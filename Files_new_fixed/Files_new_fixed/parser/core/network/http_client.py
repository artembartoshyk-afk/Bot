from __future__ import annotations

import logging

import httpx

logger = logging.getLogger("parser.network.http")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


class HttpClient:
    """Единая точка входа для всех HTTP-запросов парсера.

    Не содержит бизнес-логики выбора стратегии — только транспорт: таймауты,
    заголовки, переиспользование соединения. Retry и rate-limit подключаются
    снаружи (см. retry_policy.py, rate_limiter.py), чтобы не размазывать
    ответственность по одному классу.
    """

    def __init__(self, base_url: str, timeout_seconds: float = 15.0) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url,
            headers=DEFAULT_HEADERS,
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=True,
        )

    async def get(self, path: str, params: dict | None = None) -> httpx.Response:
        response = await self._client.get(path, params=params)
        logger.debug("GET %s -> %s", response.url, response.status_code)
        return response

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "HttpClient":
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()
