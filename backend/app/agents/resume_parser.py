from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.resume_text_parser import parse_resume_text
from app.agents.schemas import (
    EVIDENCE_SYSTEM_PROMPT,
    RESUME_PARSE_PROMPT,
    ParsedResume,
)
from app.infrastructure.openai_client import OpenAIClient

_LIST_FIELDS = (
    "experience",
    "education",
    "skills",
    "languages",
    "certifications",
    "projects",
    "additional_sections",
)


def _heuristic_parse(text: str) -> ParsedResume:
    """Offline fallback when the LLM is unavailable."""
    return parse_resume_text(text)


def _backfill(primary: ParsedResume, fallback: ParsedResume) -> ParsedResume:
    """Fill sections the LLM returned empty from the deterministic parse.

    A partial extraction would otherwise silently erase whole résumé sections.
    """
    for field in _LIST_FIELDS:
        if not getattr(primary, field) and getattr(fallback, field):
            setattr(primary, field, getattr(fallback, field))
    if not primary.summary.strip():
        primary.summary = fallback.summary
    merged_info = {**fallback.personal_info, **primary.personal_info}
    primary.personal_info = {k: v for k, v in merged_info.items() if v}
    return primary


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
        heuristic = _heuristic_parse(text)
        try:
            if self.openai.available:
                parsed = await self.openai.structured(
                    system=EVIDENCE_SYSTEM_PROMPT,
                    user=RESUME_PARSE_PROMPT.format(language=language, text=text[:20000]),
                    response_model=ParsedResume,
                )
                parsed = _backfill(parsed, heuristic)
            else:
                self.log.warning("llm_unavailable_using_heuristic")
                parsed = heuristic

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
            return AgentResult(
                success=True,
                data={"parsed": heuristic.model_dump(), "warning": str(exc)},
                errors=[str(exc)],
            )
