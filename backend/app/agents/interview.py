"""Phase 4 — Interview Agent (stub)."""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent


class InterviewAgent(BaseAgent):
    name = "interview"

    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        return AgentResult(
            success=False,
            errors=["InterviewAgent is scheduled for Phase 4"],
            data={"phase": 4},
        )
