from __future__ import annotations

from typing import Any, Optional

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.infrastructure.documents import normalize_skill, skills_match


class EvidenceAgent(BaseAgent):
    """
    Guards the core principle: never invent experience.
    Searches resume facts → GitHub → confirmations before allowing a claim.
    """

    name = "evidence"

    async def run(
        self,
        ctx: AgentContext,
        *,
        claim: str,
        claim_type: str = "skill",
        resume_skills: list[str] | None = None,
        github_technologies: list[str] | None = None,
        confirmed_facts: list[str] | None = None,
        **_: Any,
    ) -> AgentResult:
        resume_skills = resume_skills or []
        github_technologies = github_technologies or []
        confirmed_facts = confirmed_facts or []

        if skills_match(resume_skills, claim):
            return AgentResult(
                success=True,
                data={
                    "allowed": True,
                    "needs_confirmation": False,
                    "evidence_source": "resume",
                    "claim": claim,
                },
            )

        if skills_match(github_technologies, claim):
            return AgentResult(
                success=True,
                data={
                    "allowed": True,
                    "needs_confirmation": False,
                    "evidence_source": "github",
                    "claim": claim,
                },
            )

        if any(normalize_skill(claim) == normalize_skill(f) for f in confirmed_facts):
            return AgentResult(
                success=True,
                data={
                    "allowed": True,
                    "needs_confirmation": False,
                    "evidence_source": "user_confirmation",
                    "claim": claim,
                },
            )

        return AgentResult(
            success=True,
            data={
                "allowed": False,
                "needs_confirmation": True,
                "evidence_source": None,
                "claim": claim,
                "message": (
                    f"No verified evidence found for '{claim}'. "
                    "Ask the user before adding it to any resume."
                ),
            },
        )

    async def verify_batch(
        self,
        ctx: AgentContext,
        claims: list[str],
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        results = []
        for claim in claims:
            result = await self.run(ctx, claim=claim, **kwargs)
            results.append(result.data)
        return results
