from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from parser.core.interfaces.source_client import Outcome, ResourceType
from parser.core.network.http_client import HttpClient
from parser.core.network.rate_limiter import RateLimiter
from parser.core.network.retry_policy import AllRetriesExhausted, with_retry

logger = logging.getLogger("parser.sources.green.strategies")

# Next.js кладёт хайдрейшн-данные в этот тег на КАЖДОЙ SSR-странице — это часть
# публичного контракта фреймворка, не зависит от вёрстки и не требует знания
# buildId заранее (он лежит внутри этого же JSON).
_NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)


class HydrationCache:
    """Стратегии Hydration/NextData/HtmlSelector в реальности работают на одном
    и том же HTTP-ответе — fallback не должен стоить лишнего запроса. Этот
    маленький per-request кеш переиспользует уже скачанное тело между стратегиями
    в рамках одной попытки fetch().
    """

    def __init__(self) -> None:
        self.raw_html: str | None = None
        self.next_data: dict[str, Any] | None = None
        self.build_id: str | None = None


class HydrationStrategy:
    name = "hydration"

    def __init__(self, http: HttpClient, limiter: RateLimiter, cache: HydrationCache) -> None:
        self._http = http
        self._limiter = limiter
        self._cache = cache

    async def _fetch_html(self, path: str) -> str:
        if self._cache.raw_html is not None:
            return self._cache.raw_html

        async with self._limiter.slot():
            response = await with_retry(
                lambda: self._http.get(path), context=f"hydration:{path}"
            )
        response.raise_for_status()
        self._cache.raw_html = response.text
        return response.text

    def _extract_next_data(self, html_text: str) -> dict[str, Any] | None:
        match = _NEXT_DATA_RE.search(html_text)
        if not match:
            return None
        try:
            data = json.loads(match.group(1))
        except json.JSONDecodeError:
            logger.warning("Найден __NEXT_DATA__, но не распарсился как JSON")
            return None
        self._cache.next_data = data
        self._cache.build_id = data.get("buildId")
        return data

    async def try_fetch(self, resource_type: ResourceType, **kwargs: Any) -> Outcome:
        path = kwargs["path"]
        try:
            html_text = await self._fetch_html(path)
        except (AllRetriesExhausted, httpx.HTTPStatusError) as exc:
            return Outcome(ok=False, strategy_name=self.name, error=str(exc))

        data = self._extract_next_data(html_text)
        if data is None:
            return Outcome(ok=False, strategy_name=self.name, error="__NEXT_DATA__ не найден")

        page_props = data.get("props", {}).get("pageProps")
        if not page_props:
            return Outcome(ok=False, strategy_name=self.name, error="pageProps пуст")

        return Outcome(ok=True, data=page_props, strategy_name=self.name)


class NextDataStrategy:
    """Отдельный data-route Next.js: /_next/data/{buildId}/{path}.json.
    Дешевле по трафику (чистый JSON, без разметки), но зависит от актуального
    buildId — если он протух, HydrationStrategy в этом же цикле достанет свежий
    из __NEXT_DATA__, и на следующей попытке NextData снова заработает.
    """

    name = "next_data"

    def __init__(self, http: HttpClient, limiter: RateLimiter, cache: HydrationCache) -> None:
        self._http = http
        self._limiter = limiter
        self._cache = cache

    async def try_fetch(self, resource_type: ResourceType, **kwargs: Any) -> Outcome:
        path = kwargs["path"]
        build_id = self._cache.build_id or kwargs.get("known_build_id")

        if not build_id:
            return Outcome(ok=False, strategy_name=self.name, error="buildId неизвестен")

        data_path = f"/_next/data/{build_id}{path.rstrip('/')}.json"

        try:
            async with self._limiter.slot():
                response = await with_retry(
                    lambda: self._http.get(data_path), context=f"next_data:{data_path}"
                )
        except AllRetriesExhausted as exc:
            return Outcome(ok=False, strategy_name=self.name, error=str(exc))

        if response.status_code == 404:
            # Протухший buildId — не фатально для СИСТЕМЫ, только для этой
            # стратегии в этом цикле; HydrationStrategy обновит build_id рядом.
            return Outcome(ok=False, strategy_name=self.name, error="404 (buildId протух?)")

        if response.status_code != 200:
            return Outcome(ok=False, strategy_name=self.name, error=f"HTTP {response.status_code}")

        try:
            payload = response.json()
        except json.JSONDecodeError:
            return Outcome(ok=False, strategy_name=self.name, error="невалидный JSON")

        page_props = payload.get("pageProps")
        if not page_props:
            return Outcome(ok=False, strategy_name=self.name, error="pageProps пуст")

        return Outcome(ok=True, data=page_props, strategy_name=self.name)


class HtmlSelectorStrategy:
    """Крайний fallback — CSS-селекторы по сырому HTML. Селекторы ниже —
    ЗАГЛУШКИ (best-effort по терминам, которые видны в отрендеренном тексте
    страницы), их обязательно нужно сверить с реальным DOM перед продакшеном:
    инструмент, которым велось исследование сайта, не показывает разметку,
    только извлечённый текст, поэтому реальные CSS-классы неизвестны.
    """

    name = "html_selector"

    def __init__(self, http: HttpClient, limiter: RateLimiter, cache: HydrationCache) -> None:
        self._http = http
        self._limiter = limiter
        self._cache = cache

    async def _fetch_html(self, path: str) -> str:
        if self._cache.raw_html is not None:
            return self._cache.raw_html
        async with self._limiter.slot():
            response = await with_retry(lambda: self._http.get(path), context=f"html:{path}")
        response.raise_for_status()
        self._cache.raw_html = response.text
        return response.text

    async def try_fetch(self, resource_type: ResourceType, **kwargs: Any) -> Outcome:
        from bs4 import BeautifulSoup  # локальный импорт: нужен только для fallback-пути

        path = kwargs["path"]
        try:
            html_text = await self._fetch_html(path)
        except (AllRetriesExhausted, httpx.HTTPStatusError) as exc:
            return Outcome(ok=False, strategy_name=self.name, error=str(exc))

        soup = BeautifulSoup(html_text, "lxml")

        # TODO: заменить на реальные селекторы после инспекции живого DOM.
        raw: dict[str, Any] = {
            "name": _text_or_none(soup.select_one("h1")),
            "description": _text_or_none(soup.select_one('[data-testid="product-description"]')),
            "price_block": _text_or_none(soup.select_one('[data-testid="product-price"]')),
        }

        if not raw["name"]:
            return Outcome(ok=False, strategy_name=self.name, error="h1 не найден — верстка изменилась?")

        return Outcome(ok=True, data=raw, strategy_name=self.name)


def _text_or_none(node: Any) -> str | None:
    if node is None:
        return None
    text = node.get_text(strip=True)
    return text or None
