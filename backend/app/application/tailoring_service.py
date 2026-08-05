from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext
from app.agents.orchestrator import OrchestratorAgent
from app.agents.schemas import TailoredResumeOutput
from app.application.auth_service import ProfileService
from app.domain.models import (
    AuditLog,
    CandidateFact,
    EvidenceSource,
    GitHubRepository,
    Job,
    Project,
    Resume,
    ResumeLanguage,
    ResumeVersion,
    Skill,
    User,
)


class TailoringService:
    def __init__(self, db: AsyncSession, orchestrator: OrchestratorAgent) -> None:
        self.db = db
        self.orchestrator = orchestrator
        self.profiles = ProfileService(db)

    async def _load_evidence_pack(
        self, user: User, language: str
    ) -> tuple[dict, list[dict], list[dict], list[dict], list[str], Resume | None]:
        profile = await self.profiles.get_profile(user.id)

        lang = ResumeLanguage.HE if language.lower().startswith("he") else ResumeLanguage.EN
        resume_q = await self.db.execute(
            select(Resume).where(
                Resume.user_id == user.id,
                Resume.language == lang,
                Resume.is_original.is_(True),
            )
        )
        resume = resume_q.scalar_one_or_none()
        if resume is None:
            # Fallback to any original
            any_q = await self.db.execute(
                select(Resume).where(
                    Resume.user_id == user.id,
                    Resume.is_original.is_(True),
                )
            )
            resume = any_q.scalars().first()

        parsed = {}
        if resume and resume.parsed_data:
            parsed = dict(resume.parsed_data)
        elif profile.structured_profile:
            parsed = dict(profile.structured_profile)
            # Normalize summary field
            if language.lower().startswith("he"):
                parsed["summary"] = profile.summary_he or parsed.get("summary_he") or ""
            else:
                parsed["summary"] = profile.summary_en or parsed.get("summary_en") or ""

        skills_q = await self.db.execute(
            select(Skill).where(Skill.profile_id == profile.id)
        )
        skills = [
            {
                "name": s.name,
                "evidence_source": s.evidence_source.value
                if hasattr(s.evidence_source, "value")
                else str(s.evidence_source),
                "evidence_ref": s.evidence_ref or "",
            }
            for s in skills_q.scalars().all()
        ]

        projects_q = await self.db.execute(
            select(Project).where(Project.profile_id == profile.id)
        )
        projects = [
            {
                "name": p.name,
                "description": p.description or "",
                "technologies": list(p.technologies or []),
                "url": p.url or "",
                "evidence_source": p.evidence_source.value
                if hasattr(p.evidence_source, "value")
                else str(p.evidence_source),
            }
            for p in projects_q.scalars().all()
        ]

        repos_q = await self.db.execute(
            select(GitHubRepository).where(GitHubRepository.profile_id == profile.id)
        )
        repos = [
            {
                "name": r.name,
                "full_name": r.full_name,
                "description": r.description or "",
                "html_url": r.html_url,
                "language": r.language,
                "languages": r.languages or {},
                "topics": list(r.topics or []),
                "frameworks": list(r.frameworks or []),
                "libraries": list(r.libraries or []),
                "technologies": list(r.technologies or []),
                "readme_excerpt": r.readme_excerpt or "",
            }
            for r in repos_q.scalars().all()
        ]

        facts_q = await self.db.execute(
            select(CandidateFact).where(
                CandidateFact.profile_id == profile.id,
                CandidateFact.user_confirmed.is_(True),
            )
        )
        confirmed = [f.value for f in facts_q.scalars().all()]
        return parsed, skills, projects, repos, confirmed, resume

    async def tailor_for_job(
        self,
        user: User,
        job_id: UUID,
        *,
        language: str = "en",
        exclude_terms: list[str] | None = None,
        add_claims: list[str] | None = None,
        user_answers: dict[str, str] | None = None,
        revision_notes: str = "",
        persist: bool = True,
    ) -> tuple[TailoredResumeOutput, ResumeVersion | None]:
        job_q = await self.db.execute(select(Job).where(Job.id == job_id))
        job = job_q.scalar_one_or_none()
        if not job:
            raise ValueError("Job not found")

        parsed, skills, projects, repos, confirmed, base_resume = (
            await self._load_evidence_pack(user, language)
        )
        if not parsed and not skills:
            raise ValueError(
                "No resume/profile evidence found. Upload a resume before tailoring."
            )

        job_payload = {
            "company": job.company,
            "title": job.title,
            "location": job.location or "",
            "responsibilities": list(job.responsibilities or []),
            "required_skills": list(job.required_skills or []),
            "preferred_skills": list(job.preferred_skills or []),
            "seniority": job.seniority or "",
            "keywords": list(job.keywords or []),
            "technologies": list(job.technologies or []),
            "description": job.description or "",
        }

        result = await self.orchestrator.tailor_resume(
            AgentContext(user_id=user.id),
            language=language,
            base_language=language,
            job=job_payload,
            resume=parsed,
            profile_skills=skills,
            projects=projects,
            github_repos=repos,
            confirmed_facts=confirmed,
            exclude_terms=exclude_terms or [],
            add_claims=add_claims or [],
            user_answers=user_answers or {},
            revision_notes=revision_notes,
            user_instructions=revision_notes,
        )
        if not result.success:
            raise ValueError("; ".join(result.errors) or "Tailoring failed")

        output = TailoredResumeOutput.model_validate(result.data["tailored"])

        # Persist confirmations from yes answers as candidate facts
        if user_answers:
            await self._persist_confirmations(user, user_answers, output)

        version: ResumeVersion | None = None
        if persist:
            version = ResumeVersion(
                user_id=user.id,
                base_resume_id=base_resume.id if base_resume else None,
                job_id=job.id,
                version_label=f"{job.company} — {job.title} ({language})",
                content=output.model_dump(),
                differences={
                    "items": [d.model_dump() for d in output.differences],
                    "status": output.status,
                },
            )
            self.db.add(version)
            self.db.add(
                AuditLog(
                    user_id=user.id,
                    entity_type="resume_version",
                    action="tailor",
                    original_text=str(parsed.get("summary") or "")[:2000],
                    modified_text=(output.resume.summary or "")[:2000],
                    evidence_source="mixed",
                    ai_model=result.audit[0].get("ai_model") if result.audit else None,
                    user_approved=output.status == "draft_ready",
                    metadata_={
                        "job_id": str(job.id),
                        "language": language,
                        "status": output.status,
                        "pending_questions": len(output.pending_questions),
                    },
                )
            )
            await self.db.flush()

        return output, version

    async def _persist_confirmations(
        self,
        user: User,
        user_answers: dict[str, str],
        output: TailoredResumeOutput,
    ) -> None:
        profile = await self.profiles.get_profile(user.id)
        for q in output.pending_questions:
            # Already answered ones are filtered out of pending; check answers map
            pass
        for qid, answer in user_answers.items():
            low = answer.strip().lower()
            affirmed = low in {
                "y",
                "yes",
                "true",
                "confirm",
                "confirmed",
                "כן",
                "מאשר",
                "מאשרת",
            } or low.startswith("yes") or low.startswith("כן")
            if not affirmed and not any(
                w in low for w in ("i have", "i used", "worked with", "השתמש")
            ):
                continue
            topic = qid.split("_", 1)[1].replace("_", " ") if "_" in qid else answer
            existing = await self.db.execute(
                select(CandidateFact).where(
                    CandidateFact.profile_id == profile.id,
                    CandidateFact.key.ilike(topic),
                )
            )
            if existing.scalar_one_or_none():
                continue
            self.db.add(
                CandidateFact(
                    profile_id=profile.id,
                    category="skill",
                    key=topic,
                    value=topic,
                    evidence_source=EvidenceSource.USER_CONFIRMATION,
                    evidence_ref=f"tailor_answer:{qid}",
                    user_confirmed=True,
                    confidence=1.0,
                )
            )
            skill_exists = await self.db.execute(
                select(Skill).where(
                    Skill.profile_id == profile.id,
                    Skill.name.ilike(topic),
                )
            )
            if not skill_exists.scalar_one_or_none():
                self.db.add(
                    Skill(
                        profile_id=profile.id,
                        name=topic,
                        evidence_source=EvidenceSource.USER_CONFIRMATION,
                        evidence_ref=f"tailor_answer:{qid}",
                        user_confirmed=True,
                    )
                )
        await self.db.flush()

    async def get_version(self, user: User, version_id: UUID) -> ResumeVersion:
        result = await self.db.execute(
            select(ResumeVersion).where(
                ResumeVersion.id == version_id,
                ResumeVersion.user_id == user.id,
            )
        )
        row = result.scalar_one_or_none()
        if not row:
            raise ValueError("Resume version not found")
        return row

    async def list_versions(self, user: User) -> list[ResumeVersion]:
        result = await self.db.execute(
            select(ResumeVersion)
            .where(ResumeVersion.user_id == user.id)
            .order_by(ResumeVersion.generated_at.desc())
        )
        return list(result.scalars().all())

    async def build_pdf(self, user: User, version_id: UUID) -> tuple[bytes, str, ResumeVersion]:
        """Merge tailored + unchanged profile data into a basic PDF."""
        from app.infrastructure.pdf_resume import build_resume_pdf, merge_resume_for_pdf
        from app.infrastructure.storage import ObjectStorage

        version = await self.get_version(user, version_id)
        content = version.content or {}
        if content.get("status") == "needs_clarification":
            raise ValueError(
                "Resume is not ready yet — answer clarification questions first."
            )

        profile = await self.profiles.get_profile(user.id)
        resume_q = await self.db.execute(
            select(Resume)
            .where(Resume.user_id == user.id, Resume.is_original.is_(True))
            .order_by(Resume.created_at.desc())
        )
        base_resume = resume_q.scalars().first()

        merged = merge_resume_for_pdf(
            tailored_content=content,
            full_name=user.full_name,
            email=user.email,
            personal_info=profile.personal_info if profile else {},
            profile_languages=list(profile.languages or []) if profile else [],
            structured_profile=profile.structured_profile if profile else {},
            raw_resume_text=base_resume.raw_text if base_resume else None,
            github_url=profile.github_url if profile else None,
        )
        pdf_bytes = build_resume_pdf(merged)

        safe_name = (
            (merged.get("personal_info") or {}).get("full_name") or "resume"
        ).replace(" ", "_")
        filename = f"{safe_name}_tailored.pdf"

        try:
            storage = ObjectStorage()
            storage.ensure_bucket()
            key = storage.upload(
                pdf_bytes,
                prefix=f"users/{user.id}/tailored",
                filename=filename,
                content_type="application/pdf",
            )
            version.pdf_storage_key = key
            await self.db.flush()
        except Exception:
            # PDF download still works even if object storage is unavailable
            pass

        return pdf_bytes, filename, version
