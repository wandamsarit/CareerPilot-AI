from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.evidence import EvidenceAgent
from app.agents.job_analyzer import JobAnalyzerAgent
from app.agents.resume_parser import ResumeParserAgent
from app.application.match_scoring import calculate_match_score


class OrchestratorAgent(BaseAgent):
    """Coordinates multi-agent workflows for CareerPilot AI."""

    name = "orchestrator"

    def __init__(
        self,
        resume_parser: ResumeParserAgent,
        job_analyzer: JobAnalyzerAgent,
        evidence: EvidenceAgent,
    ) -> None:
        super().__init__()
        self.resume_parser = resume_parser
        self.job_analyzer = job_analyzer
        self.evidence = evidence

    async def parse_resume(
        self, ctx: AgentContext, *, text: str, language: str
    ) -> AgentResult:
        return await self.resume_parser.run(ctx, text=text, language=language)

    async def analyze_job(
        self,
        ctx: AgentContext,
        *,
        url: str | None = None,
        description: str | None = None,
    ) -> AgentResult:
        return await self.job_analyzer.run(ctx, url=url, description=description)

    async def verify_skill(
        self,
        ctx: AgentContext,
        *,
        skill: str,
        resume_skills: list[str],
        github_technologies: list[str],
        confirmed_facts: list[str],
    ) -> AgentResult:
        return await self.evidence.run(
            ctx,
            claim=skill,
            claim_type="skill",
            resume_skills=resume_skills,
            github_technologies=github_technologies,
            confirmed_facts=confirmed_facts,
        )

    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        action = kwargs.get("action", "health")
        if action == "health":
            return AgentResult(
                success=True,
                data={
                    "agents": [
                        self.resume_parser.name,
                        self.job_analyzer.name,
                        self.evidence.name,
                        self.name,
                    ]
                },
            )
        return AgentResult(success=False, errors=[f"Unknown action: {action}"])
