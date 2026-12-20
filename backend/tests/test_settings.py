import pytest
from pydantic import ValidationError

from app.core.config import Settings


def valid_settings(**overrides: str) -> dict[str, str]:
    values = {
        "PROJECT_NAME": "Rooz SEO",
        "SECRET_KEY": "test_only_key_with_at_least_32_characters",
        "DATABASE_URL": "postgresql://test:test@localhost/app",
        "FIRST_SUPERUSER": "admin@example.com",
        "FIRST_SUPERUSER_PASSWORD": "test-only-password-12345",
        "FASTAPI_ENV": "production",
    }
    return {**values, **overrides}


def test_settings_accept_strong_test_configuration() -> None:
    settings = Settings(_env_file=None, **valid_settings())
    assert settings.FASTAPI_ENV == "production"


@pytest.mark.parametrize(
    "overrides",
    [
        {"SECRET_KEY": "too-short"},
        {"SECRET_KEY": "replace_with_a_real_secret_at_least_32_chars"},
        {"DATABASE_URL": "postgresql://test:replace_with_password@localhost/app"},
        {"FIRST_SUPERUSER_PASSWORD": "replace_with_password"},
    ],
)
def test_production_settings_reject_placeholder_or_weak_secrets(
    overrides: dict[str, str],
) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **valid_settings(**overrides))
