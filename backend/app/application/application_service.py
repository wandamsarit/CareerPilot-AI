from __future__ import annotations

import math
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    Application, ApplicationStatus, ApplicationStatusHistory, AuditLog, Job,
    ResumeVersion, User,
)
from app.domain.schemas import ApplicationCreate, ApplicationUpdate


class DuplicateApplicationError(ValueError):
    def __init__(self, existing_id: UUID):
        self.existing_id = existing_id
        super().__init__("An application for this position already exists.")


class ApplicationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, user_id: UUID, application_id: UUID) -> Application:
        result = await self.db.execute(select(Application).where(
            Application.id == application_id,
            Application.user_id == user_id,
            Application.deleted_at.is_(None),
        ))
        item = result.scalar_one_or_none()
        if not item:
            raise ValueError("Application not found")
        return item

    async def for_job(self, user_id: UUID, job_id: UUID) -> Application | None:
        result = await self.db.execute(select(Application).where(
            Application.user_id == user_id, Application.job_id == job_id,
            Application.deleted_at.is_(None),
        ).order_by(Application.created_at.desc()).limit(1))
        return result.scalar_one_or_none()

    async def create(self, user: User, data: ApplicationCreate) -> Application:
        if data.job_id:
            job = await self.db.get(Job, data.job_id)
            if not job:
                raise ValueError("Job not found")
        if data.resume_version_id:
            resume = await self.db.get(ResumeVersion, data.resume_version_id)
            if not resume or resume.user_id != user.id:
                raise ValueError("Resume version not found")
        duplicate = await self.db.execute(select(Application.id).where(
            Application.user_id == user.id,
            Application.deleted_at.is_(None),
            or_(
                Application.job_id == data.job_id if data.job_id else False,
                (func.lower(Application.company) == data.company.lower()) &
                (func.lower(Application.job_title) == data.job_title.lower()) &
                (Application.job_url == data.job_url if data.job_url else True),
            ),
        ).limit(1))
        existing_id = duplicate.scalar_one_or_none()
        if existing_id and not data.allow_duplicate:
            raise DuplicateApplicationError(existing_id)
        values = data.model_dump(exclude={"allow_duplicate"})
        values["status"] = ApplicationStatus(values["status"])
        if values.get("match_score") is not None and values.get("match_score_100") is None:
            values["match_score_100"] = values["match_score"] * 10
        item = Application(user_id=user.id, **values)
        self.db.add(item)
        await self.db.flush()
        self.db.add(ApplicationStatusHistory(
            application_id=item.id, previous_status=None, new_status=values["status"].value,
            note="Application added to tracker",
        ))
        self._audit(user.id, item.id, "create")
        await self.db.flush()
        return item

    async def list(self, user_id: UUID, *, search: str | None, status: str | None,
                   source: str | None, min_score: float | None, max_score: float | None,
                   page: int, page_size: int, sort: str):
        filters = [Application.user_id == user_id, Application.deleted_at.is_(None)]
        if search:
            term = f"%{search.lower()}%"
            filters.append(or_(*[func.lower(col).like(term) for col in (
                Application.job_title, Application.company, Application.location,
                Application.recruiter_contact, Application.notes,
            )]))
        if status: filters.append(Application.status == ApplicationStatus(status))
        if source: filters.append(Application.source == source)
        if min_score is not None: filters.append(Application.match_score >= min_score)
        if max_score is not None: filters.append(Application.match_score <= max_score)
        total = (await self.db.execute(select(func.count()).select_from(Application).where(*filters))).scalar() or 0
        sort_map = {
            "applied_at_asc": asc(Application.application_date),
            "score_desc": desc(Application.match_score), "score_asc": asc(Application.match_score),
            "applied_at_desc": desc(Application.application_date),
        }
        query = select(Application).where(*filters).order_by(sort_map.get(sort, sort_map["applied_at_desc"]), Application.created_at.desc())
        result = await self.db.execute(query.offset((page - 1) * page_size).limit(page_size))
        return result.scalars().all(), total, math.ceil(total / page_size) if total else 0

    async def update(self, user: User, application_id: UUID, data: ApplicationUpdate) -> Application:
        item = await self.get(user.id, application_id)
        changes = data.model_dump(exclude_unset=True)
        for key, value in changes.items(): setattr(item, key, value)
        self._audit(user.id, item.id, "edit", changes)
        await self.db.flush()
        return item

    async def update_status(self, user: User, application_id: UUID, status: ApplicationStatus, note: str | None) -> Application:
        item = await self.get(user.id, application_id)
        previous = item.status.value
        item.status = status
        self.db.add(ApplicationStatusHistory(
            application_id=item.id, previous_status=previous,
            new_status=status.value, note=note,
        ))
        self._audit(user.id, item.id, "status_update", {"from": previous, "to": status.value})
        await self.db.flush()
        return item

    async def delete(self, user: User, application_id: UUID):
        item = await self.get(user.id, application_id)
        item.deleted_at = datetime.now(timezone.utc)
        self._audit(user.id, item.id, "delete")
        await self.db.flush()

    def _audit(self, user_id: UUID, entity_id: UUID, action: str, metadata: dict | None = None):
        self.db.add(AuditLog(user_id=user_id, entity_type="application", entity_id=str(entity_id),
                             action=action, metadata_=metadata or {}, user_approved=True))
