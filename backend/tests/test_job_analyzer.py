"""Tests for job URL fetching and anti-bot handling."""

import pytest

from app.agents.base import AgentContext
from app.agents.job_analyzer import (
    JobAnalyzerAgent,
    JobFetchBlockedError,
    _looks_like_bot_wall,
)


class _StubOpenAI:
    model = "stub"
    available = False


GLASSDOOR_URL = (
    "https://www.glassdoor.com/partner/jobListing.htm?pos=101&jobListingId=1010170328119"
)


@pytest.mark.asyncio
async def test_bot_protected_domain_short_circuits():
    agent = JobAnalyzerAgent(_StubOpenAI())
    with pytest.raises(JobFetchBlockedError) as exc:
        await agent._fetch_url(GLASSDOOR_URL)
    message = str(exc.value)
    assert "glassdoor.com" in message
    assert "paste" in message.lower()


@pytest.mark.asyncio
async def test_blocked_url_returns_actionable_error_not_raw_403():
    agent = JobAnalyzerAgent(_StubOpenAI())
    result = await agent.run(AgentContext(), url=GLASSDOOR_URL)
    assert result.success is False
    assert result.data.get("needs_manual_description") is True
    joined = " ".join(result.errors).lower()
    assert "403 forbidden" not in joined
    assert "blocks automated access" in joined
    assert "paste" in joined


@pytest.mark.asyncio
async def test_pasted_description_still_works_for_blocked_site():
    agent = JobAnalyzerAgent(_StubOpenAI())
    result = await agent.run(
        AgentContext(),
        url=GLASSDOOR_URL,
        description="Senior Backend Engineer. Requirements: Python, Docker, PostgreSQL.",
    )
    assert result.success is True
    parsed = result.data["parsed"]
    assert "python" in [s.lower() for s in parsed["required_skills"]]


def test_bot_wall_detection():
    assert _looks_like_bot_wall("Please verify you are human to continue")
    assert _looks_like_bot_wall("Access Denied")
    assert not _looks_like_bot_wall("We are hiring a backend engineer with Python")
