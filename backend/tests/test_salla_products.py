import json

import pytest

from app.services.salla_products import (
    MAX_PRODUCT_PAGE_BYTES,
    ProductFinding,
    SallaProductError,
    audit_product_catalog,
    audit_product_page,
)


def response(products: list[object], **pagination: object) -> bytes:
    return json.dumps(
        {
            "status": 200,
            "success": True,
            "data": products,
            "pagination": {
                "currentPage": 1,
                "totalPages": 1,
                "total": len(products),
                "count": len(products),
                "perPage": 20,
                **pagination,
            },
            "links": {"next": "http://untrusted.example.com/"},
        }
    ).encode()


def test_product_evidence_is_deterministic_and_page_limited() -> None:
    first = {
        "id": 1,
        "description": "<p>&nbsp;</p><script>do not count</script>",
        "metadata": {"title": "عود فاخر", "description": ""},
        "images": [{"type": "image", "alt": ""}, {"type": "image", "alt": "عود"}],
    }
    second = {
        "id": 2,
        "description": "<h2>وصف المنتج</h2>",
        "metadata": {"title": "  عود فاخر ", "description": "وصف"},
        "images": [{"type": "video", "alt": ""}],
    }
    result = audit_product_page(
        response([first, second], total=25, totalPages=2), requested_page=1
    )
    assert result.reported_total_products == 25
    assert result.inspected_products == 2
    assert result.incomplete_product_ids == (2,)
    assert set(result.findings) == {
        ProductFinding(1, "missing_description"),
        ProductFinding(1, "missing_seo_description"),
        ProductFinding(1, "missing_image_alt"),
        ProductFinding(1, "duplicate_seo_title_on_page", 2),
        ProductFinding(2, "duplicate_seo_title_on_page", 2),
    }


def test_omitted_fields_are_not_missing_evidence() -> None:
    result = audit_product_page(
        response(
            [
                {"id": 1},
                {
                    "id": 2,
                    "description": "Text",
                    "metadata": {"title": None},
                    "images": [{"type": "image"}],
                },
                {"id": 3, "description": "Text", "metadata": None, "images": None},
            ]
        ),
        requested_page=1,
    )
    assert result.incomplete_product_ids == (1, 2, 3)
    assert result.findings == (ProductFinding(2, "missing_seo_title"),)


def test_empty_catalog_is_not_an_error() -> None:
    result = audit_product_page(response([], totalPages=0), requested_page=1)
    assert result.inspected_products == 0
    assert not result.findings


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"not JSON",
        b"x" * (MAX_PRODUCT_PAGE_BYTES + 1),
        b'{"status":200,"status":200}',
        b'{"status":400,"success":false}',
        response([{"id": 1}, {"id": 1}]),
        response([{"id": True}]),
        response([{"id": 0}]),
        response([None]),
        response([{"id": 1, "description": 99}]),
        response([{"id": 1, "metadata": []}]),
        response([{"id": 1, "images": "invalid"}]),
        response([{"id": 1, "images": [None]}]),
        response([{"id": 1}], count=2),
        response([{"id": 1}], currentPage=2),
        response([{"id": 1}], perPage=51),
        response([{"id": 1}], total=30),
        response([{"id": 1}], totalPages=0),
        response([], totalPages=3),
    ],
)
def test_invalid_responses_fail_closed(raw: bytes) -> None:
    with pytest.raises(SallaProductError, match="Invalid product response"):
        audit_product_page(raw, requested_page=1)


def catalog_page(page: int, total: int, *, start: int | None = None) -> bytes:
    start = start if start is not None else (page - 1) * 20 + 1
    count = min(20, max(0, total - (page - 1) * 20))
    rows: list[object] = [
        {
            "id": product_id,
            "metadata": {
                "title": " shared " if product_id in (1, 21) else str(product_id)
            },
        }
        for product_id in range(start, start + count)
    ]
    return response(rows, currentPage=page, total=total, totalPages=(total + 19) // 20)


@pytest.mark.parametrize(
    ("total", "pages", "inspected", "all_read"),
    [(0, 1, 0, True), (21, 2, 21, True), (60, 3, 60, True), (61, 3, 60, False)],
)
def test_catalog_is_bounded_and_detects_cross_page_duplicates(
    total: int, pages: int, inspected: int, all_read: bool
) -> None:
    called: list[int] = []

    def fetch(page: int) -> bytes:
        called.append(page)
        return catalog_page(page, total)

    result = audit_product_catalog(fetch)
    assert called == list(range(1, pages + 1))
    assert result.inspected_products == inspected
    assert result.inspected_pages == pages
    assert result.all_reported_pages_read is all_read
    assert set(result.findings) == (
        {
            ProductFinding(1, "duplicate_seo_title_in_sample", 2),
            ProductFinding(21, "duplicate_seo_title_in_sample", 2),
        }
        if total >= 21
        else set()
    )


@pytest.mark.parametrize(
    "second",
    [
        catalog_page(2, 41),  # Changed total.
        catalog_page(2, 40, start=1),  # Duplicate IDs.
        response([{"id": 21}], currentPage=2, total=40, totalPages=2),  # Short page.
        catalog_page(1, 40),  # Incorrect page number.
    ],
)
def test_catalog_rejects_inconsistent_pages(second: bytes) -> None:
    with pytest.raises(SallaProductError):
        audit_product_catalog(lambda page: catalog_page(1, 40) if page == 1 else second)
