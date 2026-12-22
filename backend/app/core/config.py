import uuid
import warnings
from typing import Literal, Self

from pydantic import (
    EmailStr,
    Field,
    HttpUrl,
    PostgresDsn,
    SecretStr,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
    )
    API_V1_STR: str = "/api/v1"
    # 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    FASTAPI_ENV: Literal["development", "production", "test"] | None = None

    PROJECT_NAME: str
    SECRET_KEY: str = Field(min_length=32)
    SENTRY_DSN: HttpUrl | None = None
    DATABASE_URL: PostgresDsn
    REDIS_URL: str = "redis://redis:6379/0"
    SIGNUP_RATE_LIMIT: int = Field(default=5, ge=1)
    SIGNUP_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=3600, ge=1)
    MAX_ACCOUNTS_PER_USER: int = Field(default=5, ge=1)
    # Off by default, and restricted to one configured demo merchant.
    SALLA_DEMO_ENABLED: bool = False
    SALLA_DEMO_LINK_ENABLED: bool = False
    SALLA_DEMO_PRODUCT_SYNC_ENABLED: bool = False
    SALLA_DEMO_MULTI_PAGE_ENABLED: bool = False
    SALLA_DEMO_AI_DRAFT_ENABLED: bool = False
    SALLA_DEMO_AI_EGRESS_VERIFIED: bool = False
    GROQ_API_KEY: SecretStr | None = None
    SALLA_DEMO_EGRESS_VERIFIED: bool = False
    SALLA_DEMO_ACCOUNT_ID: uuid.UUID | None = None
    SALLA_DEMO_APP_ID: int | None = Field(default=None, ge=1, le=2**63 - 1)
    SALLA_DEMO_MERCHANT_ID: int | None = Field(default=None, ge=1, le=2**63 - 1)
    SALLA_WEBHOOK_SECRET: SecretStr | None = None
    SALLA_VAULT_KEYS: SecretStr | None = None
    SALLA_VAULT_ACTIVE_KEY_ID: str | None = None
    AUDIT_RESERVATIONS_ENABLED: bool = False
    AUDIT_CRAWLING_ENABLED: bool = False
    AUDIT_DISPATCH_ENABLED: bool = False
    AUDIT_MAX_PAGES_PER_RUN: int = Field(default=100, ge=1)
    AUDIT_MAX_CONCURRENT_PER_ACCOUNT: int = Field(default=1, ge=1)
    AUDIT_MAX_CONCURRENT_GLOBAL: int = Field(default=2, ge=1)
    AUDIT_RESERVATION_TTL_SECONDS: int = Field(default=900, ge=60)
    AUDIT_JOB_LEASE_SECONDS: int = Field(default=120, ge=30, le=1800)
    AUDIT_HTTP_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=30)
    AUDIT_MAX_RESPONSE_BYTES: int = Field(default=2097152, ge=1024, le=10485760)

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value: str | PostgresDsn) -> str:
        database_url = str(value)
        for scheme in ("postgres://", "postgresql://"):
            if database_url.startswith(scheme):
                return database_url.replace(scheme, "postgresql+psycopg://", 1)
        return database_url

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    EMAIL_RESET_TOKEN_EXPIRE_HOURS: int = 48

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str = Field(min_length=12, max_length=128)

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value and (
            value.lower() == "changethis" or value.lower().startswith("replace_with_")
        ):
            message = (
                f"The value of {var_name} is a known placeholder; "
                "replace it with a unique secret before deployment."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        for host in self.DATABASE_URL.hosts():
            self._check_default_secret("DATABASE_URL password", host["password"])
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore # ty: ignore[unused-ignore-comment]


def audit_dispatch_enabled() -> bool:
    return (
        settings.AUDIT_RESERVATIONS_ENABLED
        and settings.AUDIT_CRAWLING_ENABLED
        and settings.AUDIT_DISPATCH_ENABLED
    )
