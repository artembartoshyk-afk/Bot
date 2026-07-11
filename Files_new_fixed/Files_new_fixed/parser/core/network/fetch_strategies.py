from __future__ import annotations

from typing import Any, Protocol

from parser.core.interfaces.source_client import Outcome, ResourceType


class FetchStrategy(Protocol):
    """Контракт стратегии извлечения. Стратегии НЕ знают друг о друге и не
    решают порядок вызова — это делает StrategyResolver. Стратегия умеет
    только: попытаться извлечь данные и вернуть Outcome.
    """

    name: str

    async def try_fetch(self, resource_type: ResourceType, **kwargs: Any) -> Outcome: ...
