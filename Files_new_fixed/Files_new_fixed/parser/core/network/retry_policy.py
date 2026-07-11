from __future__ import annotations

import asyncio
import logging
import random
from typing import Awaitable, Callable, TypeVar

import httpx

logger = logging.getLogger("parser.network.retry")

T = TypeVar("T")

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class AllRetriesExhausted(Exception):
    pass


async def with_retry(
    call: Callable[[], Awaitable[httpx.Response]],
    *,
    max_attempts: int = 4,
    base_delay: float = 0.5,
    max_delay: float = 8.0,
    context: str = "",
) -> httpx.Response:
    """Оборачивает произвольный HTTP-вызов повторами с экспоненциальным backoff + jitter.

    Различает: сетевые таймауты/ошибки соединения, retryable статусы (429/5xx) —
    повторяем; остальные статусы (200, 404, 403 и т.п.) — отдаём как есть,
    решение "это провал стратегии или нет" принимает вызывающий код, не retry.
    """

    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = await call()
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            logger.warning("%s: попытка %s/%s упала (%s)", context, attempt, max_attempts, exc)
        else:
            if response.status_code not in RETRYABLE_STATUS_CODES:
                return response
            logger.warning(
                "%s: попытка %s/%s получила статус %s (retryable)",
                context, attempt, max_attempts, response.status_code,
            )
            last_exc = None

        if attempt == max_attempts:
            break

        delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
        delay += random.uniform(0, delay * 0.25)
        await asyncio.sleep(delay)

    if last_exc is not None:
        raise AllRetriesExhausted(f"{context}: исчерпаны попытки, последняя ошибка: {last_exc}")

    raise AllRetriesExhausted(f"{context}: исчерпаны попытки, стабильно retryable-статус")
