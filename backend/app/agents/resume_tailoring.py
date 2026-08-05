"""Phase 2 — Resume Tailoring Agent (stub).

May modify ONLY intro, skill order, and project descriptions.
Missing skills require Evidence Agent confirmation before addition.
"""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent


class ResumeTailoringAgent(BaseAgent):
    name = "resume_tailoring"

    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        return AgentResult(
            success=False,
            errors=["ResumeTailoringAgent is scheduled for Phase 2"],
            data={"phase": 2},
        )
