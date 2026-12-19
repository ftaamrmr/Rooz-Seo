import pytest
from pydantic import ValidationError

from app.models import AccountOnboard, StoreCreate, normalize_store_domain
from app.security.ssrf import validate_public_http_url, validate_resolved_ip


def test_normalize_salla_store_domain() -> None:
    store = StoreCreate(
        name="  My shop  ",
        domain="HTTPS://Shop.Example/",
        platform="salla",
    )
    assert store.name == "My shop"
    assert store.domain == "shop.example"


@pytest.mark.parametrize(
    "domain",
    [
        "localhost",
        "store.local",
        "127.0.0.1",
        "https://user:pass@shop.example",
        "https://shop.example/admin",
        "shop..example",
    ],
)
def test_store_domain_rejects_unsafe_or_malformed_values(domain: str) -> None:
    with pytest.raises(ValueError):
        normalize_store_domain(domain)


def test_onboarding_rejects_platform_escalation() -> None:
    with pytest.raises(ValidationError):
        AccountOnboard(
            account_name="Account",
            store_name="Store",
            store_domain="shop.example",
            platform="custom",
        )


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://localhost/",
        "http://user:pass@shop.example/",
        "http://shop.example:8080/",
    ],
)
def test_ssrf_url_guard_rejects_private_or_unexpected_urls(url: str) -> None:
    with pytest.raises(ValueError):
        validate_public_http_url(url)


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "::1", "169.254.1.1"])
def test_ssrf_dns_guard_rejects_non_global_addresses(address: str) -> None:
    with pytest.raises(ValueError):
        validate_resolved_ip(address)
