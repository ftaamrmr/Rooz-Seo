import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from app.services.salla_identity import SallaIdentityError
from app.services.salla_remote import (
    HARD_TIMEOUT_SECONDS,
    DeadlineIdentityTransport,
    DeadlineProductTransport,
)
from app.services.salla_remote_worker import perform_request


def test_deadline_worker_passes_secret_only_via_stdin() -> None:
    token = "synthetic-secret"
    with patch("app.services.salla_remote.subprocess.run") as runner:
        runner.return_value = subprocess.CompletedProcess(
            [], 0, stdout=b"{}", stderr=None
        )
        assert (
            DeadlineIdentityTransport().request("introspect", token, app_id=123)
            == b"{}"
        )
        args, kwargs = runner.call_args
        assert token not in repr(args)
        assert token not in repr(kwargs["env"])
        assert json.loads(kwargs["input"]) == {
            "endpoint": "introspect",
            "token": token,
            "app_id": 123,
        }
        assert kwargs["timeout"] == HARD_TIMEOUT_SECONDS
        assert kwargs["stderr"] == subprocess.DEVNULL
        assert kwargs["env"] == {"PATH": kwargs["env"]["PATH"], "PYTHONUTF8": "1"}


def test_timeout_and_child_error_are_redacted() -> None:
    with patch("app.services.salla_remote.subprocess.run") as runner:
        runner.side_effect = subprocess.TimeoutExpired(
            "child", 12, output=b"synthetic-secret"
        )
        with pytest.raises(SallaIdentityError) as caught:
            DeadlineProductTransport().first_page("synthetic-secret")
        assert "synthetic-secret" not in str(caught.value)
        runner.side_effect = None
        runner.return_value = subprocess.CompletedProcess(
            [], 1, stdout=b"synthetic-secret"
        )
        with pytest.raises(SallaIdentityError) as caught:
            DeadlineProductTransport().first_page("synthetic-secret")
        assert "synthetic-secret" not in str(caught.value)
        runner.return_value = subprocess.CompletedProcess(
            [], 0, stdout=b"0" * (2 * 1024 * 1024 + 1)
        )
        with pytest.raises(SallaIdentityError):
            DeadlineProductTransport().first_page("synthetic-secret")


def test_worker_default_reads_first_fixed_product_page() -> None:
    payload = json.dumps(
        {"endpoint": "products", "token": "synthetic", "app_id": None}
    ).encode()
    with patch(
        "app.services.salla_remote_worker._pinned_json_request", return_value=b"{}"
    ) as request:
        assert perform_request(payload) == b"{}"
        args = request.call_args.args
        assert args[:3] == (
            "api.salla.dev",
            "/admin/v2/products?page=1&per_page=20",
            "GET",
        )
        assert args[3]["Authorization"] == "Bearer synthetic"
        assert args[4] is None


@pytest.mark.parametrize(
    "payload",
    [
        b"invalid",
        b'{"endpoint":"https://example.com","token":"synthetic","app_id":null}',
        b'{"endpoint":"products","token":"synthetic","app_id":1}',
        b'{"endpoint":"products","token":"bad\\nheader","app_id":null}',
        b'{"endpoint":"products","token":"synthetic","app_id":null,"page":4}',
        b'{"endpoint":"products","token":"synthetic","app_id":null,"page":true}',
        b'{"endpoint":"products","token":"synthetic","app_id":null,"page":"2"}',
        b'{"endpoint":"products","token":"synthetic","app_id":null,"page":0}',
        b'{"endpoint":"userinfo","token":"synthetic","app_id":null,"page":2}',
    ],
)
def test_worker_rejects_unapproved_requests(payload: bytes) -> None:
    with patch("app.services.salla_remote_worker._pinned_json_request") as network:
        with pytest.raises(SallaIdentityError):
            perform_request(payload)
        network.assert_not_called()


def test_real_child_rejects_bad_input_without_network() -> None:
    # Exercise the same module import, stdin and redacted process exit as the
    # production wrapper; the supplied malformed request cannot invoke I/O.
    result = subprocess.run(
        [sys.executable, "-m", "app.services.salla_remote_worker"],
        cwd=Path(__file__).resolve().parents[1],
        input=b'{"endpoint":"unsupported","token":"synthetic-secret","app_id":null}',
        capture_output=True,
        timeout=HARD_TIMEOUT_SECONDS,
        check=False,
    )
    assert result.returncode == 1
    assert result.stdout == b"" and result.stderr == b""


@pytest.mark.parametrize("number", [2, 3])
def test_worker_reads_only_numbered_fixed_pages(number: int) -> None:
    with patch(
        "app.services.salla_remote_worker._pinned_json_request", return_value=b"{}"
    ) as request:
        payload = json.dumps(
            {
                "endpoint": "products",
                "token": "synthetic",
                "app_id": None,
                "page": number,
            }
        ).encode()
        assert perform_request(payload) == b"{}"
        assert request.call_args.args[:3] == (
            "api.salla.dev",
            f"/admin/v2/products?page={number}&per_page=20",
            "GET",
        )


def test_parent_rejects_out_of_range_page() -> None:
    with patch("app.services.salla_remote.subprocess.run") as runner:
        with pytest.raises(SallaIdentityError):
            DeadlineProductTransport().page("synthetic", 4)
        runner.assert_not_called()
