import json
import re
import socket
import ssl
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException, HTTPResponse, HTTPSConnection
from time import monotonic
from urllib.parse import urljoin, urlsplit, urlunsplit

from app.core.config import settings
from app.security.ssrf import validate_public_http_url, validate_resolved_ip

MAX_REDIRECTS_PER_PAGE = 5
MAX_CRAWL_SECONDS = 900
MAX_LINKS_PER_PAGE = 1000
READ_CHUNK_BYTES = 64 * 1024
MAX_JSON_LD_BLOCKS = 8
MAX_JSON_LD_CHARS = 64 * 1024
MAX_JSON_LD_DEPTH = 64


class CrawlFetchError(ValueError):
    def __init__(
        self,
        error_type: str,
        *,
        status_code: int | None = None,
        content_type: str | None = None,
        response_bytes: int = 0,
        request_urls: tuple[str, ...] = (),
        requests_used: int = 0,
    ) -> None:
        super().__init__(error_type)
        self.error_type = error_type
        self.status_code = status_code
        self.content_type = content_type
        self.response_bytes = response_bytes
        self.request_urls = request_urls
        self.requests_used = requests_used


@dataclass(frozen=True)
class FetchedPage:
    url: str
    status_code: int
    content_type: str | None
    body: bytes
    requests_used: int
    error_type: str | None = None
    request_urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParsedPage:
    title: str | None
    meta_description: str | None
    h1_count: int
    canonical_url: str | None
    robots_noindex: bool
    links: list[str]
    invalid_json_ld_blocks: int = 0
    unchecked_json_ld_blocks: int = 0
    googlebot_noindex: bool = False
    snippet_blocked: bool = False
    data_nosnippet_elements: int = 0
    product_nodes_missing_name: int = 0
    product_nodes_missing_description: int = 0


@dataclass(frozen=True)
class CrawlFinding:
    url: str
    code: str
    severity: str
    evidence: str


def _reject_json_constant(_value: str) -> None:
    # NaN and Infinity are accepted by Python's decoder, but are not JSON.
    raise ValueError("Invalid JSON constant")


def _json_nesting_exceeds_limit(value: str) -> bool:
    depth = 0
    in_string = False
    escaped = False
    for character in value:
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
        elif character == '"':
            in_string = True
        elif character in "[{":
            depth += 1
            if depth > MAX_JSON_LD_DEPTH:
                return True
        elif character in "]}":
            depth = max(0, depth - 1)
    return False


def _has_robots_directive(content: str, directive: str) -> bool:
    # Do not match a directive hidden inside an unrelated token or value.
    return directive in re.split(r"[,\s]+", content.lower())


def _blocks_text_snippet(content: str) -> bool:
    return _has_robots_directive(content, "nosnippet") or bool(
        re.search(r"(?:^|[,\s])max-snippet\s*:\s*0+(?=$|[,\s])", content.lower())
    )


_PRODUCT_TYPES = ("Product", "https://schema.org/Product", "http://schema.org/Product")


def _missing_literal_field(node: dict[str, object], key: str) -> bool:
    value = node.get(key)
    # Do not treat complex JSON-LD value objects or language maps as absent.
    return (
        value is None or (isinstance(value, str) and not value.strip()) or value == []
    )


def _review_product_declarations(document: object) -> tuple[int, int]:
    """Inspect literal top-level/@graph Product declarations, not JSON-LD semantics."""
    pending: list[object] = [document]
    missing_name = 0
    missing_description = 0
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            graph = node.get("@graph")
            if isinstance(graph, (list, dict)):
                pending.append(graph)
            declared = node.get("@type")
            types = declared if isinstance(declared, list) else [declared]
            if any(
                isinstance(value, str) and value in _PRODUCT_TYPES for value in types
            ):
                # These are literal fields only. Aliases and @nest may supply
                # them semantically; this is a review hint, never validation.
                missing_name += int(_missing_literal_field(node, "name"))
                missing_description += int(_missing_literal_field(node, "description"))
    return missing_name, missing_description


class _SEOParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.description: str | None = None
        self.canonical: str | None = None
        self.robots_noindex = False
        self.googlebot_noindex = False
        self.snippet_blocked = False
        self.data_nosnippet_elements = 0
        self.product_nodes_missing_name = 0
        self.product_nodes_missing_description = 0
        self.h1_count = 0
        self.links: list[str] = []
        self._in_title = False
        self._json_ld_blocks = 0
        self._json_ld_active = False
        self._json_ld_skip = False
        self._json_ld_parts: list[str] = []
        self._json_ld_chars = 0
        self.invalid_json_ld_blocks = 0
        self.unchecked_json_ld_blocks = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value for key, value in attrs}
        if tag in {"div", "span", "section"} and "data-nosnippet" in attributes:
            self.data_nosnippet_elements += 1
        if tag == "title":
            self._in_title = True
        elif (
            tag == "script"
            and (attributes.get("type") or "").split(";", 1)[0].strip().lower()
            == "application/ld+json"
        ):
            self._json_ld_blocks += 1
            self._json_ld_active = True
            self._json_ld_skip = (
                self._json_ld_blocks > MAX_JSON_LD_BLOCKS or "src" in attributes
            )
            self._json_ld_parts = []
            self._json_ld_chars = 0
            if self._json_ld_skip:
                self.unchecked_json_ld_blocks += 1
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "meta":
            name = (attributes.get("name") or "").strip().lower()
            content = (attributes.get("content") or "").strip()
            if name == "description" and self.description is None:
                self.description = content[:2000]
            elif name in {"robots", "googlebot"}:
                noindex = _has_robots_directive(content, "noindex") or (
                    _has_robots_directive(content, "none")
                )
                if name == "robots" and noindex:
                    self.robots_noindex = True
                elif name == "googlebot" and noindex:
                    self.googlebot_noindex = True
                if _blocks_text_snippet(content):
                    self.snippet_blocked = True
        elif tag == "link":
            rel = (attributes.get("rel") or "").lower().split()
            href = attributes.get("href")
            if "canonical" in rel and href and self.canonical is None:
                self.canonical = href.strip()[:2048]
        elif tag == "a" and len(self.links) < MAX_LINKS_PER_PAGE:
            href = attributes.get("href")
            rel = (attributes.get("rel") or "").lower().split()
            if href and "nofollow" not in rel:
                self.links.append(href.strip()[:2048])

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._json_ld_active:
            if not self._json_ld_skip:
                document = "".join(self._json_ld_parts)
                if _json_nesting_exceeds_limit(document):
                    self.unchecked_json_ld_blocks += 1
                else:
                    try:
                        # Syntax and literal field hints only. No script execution,
                        # context expansion, remote fetch, or raw value retention.
                        value = json.loads(
                            document,
                            parse_int=str,
                            parse_float=str,
                            parse_constant=_reject_json_constant,
                        )
                        missing_name, missing_description = (
                            _review_product_declarations(value)
                        )
                        self.product_nodes_missing_name += missing_name
                        self.product_nodes_missing_description += missing_description
                    except RecursionError:
                        self.unchecked_json_ld_blocks += 1
                    except ValueError:
                        self.invalid_json_ld_blocks += 1
            self._json_ld_active = False
            self._json_ld_parts = []

    def handle_data(self, data: str) -> None:
        if self._json_ld_active:
            if not self._json_ld_skip:
                self._json_ld_chars += len(data)
                if self._json_ld_chars > MAX_JSON_LD_CHARS:
                    self._json_ld_skip = True
                    self._json_ld_parts = []
                    self.unchecked_json_ld_blocks += 1
                else:
                    self._json_ld_parts.append(data)
        elif self._in_title:
            self.title_parts.append(data)

    def finish_json_ld(self) -> None:
        # An unterminated script may be incomplete markup rather than invalid
        # JSON. Record an unchecked block instead of inferring a syntax error.
        if self._json_ld_active and not self._json_ld_skip:
            self.unchecked_json_ld_blocks += 1
        self._json_ld_parts = []
        self._json_ld_active = False


def parse_html(body: bytes, content_type: str | None) -> ParsedPage:
    parser = _SEOParser()
    if content_type:
        charset = "utf-8"
        for parameter in content_type.split(";")[1:]:
            key, separator, value = parameter.strip().partition("=")
            if separator and key.lower() == "charset":
                charset = value.strip().strip("\"'")[:40]
                break
    else:
        charset = "utf-8"
    try:
        decoded = body.decode(charset, errors="replace")
    except LookupError:
        decoded = body.decode("utf-8", errors="replace")
    parser.feed(decoded)
    parser.finish_json_ld()
    title = " ".join(" ".join(parser.title_parts).split())[:1000] or None
    return ParsedPage(
        title=title,
        meta_description=parser.description,
        h1_count=parser.h1_count,
        canonical_url=parser.canonical,
        robots_noindex=parser.robots_noindex,
        links=parser.links,
        invalid_json_ld_blocks=parser.invalid_json_ld_blocks,
        unchecked_json_ld_blocks=parser.unchecked_json_ld_blocks,
        googlebot_noindex=parser.googlebot_noindex,
        snippet_blocked=parser.snippet_blocked,
        data_nosnippet_elements=parser.data_nosnippet_elements,
        product_nodes_missing_name=parser.product_nodes_missing_name,
        product_nodes_missing_description=parser.product_nodes_missing_description,
    )


def _resolve_public_addresses(host: str, port: int) -> list[str]:
    try:
        answers = socket.getaddrinfo(
            host, port, family=socket.AF_UNSPEC, type=socket.SOCK_STREAM
        )
    except OSError as exc:
        raise CrawlFetchError("DNSResolutionError") from exc

    addresses: list[str] = []
    for answer in answers:
        try:
            raw_address = answer[4][0]
            if not isinstance(raw_address, str):
                raise ValueError("Unexpected DNS answer")
            address = validate_resolved_ip(raw_address)
        except ValueError as exc:
            raise CrawlFetchError("UnsafeResolvedAddress") from exc
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise CrawlFetchError("DNSResolutionError")
    return addresses


class _PinnedHTTPConnection(HTTPConnection):
    def __init__(
        self,
        host: str,
        port: int,
        pinned_ip: str,
        timeout: int,
        connection_guard: Callable[[], None],
    ) -> None:
        super().__init__(host, port, timeout=timeout)
        self._pinned_ip = pinned_ip
        self._connection_guard = connection_guard

    def connect(self) -> None:
        self._connection_guard()
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout)


class _PinnedHTTPSConnection(HTTPSConnection):
    def __init__(
        self,
        host: str,
        port: int,
        pinned_ip: str,
        timeout: int,
        connection_guard: Callable[[], None],
    ) -> None:
        self._ssl_context = ssl.create_default_context()
        super().__init__(host, port, timeout=timeout, context=self._ssl_context)
        self._pinned_ip = pinned_ip
        self._connection_guard = connection_guard

    def connect(self) -> None:
        self._connection_guard()
        raw_socket = socket.create_connection(
            (self._pinned_ip, self.port), self.timeout
        )
        try:
            self.sock = self._ssl_context.wrap_socket(
                raw_socket, server_hostname=self.host
            )
        except BaseException:
            raw_socket.close()
            raise


class SafeHTTPFetcher:
    def __init__(self, approved_domain: str) -> None:
        self.approved_domain = approved_domain.rstrip(".").lower()

    def _validate_target(self, value: str, previous_scheme: str | None = None) -> str:
        if any(ord(character) < 32 or ord(character) == 127 for character in value):
            raise CrawlFetchError("UnsafeURL")
        try:
            validate_public_http_url(value)
        except ValueError as exc:
            raise CrawlFetchError("UnsafeURL") from exc
        parsed = urlsplit(value)
        host = (parsed.hostname or "").rstrip(".").lower()
        if host != self.approved_domain:
            raise CrawlFetchError("CrossDomainURL")
        if previous_scheme == "https" and parsed.scheme != "https":
            raise CrawlFetchError("InsecureRedirect")
        if len(value) > 2048:
            raise CrawlFetchError("URLTooLong")
        return urlunsplit(
            (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", "", "")
        )

    @staticmethod
    def _response_body(response: HTTPResponse) -> bytes:
        length = response.getheader("Content-Length")
        if length:
            try:
                declared_length = int(length)
                if declared_length < 0:
                    raise ValueError("Negative content length")
            except ValueError as exc:
                raise CrawlFetchError(
                    "InvalidContentLength",
                    status_code=response.status,
                    content_type=response.getheader("Content-Type"),
                ) from exc
            if declared_length > settings.AUDIT_MAX_RESPONSE_BYTES:
                raise CrawlFetchError(
                    "ResponseTooLarge",
                    status_code=response.status,
                    content_type=response.getheader("Content-Type"),
                )

        body = bytearray()
        while chunk := response.read(
            min(READ_CHUNK_BYTES, settings.AUDIT_MAX_RESPONSE_BYTES + 1 - len(body))
        ):
            body.extend(chunk)
            if len(body) > settings.AUDIT_MAX_RESPONSE_BYTES:
                raise CrawlFetchError(
                    "ResponseTooLarge",
                    status_code=response.status,
                    content_type=response.getheader("Content-Type"),
                    response_bytes=len(body),
                )
        return bytes(body)

    def _request(
        self,
        url: str,
        ip: str,
        connection_guard: Callable[[], None],
    ) -> tuple[HTTPConnection, HTTPResponse]:
        parsed = urlsplit(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        connection_type = (
            _PinnedHTTPSConnection
            if parsed.scheme == "https"
            else _PinnedHTTPConnection
        )
        connection = connection_type(
            parsed.hostname or "",
            port,
            ip,
            settings.AUDIT_HTTP_TIMEOUT_SECONDS,
            connection_guard,
        )
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        try:
            connection.request(
                "GET",
                path,
                headers={
                    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.1",
                    "Accept-Encoding": "identity",
                    "User-Agent": "RoozSEO-Audit/1.0",
                    "Connection": "close",
                },
            )
            return connection, connection.getresponse()
        except (HTTPException, OSError, ssl.SSLError) as exc:
            connection.close()
            raise CrawlFetchError(type(exc).__name__) from exc

    def fetch(
        self,
        url: str,
        *,
        request_budget: int,
        connection_guard: Callable[[str], None],
        request_guard: Callable[[str], None],
    ) -> FetchedPage:
        current_url = self._validate_target(url)
        requests_used = 0
        request_urls: list[str] = []
        previous_scheme: str | None = None
        for _ in range(MAX_REDIRECTS_PER_PAGE + 1):
            if requests_used >= request_budget:
                return FetchedPage(
                    url=current_url,
                    status_code=0,
                    content_type=None,
                    body=b"",
                    requests_used=requests_used,
                    error_type="RequestBudgetExhausted",
                    request_urls=tuple(request_urls),
                )

            current_url = self._validate_target(current_url, previous_scheme)
            # Charge a durable slot before DNS or network I/O, including redirects.
            request_guard(current_url)
            requests_used += 1
            request_urls.append(current_url)
            connection: HTTPConnection | None = None
            response: HTTPResponse | None = None
            try:
                parsed = urlsplit(current_url)
                port = parsed.port or (443 if parsed.scheme == "https" else 80)
                addresses = _resolve_public_addresses(parsed.hostname or "", port)
                connection_guard(current_url)
                connection, response = self._request(
                    current_url,
                    addresses[0],
                    partial(connection_guard, current_url),
                )
                location = response.getheader("Location")
                if response.status in {301, 302, 303, 307, 308} and location:
                    next_url = self._validate_target(
                        urljoin(current_url, location), parsed.scheme
                    )
                    status_code = response.status
                    content_type = response.getheader("Content-Type")
                    response.close()
                    connection.close()
                    previous_scheme = parsed.scheme
                    if requests_used >= request_budget:
                        return FetchedPage(
                            url=current_url,
                            status_code=status_code,
                            content_type=content_type,
                            body=b"",
                            requests_used=requests_used,
                            error_type="RequestBudgetExhausted",
                            request_urls=tuple(request_urls),
                        )
                    current_url = next_url
                    continue

                content_type = response.getheader("Content-Type")
                content_encoding = (
                    response.getheader("Content-Encoding") or "identity"
                ).lower()
                if content_encoding not in {"", "identity"}:
                    raise CrawlFetchError(
                        "UnsupportedContentEncoding",
                        status_code=response.status,
                        content_type=content_type,
                    )
                try:
                    body = self._response_body(response)
                except CrawlFetchError as exc:
                    return FetchedPage(
                        url=current_url,
                        status_code=exc.status_code or response.status,
                        content_type=exc.content_type or content_type,
                        body=b"",
                        requests_used=requests_used,
                        error_type=exc.error_type,
                        request_urls=tuple(request_urls),
                    )
                return FetchedPage(
                    url=current_url,
                    status_code=response.status,
                    content_type=content_type,
                    body=body,
                    requests_used=requests_used,
                    request_urls=tuple(request_urls),
                )
            except CrawlFetchError as exc:
                exc.request_urls = tuple(request_urls)
                exc.requests_used = requests_used
                raise
            except (HTTPException, OSError, ssl.SSLError) as exc:
                raise CrawlFetchError(
                    type(exc).__name__,
                    request_urls=tuple(request_urls),
                    requests_used=requests_used,
                ) from exc
            finally:
                if response is not None:
                    response.close()
                if connection is not None:
                    connection.close()

        return FetchedPage(
            url=current_url,
            status_code=0,
            content_type=None,
            body=b"",
            requests_used=requests_used,
            error_type="RedirectLimitExceeded",
            request_urls=tuple(request_urls),
        )


def _crawl_url(value: str, current_url: str, domain: str) -> str | None:
    try:
        resolved = urljoin(current_url, value)
        candidate = SafeHTTPFetcher(domain)._validate_target(resolved)
    except ValueError:
        return None
    parsed = urlsplit(candidate)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", "", ""))


def _findings_for_page(
    url: str, status_code: int, parsed: ParsedPage | None, approved_domain: str
) -> list[CrawlFinding]:
    findings: list[CrawlFinding] = []
    if status_code >= 400:
        findings.append(
            CrawlFinding(url, "http_error", "warning", f"HTTP status {status_code}")
        )
    if parsed is None:
        return findings

    if not parsed.title:
        findings.append(CrawlFinding(url, "title_missing", "warning", "No title tag"))
    elif len(parsed.title) < 30:
        findings.append(
            CrawlFinding(
                url, "title_short", "info", f"Title is {len(parsed.title)} characters"
            )
        )
    elif len(parsed.title) > 60:
        findings.append(
            CrawlFinding(
                url, "title_long", "warning", f"Title is {len(parsed.title)} characters"
            )
        )
    if not parsed.meta_description:
        findings.append(
            CrawlFinding(url, "meta_description_missing", "warning", "No description")
        )
    elif len(parsed.meta_description) < 70 or len(parsed.meta_description) > 160:
        findings.append(
            CrawlFinding(
                url,
                "meta_description_length",
                "info",
                f"Description is {len(parsed.meta_description)} characters",
            )
        )
    if parsed.h1_count == 0:
        findings.append(CrawlFinding(url, "h1_missing", "warning", "No h1 heading"))
    elif parsed.h1_count > 1:
        findings.append(
            CrawlFinding(
                url, "h1_multiple", "info", f"Found {parsed.h1_count} h1 headings"
            )
        )
    if parsed.canonical_url is None:
        findings.append(
            CrawlFinding(url, "canonical_missing", "info", "No canonical link")
        )
    else:
        try:
            canonical = SafeHTTPFetcher(approved_domain)._validate_target(
                urljoin(url, parsed.canonical_url)
            )
        except CrawlFetchError:
            findings.append(
                CrawlFinding(
                    url,
                    "canonical_out_of_scope",
                    "warning",
                    "Canonical is not on the approved domain",
                )
            )
        else:
            parsed_canonical = urlsplit(canonical)
            normalized = urlunsplit(
                (
                    parsed_canonical.scheme,
                    parsed_canonical.netloc,
                    parsed_canonical.path or "/",
                    "",
                    "",
                )
            )
            if normalized != url:
                findings.append(
                    CrawlFinding(
                        url,
                        "canonical_mismatch",
                        "info",
                        f"Canonical points to {normalized}",
                    )
                )
    if status_code == 200:
        if parsed.googlebot_noindex and not parsed.robots_noindex:
            findings.append(
                CrawlFinding(
                    url,
                    "geo_googlebot_noindex",
                    "info",
                    "Googlebot HTML meta tag contains noindex or none",
                )
            )
        if parsed.snippet_blocked:
            findings.append(
                CrawlFinding(
                    url,
                    "geo_snippet_blocked",
                    "info",
                    "Robots/Googlebot HTML meta tag contains nosnippet or max-snippet:0",
                )
            )
        if parsed.data_nosnippet_elements:
            findings.append(
                CrawlFinding(
                    url,
                    "geo_data_nosnippet",
                    "info",
                    f"data-nosnippet present on {parsed.data_nosnippet_elements} div/span/section element(s)",
                )
            )
        if parsed.product_nodes_missing_name:
            findings.append(
                CrawlFinding(
                    url,
                    "geo_product_name_review",
                    "info",
                    f"{parsed.product_nodes_missing_name} literal Product declaration(s) without a nonempty literal name field",
                )
            )
        if parsed.product_nodes_missing_description:
            findings.append(
                CrawlFinding(
                    url,
                    "geo_product_description_review",
                    "info",
                    f"{parsed.product_nodes_missing_description} literal Product declaration(s) without a nonempty literal description field",
                )
            )
        if parsed.invalid_json_ld_blocks:
            findings.append(
                CrawlFinding(
                    url,
                    "json_ld_invalid",
                    "warning",
                    f"Invalid JSON syntax in {parsed.invalid_json_ld_blocks} inline JSON-LD block(s)",
                )
            )
        if parsed.unchecked_json_ld_blocks:
            findings.append(
                CrawlFinding(
                    url,
                    "json_ld_unchecked",
                    "info",
                    f"{parsed.unchecked_json_ld_blocks} JSON-LD block(s) not checked within syntax limits",
                )
            )
    if parsed.robots_noindex:
        findings.append(
            CrawlFinding(
                url,
                "robots_noindex",
                "info",
                "Robots meta tag contains noindex or none",
            )
        )
    return findings


def crawl_site(
    approved_domain: str,
    page_limit: int,
    *,
    connection_guard: Callable[[str], None],
    request_guard: Callable[[str], None],
    fetcher: SafeHTTPFetcher | None = None,
    initial_urls: list[str] | None = None,
    visited_urls: set[str] | None = None,
    requests_used: int = 0,
    on_page: Callable[
        [FetchedPage, ParsedPage | None, list[CrawlFinding], list[str]], None
    ]
    | None = None,
) -> tuple[list[tuple[FetchedPage, ParsedPage | None]], list[CrawlFinding]]:
    crawler = fetcher or SafeHTTPFetcher(approved_domain)
    root = f"https://{approved_domain}/"
    previous_urls = visited_urls or set()
    queue = deque([root, *(initial_urls or [])])
    scheduled = {root, *previous_urls, *(initial_urls or [])}
    fetched_urls = set(previous_urls)
    pages: list[tuple[FetchedPage, ParsedPage | None]] = []
    findings: list[CrawlFinding] = []
    requests_made = requests_used
    deadline = monotonic() + MAX_CRAWL_SECONDS

    while (
        queue
        and len(fetched_urls) < page_limit
        and requests_made < page_limit
        and monotonic() < deadline
    ):
        url = queue.popleft()
        if url in fetched_urls:
            continue
        fetched_urls.add(url)
        remaining_budget = page_limit - requests_made
        try:
            page = crawler.fetch(
                url,
                request_budget=remaining_budget,
                connection_guard=connection_guard,
                request_guard=request_guard,
            )
        except CrawlFetchError as exc:
            page = FetchedPage(
                url=url,
                status_code=exc.status_code or 0,
                content_type=exc.content_type,
                body=b"",
                requests_used=exc.requests_used,
                error_type=exc.error_type,
                request_urls=exc.request_urls,
            )
        requests_made += page.requests_used

        parsed: ParsedPage | None = None
        if (
            page.error_type is None
            and page.status_code < 400
            and page.content_type
            and page.content_type.split(";", 1)[0].strip().lower()
            in {"text/html", "application/xhtml+xml"}
        ):
            parsed = parse_html(page.body, page.content_type)
        pages.append((page, parsed))
        page_findings = _findings_for_page(
            page.url, page.status_code, parsed, approved_domain
        )
        if page.error_type:
            page_findings.append(
                CrawlFinding(
                    page.url, "page_fetch_failed", "warning", page.error_type[:200]
                )
            )
        discovered_urls: list[str] = []
        if parsed is not None and page.status_code < 400:
            for link in parsed.links:
                candidate = _crawl_url(link, page.url, approved_domain)
                if candidate is not None:
                    discovered_urls.append(candidate)
                    if candidate not in scheduled:
                        scheduled.add(candidate)
                        queue.append(candidate)
        if on_page is not None:
            on_page(page, parsed, page_findings, discovered_urls)
        findings.extend(page_findings)

    return pages, findings
