from __future__ import annotations

from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.evidence import EvidenceAgent
from app.agents.job_analyzer import JobAnalyzerAgent
from app.agents.orchestrator import OrchestratorAgent
from app.agents.resume_parser import ResumeParserAgent
from app.agents.resume_tailoring import ResumeTailoringAgent
from app.domain.models import User
from app.infrastructure.database import get_db
from app.infrastructure.openai_client import OpenAIClient
from app.infrastructure.security import decode_token
from app.infrastructure.storage import ObjectStorage

security = HTTPBearer()

_openai: OpenAIClient | None = None
_storage: ObjectStorage | None = None
_orchestrator: OrchestratorAgent | None = None


def get_openai() -> OpenAIClient:
    global _openai
    if _openai is None:
        _openai = OpenAIClient()
    return _openai


def get_storage() -> ObjectStorage:
    global _storage
    if _storage is None:
        _storage = ObjectStorage()
    return _storage


def get_orchestrator(
    openai: OpenAIClient = Depends(get_openai),
) -> OrchestratorAgent:
    global _orchestrator
    if _orchestrator is None:
        evidence = EvidenceAgent()
        _orchestrator = OrchestratorAgent(
            resume_parser=ResumeParserAgent(openai),
            job_analyzer=JobAnalyzerAgent(openai),
            evidence=evidence,
            resume_tailoring=ResumeTailoringAgent(openai=openai, evidence=evidence),
        )
    return _orchestrator


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("type") != "access":
            raise ValueError("Not an access token")
        user_id = UUID(payload["sub"])
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user
