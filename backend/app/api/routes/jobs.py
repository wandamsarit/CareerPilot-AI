from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_orchestrator
from app.application.job_service import JobService
from app.domain.models import User
from app.application.application_service import ApplicationService
from app.domain.schemas import ApplicationOut
from app.domain.schemas import (
    JobAnalyzeRequest,
    JobMatchOut,
    JobOut,
    MatchScoreBreakdown,
)
from app.infrastructure.database import get_db
from app.agents.orchestrator import OrchestratorAgent

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}/application", response_model=ApplicationOut | None)
async def get_job_application(job_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await ApplicationService(db).for_job(user.id, job_id)


@router.post("/analyze", response_model=JobOut, status_code=201)
async def analyze_job(
    body: JobAnalyzeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    if not body.url and not body.description:
        raise HTTPException(status_code=400, detail="Provide url or description")
    service = JobService(db, orchestrator)
    try:
        job = await service.analyze(user, url=body.url, description=body.description)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return job


@router.get("/{job_id}", response_model=JobOut)
async def get_job(
    job_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    service = JobService(db, orchestrator)
    try:
        return await service.get_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{job_id}/match", response_model=JobMatchOut)
async def match_job(
    job_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    service = JobService(db, orchestrator)
    try:
        match = await service.compute_match(user, job_id)
        job = await service.get_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return JobMatchOut(
        id=match.id,
        job_id=match.job_id,
        score=match.score,
        breakdown=MatchScoreBreakdown(**match.breakdown),
        explanation=match.explanation,
        keyword_analysis=match.keyword_analysis,
        recommendations=(match.keyword_analysis or {}).get("recommendations") or {},
        job=JobOut.model_validate(job),
    )
