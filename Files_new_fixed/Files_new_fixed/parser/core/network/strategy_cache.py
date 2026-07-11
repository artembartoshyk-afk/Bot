from __future__ import annotations

import time
from dataclasses import dataclass

from parser.core.interfaces.source_client import ResourceType


@dataclass(slots=True)
class CachedOrder:
    strategy_names: list[str]
    created_at: float
    requests_served: int = 0


class StrategyCache:
    """Кеширует посчитанный порядок стратегий на короткое время/число запросов,
    чтобы не пересчитывать score на КАЖДЫЙ вызов resolve(). TTL, а не "навсегда":
    confidence должна успевать переоцениваться при деградации (смена buildId,
    редизайн вёрстки) без отдельной фазы re-discovery — инвалидация встроена
    в обычный поток через report_outcome().
    """

    def __init__(self, ttl_seconds: float = 60.0, ttl_requests: int = 20) -> None:
        self._ttl_seconds = ttl_seconds
        self._ttl_requests = ttl_requests
        self._entries: dict[ResourceType, CachedOrder] = {}

    def get(self, resource_type: ResourceType) -> list[str] | None:
        entry = self._entries.get(resource_type)
        if entry is None:
            return None
        expired_by_time = (time.time() - entry.created_at) > self._ttl_seconds
        expired_by_count = entry.requests_served >= self._ttl_requests
        if expired_by_time or expired_by_count:
            del self._entries[resource_type]
            return None
        entry.requests_served += 1
        return entry.strategy_names

    def set(self, resource_type: ResourceType, strategy_names: list[str]) -> None:
        self._entries[resource_type] = CachedOrder(
            strategy_names=strategy_names, created_at=time.time()
        )

    def invalidate(self, resource_type: ResourceType) -> None:
        self._entries.pop(resource_type, None)
