from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext
from app.agents.orchestrator import OrchestratorAgent
from app.application.auth_service import ProfileService
from app.domain.models import AuditLog, Resume, ResumeLanguage, User
from app.infrastructure.documents import extract_text
from app.infrastructure.openai_client import OpenAIClient
from app.infrastructure.storage import ObjectStorage


class ResumeService:
    def __init__(
        self,
        db: AsyncSession,
        storage: ObjectStorage,
        orchestrator: OrchestratorAgent,
        openai: OpenAIClient,
    ) -> None:
        self.db = db
        self.storage = storage
        self.orchestrator = orchestrator
        self.openai = openai
        self.profiles = ProfileService(db)

    async def upload_original(
        self,
        user: User,
        *,
        language: ResumeLanguage,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> Resume:
        # One original per language
        existing = await self.db.execute(
            select(Resume).where(
                Resume.user_id == user.id,
                Resume.language == language,
                Resume.is_original.is_(True),
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError(
                f"Original {language.value} resume already uploaded. "
                "Resumes are uploaded once during onboarding."
            )

        key = self.storage.upload(
            data,
            prefix=f"resumes/{user.id}",
            filename=filename,
            content_type=content_type,
        )
        raw_text = extract_text(data, content_type, filename)
        ctx = AgentContext(user_id=user.id)
        parse_result = await self.orchestrator.parse_resume(
            ctx, text=raw_text, language=language.value
        )
        parsed = parse_result.data.get("parsed", {})

        embedding = None
        if raw_text:
            embedding = await self.openai.embed(raw_text[:4000])

        resume = Resume(
            user_id=user.id,
            language=language,
            original_filename=filename,
            storage_key=key,
            content_type=content_type,
            raw_text=raw_text,
            parsed_data=parsed,
            embedding=embedding,
            is_original=True,
        )
        self.db.add(resume)
        self.db.add(
            AuditLog(
                user_id=user.id,
                entity_type="resume",
                action="upload_and_parse",
                original_text=raw_text[:2000] if raw_text else None,
                modified_text=str(parsed)[:2000],
                evidence_source="resume",
                ai_model=parse_result.audit[0].get("ai_model") if parse_result.audit else None,
                user_approved=True,
                metadata_={"language": language.value, "filename": filename},
            )
        )
        await self.db.flush()

        # If both languages exist, merge into profile
        await self._maybe_merge(user.id)
        return resume

    async def reparse(self, user: User, resume_id: UUID) -> Resume:
        """Re-run parsing on the stored text.

        Onboarding parses can be degraded when the LLM is rate-limited, so this
        lets the candidate rebuild the structured data without re-uploading.
        """
        result = await self.db.execute(
            select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id)
        )
        resume = result.scalar_one_or_none()
        if resume is None:
            raise ValueError("Resume not found")

        raw_text = resume.raw_text
        if not raw_text:
            data = self.storage.download(resume.storage_key)
            raw_text = extract_text(data, resume.content_type, resume.original_filename)
            resume.raw_text = raw_text
        if not raw_text:
            raise ValueError("No resume text available to parse")

        parse_result = await self.orchestrator.parse_resume(
            AgentContext(user_id=user.id),
            text=raw_text,
            language=resume.language.value,
        )
        resume.parsed_data = parse_result.data.get("parsed", {})
        self.db.add(
            AuditLog(
                user_id=user.id,
                entity_type="resume",
                action="reparse",
                original_text=raw_text[:2000],
                modified_text=str(resume.parsed_data)[:2000],
                evidence_source="resume",
                ai_model=parse_result.audit[0].get("ai_model")
                if parse_result.audit
                else None,
                user_approved=True,
                metadata_={"language": resume.language.value},
            )
        )
        await self.db.flush()
        await self._maybe_merge(user.id)
        return resume

    async def _maybe_merge(self, user_id: UUID) -> None:
        result = await self.db.execute(
            select(Resume).where(
                Resume.user_id == user_id,
                Resume.is_original.is_(True),
            )
        )
        resumes = list(result.scalars().all())
        by_lang = {r.language: r for r in resumes}
        if ResumeLanguage.EN in by_lang and ResumeLanguage.HE in by_lang:
            profile = await self.profiles.get_profile(user_id)
            await self.profiles.merge_parsed_resumes(
                profile,
                by_lang[ResumeLanguage.EN].parsed_data or {},
                by_lang[ResumeLanguage.HE].parsed_data or {},
            )
        elif len(by_lang) == 1:
            # Allow single-language onboarding merge
            profile = await self.profiles.get_profile(user_id)
            only = next(iter(by_lang.values()))
            en = only.parsed_data if only.language == ResumeLanguage.EN else {}
            he = only.parsed_data if only.language == ResumeLanguage.HE else {}
            await self.profiles.merge_parsed_resumes(profile, en, he)

    async def list_resumes(self, user_id: UUID) -> list[Resume]:
        result = await self.db.execute(
            select(Resume).where(Resume.user_id == user_id).order_by(Resume.created_at)
        )
        return list(result.scalars().all())

    async def download_resume(
        self, user_id: UUID, resume_id: UUID
    ) -> tuple[bytes, str, str]:
        result = await self.db.execute(
            select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
        )
        resume = result.scalar_one_or_none()
        if not resume:
            raise ValueError("Resume not found")
        data = self.storage.download(resume.storage_key)
        return data, resume.original_filename, resume.content_type
