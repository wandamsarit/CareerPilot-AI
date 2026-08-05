from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.schemas import EVIDENCE_SYSTEM_PROMPT, JOB_PARSE_PROMPT, ParsedJob
from app.infrastructure.openai_client import OpenAIClient


# Boards that reject server-side requests regardless of headers
BOT_PROTECTED_DOMAINS = (
    "glassdoor.com",
    "glassdoor.co.uk",
    "linkedin.com",
    "indeed.com",
    "ziprecruiter.com",
    "monster.com",
    "dice.com",
)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9,he;q=0.8",
    "Cache-Control": "no-cache",
    "Upgrade-Insecure-Requests": "1",
}

_BOT_WALL_MARKERS = (
    "enable javascript",
    "verify you are human",
    "are you a robot",
    "access denied",
    "captcha",
    "cloudflare",
    "unusual traffic",
)


def _looks_like_bot_wall(text: str) -> bool:
    lower = text.lower()
    return any(marker in lower for marker in _BOT_WALL_MARKERS)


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


class JobFetchBlockedError(Exception):
    """Raised when a job board actively blocks automated access."""


class JobAnalyzerAgent(BaseAgent):
    name = "job_analyzer"

    def __init__(self, openai: OpenAIClient) -> None:
        super().__init__()
        self.openai = openai

    def _blocked_message(self, url: str, reason: str) -> str:
        host = urlparse(url).netloc.replace("www.", "") or "this site"
        return (
            f"{host} blocks automated access ({reason}). "
            "Open the posting in your browser, copy the job description text, "
            "and paste it into the description field instead — analysis works "
            "identically from pasted text."
        )

    async def _fetch_url(self, url: str) -> str:
        host = urlparse(url).netloc.replace("www.", "").lower()
        if any(host.endswith(d) for d in BOT_PROTECTED_DOMAINS):
            raise JobFetchBlockedError(
                self._blocked_message(url, "anti-bot protection")
            )

        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers=BROWSER_HEADERS,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                html = resp.text
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            if code in (401, 403, 405, 429) or code >= 500:
                raise JobFetchBlockedError(
                    self._blocked_message(url, f"HTTP {code}")
                ) from exc
            raise JobFetchBlockedError(
                f"Could not fetch the job page (HTTP {code}). "
                "Paste the job description text instead."
            ) from exc
        except httpx.RequestError as exc:
            raise JobFetchBlockedError(
                f"Could not reach the job page ({type(exc).__name__}). "
                "Paste the job description text instead."
            ) from exc

        # Crude HTML → text
        text = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
        text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
        text = text.strip()[:25000]

        if len(text) < 200 or _looks_like_bot_wall(text):
            raise JobFetchBlockedError(
                self._blocked_message(url, "bot verification page")
            )
        return text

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
            except JobFetchBlockedError as exc:
                self.log.warning("job_fetch_blocked", url=url, reason=str(exc))
                return AgentResult(
                    success=False,
                    errors=[str(exc)],
                    data={"blocked_url": url, "needs_manual_description": True},
                )
            except Exception as exc:
                self.log.exception("job_fetch_failed")
                return AgentResult(
                    success=False,
                    errors=[
                        f"Could not fetch the job page ({exc}). "
                        "Paste the job description text instead."
                    ],
                    data={"blocked_url": url, "needs_manual_description": True},
                )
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
