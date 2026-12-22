"""Fixed-host AI provider worker; credentials travel over stdin only."""

import sys

from app.services.salla_identity import _pinned_json_request
from app.services.seo_ai import (
    MAX_INPUT_BYTES,
    MAX_RESPONSE_BYTES,
    SeoDraftError,
    decode_object,
    provider_body,
    valid_key,
)


def perform_request(raw: bytes) -> bytes:
    data = decode_object(raw, MAX_INPUT_BYTES)
    key = data.get("key")
    if (
        set(data) != {"key", "product_name", "facts", "language"}
        or not isinstance(key, str)
        or not valid_key(key)
    ):
        raise SeoDraftError("Invalid worker request")
    return _pinned_json_request(
        "api.groq.com",
        "/openai/v1/chat/completions",
        "POST",
        {
            "Accept": "application/json",
            "Accept-Encoding": "identity",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        provider_body(data["product_name"], data["facts"], data["language"]),
        MAX_RESPONSE_BYTES,
    )


def main() -> int:
    try:
        result = perform_request(sys.stdin.buffer.read(MAX_INPUT_BYTES + 1))
        sys.stdout.buffer.write(result)
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
