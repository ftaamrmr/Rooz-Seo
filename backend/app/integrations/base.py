from typing import Protocol


class IntegrationProvider(Protocol):
    provider_id: str

    def is_configured(self) -> bool: ...


PROVIDER_IDS = (
    "salla",
    "google_search_console",
    "google_analytics_4",
    "pagespeed_insights",
    "scrapy",
    "lighthouse",
    "openai_compatible",
    "groq",
)
