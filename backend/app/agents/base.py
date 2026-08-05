from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class AgentContext:
    user_id: Optional[UUID] = None
    correlation_id: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    audit: list[dict[str, Any]] = field(default_factory=list)


class BaseAgent(ABC):
    name: str = "base"

    def __init__(self) -> None:
        self.log = logger.bind(agent=self.name)

    @abstractmethod
    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        ...
