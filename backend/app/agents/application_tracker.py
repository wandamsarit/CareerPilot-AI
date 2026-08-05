"""Phase 3 — Application Tracker Agent (stub)."""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent


class ApplicationTrackerAgent(BaseAgent):
    name = "application_tracker"

    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        return AgentResult(
            success=False,
            errors=["ApplicationTrackerAgent is scheduled for Phase 3"],
            data={"phase": 3},
        )
