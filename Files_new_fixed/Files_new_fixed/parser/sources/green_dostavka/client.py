from __future__ import annotations

import logging
import re
from typing import AsyncIterator

from parser.core.interfaces.source_client import (
    RawCategory,
    RawProduct,
    RawProductRef,
    ResourceType,
)
from parser.core.network.http_client import HttpClient
from parser.core.network.rate_limiter import RateLimiter
from parser.core.network.strategy_resolver import AllStrategiesFailed, StrategyResolver
from parser.sources.green_dostavka.normalizer import (
    normalize_from_html_selector,
    normalize_from_page_props,
)
from parser.sources.green_dostavka.strategies import (
    HydrationCache,
    HydrationStrategy,
    HtmlSelectorStrategy,
    NextDataStrategy,
)

logger = logging.getLogger("parser.sources.green.client")

BASE_URL = "https://green-dostavka.by"

# Категории верхнего уровня — гипотеза о путях, основана на структуре /catalog/.
# Полный список должен подтягиваться динамически (см. fetch_categories),
# это только точка входа для обхода.
CATALOG_ROOT_PATH = "/catalog/"

_PRODUCT_ID_RE = re.compile(r"-(\d+)/?$")
_OFFSET_RE = re.compile(r"[?&]offset=(\d+)")


def _build_strategies(http: HttpClient, limiter: RateLimiter, cache: HydrationCache) -> list:
    return [
        HydrationStrategy(http, limiter, cache),
        NextDataStrategy(http, limiter, cache),
        HtmlSelectorStrategy(http, limiter, cache),
    ]


class GreenDostavkaClient:
    def __init__(self, *, max_concurrent_requests: int = 5) -> None:
        self._http = HttpClient(base_url=BASE_URL)
        self._limiter = RateLimiter(max_concurrent=max_concurrent_requests)

    def _new_resolver(self) -> tuple[StrategyResolver, HydrationCache]:
        # Новый HydrationCache на каждый resolve-цикл: он должен жить ровно
        # в рамках одной попытки fetch() одного ресурса, не переживать между
        # разными страницами (иначе стратегии будут читать чужой raw_html).
        cache = HydrationCache()
        resolver = StrategyResolver(_build_strategies(self._http, self._limiter, cache))
        return resolver, cache

    async def aclose(self) -> None:
        await self._http.aclose()

    # --- Категории ---------------------------------------------------

    async def fetch_categories(self) -> list[RawCategory]:
        resolver, _ = self._new_resolver()
        try:
            outcome = await resolver.fetch(ResourceType.CATEGORY_LIST, path=CATALOG_ROOT_PATH)
        except AllStrategiesFailed as exc:
            logger.error("Не удалось получить список категорий: %s", exc.errors)
            return []

        data = outcome.data
        # TODO: гипотеза о структуре — поправить после инспекции реального pageProps.
        raw_categories = data.get("categories") if isinstance(data, dict) else None
        if not raw_categories:
            logger.warning("Категории не найдены в ответе (%s)", outcome.strategy_name)
            return []

        categories: list[RawCategory] = []
        for item in raw_categories:
            categories.append(
                RawCategory(
                    site_category_id=str(item.get("id")),
                    name=item.get("name", ""),
                    slug=item.get("slug", ""),
                    parent_site_id=str(item["parentId"]) if item.get("parentId") else None,
                    url=item.get("url", ""),
                    product_count_hint=item.get("productsCount"),
                )
            )
        return categories

    # --- Товары в категории (offset-пагинация) ------------------------

    async def fetch_product_refs(self, category: RawCategory) -> AsyncIterator[RawProductRef]:
        offset = 0
        page_size_hint = 20  # уточняется по факту первого ответа, см. ниже

        while True:
            resolver, _ = self._new_resolver()
            path = f"{category.url}?offset={offset}" if offset else category.url

            try:
                outcome = await resolver.fetch(ResourceType.CATEGORY_PAGE, path=path)
            except AllStrategiesFailed as exc:
                logger.error("Категория %s остановлена на offset=%s: %s", category.slug, offset, exc.errors)
                return

            data = outcome.data
            items = data.get("products", []) if isinstance(data, dict) else []
            total = data.get("total") if isinstance(data, dict) else None

            if not items:
                return

            for item in items:
                product_url = item.get("url") or ""
                product_id_match = _PRODUCT_ID_RE.search(product_url)
                if not product_id_match:
                    continue
                yield RawProductRef(
                    site_product_id=product_id_match.group(1),
                    url=product_url,
                    category_site_id=category.site_category_id,
                )

            page_size_hint = len(items) or page_size_hint
            offset += page_size_hint

            if total is not None and offset >= total:
                return

    # --- Карточка товара -----------------------------------------------

    async def fetch_product(self, ref: RawProductRef) -> RawProduct | None:
        resolver, _ = self._new_resolver()

        try:
            outcome = await resolver.fetch(ResourceType.PRODUCT_PAGE, path=ref.url)
        except AllStrategiesFailed as exc:
            logger.error("Товар %s недоступен всеми стратегиями: %s", ref.url, exc.errors)
            return None

        if outcome.strategy_name == "html_selector":
            product = normalize_from_html_selector(
                outcome.data, site_product_id=ref.site_product_id, url=ref.url
            )
        else:
            product = normalize_from_page_props(
                outcome.data, site_product_id=ref.site_product_id, url=ref.url
            )

        product.extraction_confidence = 1.0 if outcome.strategy_name != "html_selector" else 0.6
        product.extraction_strategy = outcome.strategy_name
        return product
