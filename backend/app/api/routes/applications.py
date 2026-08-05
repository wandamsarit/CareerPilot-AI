from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.application.application_service import ApplicationService, DuplicateApplicationError
from app.domain.models import ApplicationStatus, ApplicationStatusHistory, User
from app.domain.schemas import (
    ApplicationCreate, ApplicationList, ApplicationOut, ApplicationStatusHistoryOut,
    ApplicationStatusUpdate, ApplicationUpdate,
    GoogleSheetAppendRequest, GoogleSheetAppendResponse,
)
from app.infrastructure.database import get_db
from app.infrastructure.google_sheets import GoogleSheetsService

router = APIRouter(prefix="/applications", tags=["applications"])


@router.post("", response_model=ApplicationOut, status_code=201)
async def create_application(body: ApplicationCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        return await ApplicationService(db).create(user, body)
    except DuplicateApplicationError as exc:
        raise HTTPException(409, detail={"message": str(exc), "existing_application_id": str(exc.existing_id)}) from exc
    except ValueError as exc:
        raise HTTPException(400, detail=str(exc)) from exc


@router.get("", response_model=ApplicationList)
async def list_applications(search: str | None = None, status: str | None = None,
    source: str | None = None, min_score: float | None = Query(None, ge=1, le=10),
    max_score: float | None = Query(None, ge=1, le=10), sort: str = "applied_at_desc",
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try:
        items, total, pages = await ApplicationService(db).list(user.id, search=search, status=status,
            source=source, min_score=min_score, max_score=max_score, page=page, page_size=page_size, sort=sort)
    except ValueError as exc: raise HTTPException(422, detail=str(exc)) from exc
    return ApplicationList(items=items, total=total, page=page, page_size=page_size, pages=pages)


@router.post("/google-sheet", response_model=GoogleSheetAppendResponse)
async def append_to_google_sheet(body: GoogleSheetAppendRequest, user: User = Depends(get_current_user)):
    try:
        spreadsheet_id = await GoogleSheetsService().append(body.spreadsheet_url, body.application, body.tab_name)
    except (ValueError, httpx.HTTPError) as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    return GoogleSheetAppendResponse(
        message="The application was added to your Google Sheet successfully.",
        spreadsheet_id=spreadsheet_id,
    )


@router.get("/{application_id}", response_model=ApplicationOut)
async def get_application(application_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try: return await ApplicationService(db).get(user.id, application_id)
    except ValueError as exc: raise HTTPException(404, detail=str(exc)) from exc


@router.patch("/{application_id}", response_model=ApplicationOut)
async def update_application(application_id: UUID, body: ApplicationUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try: return await ApplicationService(db).update(user, application_id, body)
    except ValueError as exc: raise HTTPException(404, detail=str(exc)) from exc


@router.delete("/{application_id}", status_code=204)
async def delete_application(application_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try: await ApplicationService(db).delete(user, application_id)
    except ValueError as exc: raise HTTPException(404, detail=str(exc)) from exc
    return Response(status_code=204)


@router.post("/{application_id}/status", response_model=ApplicationOut)
async def update_status(application_id: UUID, body: ApplicationStatusUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try: return await ApplicationService(db).update_status(user, application_id, ApplicationStatus(body.status), body.note)
    except ValueError as exc: raise HTTPException(404, detail=str(exc)) from exc


@router.get("/{application_id}/status-history", response_model=list[ApplicationStatusHistoryOut])
async def status_history(application_id: UUID, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try: await ApplicationService(db).get(user.id, application_id)
    except ValueError as exc: raise HTTPException(404, detail=str(exc)) from exc
    rows = await db.execute(select(ApplicationStatusHistory).where(
        ApplicationStatusHistory.application_id == application_id).order_by(ApplicationStatusHistory.changed_at.desc()))
    return rows.scalars().all()
