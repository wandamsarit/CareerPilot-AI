from __future__ import annotations

import re
import html as html_lib
import json
from typing import Any
from urllib.parse import urlparse

import httpx

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.schemas import EVIDENCE_SYSTEM_PROMPT, JOB_PARSE_PROMPT, ParsedJob
from app.infrastructure.openai_client import OpenAIClient


def _extract_linkedin_metadata(html: str, url: str) -> dict[str, str]:
    """Extract stable job identity from LinkedIn's page title/OG metadata.

    LinkedIn titles consistently use: Company hiring Role in Location | LinkedIn.
    Page body text contains navigation chrome that must never become a job title.
    """
    if "linkedin.com/jobs" not in url.lower():
        return {}
    candidates = []
    for pattern in (
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
        r"<title[^>]*>(.*?)</title>",
    ):
        match = re.search(pattern, html, flags=re.I | re.S)
        if match:
            candidates.append(html_lib.unescape(re.sub(r"\s+", " ", match.group(1))).strip())
    for candidate in candidates:
        clean = re.sub(r"\s*\|\s*LinkedIn.*$", "", candidate, flags=re.I).strip()
        match = re.match(r"^(?P<company>.+?)\s+hiring\s+(?P<title>.+?)\s+in\s+(?P<location>.+)$", clean, flags=re.I)
        if match:
            return {key: value.strip() for key, value in match.groupdict().items()}
    return {}


def _find_job_posting(value: Any) -> dict[str, Any] | None:
    if isinstance(value, dict):
        types = value.get("@type")
        if types == "JobPosting" or isinstance(types, list) and "JobPosting" in types:
            return value
        for child in value.values():
            found = _find_job_posting(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_job_posting(child)
            if found:
                return found
    return None


def _extract_job_metadata(html: str, url: str) -> dict[str, str]:
    """Extract job identity using schema.org first, then safe page metadata."""
    for raw in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html, flags=re.I | re.S,
    ):
        try:
            posting = _find_job_posting(json.loads(html_lib.unescape(raw).strip()))
        except (json.JSONDecodeError, TypeError):
            continue
        if not posting:
            continue
        organization = posting.get("hiringOrganization") or {}
        address = ((posting.get("jobLocation") or {}).get("address") or {})
        country = address.get("addressCountry") or ""
        if isinstance(country, dict):
            country = country.get("name") or ""
        location_parts = [
            address.get("addressLocality"), address.get("addressRegion"), country,
        ]
        location = ", ".join(dict.fromkeys(str(part).strip() for part in location_parts if part))
        result = {
            "title": str(posting.get("title") or "").strip(),
            "company": str(organization.get("name") or "").strip() if isinstance(organization, dict) else "",
            "location": location,
        }
        return {key: value for key, value in result.items() if value}

    linkedin = _extract_linkedin_metadata(html, url)
    if linkedin:
        return linkedin

    def meta(property_name: str) -> str:
        escaped = re.escape(property_name)
        patterns = (
            rf'<meta[^>]+(?:property|name)=["\']{escaped}["\'][^>]+content=["\']([^"\']+)',
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{escaped}["\']',
        )
        for pattern in patterns:
            match = re.search(pattern, html, flags=re.I)
            if match:
                return html_lib.unescape(match.group(1)).strip()
        return ""

    title = meta("og:title")
    company = meta("og:site_name")
    return {key: value for key, value in {"title": title, "company": company}.items() if value}


def _heuristic_job_parse(text: str, url: str | None = None) -> ParsedJob:
    company = ""
    title = ""
    if url:
        host = urlparse(url).netloc.replace("www.", "")
        company = host.split(".")[0].title() if host else ""

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        title = lines[0][:200]

    # Extract skill-like tokens from common patterns
    skill_hits: list[str] = []
    known = [
        "python", "java", "javascript", "typescript", "react", "node", "aws",
        "docker", "kubernetes", "sql", "postgresql", "mongodb", "fastapi",
        "django", "flask", "go", "rust", "c++", "csharp", "c#", ".net",
        "redis", "kafka", "graphql", "rest", "ci/cd", "terraform", "linux",
    ]
    lower = text.lower()
    for k in known:
        if k in lower:
            skill_hits.append(k)

    return ParsedJob(
        company=company,
        title=title or "Untitled Role",
        location="",
        description=text[:5000],
        required_skills=skill_hits[:15],
        preferred_skills=[],
        responsibilities=[],
        seniority="",
        keywords=skill_hits,
        technologies=skill_hits,
    )


class JobAnalyzerAgent(BaseAgent):
    name = "job_analyzer"

    def __init__(self, openai: OpenAIClient) -> None:
        super().__init__()
        self.openai = openai

    async def _fetch_url(self, url: str) -> tuple[str, dict[str, str]]:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "CareerPilotAI/1.0"})
            resp.raise_for_status()
            html = resp.text
        metadata = _extract_job_metadata(html, url)
        # Crude HTML → text
        text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
        text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()[:25000], metadata

    async def run(
        self,
        ctx: AgentContext,
        *,
        url: str | None = None,
        description: str | None = None,
        **_: Any,
    ) -> AgentResult:
        if not url and not description:
            return AgentResult(success=False, errors=["Provide job url or description"])

        text = description or ""
        metadata: dict[str, str] = {}
        if url and not description:
            try:
                text, metadata = await self._fetch_url(url)
            except Exception as exc:
                return AgentResult(success=False, errors=[f"Failed to fetch URL: {exc}"])
        elif url and description:
            text = f"URL: {url}\n\n{description}"

        self.log.info("analyzing_job", url=url, chars=len(text))
        try:
            if self.openai.available:
                parsed = await self.openai.structured(
                    system=EVIDENCE_SYSTEM_PROMPT,
                    user=JOB_PARSE_PROMPT.format(text=text[:20000]),
                    response_model=ParsedJob,
                )
            else:
                parsed = _heuristic_job_parse(text, url)

            if metadata:
                parsed = parsed.model_copy(update=metadata)

            data = parsed.model_dump()
            if url and not data.get("url"):
                data["source_url"] = url
            return AgentResult(
                success=True,
                data={"parsed": data, "raw_text": text[:50000]},
                audit=[
                    {
                        "action": "job_analyze",
                        "ai_model": self.openai.model if self.openai.available else "heuristic",
                    }
                ],
            )
        except Exception as exc:
            self.log.exception("job_analyze_failed")
            fallback = _heuristic_job_parse(text, url)
            return AgentResult(
                success=True,
                data={"parsed": fallback.model_dump(), "raw_text": text[:50000], "warning": str(exc)},
                errors=[str(exc)],
            )
