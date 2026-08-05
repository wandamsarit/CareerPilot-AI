from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.schemas import EVIDENCE_SYSTEM_PROMPT, JOB_PARSE_PROMPT, ParsedJob
from app.infrastructure.openai_client import OpenAIClient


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

    async def _fetch_url(self, url: str) -> str:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "CareerPilotAI/1.0"})
            resp.raise_for_status()
            html = resp.text
        # Crude HTML → text
        text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
        text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text.strip()[:25000]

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
        if url and not description:
            try:
                text = await self._fetch_url(url)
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
