from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    CandidateFact,
    CandidateProfile,
    EvidenceSource,
    Project,
    Resume,
    ResumeLanguage,
    Skill,
    User,
    WorkPreference,
    SeniorityLevel,
)
from app.domain.schemas import OnboardingRequest, ProfileUpdateRequest
from app.infrastructure.security import (
    create_access_token,
    create_password_reset_token,
    create_refresh_token,
    decode_token,
    hash_password,
    password_fingerprint,
    verify_password,
)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _dedupe_languages(entries: list[str]) -> list[str]:
    """Collapse "Hebrew" into "Hebrew - Native", keeping the richer entry."""
    best: dict[str, str] = {}
    order: list[str] = []
    for entry in entries:
        text = (entry or "").strip()
        if not text:
            continue
        key = re.split(r"[-–—:,(]", text)[0].strip().lower()
        if not key:
            continue
        if key not in best:
            order.append(key)
            best[key] = text
        elif len(text) > len(best[key]):
            best[key] = text
    return [best[k] for k in order]


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def register(self, email: str, password: str, full_name: str | None) -> User:
        normalized = normalize_email(email)
        existing = await self.db.execute(select(User).where(User.email == normalized))
        if existing.scalar_one_or_none():
            raise ValueError("Email already registered")
        user = User(
            email=normalized,
            hashed_password=hash_password(password),
            full_name=full_name,
        )
        self.db.add(user)
        try:
            await self.db.flush()
        except IntegrityError as exc:
            await self.db.rollback()
            raise ValueError("Email already registered") from exc
        profile = CandidateProfile(user_id=user.id)
        self.db.add(profile)
        await self.db.flush()
        return user

    async def authenticate(self, email: str, password: str) -> User:
        result = await self.db.execute(
            select(User).where(User.email == normalize_email(email))
        )
        user = result.scalar_one_or_none()
        if not user or not verify_password(password, user.hashed_password):
            raise ValueError("Invalid email or password")
        if not user.is_active:
            raise ValueError("Account is disabled")
        return user

    async def refresh(self, refresh_token: str) -> User:
        try:
            payload = decode_token(refresh_token)
        except ValueError as exc:
            raise ValueError("Invalid or expired refresh token") from exc
        if payload.get("type") != "refresh":
            raise ValueError("Invalid or expired refresh token")
        try:
            user_id = UUID(str(payload["sub"]))
        except (KeyError, ValueError) as exc:
            raise ValueError("Invalid or expired refresh token") from exc

        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None or not user.is_active:
            raise ValueError("Invalid or expired refresh token")
        return user

    async def request_password_reset(self, email: str) -> tuple[User, str] | None:
        """Returns the user and a reset token, or None if the email is unknown.

        Callers must not leak which of the two happened.
        """
        result = await self.db.execute(
            select(User).where(User.email == normalize_email(email))
        )
        user = result.scalar_one_or_none()
        if user is None or not user.is_active:
            return None
        return user, create_password_reset_token(user.id, user.hashed_password)

    async def reset_password(self, token: str, new_password: str) -> User:
        try:
            payload = decode_token(token)
        except ValueError as exc:
            raise ValueError("Invalid or expired reset link") from exc
        if payload.get("type") != "password_reset":
            raise ValueError("Invalid or expired reset link")
        try:
            user_id = UUID(str(payload["sub"]))
        except (KeyError, ValueError) as exc:
            raise ValueError("Invalid or expired reset link") from exc

        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None or not user.is_active:
            raise ValueError("Invalid or expired reset link")
        if payload.get("pwf") != password_fingerprint(user.hashed_password):
            raise ValueError("This reset link has already been used")

        user.hashed_password = hash_password(new_password)
        await self.db.flush()
        return user

    async def change_password(
        self, user: User, current_password: str, new_password: str
    ) -> User:
        if not verify_password(current_password, user.hashed_password):
            raise ValueError("Current password is incorrect")
        user.hashed_password = hash_password(new_password)
        await self.db.flush()
        return user

    def issue_tokens(self, user: User) -> dict[str, str]:
        return {
            "access_token": create_access_token(user.id, {"email": user.email}),
            "refresh_token": create_refresh_token(user.id),
            "token_type": "bearer",
        }


class ProfileService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_profile(self, user_id: UUID) -> CandidateProfile:
        result = await self.db.execute(
            select(CandidateProfile).where(CandidateProfile.user_id == user_id)
        )
        profile = result.scalar_one_or_none()
        if not profile:
            raise ValueError("Profile not found")
        return profile

    async def update_profile(
        self, user: User, data: ProfileUpdateRequest
    ) -> CandidateProfile:
        profile = await self.get_profile(user.id)

        if data.full_name is not None:
            user.full_name = data.full_name.strip() or None
        if data.email is not None:
            new_email = str(data.email).lower().strip()
            if new_email != user.email:
                existing = await self.db.execute(
                    select(User).where(User.email == new_email, User.id != user.id)
                )
                if existing.scalar_one_or_none():
                    raise ValueError("Email already in use")
                user.email = new_email

        personal = dict(profile.personal_info or {})
        field_map = {
            "phone": data.phone,
            "address": data.address,
            "location": data.location,
            "linkedin_url": data.linkedin_url,
            "website": data.website,
            "portfolio_url": data.portfolio_url,
        }
        for key, value in field_map.items():
            if value is not None:
                personal[key] = value.strip()
        if data.full_name is not None:
            personal["full_name"] = data.full_name.strip()
        if data.email is not None:
            personal["email"] = str(data.email).lower().strip()
        if data.github_url is not None:
            personal["github_url"] = data.github_url.strip()
            profile.github_url = data.github_url.strip() or None
        if data.linkedin_url is not None:
            personal["linkedin"] = data.linkedin_url.strip()

        profile.personal_info = personal

        if data.summary_en is not None:
            profile.summary_en = data.summary_en.strip() or None
        if data.summary_he is not None:
            profile.summary_he = data.summary_he.strip() or None
        if data.preferred_job_titles is not None:
            profile.preferred_job_titles = data.preferred_job_titles
        if data.preferred_locations is not None:
            profile.preferred_locations = data.preferred_locations
        if data.preferred_industries is not None:
            profile.preferred_industries = data.preferred_industries
        if data.languages is not None:
            profile.languages = data.languages
        if data.companies_to_follow is not None:
            profile.companies_to_follow = data.companies_to_follow
        if data.work_preference is not None:
            try:
                profile.work_preference = WorkPreference(data.work_preference)
            except ValueError:
                pass
        if data.seniority is not None:
            if data.seniority == "":
                profile.seniority = None
            else:
                try:
                    profile.seniority = SeniorityLevel(data.seniority)
                except ValueError:
                    pass

        # Keep structured_profile personal_info in sync for PDF/tailoring fallbacks
        structured = dict(profile.structured_profile or {})
        structured["personal_info"] = personal
        if data.summary_en is not None:
            structured["summary_en"] = data.summary_en.strip()
        profile.structured_profile = structured

        await self.db.flush()
        return profile

    async def complete_onboarding(
        self, user_id: UUID, data: OnboardingRequest
    ) -> CandidateProfile:
        profile = await self.get_profile(user_id)
        profile.github_url = data.github_url
        profile.preferred_job_titles = data.preferred_job_titles
        profile.preferred_locations = data.preferred_locations
        try:
            profile.work_preference = WorkPreference(data.work_preference)
        except ValueError:
            profile.work_preference = WorkPreference.ANY
        if data.seniority:
            try:
                profile.seniority = SeniorityLevel(data.seniority)
            except ValueError:
                profile.seniority = None
        profile.preferred_industries = data.preferred_industries
        profile.languages = data.languages
        profile.companies_to_follow = data.companies_to_follow
        profile.onboarding_completed = True
        await self.db.flush()
        return profile

    async def merge_parsed_resumes(
        self, profile: CandidateProfile, en_data: dict, he_data: dict
    ) -> CandidateProfile:
        """Merge EN + HE parsed resumes into a single structured profile."""
        personal = {**(he_data.get("personal_info") or {}), **(en_data.get("personal_info") or {})}
        skills = list(
            dict.fromkeys(
                (en_data.get("skills") or []) + (he_data.get("skills") or [])
            )
        )
        languages = _dedupe_languages(
            (en_data.get("languages") or [])
            + (he_data.get("languages") or [])
            + (profile.languages or [])
        )

        structured = {
            "personal_info": personal,
            "summary_en": en_data.get("summary") or "",
            "summary_he": he_data.get("summary") or "",
            "experience": (en_data.get("experience") or [])
            or (he_data.get("experience") or []),
            "education": (en_data.get("education") or [])
            or (he_data.get("education") or []),
            "skills": skills,
            "languages": languages,
            "certifications": (en_data.get("certifications") or [])
            + (he_data.get("certifications") or []),
            "projects": (en_data.get("projects") or [])
            + (he_data.get("projects") or []),
            "additional_sections": (en_data.get("additional_sections") or [])
            or (he_data.get("additional_sections") or []),
        }

        profile.personal_info = personal
        profile.summary_en = structured["summary_en"]
        profile.summary_he = structured["summary_he"]
        profile.structured_profile = structured
        profile.languages = languages

        # Upsert skills with resume evidence
        existing = await self.db.execute(
            select(Skill).where(Skill.profile_id == profile.id)
        )
        existing_names = {s.name.lower(): s for s in existing.scalars().all()}
        for skill_name in skills:
            key = skill_name.lower()
            if key in existing_names:
                continue
            self.db.add(
                Skill(
                    profile_id=profile.id,
                    name=skill_name,
                    evidence_source=EvidenceSource.RESUME,
                    evidence_ref="resume_parse",
                    user_confirmed=True,  # extracted from user's own resume
                )
            )

        # Projects from resume
        for proj in structured["projects"]:
            if not isinstance(proj, dict) or not proj.get("name"):
                continue
            self.db.add(
                Project(
                    profile_id=profile.id,
                    name=proj.get("name", ""),
                    description=proj.get("description"),
                    technologies=proj.get("technologies") or [],
                    url=proj.get("url") or None,
                    evidence_source=EvidenceSource.RESUME,
                    user_confirmed=True,
                )
            )

        # Persist facts
        for skill_name in skills:
            self.db.add(
                CandidateFact(
                    profile_id=profile.id,
                    category="skill",
                    key=skill_name,
                    value=skill_name,
                    evidence_source=EvidenceSource.RESUME,
                    evidence_ref="resume_parse",
                    user_confirmed=True,
                    confidence=1.0,
                )
            )

        await self.db.flush()
        return profile

    async def list_skills(self, profile_id: UUID) -> list[Skill]:
        result = await self.db.execute(
            select(Skill).where(Skill.profile_id == profile_id)
        )
        return list(result.scalars().all())

    async def list_projects(self, profile_id: UUID) -> list[Project]:
        result = await self.db.execute(
            select(Project).where(Project.profile_id == profile_id)
        )
        return list(result.scalars().all())

    async def confirm_fact(
        self, user_id: UUID, fact_id: UUID, confirmed: bool, value: str | None
    ) -> CandidateFact:
        profile = await self.get_profile(user_id)
        result = await self.db.execute(
            select(CandidateFact).where(
                CandidateFact.id == fact_id,
                CandidateFact.profile_id == profile.id,
            )
        )
        fact = result.scalar_one_or_none()
        if not fact:
            raise ValueError("Fact not found")
        fact.user_confirmed = confirmed
        if value is not None:
            fact.value = value
        if confirmed and fact.category == "skill":
            existing = await self.db.execute(
                select(Skill).where(
                    Skill.profile_id == profile.id,
                    Skill.name.ilike(fact.key),
                )
            )
            if not existing.scalar_one_or_none():
                self.db.add(
                    Skill(
                        profile_id=profile.id,
                        name=fact.key,
                        evidence_source=EvidenceSource.USER_CONFIRMATION,
                        evidence_ref=str(fact.id),
                        user_confirmed=True,
                    )
                )
        await self.db.flush()
        return fact
