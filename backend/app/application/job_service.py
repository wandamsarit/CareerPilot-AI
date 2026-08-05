from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext
from app.agents.orchestrator import OrchestratorAgent
from app.application.auth_service import ProfileService
from app.application.match_scoring import calculate_match_score
from app.domain.models import (
    AuditLog,
    CandidateFact,
    Job,
    JobMatch,
    JobRequirement,
    Project,
    RequirementStatus,
    Skill,
    User,
)


class JobService:
    def __init__(
        self,
        db: AsyncSession,
        orchestrator: OrchestratorAgent,
    ) -> None:
        self.db = db
        self.orchestrator = orchestrator
        self.profiles = ProfileService(db)

    async def analyze(
        self,
        user: User,
        *,
        url: str | None,
        description: str | None,
    ) -> Job:
        ctx = AgentContext(user_id=user.id)
        result = await self.orchestrator.analyze_job(
            ctx, url=url, description=description
        )
        if not result.success:
            raise ValueError("; ".join(result.errors) or "Job analysis failed")

        parsed = result.data["parsed"]
        job = Job(
            company=parsed.get("company") or "Unknown",
            title=parsed.get("title") or "Untitled",
            location=parsed.get("location") or None,
            url=url or "manual://input",
            description=parsed.get("description") or result.data.get("raw_text"),
            responsibilities=parsed.get("responsibilities") or [],
            required_skills=parsed.get("required_skills") or [],
            preferred_skills=parsed.get("preferred_skills") or [],
            seniority=parsed.get("seniority") or None,
            keywords=parsed.get("keywords") or [],
            technologies=parsed.get("technologies") or [],
            structured_data=parsed,
            source_name="manual",
        )
        self.db.add(job)
        await self.db.flush()

        for skill in job.required_skills:
            self.db.add(
                JobRequirement(
                    job_id=job.id,
                    requirement_text=skill,
                    category="skill",
                    is_required=True,
                )
            )
        for skill in job.preferred_skills:
            self.db.add(
                JobRequirement(
                    job_id=job.id,
                    requirement_text=skill,
                    category="skill",
                    is_required=False,
                )
            )

        self.db.add(
            AuditLog(
                user_id=user.id,
                entity_type="job",
                entity_id=str(job.id),
                action="analyze",
                original_text=(description or url or "")[:2000],
                modified_text=str(parsed)[:2000],
                ai_model=result.audit[0].get("ai_model") if result.audit else None,
                user_approved=True,
            )
        )
        await self.db.flush()
        return job

    async def get_job(self, job_id: UUID) -> Job:
        result = await self.db.execute(select(Job).where(Job.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            raise ValueError("Job not found")
        return job

    async def compute_match(self, user: User, job_id: UUID) -> JobMatch:
        job = await self.get_job(job_id)
        profile = await self.profiles.get_profile(user.id)

        skills_result = await self.db.execute(
            select(Skill).where(Skill.profile_id == profile.id)
        )
        skills = [s.name for s in skills_result.scalars().all()]
        if not skills and profile.structured_profile:
            skills = list(profile.structured_profile.get("skills") or [])

        projects_result = await self.db.execute(
            select(Project).where(Project.profile_id == profile.id)
        )
        project_techs = [
            list(p.technologies or []) for p in projects_result.scalars().all()
        ]

        facts_result = await self.db.execute(
            select(CandidateFact).where(
                CandidateFact.profile_id == profile.id,
                CandidateFact.user_confirmed.is_(True),
            )
        )
        confirmed = [f.value for f in facts_result.scalars().all()]

        has_education = bool(
            (profile.structured_profile or {}).get("education")
        )
        years = None
        experience = (profile.structured_profile or {}).get("experience") or []
        # crude years estimate from number of roles if dates absent
        if experience:
            years = float(len(experience)) * 1.5

        match = calculate_match_score(
            required_skills=list(job.required_skills or []),
            preferred_skills=list(job.preferred_skills or []),
            technologies=list(job.technologies or []),
            job_seniority=job.seniority,
            job_location=job.location,
            job_description=job.description,
            candidate_skills=skills,
            candidate_seniority=profile.seniority.value if profile.seniority else None,
            years_experience=years,
            project_technologies=project_techs,
            has_education=has_education,
            candidate_languages=list(profile.languages or []),
            preferred_locations=list(profile.preferred_locations or []),
            work_preference=profile.work_preference.value if profile.work_preference else None,
            confirmed_facts=confirmed,
        )

        # Persist recommendations inside keyword_analysis (no schema migration)
        analysis = dict(match.keyword_analysis or {})
        analysis["recommendations"] = match.recommendations
        match.keyword_analysis = analysis

        # Persist requirement statuses
        reqs = await self.db.execute(
            select(JobRequirement).where(JobRequirement.job_id == job.id)
        )
        status_map = {
            item["requirement"]: item["status"]
            for item in match.keyword_analysis.get("items", [])
        }
        for req in reqs.scalars().all():
            st = status_map.get(req.requirement_text)
            if st:
                req.status = RequirementStatus(st)

        existing = await self.db.execute(
            select(JobMatch).where(
                JobMatch.user_id == user.id,
                JobMatch.job_id == job.id,
            )
        )
        row = existing.scalar_one_or_none()
        if row:
            row.score = match.score
            row.breakdown = match.breakdown
            row.explanation = match.explanation
            row.keyword_analysis = match.keyword_analysis
            await self.db.flush()
            return row

        row = JobMatch(
            user_id=user.id,
            job_id=job.id,
            score=match.score,
            breakdown=match.breakdown,
            explanation=match.explanation,
            keyword_analysis=match.keyword_analysis,
        )
        self.db.add(row)
        await self.db.flush()
        return row
