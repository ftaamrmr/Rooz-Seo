"""Offline checks on a bounded page of the documented Salla product response.

No URL is followed, no credentials are accepted, and no store-level ranking,
indexability claim or catalog-wide duplicate count is inferred.
"""

import json
import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Literal

MAX_PRODUCT_PAGE_BYTES = 2 * 1024 * 1024
MAX_PRODUCTS_PER_PAGE = 50
DEMO_PRODUCTS_PER_PAGE = 20
MAX_DEMO_PAGES = 3
MAX_IMAGES_PER_PRODUCT = 200
MAX_FIELD_LENGTH = 64 * 1024

type FindingCode = Literal[
    "missing_description",
    "missing_seo_title",
    "missing_seo_description",
    "missing_image_alt",
    "duplicate_seo_title_on_page",
    "duplicate_seo_title_in_sample",
]


class SallaProductError(ValueError):
    """Redacted response error: never includes provider content."""


@dataclass(frozen=True, slots=True)
class ProductFinding:
    product_id: int
    code: FindingCode
    affected_count: int = 1


@dataclass(frozen=True, slots=True)
class ProductPageAudit:
    page: int
    total_pages: int
    reported_total_products: int
    inspected_products: int
    incomplete_product_ids: tuple[int, ...]
    findings: tuple[ProductFinding, ...]
    product_names: tuple[tuple[int, str], ...] = ()
    per_page: int = 0
    product_ids: tuple[int, ...] = ()
    normalized_titles: tuple[tuple[str, int], ...] = field(default=(), repr=False)


@dataclass(frozen=True, slots=True)
class ProductCatalogAudit:
    inspected_pages: int
    total_pages: int
    reported_total_products: int
    inspected_products: int
    all_reported_pages_read: bool
    incomplete_product_ids: tuple[int, ...]
    findings: tuple[ProductFinding, ...]
    product_names: tuple[tuple[int, str], ...]


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "template"} and not self.hidden:
            self.hidden = tag

    def handle_endtag(self, tag: str) -> None:
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise SallaProductError("Invalid product response")
        result[key] = value
    return result


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise SallaProductError("Invalid product response")
    return value


def _integer(value: object, *, minimum: int = 0) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not minimum <= value <= 2**63 - 1
    ):
        raise SallaProductError("Invalid product response")
    return value


def _plain_text(value: object, *, html: bool = False) -> str:
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > MAX_FIELD_LENGTH:
        raise SallaProductError("Invalid product field")
    if html:
        parser = _VisibleText()
        parser.feed(value)
        parser.close()
        value = " ".join(parser.parts)
    normalized = unicodedata.normalize("NFKC", value)
    return " ".join(
        "".join(
            (" " if c.isspace() else c)
            for c in normalized
            if c.isspace() or unicodedata.category(c) not in {"Cf", "Cc"}
        ).split()
    )


def audit_product_page(raw: bytes, *, requested_page: int) -> ProductPageAudit:
    """Analyze only explicit fields; omitted fields are incomplete evidence."""
    try:
        if not 0 < len(raw) <= MAX_PRODUCT_PAGE_BYTES:
            raise SallaProductError("Invalid product response")
        response = _object(json.loads(raw, object_pairs_hook=_unique_object))
        if response.get("status") != 200 or response.get("success") is not True:
            raise SallaProductError("Invalid product response")
        products = response.get("data")
        if not isinstance(products, list) or len(products) > MAX_PRODUCTS_PER_PAGE:
            raise SallaProductError("Invalid product response")
        pagination = _object(response.get("pagination"))
        page = _integer(pagination.get("currentPage"), minimum=1)
        total = _integer(pagination.get("total"))
        total_pages = _integer(pagination.get("totalPages"))
        count = _integer(pagination.get("count"))
        per_page = _integer(pagination.get("perPage"), minimum=1)
        if (
            page != _integer(requested_page, minimum=1)
            or per_page > MAX_PRODUCTS_PER_PAGE
            or count != len(products)
            or count > per_page
            or count > total
            or (
                total > 0
                and (
                    page > total_pages
                    or total_pages != (total + per_page - 1) // per_page
                )
            )
            or (total == 0 and (page != 1 or total_pages not in (0, 1)))
        ):
            raise SallaProductError("Invalid product pagination")

        product_ids: set[int] = set()
        product_names: dict[int, str] = {}
        incomplete: set[int] = set()
        findings: list[ProductFinding] = []
        titles: dict[str, list[int]] = defaultdict(list)
        for item in products:
            product = _object(item)
            product_id = _integer(product.get("id"), minimum=1)
            if product_id in product_ids:
                raise SallaProductError("Duplicate product in response")
            product_ids.add(product_id)
            if isinstance(product.get("name"), str):
                name = _plain_text(product["name"], html=True)
                if name:
                    product_names[product_id] = name[:200]

            if "description" not in product:
                incomplete.add(product_id)
            elif not _plain_text(product["description"], html=True):
                findings.append(ProductFinding(product_id, "missing_description"))

            metadata = product.get("metadata")
            if metadata is None:
                incomplete.add(product_id)
            else:
                meta = _object(metadata)
                if "title" not in meta:
                    incomplete.add(product_id)
                else:
                    title = _plain_text(meta["title"])
                    if title:
                        titles[title.casefold()].append(product_id)
                    else:
                        findings.append(ProductFinding(product_id, "missing_seo_title"))
                if "description" not in meta:
                    incomplete.add(product_id)
                elif not _plain_text(meta["description"]):
                    findings.append(
                        ProductFinding(product_id, "missing_seo_description")
                    )

            images = product.get("images")
            if images is None:
                incomplete.add(product_id)
            else:
                if not isinstance(images, list) or len(images) > MAX_IMAGES_PER_PRODUCT:
                    raise SallaProductError("Invalid product images")
                missing_alt = 0
                for entry in images:
                    image = _object(entry)
                    # Non-image media and omitted fields cannot establish missing alt.
                    if image.get("type") != "image":
                        incomplete.add(product_id)
                    elif "alt" not in image:
                        incomplete.add(product_id)
                    elif not _plain_text(image["alt"]):
                        missing_alt += 1
                if missing_alt:
                    findings.append(
                        ProductFinding(product_id, "missing_image_alt", missing_alt)
                    )

        for ids in titles.values():
            if len(ids) > 1:
                findings.extend(
                    ProductFinding(product_id, "duplicate_seo_title_on_page", len(ids))
                    for product_id in ids
                )

        return ProductPageAudit(
            page=page,
            total_pages=total_pages,
            reported_total_products=total,
            inspected_products=len(product_ids),
            incomplete_product_ids=tuple(sorted(incomplete)),
            product_names=tuple(sorted(product_names.items())),
            per_page=per_page,
            product_ids=tuple(sorted(product_ids)),
            normalized_titles=tuple(
                (title, product_id)
                for title, ids in titles.items()
                for product_id in ids
            ),
            findings=tuple(
                sorted(findings, key=lambda finding: (finding.product_id, finding.code))
            ),
        )
    except ValueError, RecursionError:
        raise SallaProductError("Invalid product response") from None


def audit_product_catalog(fetch_page: Callable[[int], bytes]) -> ProductCatalogAudit:
    """Read at most three numbered pages. Publish nothing on inconsistent data.

    The provider can change between requests: coverage reflects only its
    reported pagination in this run, not a transactional catalog snapshot.
    """
    pages: list[ProductPageAudit] = []
    seen: set[int] = set()
    titles: dict[str, list[int]] = defaultdict(list)
    for number in range(1, MAX_DEMO_PAGES + 1):
        page = audit_product_page(fetch_page(number), requested_page=number)
        if (
            page.per_page != DEMO_PRODUCTS_PER_PAGE
            or page.inspected_products
            != min(
                DEMO_PRODUCTS_PER_PAGE,
                max(0, page.reported_total_products - (number - 1) * page.per_page),
            )
            or seen.intersection(page.product_ids)
            or (
                pages
                and (
                    page.reported_total_products != pages[0].reported_total_products
                    or page.total_pages != pages[0].total_pages
                )
            )
        ):
            raise SallaProductError("Inconsistent product pagination")
        seen.update(page.product_ids)
        pages.append(page)
        for title, product_id in page.normalized_titles:
            titles[title].append(product_id)
        if number >= page.total_pages:
            break

    findings = [
        finding
        for page in pages
        for finding in page.findings
        if finding.code != "duplicate_seo_title_on_page"
    ]
    for ids in titles.values():
        if len(ids) > 1:
            findings.extend(
                ProductFinding(product_id, "duplicate_seo_title_in_sample", len(ids))
                for product_id in ids
            )
    return ProductCatalogAudit(
        inspected_pages=len(pages),
        total_pages=pages[0].total_pages,
        reported_total_products=pages[0].reported_total_products,
        inspected_products=len(seen),
        all_reported_pages_read=len(pages) >= pages[0].total_pages,
        incomplete_product_ids=tuple(
            sorted(
                product_id
                for page in pages
                for product_id in page.incomplete_product_ids
            )
        ),
        product_names=tuple(
            sorted(name for page in pages for name in page.product_names)
        ),
        findings=tuple(
            sorted(findings, key=lambda finding: (finding.product_id, finding.code))
        ),
    )
