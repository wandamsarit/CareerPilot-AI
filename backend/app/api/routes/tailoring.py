from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import OrchestratorAgent
from app.api.deps import get_current_user, get_orchestrator
from app.application.tailoring_service import TailoringService
from app.domain.models import User
from app.domain.schemas import (
    ResumeVersionOut,
    TailorResumeRequest,
    TailorResumeResponse,
)
from app.infrastructure.database import get_db

router = APIRouter(tags=["tailoring"])


@router.post("/jobs/{job_id}/tailor", response_model=TailorResumeResponse)
async def tailor_resume(
    job_id: UUID,
    body: TailorResumeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    service = TailoringService(db, orchestrator)
    try:
        output, version = await service.tailor_for_job(
            user,
            job_id,
            language=body.language,
            exclude_terms=body.exclude_terms,
            add_claims=body.add_claims,
            user_answers=body.user_answers,
            revision_notes=body.revision_notes,
            persist=body.persist,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return TailorResumeResponse(
        version_id=version.id if version else None,
        tailored=output.model_dump(),
    )


@router.post("/resume-versions/{version_id}/revise", response_model=TailorResumeResponse)
async def revise_tailored_resume(
    version_id: UUID,
    body: TailorResumeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    service = TailoringService(db, orchestrator)
    try:
        existing = await service.get_version(user, version_id)
        if not existing.job_id:
            raise ValueError("Version has no linked job")
        output, version = await service.tailor_for_job(
            user,
            existing.job_id,
            language=body.language or (existing.content or {}).get("language", "en"),
            exclude_terms=body.exclude_terms,
            add_claims=body.add_claims,
            user_answers=body.user_answers,
            revision_notes=body.revision_notes,
            persist=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return TailorResumeResponse(
        version_id=version.id if version else None,
        tailored=output.model_dump(),
    )


@router.get("/resume-versions", response_model=list[ResumeVersionOut])
async def list_resume_versions(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    service = TailoringService(db, orchestrator)
    versions = await service.list_versions(user)
    return [
        ResumeVersionOut(
            id=v.id,
            job_id=v.job_id,
            version_label=v.version_label,
            status=(v.content or {}).get("status"),
            generated_at=v.generated_at,
            content=v.content or {},
            differences=v.differences or {},
        )
        for v in versions
    ]


@router.get("/resume-versions/{version_id}", response_model=ResumeVersionOut)
async def get_resume_version(
    version_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    service = TailoringService(db, orchestrator)
    try:
        v = await service.get_version(user, version_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ResumeVersionOut(
        id=v.id,
        job_id=v.job_id,
        version_label=v.version_label,
        status=(v.content or {}).get("status"),
        generated_at=v.generated_at,
        content=v.content or {},
        differences=v.differences or {},
    )


@router.get("/resume-versions/{version_id}/pdf")
async def download_resume_pdf(
    version_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
):
    """Download a basic PDF of the tailored resume (merged with unchanged profile data)."""
    service = TailoringService(db, orchestrator)
    try:
        pdf_bytes, filename, _version = await service.build_pdf(user, version_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
