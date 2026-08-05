"""Phase 5 — Job Discovery Agent (stub)."""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent


class JobDiscoveryAgent(BaseAgent):
    name = "job_discovery"

    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        return AgentResult(
            success=False,
            errors=["JobDiscoveryAgent is scheduled for Phase 5"],
            data={"phase": 5, "providers": ["greenhouse", "lever", "ashby", "career_page"]},
        )
