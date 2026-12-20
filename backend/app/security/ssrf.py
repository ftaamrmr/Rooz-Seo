import ipaddress
from urllib.parse import urlsplit


def validate_public_http_url(value: str) -> str:
    """Apply lexical SSRF checks; network callers must also validate resolved IPs."""
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute HTTP or HTTPS URLs are allowed")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL contains an invalid port") from exc
    if port not in (None, 80, 443):
        raise ValueError("URL uses a disallowed port")

    hostname = parsed.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    if hostname == "localhost" or hostname.endswith(
        (".localhost", ".local", ".internal", ".test")
    ):
        raise ValueError("Private hostnames are not allowed")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        return value
    if not address.is_global:
        raise ValueError("Non-public IP addresses are not allowed")
    return value


def validate_resolved_ip(value: str) -> str:
    """Reject private, reserved, and otherwise non-global DNS answers."""
    address = ipaddress.ip_address(value)
    if not address.is_global:
        raise ValueError("DNS resolved to a non-public IP address")
    return str(address)
