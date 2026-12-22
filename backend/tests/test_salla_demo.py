import base64
import hmac
import json
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.api.deps import get_db
from app.api.routes.salla_demo import router
from app.core.config import settings
from app.models import SallaInstallation, get_datetime_utc
from app.services.salla_events import MAX_EVENT_BYTES

SECRET = b"synthetic-demo-webhook-secret"
PATH = "/salla/demo/webhook"


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Session]]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)

    def local_db() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = local_db
    key = base64.urlsafe_b64encode(b"\x02" * 32).decode("ascii")
    monkeypatch.setattr(settings, "SALLA_DEMO_ENABLED", True)
    monkeypatch.setattr(settings, "SALLA_DEMO_MERCHANT_ID", 123)
    monkeypatch.setattr(settings, "SALLA_WEBHOOK_SECRET", SecretStr(SECRET.decode()))
    monkeypatch.setattr(
        settings, "SALLA_VAULT_KEYS", SecretStr(json.dumps({"test": key}))
    )
    monkeypatch.setattr(settings, "SALLA_VAULT_ACTIVE_KEY_ID", "test")
    with TestClient(app) as client, Session(engine) as session:
        yield client, session
    engine.dispose()


def body(merchant: int = 123, *, uninstall: bool = False) -> bytes:
    if uninstall:
        return json.dumps({"event": "app.uninstalled", "merchant": merchant}).encode()
    return json.dumps(
        {
            "event": "app.store.authorize",
            "merchant": merchant,
            "data": {
                "access_token": "synthetic-access",
                "refresh_token": "synthetic-refresh",
                "expires": int(get_datetime_utc().timestamp()) + 300,
                "scope": "products.read offline_access",
                "token_type": "bearer",
            },
        }
    ).encode()


def headers(raw: bytes) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "X-Salla-Security-Strategy": "Signature",
        "X-Salla-Signature": hmac.digest(SECRET, raw, "sha256").hex(),
    }


def test_disabled_and_incomplete_config(
    demo: tuple[TestClient, Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, session = demo
    raw = body()
    monkeypatch.setattr(settings, "SALLA_DEMO_ENABLED", False)
    assert client.post(PATH, content=raw, headers=headers(raw)).status_code == 404
    monkeypatch.setattr(settings, "SALLA_DEMO_ENABLED", True)
    monkeypatch.setattr(settings, "SALLA_VAULT_KEYS", None)
    assert client.post(PATH, content=raw, headers=headers(raw)).status_code == 503
    monkeypatch.setattr(settings, "SALLA_VAULT_KEYS", SecretStr("invalid"))
    assert client.post(PATH, content=raw, headers=headers(raw)).status_code == 503
    monkeypatch.setattr(
        settings, "SALLA_WEBHOOK_SECRET", SecretStr(settings.SECRET_KEY)
    )
    assert client.post(PATH, content=raw, headers=headers(raw)).status_code == 503
    assert session.get(SallaInstallation, 123) is None


def test_signed_lifecycle_persists_and_revokes(
    demo: tuple[TestClient, Session],
) -> None:
    client, session = demo
    raw = body()
    assert client.post(PATH, content=raw, headers=headers(raw)).status_code == 204
    row = session.get_one(SallaInstallation, 123)
    assert row.status == "pending" and row.ciphertext
    assert "synthetic-access" not in row.ciphertext
    uninstall = body(uninstall=True)
    assert (
        client.post(PATH, content=uninstall, headers=headers(uninstall)).status_code
        == 204
    )
    # Replaying a genuinely signed authorization cannot resurrect access.
    assert client.post(PATH, content=raw, headers=headers(raw)).status_code == 204
    session.refresh(row)
    assert row.status == "revoked" and row.ciphertext is None


def test_reject_wrong_merchant_and_bad_signature(
    demo: tuple[TestClient, Session],
) -> None:
    client, session = demo
    wrong = body(456)
    assert client.post(PATH, content=wrong, headers=headers(wrong)).status_code == 400
    raw = body()
    invalid = headers(raw)
    invalid["X-Salla-Signature"] = "0" * 64
    response = client.post(PATH, content=raw, headers=invalid)
    assert response.status_code == 400
    assert "synthetic" not in response.text
    assert session.get(SallaInstallation, 123) is None
    assert session.get(SallaInstallation, 456) is None


@pytest.mark.parametrize(
    "extra,expected",
    [
        ({"Content-Type": "text/plain"}, 415),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Length": str(MAX_EVENT_BYTES + 1)}, 413),
        ({"Content-Length": "bad"}, 400),
    ],
)
def test_invalid_headers(
    demo: tuple[TestClient, Session], extra: dict[str, str], expected: int
) -> None:
    client, session = demo
    raw = body()
    assert (
        client.post(PATH, content=raw, headers={**headers(raw), **extra}).status_code
        == expected
    )
    assert session.get(SallaInstallation, 123) is None


def test_chunked_oversized_body_and_duplicate_signature(
    demo: tuple[TestClient, Session],
) -> None:
    client, session = demo
    raw = body()
    repeated = list(headers(raw).items()) + [("X-Salla-Signature", "0" * 64)]
    assert client.post(PATH, content=raw, headers=repeated).status_code == 400
    large = b"0" * (MAX_EVENT_BYTES + 1)
    assert (
        client.post(PATH, content=iter([large]), headers=headers(large)).status_code
        == 413
    )
    assert session.get(SallaInstallation, 123) is None
