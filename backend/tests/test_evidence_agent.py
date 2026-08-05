import pytest

from app.agents.base import AgentContext
from app.agents.evidence import EvidenceAgent


@pytest.mark.asyncio
async def test_evidence_from_resume():
    agent = EvidenceAgent()
    result = await agent.run(
        AgentContext(),
        claim="Python",
        resume_skills=["Python", "Django"],
        github_technologies=[],
        confirmed_facts=[],
    )
    assert result.data["allowed"] is True
    assert result.data["evidence_source"] == "resume"
    assert result.data["needs_confirmation"] is False


@pytest.mark.asyncio
async def test_evidence_asks_when_missing():
    agent = EvidenceAgent()
    result = await agent.run(
        AgentContext(),
        claim="Rust",
        resume_skills=["Python"],
        github_technologies=["TypeScript"],
        confirmed_facts=[],
    )
    assert result.data["allowed"] is False
    assert result.data["needs_confirmation"] is True


@pytest.mark.asyncio
async def test_evidence_from_confirmation():
    agent = EvidenceAgent()
    result = await agent.run(
        AgentContext(),
        claim="GraphQL",
        resume_skills=[],
        github_technologies=[],
        confirmed_facts=["GraphQL"],
    )
    assert result.data["allowed"] is True
    assert result.data["evidence_source"] == "user_confirmation"
