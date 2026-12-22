from collections.abc import Callable
from unittest.mock import Mock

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

    monkeypatch.setattr(
        "app.services.audit_crawler._resolve_public_addresses", fail_dns
    )
    with pytest.raises(CrawlFetchError, match="DNSResolutionError") as error:
        SafeHTTPFetcher("shop.example.com").fetch(
            "https://shop.example.com/",
            request_budget=1,
            request_guard=charged.append,
            connection_guard=lambda _url: None,
        )
    assert error.value.requests_used == 1


def test_dns_validation_rejects_any_private_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import audit_crawler as crawler

    def answer(ip: str) -> tuple[int, int, int, str, tuple[str, int]]:
        return (2, 1, 6, "", (ip, 443))

    monkeypatch.setattr(
        crawler.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [answer("93.184.216.34"), answer("127.0.0.1")],
    )
    with pytest.raises(CrawlFetchError, match="UnsafeResolvedAddress"):
        crawler._resolve_public_addresses("shop.example.com", 443)

    monkeypatch.setattr(
        crawler.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [answer("93.184.216.34")] * 2,
    )
    assert crawler._resolve_public_addresses("shop.example.com", 443) == [
        "93.184.216.34"
    ]

    monkeypatch.setattr(crawler.socket, "getaddrinfo", lambda *_a, **_kw: [])
    with pytest.raises(CrawlFetchError, match="DNSResolutionError"):
        crawler._resolve_public_addresses("shop.example.com", 443)

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise OSError("mocked DNS failure")

    monkeypatch.setattr(crawler.socket, "getaddrinfo", unavailable)
    with pytest.raises(CrawlFetchError, match="DNSResolutionError"):
        crawler._resolve_public_addresses("shop.example.com", 443)


def test_connections_pin_ip_and_preserve_tls_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import audit_crawler as crawler

    raw = Mock()
    connect = Mock(return_value=raw)
    guard = Mock()
    monkeypatch.setattr(crawler.socket, "create_connection", connect)
    http = crawler._PinnedHTTPConnection(
        "shop.example.com", 80, "93.184.216.34", 3, guard
    )
    http.connect()
    connect.assert_called_once_with(("93.184.216.34", 80), 3)
    guard.assert_called_once()
    assert http.sock is raw

    wrapped = Mock()
    wrap = Mock(return_value=wrapped)
    monkeypatch.setattr(crawler.ssl.SSLContext, "wrap_socket", wrap)
    https = crawler._PinnedHTTPSConnection(
        "shop.example.com", 443, "93.184.216.34", 3, guard
    )
    https.connect()
    connect.assert_called_with(("93.184.216.34", 443), 3)
    wrap.assert_called_once_with(raw, server_hostname="shop.example.com")
    assert https.sock is wrapped
    wrap.side_effect = OSError("TLS setup failed")
    with pytest.raises(OSError, match="TLS setup failed"):
        https.connect()
    raw.close.assert_called_once()


def fake_response(
    status: int = 200,
    headers: dict[str, str] | None = None,
    body: bytes = b"",
) -> Mock:
    response = Mock()
    response.status = status
    response.getheader.side_effect = (headers or {}).get
    response.read.side_effect = [body, b""] if body else [b""]
    return response


@pytest.mark.parametrize(
    ("headers", "body", "error"),
    [
        ({"Content-Length": "invalid"}, b"", "InvalidContentLength"),
        ({"Content-Length": "-1"}, b"", "InvalidContentLength"),
        ({"Content-Length": "1025"}, b"", "ResponseTooLarge"),
        ({}, b"x" * 1025, "ResponseTooLarge"),
        ({"Content-Length": "2"}, b"ok", None),
    ],
)
def test_bounded_response_body(
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
    body: bytes,
    error: str | None,
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "AUDIT_MAX_RESPONSE_BYTES", 1024)
    response = fake_response(headers=headers, body=body)
    if error:
        with pytest.raises(CrawlFetchError, match=error):
            SafeHTTPFetcher._response_body(response)
    else:
        assert SafeHTTPFetcher._response_body(response) == body


def test_request_uses_pinned_transport_and_closes_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import audit_crawler as crawler

    connection = Mock()
    create_http = Mock(return_value=connection)
    create_https = Mock(return_value=connection)
    monkeypatch.setattr(crawler, "_PinnedHTTPConnection", create_http)
    monkeypatch.setattr(crawler, "_PinnedHTTPSConnection", create_https)
    fetcher = SafeHTTPFetcher("shop.example.com")
    guard = Mock()
    for scheme, port, create in [
        ("http", 80, create_http),
        ("https", 443, create_https),
    ]:
        result, response = fetcher._request(
            f"{scheme}://shop.example.com/path?q=test", "93.184.216.34", guard
        )
        assert result is connection
        assert response is connection.getresponse.return_value
        assert create.call_args.args[:3] == ("shop.example.com", port, "93.184.216.34")
        assert connection.request.call_args.args == ("GET", "/path?q=test")
    connection.request.side_effect = OSError("mocked connection failure")
    with pytest.raises(CrawlFetchError, match="OSError"):
        fetcher._request("https://shop.example.com/", "93.184.216.34", guard)
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    ("destination", "budget", "expected_error", "expected_requests"),
    [
        ("/next", 2, None, 2),
        ("/next", 1, "RequestBudgetExhausted", 1),
        ("https://other.example.com/", 2, "CrossDomainURL", 1),
        ("http://shop.example.com/", 2, "InsecureRedirect", 1),
    ],
)
def test_redirects_revalidate_and_charge_each_attempt(
    monkeypatch: pytest.MonkeyPatch,
    destination: str,
    budget: int,
    expected_error: str | None,
    expected_requests: int,
) -> None:
    from app.services import audit_crawler as crawler

    charged: list[str] = []
    redirect_response = fake_response(302, {"Location": destination})
    final_response = fake_response(200, {"Content-Type": "text/html"}, b"<h1>OK</h1>")
    connection = Mock()
    request = Mock(
        side_effect=[(connection, redirect_response), (connection, final_response)]
    )
    monkeypatch.setattr(
        crawler, "_resolve_public_addresses", lambda *_: ["93.184.216.34"]
    )
    monkeypatch.setattr(SafeHTTPFetcher, "_request", request)
    fetcher = SafeHTTPFetcher("shop.example.com")
    if expected_error in {"CrossDomainURL", "InsecureRedirect"}:
        with pytest.raises(CrawlFetchError, match=expected_error) as exc:
            fetcher.fetch(
                "https://shop.example.com/",
                request_budget=budget,
                connection_guard=lambda _: None,
                request_guard=charged.append,
            )
        assert exc.value.requests_used == expected_requests
    else:
        page = fetcher.fetch(
            "https://shop.example.com/",
            request_budget=budget,
            connection_guard=lambda _: None,
            request_guard=charged.append,
        )
        assert page.error_type == expected_error
        assert page.requests_used == expected_requests
    assert len(charged) == request.call_count == expected_requests


@pytest.mark.parametrize(
    ("headers", "body", "error"),
    [
        ({"Content-Encoding": "gzip"}, b"", "UnsupportedContentEncoding"),
        ({"Content-Length": "99999999"}, b"", "ResponseTooLarge"),
    ],
)
def test_fetch_rejects_unsafe_response(
    monkeypatch: pytest.MonkeyPatch,
    headers: dict[str, str],
    body: bytes,
    error: str,
) -> None:
    from app.services import audit_crawler as crawler

    connection = Mock()
    response = fake_response(headers=headers, body=body)
    monkeypatch.setattr(
        crawler, "_resolve_public_addresses", lambda *_: ["93.184.216.34"]
    )
    monkeypatch.setattr(
        SafeHTTPFetcher, "_request", Mock(return_value=(connection, response))
    )
    fetcher = SafeHTTPFetcher("shop.example.com")
    if error == "UnsupportedContentEncoding":
        with pytest.raises(CrawlFetchError, match=error):
            fetcher.fetch(
                "https://shop.example.com/",
                request_budget=1,
                connection_guard=lambda _: None,
                request_guard=lambda _: None,
            )
    else:
        page = fetcher.fetch(
            "https://shop.example.com/",
            request_budget=1,
            connection_guard=lambda _: None,
            request_guard=lambda _: None,
        )
        assert page.error_type == error
    connection.close.assert_called_once()
    response.close.assert_called_once()


def test_parser_and_findings_measure_actual_html() -> None:
    from app.services.audit_crawler import _findings_for_page, parse_html

    url = "https://shop.example.com/"
    parsed = parse_html(
        b"<title>" + b"x" * 61 + b"</title>"
        b'<meta name="description" content="short">'
        b'<meta name="robots" content="noindex">'
        b'<link rel="canonical" href="/canonical">'
        b'<h1>A</h1><h1>B</h1><a href="/item">Item</a>'
        b'<a rel="nofollow" href="/skip">Skip</a>',
        "text/html; charset=not-a-real-charset",
    )
    assert parsed.links == ["/item"]
    assert parsed.robots_noindex
    assert parsed.h1_count == 2
    codes = {
        finding.code
        for finding in _findings_for_page(url, 200, parsed, "shop.example.com")
    }
    assert codes == {
        "title_long",
        "meta_description_length",
        "robots_noindex",
        "h1_multiple",
        "canonical_mismatch",
    }
    external = parse_html(
        b'<link rel="canonical" href="https://other.example.com/">', None
    )
    codes = {
        finding.code
        for finding in _findings_for_page(url, 200, external, "shop.example.com")
    }
    assert "canonical_out_of_scope" in codes
    assert "title_missing" in codes
    assert (
        _findings_for_page(url, 404, None, "shop.example.com")[0].code == "http_error"
    )


def test_crawl_records_fetch_error_without_following_external_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import audit_crawler as crawler

    url = "https://shop.example.com/"
    root_response = fake_response(
        headers={"Content-Type": "text/html"},
        body=(
            b'<a href="https://other.example.com/">External</a><a href="/item">Item</a>'
        ),
    )
    connection = Mock()
    request = Mock(
        side_effect=[
            (connection, root_response),
            CrawlFetchError("ConnectionError"),
        ]
    )
    monkeypatch.setattr(
        crawler, "_resolve_public_addresses", lambda *_: ["93.184.216.34"]
    )
    monkeypatch.setattr(SafeHTTPFetcher, "_request", request)
    saved = Mock()
    charged: list[str] = []
    pages, findings = crawl_site(
        "shop.example.com",
        3,
        connection_guard=lambda _: None,
        request_guard=charged.append,
        on_page=saved,
    )
    assert charged == [url, url + "item"]
    assert len(pages) == saved.call_count == 2
    assert any(finding.code == "page_fetch_failed" for finding in findings)


@pytest.mark.parametrize(
    ("markup", "invalid", "unchecked"),
    [
        (
            b'<script type="application/ld+json">{"@context":"https://example.org"}</script>',
            0,
            0,
        ),
        (b'<script type="application/ld+json">{"name": "broken",}</script>', 1, 0),
        (b'<script type="application/ld+json">{"number": NaN}</script>', 1, 0),
        (b'<script type="application/ld+json"></script>', 1, 0),
        (b'<script type="application/json">not json</script>', 0, 0),
        (
            b'<script type="application/ld+json" src="https://external.example/">bad</script>',
            0,
            1,
        ),
        (b'<script type="application/ld+json">{"unfinished":', 0, 1),
        (
            b'<script type="application/ld+json">{"large":"'
            + b"x" * (64 * 1024)
            + b'"}</script>',
            0,
            1,
        ),
        (b'<script type="application/ld+json">{}</script>' * 9, 0, 1),
        (
            b'<script type="application/ld+json">'
            + b"[" * 2000
            + b"0"
            + b"]" * 2000
            + b"</script>",
            0,
            1,
        ),
        (
            b'<script type="application/ld+json">{"number":'
            + b"9" * 5000
            + b"}</script>",
            0,
            0,
        ),
        (
            b'<script type="application/ld+json">{"text":"'
            + b"[" * 100
            + b'"}</script>',
            0,
            0,
        ),
    ],
)
def test_json_ld_syntax_checks_are_bounded_and_redacted(
    markup: bytes, invalid: int, unchecked: int
) -> None:
    from app.services.audit_crawler import _findings_for_page, parse_html

    parsed = parse_html(markup, "text/html")
    assert parsed.invalid_json_ld_blocks == invalid
    assert parsed.unchecked_json_ld_blocks == unchecked
    findings = [
        finding
        for finding in _findings_for_page(
            "https://shop.example.com/", 200, parsed, "shop.example.com"
        )
        if finding.code.startswith("json_ld_")
    ]
    assert {finding.code for finding in findings} == (
        ({"json_ld_invalid"} if invalid else set())
        | ({"json_ld_unchecked"} if unchecked else set())
    )
    assert all("external.example" not in finding.evidence for finding in findings)
    assert all("broken" not in finding.evidence for finding in findings)


def test_json_ld_syntax_findings_are_not_inferred_from_non_200_pages() -> None:
    from app.services.audit_crawler import _findings_for_page, parse_html

    parsed = parse_html(
        b'<script type="application/ld+json">not JSON</script>', "text/html"
    )
    assert parsed.invalid_json_ld_blocks == 1
    assert not any(
        finding.code.startswith("json_ld_")
        for finding in _findings_for_page(
            "https://shop.example.com/", 302, parsed, "shop.example.com"
        )
    )


@pytest.mark.parametrize(
    ("markup", "expected"),
    [
        (
            b'<meta name="robots" content="nosnippet">'
            b'<meta name="googlebot" content="noindex">'
            b'<div data-nosnippet="false">private</div>'
            b"<span data-nosnippet>private</span>"
            b"<p data-nosnippet>unsupported element</p>",
            {"geo_googlebot_noindex", "geo_snippet_blocked", "geo_data_nosnippet"},
        ),
        (
            b'<meta name="Googlebot" content="index, MAX-SNIPPET : 0">',
            {"geo_snippet_blocked"},
        ),
        (
            b'<meta name="robots" content="none">'
            b'<meta name="googlebot" content="noindex">',
            set(),
        ),
        (
            b'<meta name="robots" content="xnosnippet, max-snippet:01">'
            b'<meta name="googlebot-news" content="nosnippet,noindex">'
            b'<meta name="robots" content="notnoindex,max-snippet:-1">',
            set(),
        ),
        (
            b'<meta name="robots" content="max-snippet:0.5">',
            set(),
        ),
        (
            b'<script type="application/ld+json">{"@graph":['
            b'{"@type":"Product","name":"SENSITIVE-NAME"},'
            b'{"@type":["Thing","https://schema.org/Product"],"description":"SENSITIVE-DESC"},'
            b'{"@type":"Organization"},'
            b'{"@type":"Product","name":{"@value":"name"},"description":["desc"]}'
            b"]}</script>",
            {"geo_product_name_review", "geo_product_description_review"},
        ),
        (
            b'<script type="application/ld+json">'
            b'{"@context":{"Product":{"@type":"Product"}},"@type":"Organization",'
            b'"other":{"@type":"Product"},"name":"real"}</script>',
            set(),
        ),
        (
            b'<script type="application/ld+json">'
            b'{"@type":"Product","name":"valid","description":"valid"}</script>'
            b'<script type="application/ld+json">{"@type":"Product",}</script>'
            b'<script type="application/ld+json" src="https://external.example/">'
            b'{"@type":"Product"}</script>',
            set(),
        ),
    ],
)
def test_geo_html_reviews_are_literal_and_redacted(
    markup: bytes, expected: set[str]
) -> None:
    from app.services.audit_crawler import _findings_for_page, parse_html

    parsed = parse_html(markup, "text/html")
    findings = _findings_for_page(
        "https://shop.example.com/", 200, parsed, "shop.example.com"
    )
    geo = [finding for finding in findings if finding.code.startswith("geo_")]
    assert {finding.code for finding in geo} == expected
    assert all(finding.severity == "info" for finding in geo)
    assert all("SENSITIVE" not in finding.evidence for finding in geo)
    assert all("external.example" not in finding.evidence for finding in geo)
    assert not any(
        finding.code.startswith("geo_")
        for finding in _findings_for_page(
            "https://shop.example.com/", 302, parsed, "shop.example.com"
        )
    )


def test_geo_product_reviews_never_inspect_unchecked_or_invalid_blocks() -> None:
    from app.services.audit_crawler import parse_html

    parsed = parse_html(
        b'<script type="application/ld+json">{"@type":"Product",}</script>'
        + b'<script type="application/ld+json">{"a":true}</script>' * 7
        + b'<script type="application/ld+json">{"@type":"Product"}</script>',
        "text/html",
    )
    assert parsed.invalid_json_ld_blocks == 1
    assert parsed.unchecked_json_ld_blocks == 1
    assert parsed.product_nodes_missing_name == 0
    assert parsed.product_nodes_missing_description == 0


def test_geo_robots_meta_uses_exact_directives() -> None:
    from app.services.audit_crawler import parse_html

    assert not parse_html(
        b'<meta name="robots" content="notnoindex">', "text/html"
    ).robots_noindex
    assert parse_html(
        b'<meta name="robots" content="none">', "text/html"
    ).robots_noindex
