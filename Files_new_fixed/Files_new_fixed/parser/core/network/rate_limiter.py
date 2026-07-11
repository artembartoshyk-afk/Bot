from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator


class RateLimiter:
    """Ограничивает число одновременных запросов. Простой семафор вместо
    токен-бакета — для парсера с offset-пагинацией этого достаточно,
    усложнять до RPS-бакета нет смысла, пока не увидим реальный rate-limit сайта.
    """

    def __init__(self, max_concurrent: int = 5) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        async with self._semaphore:
            yield
