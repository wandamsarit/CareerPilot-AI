from __future__ import annotations

import re
import html as html_lib
import json
from typing import Any
from urllib.parse import parse_qs, urlparse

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
    "linkedin login, sign in",
    "sign in | linkedin",
)

_LOGIN_PAGE_MARKERS = (
    "linkedin login, sign in",
    "sign in | linkedin",
)


def _looks_like_bot_wall(text: str) -> bool:
    lower = text.lower()
    return any(marker in lower for marker in _BOT_WALL_MARKERS)


def _normalize_job_url(url: str) -> str:
    """Turn LinkedIn search-result URLs into their public job-detail URL."""
    parsed = urlparse(url)
    if "linkedin.com" in parsed.netloc.lower():
        job_ids = parse_qs(parsed.query).get("currentJobId") or []
        if job_ids and job_ids[0].isdigit():
            return f"https://www.linkedin.com/jobs/view/{job_ids[0]}/"
    return url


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
        match = re.match(
            r"^(?P<company>.+?)\s+hiring\s+(?P<title>.+?)\s+in\s+(?P<location>.+)$",
            clean,
            flags=re.I,
        )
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


def _html_to_text(value: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>", " ", value, flags=re.I)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]+", " ", text)).strip()


def _extract_job_metadata(html: str, url: str) -> dict[str, str]:
    """Extract job identity + description from schema.org, then page metadata.

    Many career pages (Greenhouse, Lever, Ashby, company sites) embed a full
    JobPosting description in JSON-LD. Using that lets URL-only analysis work
    even when the visible HTML is a sparse shell or bot challenge.
    """
    for raw in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        flags=re.I | re.S,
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
            address.get("addressLocality"),
            address.get("addressRegion"),
            country,
        ]
        location = ", ".join(
            dict.fromkeys(str(part).strip() for part in location_parts if part)
        )
        description = posting.get("description") or ""
        if isinstance(description, str):
            description = _html_to_text(description)
        else:
            description = ""
        result = {
            "title": str(posting.get("title") or "").strip(),
            "company": (
                str(organization.get("name") or "").strip()
                if isinstance(organization, dict)
                else ""
            ),
            "location": location,
            "description": description[:20000],
        }
        return {key: value for key, value in result.items() if value}

    linkedin = _extract_linkedin_metadata(html, url)
    if linkedin:
        description_match = re.search(
            r'<div[^>]+class=["\'][^"\']*show-more-less-html__markup[^"\']*["\'][^>]*>(.*?)</div>',
            html,
            flags=re.I | re.S,
        )
        if description_match:
            linkedin["description"] = _html_to_text(description_match.group(1))[:20000]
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
    description = meta("og:description") or meta("description")
    return {
        key: value
        for key, value in {
            "title": title,
            "company": company,
            "description": description,
        }.items()
        if value
    }


def _heuristic_job_parse(text: str, url: str | None = None) -> ParsedJob:
    company = ""
    title = ""
    if url:
        host = urlparse(url).netloc.replace("www.", "")
        company = host.split(".")[0].title() if host else ""

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        title = lines[0][:200]

    skill_hits: list[str] = []
    known = [
        "python", "java", "javascript", "typescript", "react", "node", "aws",
        "docker", "kubernetes", "sql", "postgresql", "mongodb", "fastapi",
        "django", "flask", "go", "rust", "c++", "csharp", "c#", ".net",
        "redis", "kafka", "graphql", "rest", "ci/cd", "terraform", "linux",
        "sql server", "akka", "orleans", "microservices", "event-driven",
        "streaming", "ai tools",
    ]
    lower = text.lower()
    for k in known:
        if re.search(
            rf"(?<![a-z0-9#+]){re.escape(k)}(?![a-z0-9#+])",
            lower,
        ):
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

    async def _fetch_url(self, url: str) -> tuple[str, dict[str, str]]:
        url = _normalize_job_url(url)
        host = urlparse(url).netloc.replace("www.", "").lower()
        # Known hard-blockers usually return empty shells, but we still attempt
        # the fetch — many ATS pages embed a usable JobPosting description.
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

        metadata = _extract_job_metadata(html, url)
        structured_description = metadata.pop("description", "")
        body_text = _html_to_text(html)[:25000]

        # Protected boards sometimes return HTTP 200 with login-page metadata.
        # Reject that page instead of analyzing it as a requirement-free job.
        page_identity = " ".join(
            [metadata.get("title", ""), metadata.get("company", ""), body_text[:1000]]
        )
        if any(marker in page_identity.lower() for marker in _LOGIN_PAGE_MARKERS):
            raise JobFetchBlockedError(
                self._blocked_message(url, "login or verification page")
            )

        # Prefer the structured JobPosting / OpenGraph description when the
        # rendered body is a bot wall or sparse navigation chrome.
        if structured_description and (
            len(body_text) < 400
            or _looks_like_bot_wall(body_text)
            or any(host.endswith(d) for d in BOT_PROTECTED_DOMAINS)
        ):
            return structured_description, metadata

        if structured_description and len(structured_description) > len(body_text):
            return structured_description, metadata

        if len(body_text) < 200 or _looks_like_bot_wall(body_text):
            if structured_description:
                return structured_description, metadata
            raise JobFetchBlockedError(
                self._blocked_message(url, "bot verification page")
            )
        return body_text, metadata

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
                data={
                    "parsed": fallback.model_dump(),
                    "raw_text": text[:50000],
                    "warning": str(exc),
                },
                errors=[str(exc)],
            )
