from __future__ import annotations

import logging
import random
from typing import Any

from parser.core.interfaces.source_client import Outcome, ResourceType
from parser.core.network.confidence_model import SourceReliabilityScore
from parser.core.network.fetch_strategies import FetchStrategy
from parser.core.network.strategy_cache import StrategyCache

logger = logging.getLogger("parser.network.resolver")


class AllStrategiesFailed(Exception):
    def __init__(self, resource_type: ResourceType, errors: dict[str, str]) -> None:
        self.resource_type = resource_type
        self.errors = errors
        super().__init__(f"Все стратегии провалились для {resource_type}: {errors}")


class StrategyResolver:
    """Единственный компонент, решающий, какой стратегией пробовать извлечение
    и в каком порядке. Стратегии сами по себе об этом не знают (см.
    fetch_strategies.py) — вся координация здесь, а не размазана по клиенту.

    Extraction-first: для нового resource_type НЕ делает предварительной
    discovery-фазы — первый вызов resolve() сразу отдаёт порядок по
    статическим prior'ам, и он же является discovery: report_outcome()
    сразу наполняет score и кеш.
    """

    def __init__(
        self,
        strategies: list[FetchStrategy],
        *,
        reliability: SourceReliabilityScore | None = None,
        cache: StrategyCache | None = None,
        circuit_breaker_threshold: int = 5,
    ) -> None:
        self._strategies_by_name = {s.name: s for s in strategies}
        self._reliability = reliability or SourceReliabilityScore()
        self._cache = cache or StrategyCache()
        self._consecutive_failures: dict[tuple[str, ResourceType], int] = {}
        self._circuit_breaker_threshold = circuit_breaker_threshold

    def _ranked_order(self, resource_type: ResourceType) -> list[str]:
        names = list(self._strategies_by_name.keys())
        names.sort(key=lambda n: self._reliability.score(n, resource_type), reverse=True)
        return names

    def _is_circuit_open(self, name: str, resource_type: ResourceType) -> bool:
        failures = self._consecutive_failures.get((name, resource_type), 0)
        if failures < self._circuit_breaker_threshold:
            return False
        # Circuit breaker понижает приоритет, но не глушит навсегда: с вероятностью
        # probe_probability всё равно пробуем — вдруг data-route снова заработал.
        probe_chance = self._reliability.probe_probability(name, resource_type)
        return random.random() > probe_chance

    def resolve(self, resource_type: ResourceType) -> list[str]:
        cached = self._cache.get(resource_type)
        if cached is not None:
            return cached

        order = self._ranked_order(resource_type)
        self._cache.set(resource_type, order)
        return order

    def report_outcome(self, strategy_name: str, resource_type: ResourceType, success: bool) -> None:
        self._reliability.record(strategy_name, resource_type, success)
        key = (strategy_name, resource_type)
        if success:
            self._consecutive_failures[key] = 0
        else:
            self._consecutive_failures[key] = self._consecutive_failures.get(key, 0) + 1

        # Любой исход инвалидирует кеш порядка для этого resource_type — переоценка
        # встроена в обычный поток запросов, отдельной фазы re-discovery не нужно.
        self._cache.invalidate(resource_type)

    async def fetch(self, resource_type: ResourceType, **kwargs: Any) -> Outcome:
        errors: dict[str, str] = {}

        for name in self.resolve(resource_type):
            if self._is_circuit_open(name, resource_type):
                logger.debug("Circuit open для %s/%s, пропускаю", name, resource_type)
                continue

            strategy = self._strategies_by_name[name]
            outcome = await strategy.try_fetch(resource_type, **kwargs)
            self.report_outcome(name, resource_type, outcome.ok)

            if outcome.ok:
                return outcome

            errors[name] = outcome.error or "unknown error"

        raise AllStrategiesFailed(resource_type, errors)
