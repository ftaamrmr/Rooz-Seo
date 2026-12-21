from collections.abc import Callable

import pytest

from app.services.audit_crawler import (
    CrawlFetchError,
    FetchedPage,
    SafeHTTPFetcher,
    crawl_site,
)


class FakeFetcher:
    def __init__(self) -> None:
        self.visited: list[str] = []

    def fetch(
        self,
        url: str,
        *,
        request_budget: int,
        connection_guard: Callable[[str], None],
        request_guard: Callable[[str], None],
    ) -> FetchedPage:
        assert request_budget > 0
        request_guard(url)
        connection_guard(url)
        self.visited.append(url)
        path = url.split("example.com", 1)[1]
        links = {
            "/": '<a href="/one">one</a><a href="/two">two</a>',
            "/one": "",
            "/two": "",
        }
        return FetchedPage(
            url=url,
            status_code=200,
            content_type="text/html; charset=utf-8",
            body=f"<title>Page {path}</title>{links.get(path, '')}".encode(),
            requests_used=1,
            request_urls=(url,),
        )


def test_fetcher_rejects_private_urls_and_cross_domain_redirects() -> None:
    fetcher = SafeHTTPFetcher("shop.example.com")
    with pytest.raises(CrawlFetchError, match="UnsafeURL"):
        fetcher._validate_target("http://127.0.0.1/")
    with pytest.raises(CrawlFetchError, match="CrossDomainURL"):
        fetcher._validate_target("https://other.example.com/")
    with pytest.raises(CrawlFetchError, match="InsecureRedirect"):
        fetcher._validate_target("http://shop.example.com/", "https")


def test_crawl_enforces_actual_page_limit_and_connection_guard() -> None:
    fetcher = FakeFetcher()
    guarded_urls: list[str] = []
    charged_urls: list[str] = []

    pages, _ = crawl_site(
        "shop.example.com",
        2,
        connection_guard=guarded_urls.append,
        request_guard=charged_urls.append,
        fetcher=fetcher,  # type: ignore[arg-type]
    )

    assert len(pages) == 2
    assert len(fetcher.visited) == 2
    assert len(guarded_urls) == 2
    assert charged_urls == guarded_urls
    assert fetcher.visited == [
        "https://shop.example.com/",
        "https://shop.example.com/one",
    ]



def test_dns_failure_is_charged_before_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    charged: list[str] = []

    def fail_dns(_host: str, _port: int) -> list[str]:
        assert charged == ["https://shop.example.com/"]
        raise CrawlFetchError("DNSResolutionError")

    monkeypatch.setattr("app.services.audit_crawler._resolve_public_addresses", fail_dns)
    with pytest.raises(CrawlFetchError, match="DNSResolutionError") as error:
        SafeHTTPFetcher("shop.example.com").fetch(
            "https://shop.example.com/",
            request_budget=1,
            request_guard=charged.append,
            connection_guard=lambda _url: None,
        )
    assert error.value.requests_used == 1
