"""Internal stdin/stdout worker, never a public endpoint or arbitrary HTTP client."""

import json
import sys

from app.services.salla_identity import (
    PinnedIdentityTransport,
    SallaIdentityError,
    _pinned_json_request,
    _valid_token,
)
from app.services.salla_products import (
    DEMO_PRODUCTS_PER_PAGE,
    MAX_DEMO_PAGES,
    MAX_PRODUCT_PAGE_BYTES,
)
from app.services.salla_remote import MAX_REMOTE_REQUEST_BYTES


def perform_request(raw: bytes) -> bytes:
    if not 0 < len(raw) <= MAX_REMOTE_REQUEST_BYTES:
        raise SallaIdentityError("Invalid provider worker request")
    try:
        value = json.loads(raw)
        base_keys = {"endpoint", "token", "app_id"}
        if not isinstance(value, dict) or set(value) not in (
            base_keys,
            base_keys | {"page"},
        ):
            raise SallaIdentityError("Invalid provider worker request")
        endpoint, token, app_id = value["endpoint"], value["token"], value["app_id"]
        if not isinstance(token, str) or not _valid_token(token):
            raise SallaIdentityError("Invalid provider worker request")
        if "page" in value and endpoint != "products":
            raise SallaIdentityError("Unsupported provider worker request")
        if endpoint == "userinfo" and app_id is None:
            return PinnedIdentityTransport().request("userinfo", token)
        if (
            endpoint == "introspect"
            and isinstance(app_id, int)
            and not isinstance(app_id, bool)
        ):
            return PinnedIdentityTransport().request("introspect", token, app_id=app_id)
        if endpoint == "products" and app_id is None:
            # Deliberately no format=light: SEO evidence requires full fields.
            # Never follow returned pagination links.
            page = value.get("page", 1)
            if type(page) is not int or not 1 <= page <= MAX_DEMO_PAGES:
                raise SallaIdentityError("Unsupported provider worker request")
            return _pinned_json_request(
                "api.salla.dev",
                f"/admin/v2/products?page={page}&per_page={DEMO_PRODUCTS_PER_PAGE}",
                "GET",
                {
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "Authorization": f"Bearer {token}",
                },
                None,
                MAX_PRODUCT_PAGE_BYTES,
            )
        raise SallaIdentityError("Unsupported provider worker request")
    except ValueError, RecursionError:
        raise SallaIdentityError("Provider worker request failed") from None


def main() -> int:
    try:
        output = perform_request(sys.stdin.buffer.read(MAX_REMOTE_REQUEST_BYTES + 1))
        sys.stdout.buffer.write(output)
        return 0
    except Exception:
        # An unexpected network/library failure must not dump raw responses,
        # tokens or tracebacks; the parent treats any nonzero exit as failure.
        return 1


if __name__ == "__main__":
    sys.exit(main())
