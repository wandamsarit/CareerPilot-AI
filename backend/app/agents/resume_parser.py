from __future__ import annotations

import re
from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.schemas import (
    EVIDENCE_SYSTEM_PROMPT,
    RESUME_PARSE_PROMPT,
    ParsedResume,
)
from app.infrastructure.openai_client import OpenAIClient


def _heuristic_parse(text: str) -> ParsedResume:
    """Offline fallback when Gemini is unavailable — extracts skills via simple patterns."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    skills: list[str] = []
    skill_section = False
    for ln in lines:
        lower = ln.lower()
        if re.search(r"^(skills|technologies|טכנולוגיות|כישורים)", lower):
            skill_section = True
            continue
        if skill_section:
            if re.match(r"^(experience|education|projects|ניסיון|השכלה)", lower):
                skill_section = False
                continue
            parts = re.split(r"[,•|·/;]+", ln)
            skills.extend(p.strip() for p in parts if 1 < len(p.strip()) < 40)

    email = None
    m = re.search(r"[\w.+-]+@[\w.-]+\.\w+", text)
    if m:
        email = m.group(0)

    return ParsedResume(
        personal_info={"email": email} if email else {},
        summary=lines[0] if lines else "",
        skills=list(dict.fromkeys(skills))[:50],
        experience=[],
        education=[],
        languages=[],
        certifications=[],
        projects=[],
    )


class ResumeParserAgent(BaseAgent):
    name = "resume_parser"

    def __init__(self, openai: OpenAIClient) -> None:
        super().__init__()
        self.openai = openai

    async def run(
        self,
        ctx: AgentContext,
        *,
        text: str,
        language: str = "en",
        **_: Any,
    ) -> AgentResult:
        self.log.info("parsing_resume", language=language, chars=len(text))
        try:
            if self.openai.available:
                parsed = await self.openai.structured(
                    system=EVIDENCE_SYSTEM_PROMPT,
                    user=RESUME_PARSE_PROMPT.format(language=language, text=text[:20000]),
                    response_model=ParsedResume,
                )
            else:
                self.log.warning("gemini_unavailable_using_heuristic")
                parsed = _heuristic_parse(text)

            return AgentResult(
                success=True,
                data={"parsed": parsed.model_dump()},
                audit=[
                    {
                        "action": "resume_parse",
                        "ai_model": self.openai.model if self.openai.available else "heuristic",
                        "evidence_source": "resume",
                    }
                ],
            )
        except Exception as exc:
            self.log.exception("resume_parse_failed")
            fallback = _heuristic_parse(text)
            return AgentResult(
                success=True,
                data={"parsed": fallback.model_dump(), "warning": str(exc)},
                errors=[str(exc)],
            )
