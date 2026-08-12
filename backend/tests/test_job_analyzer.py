"""Tests for job URL fetching and anti-bot handling."""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.agents.base import AgentContext
from app.agents.job_analyzer import (
    JobAnalyzerAgent,
    JobFetchBlockedError,
    _looks_like_bot_wall,
    _normalize_job_url,
)


class _StubOpenAI:
    model = "stub"
    available = False


GLASSDOOR_URL = (
    "https://www.glassdoor.com/partner/jobListing.htm?pos=101&jobListingId=1010170328119"
)


def _mock_response(html: str, status_code: int = 200) -> MagicMock:
    response = MagicMock()
    response.status_code = status_code
    response.text = html
    response.raise_for_status = MagicMock()
    if status_code >= 400:
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            f"HTTP {status_code}",
            request=MagicMock(),
            response=response,
        )
    return response


@pytest.mark.asyncio
async def test_url_fetch_uses_schema_org_description_for_tailoring():
    """Career-site links with JobPosting JSON-LD should work from URL alone."""
    html = """
    <html><body>Enable JavaScript to continue
    <script type="application/ld+json">{
      "@context":"https://schema.org","@type":"JobPosting",
      "title":"Backend Engineer",
      "description":"<p>About the job</p><p>Build APIs with Python, FastAPI and PostgreSQL.</p>",
      "hiringOrganization":{"@type":"Organization","name":"Acme"},
      "jobLocation":{"@type":"Place","address":{"@type":"PostalAddress",
        "addressLocality":"Tel Aviv","addressCountry":"IL"}}
    }</script>
    </body></html>
    """
    agent = JobAnalyzerAgent(_StubOpenAI())
    client = AsyncMock()
    client.get = AsyncMock(return_value=_mock_response(html))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.agents.job_analyzer.httpx.AsyncClient", return_value=client):
        text, metadata = await agent._fetch_url("https://boards.greenhouse.io/acme/jobs/1")

    assert "Build APIs with Python" in text
    assert "About the job" in text
    assert metadata["title"] == "Backend Engineer"
    assert metadata["company"] == "Acme"


@pytest.mark.asyncio
async def test_blocked_http_returns_actionable_error_not_raw_403():
    agent = JobAnalyzerAgent(_StubOpenAI())
    client = AsyncMock()
    client.get = AsyncMock(return_value=_mock_response("Forbidden", status_code=403))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.agents.job_analyzer.httpx.AsyncClient", return_value=client):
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


@pytest.mark.asyncio
async def test_url_only_run_succeeds_with_schema_description():
    html = """
    <script type="application/ld+json">{
      "@type":"JobPosting",
      "title":"Platform Engineer",
      "description":"Required skills: Kubernetes, Docker, AWS, Terraform.",
      "hiringOrganization":{"name":"Orbit"}
    }</script>
    """
    agent = JobAnalyzerAgent(_StubOpenAI())
    client = AsyncMock()
    client.get = AsyncMock(return_value=_mock_response(html))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.agents.job_analyzer.httpx.AsyncClient", return_value=client):
        result = await agent.run(
            AgentContext(),
            url="https://jobs.ashbyhq.com/orbit/abc",
        )

    assert result.success is True
    parsed = result.data["parsed"]
    assert parsed["title"] == "Platform Engineer"
    assert parsed["company"] == "Orbit"
    assert "kubernetes" in [s.lower() for s in parsed["required_skills"]]


def test_bot_wall_detection():
    assert _looks_like_bot_wall("Please verify you are human to continue")
    assert _looks_like_bot_wall("Access Denied")
    assert not _looks_like_bot_wall("We are hiring a backend engineer with Python")


def test_heuristic_does_not_match_go_inside_growing():
    from app.agents.job_analyzer import _heuristic_job_parse

    parsed = _heuristic_job_parse("Join our growing backend team using Python.")
    assert "python" in parsed.required_skills
    assert "go" not in parsed.required_skills


def test_linkedin_search_result_url_normalizes_to_job_detail():
    url = (
        "https://www.linkedin.com/jobs/search-results/"
        "?currentJobId=4445830965&trackingId=ignored"
    )
    assert _normalize_job_url(url) == (
        "https://www.linkedin.com/jobs/view/4445830965/"
    )


def test_linkedin_public_description_excludes_recommended_jobs():
    from app.agents.job_analyzer import _extract_job_metadata

    html = """
    <title>Centrical hiring Backend Developer in Israel | LinkedIn</title>
    <div class="show-more-less-html__markup relative overflow-hidden">
      <p>Requirements</p><ul><li>C# and .NET Core</li><li>MongoDB</li></ul>
    </div>
    <aside>Similar job requiring Python and Kubernetes</aside>
    """
    metadata = _extract_job_metadata(
        html, "https://www.linkedin.com/jobs/view/4445830965/"
    )
    assert "C# and .NET Core" in metadata["description"]
    assert "Python" not in metadata["description"]


@pytest.mark.asyncio
async def test_linkedin_login_page_is_rejected_even_with_http_200():
    html = """
    <html><head>
      <title>LinkedIn Login, Sign in | LinkedIn</title>
      <meta property="og:description" content="Join the professional network">
    </head><body>LinkedIn Login, Sign in. Email Password Sign in</body></html>
    """
    agent = JobAnalyzerAgent(_StubOpenAI())
    client = AsyncMock()
    client.get = AsyncMock(return_value=_mock_response(html))
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    with patch("app.agents.job_analyzer.httpx.AsyncClient", return_value=client):
        result = await agent.run(
            AgentContext(), url="https://www.linkedin.com/jobs/view/4445830965"
        )

    assert result.success is False
    assert result.data["needs_manual_description"] is True
    assert "paste" in " ".join(result.errors).lower()
