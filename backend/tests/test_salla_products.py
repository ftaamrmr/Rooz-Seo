import json

import pytest

from app.services.salla_products import (
    MAX_PRODUCT_PAGE_BYTES,
    ProductFinding,
    SallaProductError,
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
