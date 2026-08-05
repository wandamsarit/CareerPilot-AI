from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import OrchestratorAgent
from app.api.deps import get_current_user, get_openai, get_orchestrator, get_storage
from app.application.auth_service import ProfileService
from app.application.resume_service import ResumeService
from app.domain.models import ResumeLanguage, User
from app.domain.schemas import (
    CandidateFactOut,
    CandidateProfileOut,
    ConfirmFactRequest,
    OnboardingRequest,
    ProfileUpdateRequest,
    ProjectOut,
    ResumeOut,
    ResumeUploadResponse,
    SkillOut,
)
from app.infrastructure.database import get_db
from app.infrastructure.openai_client import OpenAIClient
from app.infrastructure.storage import ObjectStorage

router = APIRouter(tags=["profile"])


def _profile_out(profile, user: User) -> CandidateProfileOut:
    data = CandidateProfileOut.model_validate(profile)
    return data.model_copy(
        update={"email": user.email, "full_name": user.full_name}
    )


@router.post("/onboarding", response_model=CandidateProfileOut)
async def complete_onboarding(
    body: OnboardingRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ProfileService(db)
    profile = await service.complete_onboarding(user.id, body)
    return _profile_out(profile, user)


@router.get("/profile", response_model=CandidateProfileOut)
async def get_profile(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ProfileService(db)
    try:
        profile = await service.get_profile(user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _profile_out(profile, user)


@router.patch("/profile", response_model=CandidateProfileOut)
async def update_profile(
    body: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ProfileService(db)
    try:
        profile = await service.update_profile(user, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _profile_out(profile, user)


@router.get("/profile/skills", response_model=list[SkillOut])
async def list_skills(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ProfileService(db)
    profile = await service.get_profile(user.id)
    return await service.list_skills(profile.id)


@router.get("/profile/projects", response_model=list[ProjectOut])
async def list_projects(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ProfileService(db)
    profile = await service.get_profile(user.id)
    return await service.list_projects(profile.id)


@router.post("/profile/facts/{fact_id}/confirm", response_model=CandidateFactOut)
async def confirm_fact(
    fact_id: UUID,
    body: ConfirmFactRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ProfileService(db)
    try:
        return await service.confirm_fact(user.id, fact_id, body.confirmed, body.value)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/resumes", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    language: str = Form(..., description="en or he"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
    openai: OpenAIClient = Depends(get_openai),
):
    try:
        lang = ResumeLanguage(language.lower())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="language must be 'en' or 'he'") from exc

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")

    service = ResumeService(db, storage, orchestrator, openai)
    try:
        resume = await service.upload_original(
            user,
            language=lang,
            filename=file.filename or "resume",
            content_type=file.content_type or "application/octet-stream",
            data=data,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Upload failed: {exc}") from exc

    return ResumeUploadResponse(
        resume=ResumeOut.model_validate(resume),
        message=f"{lang.value.upper()} resume uploaded and parsed.",
    )


@router.get("/resumes", response_model=list[ResumeOut])
async def list_resumes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
    openai: OpenAIClient = Depends(get_openai),
):
    service = ResumeService(db, storage, orchestrator, openai)
    return await service.list_resumes(user.id)


@router.post("/resumes/{resume_id}/reparse", response_model=ResumeUploadResponse)
async def reparse_resume(
    resume_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
    openai: OpenAIClient = Depends(get_openai),
):
    service = ResumeService(db, storage, orchestrator, openai)
    try:
        resume = await service.reparse(user, resume_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Re-parse failed: {exc}") from exc

    return ResumeUploadResponse(
        resume=ResumeOut.model_validate(resume),
        message="Resume re-parsed from the stored file.",
    )


@router.get("/resumes/{resume_id}/download")
async def download_original_resume(
    resume_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: ObjectStorage = Depends(get_storage),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
    openai: OpenAIClient = Depends(get_openai),
):
    service = ResumeService(db, storage, orchestrator, openai)
    try:
        data, filename, content_type = await service.download_resume(user.id, resume_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Download failed: {exc}") from exc

    return Response(
        content=data,
        media_type=content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
