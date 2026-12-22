"""Hard-deadline child process for fixed-host Salla API requests.

No secrets in arguments or child environment. No provider-supplied URL.
The isolated process is terminated and reaped even when DNS/headers stall.
Deployment egress allowlisting is a separate activation prerequisite.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

from app.services.salla_identity import (
    IdentityEndpoint,
    SallaIdentityError,
    _positive_id,
    _valid_token,
)
from app.services.salla_products import MAX_DEMO_PAGES, MAX_PRODUCT_PAGE_BYTES

type RemoteEndpoint = Literal["userinfo", "introspect", "products"]
HARD_TIMEOUT_SECONDS = 12
MAX_REMOTE_REQUEST_BYTES = 20 * 1024
IDENTITY_RESPONSE_BYTES = 256 * 1024


def _request(
    endpoint: RemoteEndpoint,
    token: str,
    app_id: int | None = None,
    *,
    page: int | None = None,
) -> bytes:
    if not _valid_token(token):
        raise SallaIdentityError("Invalid provider token")
    if endpoint == "introspect":
        _positive_id(app_id)
    elif endpoint not in ("userinfo", "products") or app_id is not None:
        raise SallaIdentityError("Unsupported provider request")
    request = {"endpoint": endpoint, "token": token, "app_id": app_id}
    if page is not None:
        if (
            endpoint != "products"
            or type(page) is not int
            or not 1 <= page <= MAX_DEMO_PAGES
        ):
            raise SallaIdentityError("Unsupported provider request")
        request["page"] = page
    payload = json.dumps(
        request,
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("ascii")
    limit = (
        MAX_PRODUCT_PAGE_BYTES if endpoint == "products" else IDENTITY_RESPONSE_BYTES
    )
    try:
        process = subprocess.run(
            [sys.executable, "-m", "app.services.salla_remote_worker"],
            cwd=Path(__file__).resolve().parents[2],
            env={"PATH": os.defpath, "PYTHONUTF8": "1"},
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=HARD_TIMEOUT_SECONDS,
            check=False,
        )
        if process.returncode != 0 or not 0 < len(process.stdout) <= limit:
            raise SallaIdentityError("Provider request failed")
        return process.stdout
    except OSError, subprocess.SubprocessError:
        # TimeoutExpired contains the command and may contain captured output.
        # Never attach the original exception.
        raise SallaIdentityError("Provider request failed or timed out") from None


class DeadlineIdentityTransport:
    def request(
        self, endpoint: IdentityEndpoint, token: str, *, app_id: int | None = None
    ) -> bytes:
        return _request(endpoint, token, app_id)


class DeadlineProductTransport:
    def first_page(self, token: str) -> bytes:
        return _request("products", token)

    def page(self, token: str, number: int) -> bytes:
        return _request("products", token, page=number)
