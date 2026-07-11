from __future__ import annotations

import time
from dataclasses import dataclass, field

from parser.core.interfaces.source_client import ResourceType


# Статические prior'ы: насколько стратегия НАДЁЖНА как способ извлечения
# в принципе, до накопления рантайм-статистики. Экспертная оценка, не меняется
# рантаймом — на неё опирается score, пока история пуста.
#
# Hydration стоит выше NextData: __NEXT_DATA__ всегда актуален для отданной
# страницы (не зависит от buildId), а отдельный data-route ломается при
# протухании buildId между деплоями.
EXTRACTOR_CONFIDENCE_PRIORS: dict[str, float] = {
    "hydration": 0.95,
    "next_data": 0.90,
    "html_selector": 0.60,
    "regex_fallback": 0.30,
}


@dataclass(slots=True)
class StrategyStats:
    """Скользящая статистика одной стратегии для одного ResourceType."""

    ema_success_rate: float
    attempts: int = 0
    last_failure_ts: float | None = None
    last_success_ts: float | None = None


class SourceReliabilityScore:
    """Держит динамическую оценку по каждой паре (strategy, resource_type)
    и считает итоговый score = w1*prior + w2*ema_success - w3*recency_penalty.
    """

    def __init__(
        self,
        *,
        alpha: float = 0.2,
        w_prior: float = 0.4,
        w_runtime: float = 0.6,
        w_recency_penalty: float = 0.15,
        recency_window_seconds: float = 300.0,
    ) -> None:
        self._alpha = alpha
        self._w_prior = w_prior
        self._w_runtime = w_runtime
        self._w_recency_penalty = w_recency_penalty
        self._recency_window = recency_window_seconds
        self._stats: dict[tuple[str, ResourceType], StrategyStats] = {}

    def _prior(self, strategy_name: str) -> float:
        return EXTRACTOR_CONFIDENCE_PRIORS.get(strategy_name, 0.5)

    def _get_stats(self, strategy_name: str, resource_type: ResourceType) -> StrategyStats:
        key = (strategy_name, resource_type)
        if key not in self._stats:
            # Стартуем EMA с prior'а: при отсутствии истории резолвер доверяет
            # экспертной оценке из таблицы выше, а не 0.5/0.5 наугад.
            self._stats[key] = StrategyStats(ema_success_rate=self._prior(strategy_name))
        return self._stats[key]

    def record(self, strategy_name: str, resource_type: ResourceType, success: bool) -> None:
        stats = self._get_stats(strategy_name, resource_type)
        outcome = 1.0 if success else 0.0
        stats.ema_success_rate = (
            self._alpha * outcome + (1 - self._alpha) * stats.ema_success_rate
        )
        stats.attempts += 1
        now = time.time()
        if success:
            stats.last_success_ts = now
        else:
            stats.last_failure_ts = now

    def _recency_penalty(self, stats: StrategyStats) -> float:
        if stats.last_failure_ts is None:
            return 0.0
        age = time.time() - stats.last_failure_ts
        if age >= self._recency_window:
            return 0.0
        # Линейное затухание штрафа внутри окна: свежий провал штрафует сильнее.
        return 1.0 - (age / self._recency_window)

    def score(self, strategy_name: str, resource_type: ResourceType) -> float:
        stats = self._get_stats(strategy_name, resource_type)
        prior = self._prior(strategy_name)
        penalty = self._recency_penalty(stats)
        value = (
            self._w_prior * prior
            + self._w_runtime * stats.ema_success_rate
            - self._w_recency_penalty * penalty
        )
        return max(0.0, min(1.0, value))

    def probe_probability(self, strategy_name: str, resource_type: ResourceType) -> float:
        """Вероятность 'разведывательного' вызова для стратегии, которая сейчас
        не в приоритете. Чем ниже score, тем реже пробуем — но не ноль,
        иначе никогда не узнаем, что data-route снова заработал.
        """
        current_score = self.score(strategy_name, resource_type)
        return max(0.03, current_score * 0.2)
