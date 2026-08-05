from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_orchestrator
from app.agents.base import AgentContext
from app.agents.orchestrator import OrchestratorAgent
from app.domain.models import Application, ApplicationStatus, JobMatch, ResumeVersion, User
from app.domain.schemas import DashboardStats
from app.infrastructure.database import get_db

router = APIRouter(tags=["system"])


@router.get("/health")
async def health():
    return {"status": "ok", "service": "CareerPilot AI"}


@router.get("/agents/health")
async def agents_health(
    user: User = Depends(get_current_user),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    result = await orchestrator.run(AgentContext(user_id=user.id), action="health")
    return result.data


@router.get("/dashboard", response_model=DashboardStats)
async def dashboard(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    active_statuses = [
        ApplicationStatus.APPLIED,
        ApplicationStatus.RECRUITER_CONTACT,
        ApplicationStatus.PHONE_SCREEN,
        ApplicationStatus.TECHNICAL_INTERVIEW,
        ApplicationStatus.HOME_ASSIGNMENT,
        ApplicationStatus.FINAL_INTERVIEW,
        ApplicationStatus.OFFER,
        ApplicationStatus.PREPARING,
        ApplicationStatus.SAVED,
    ]
    active_q = await db.execute(
        select(func.count())
        .select_from(Application)
        .where(
            Application.user_id == user.id,
            Application.status.in_(active_statuses),
            Application.deleted_at.is_(None),
        )
    )
    avg_q = await db.execute(
        select(func.avg(JobMatch.score)).where(JobMatch.user_id == user.id)
    )
    upcoming_q = await db.execute(
        select(func.count())
        .select_from(Application)
        .where(
            Application.user_id == user.id,
            Application.interview_date.is_not(None),
            Application.deleted_at.is_(None),
        )
    )
    versions_q = await db.execute(
        select(func.count())
        .select_from(ResumeVersion)
        .where(ResumeVersion.user_id == user.id)
    )

    avg = avg_q.scalar()
    return DashboardStats(
        active_applications=active_q.scalar() or 0,
        avg_match_score=round(float(avg), 1) if avg is not None else None,
        upcoming_interviews=upcoming_q.scalar() or 0,
        new_relevant_jobs=0,
        recent_resume_versions=versions_q.scalar() or 0,
        frequent_missing_skills=[],
    )
