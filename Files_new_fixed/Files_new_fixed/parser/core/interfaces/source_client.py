from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, AsyncIterator, Protocol


class ResourceType(str, Enum):
    """Тип запрашиваемой страницы. Confidence считается отдельно для каждого типа,
    т.к. на одном сайте /category/ и /product/ могут иметь разную поддержку data-route.
    """

    CATEGORY_LIST = "category_list"
    CATEGORY_PAGE = "category_page"
    PRODUCT_PAGE = "product_page"


@dataclass(slots=True)
class RawCategory:
    site_category_id: str
    name: str
    slug: str
    parent_site_id: str | None
    url: str
    product_count_hint: int | None = None


@dataclass(slots=True)
class RawProductRef:
    """Ссылка на товар, полученная со страницы категории — ещё не полная карточка."""

    site_product_id: str
    url: str
    category_site_id: str


@dataclass(slots=True)
class RawProduct:
    """Сырые данные с карточки товара, ДО нормализации под конкретную БД."""

    site_product_id: str
    url: str
    name: str
    barcode: str | None
    price: float | None
    price_discounted: float | None
    manufacturer: str | None
    importer: str | None
    country: str | None
    weight_value: float | None
    weight_unit: str | None
    description_raw: str | None
    image_urls: list[str] = field(default_factory=list)
    attributes: dict[str, str] = field(default_factory=dict)
    extraction_confidence: float = 0.0
    extraction_strategy: str = ""


@dataclass(slots=True)
class Outcome:
    ok: bool
    data: Any | None = None
    strategy_name: str = ""
    error: str | None = None


class SourceClient(Protocol):
    """Контракт, который обязан реализовать каждый источник (магазин)."""

    async def fetch_categories(self) -> list[RawCategory]: ...

    async def fetch_product_refs(self, category: RawCategory) -> AsyncIterator[RawProductRef]: ...

    async def fetch_product(self, ref: RawProductRef) -> RawProduct | None: ...
