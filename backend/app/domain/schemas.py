from datetime import date, datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ── Auth ──────────────────────────────────────────────────────────────────────


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ForgotPasswordResponse(BaseModel):
    message: str
    # Populated only outside production, where no mailer is wired up yet.
    reset_token: Optional[str] = None


class ResetPasswordRequest(BaseModel):
    reset_token: str
    new_password: str = Field(min_length=8, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(ORMModel):
    id: UUID
    email: EmailStr
    full_name: Optional[str]
    is_active: bool
    is_verified: bool
    created_at: datetime


# ── Onboarding / Profile ──────────────────────────────────────────────────────


class OnboardingRequest(BaseModel):
    github_url: Optional[str] = None
    preferred_job_titles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_preference: str = "any"
    seniority: Optional[str] = None
    preferred_industries: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    companies_to_follow: list[str] = Field(default_factory=list)


class ProfileUpdateRequest(BaseModel):
    """Editable contact + preference fields for the profile page."""

    full_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    location: Optional[str] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    website: Optional[str] = None
    portfolio_url: Optional[str] = None
    summary_en: Optional[str] = None
    summary_he: Optional[str] = None
    preferred_job_titles: Optional[list[str]] = None
    preferred_locations: Optional[list[str]] = None
    work_preference: Optional[str] = None
    seniority: Optional[str] = None
    preferred_industries: Optional[list[str]] = None
    languages: Optional[list[str]] = None
    companies_to_follow: Optional[list[str]] = None


class CandidateProfileOut(ORMModel):
    id: UUID
    user_id: UUID
    github_url: Optional[str]
    preferred_job_titles: list
    preferred_locations: list
    work_preference: str
    seniority: Optional[str]
    preferred_industries: list
    languages: list
    companies_to_follow: list
    personal_info: dict
    summary_en: Optional[str]
    summary_he: Optional[str]
    structured_profile: dict
    onboarding_completed: bool
    created_at: datetime
    updated_at: datetime
    # Convenience fields from User (filled by API)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None


class SkillOut(ORMModel):
    id: UUID
    name: str
    category: Optional[str]
    proficiency: Optional[str]
    years: Optional[float]
    evidence_source: str
    user_confirmed: bool


class ProjectOut(ORMModel):
    id: UUID
    name: str
    description: Optional[str]
    technologies: list
    url: Optional[str]
    evidence_source: str
    user_confirmed: bool


class CandidateFactOut(ORMModel):
    id: UUID
    category: str
    key: str
    value: str
    evidence_source: str
    user_confirmed: bool
    confidence: float


class ConfirmFactRequest(BaseModel):
    confirmed: bool
    value: Optional[str] = None


# ── Resume ────────────────────────────────────────────────────────────────────


class ResumeOut(ORMModel):
    id: UUID
    language: str
    original_filename: str
    content_type: str
    is_original: bool
    parsed_data: dict
    created_at: datetime


class ResumeUploadResponse(BaseModel):
    resume: ResumeOut
    message: str


# ── Job ───────────────────────────────────────────────────────────────────────


class JobAnalyzeRequest(BaseModel):
    url: Optional[str] = None
    description: Optional[str] = None


class JobOut(ORMModel):
    id: UUID
    company: str
    title: str
    location: Optional[str]
    url: str
    description: Optional[str]
    responsibilities: list
    required_skills: list
    preferred_skills: list
    seniority: Optional[str]
    keywords: list
    technologies: list
    structured_data: dict
    published_at: Optional[datetime]
    first_seen_at: datetime
    source_name: Optional[str]
    created_at: datetime


class KeywordClassification(BaseModel):
    requirement: str
    status: str  # matched | unknown | missing
    evidence: Optional[str] = None


class MatchScoreBreakdown(BaseModel):
    required_skills: float
    technical_skills: float
    experience: float
    projects: float
    education: float
    languages: float
    location: float


class JobMatchOut(BaseModel):
    id: UUID
    job_id: UUID
    score: float
    breakdown: MatchScoreBreakdown
    explanation: str
    keyword_analysis: dict
    recommendations: dict = Field(default_factory=dict)
    job: Optional[JobOut] = None


# ── Applications (Phase 3 scaffold) ───────────────────────────────────────────


APPLICATION_STATUSES = {
    "saved", "preparing", "applied", "recruiter_contact", "phone_screen",
    "technical_interview", "home_assignment", "final_interview", "offer",
    "rejected", "withdrawn", "closed",
}


class ApplicationCreate(BaseModel):
    job_id: Optional[UUID] = None
    resume_version_id: Optional[UUID] = None
    application_date: date
    job_title: str = Field(min_length=1, max_length=512)
    company: str = Field(min_length=1, max_length=255)
    location: Optional[str] = None
    job_url: Optional[str] = None
    match_score: Optional[float] = Field(default=None, ge=1, le=10)
    match_score_100: Optional[float] = Field(default=None, ge=0, le=100)
    notes: Optional[str] = None
    status: str = Field(default="applied", pattern="^(saved|preparing|applied|recruiter_contact|phone_screen|technical_interview|home_assignment|final_interview|offer|rejected|withdrawn|closed)$")
    source: Optional[str] = None
    next_follow_up_date: Optional[date] = None
    recruiter_contact: Optional[str] = None
    interview_date: Optional[datetime] = None
    result: Optional[str] = None
    published_date: Optional[datetime] = None
    first_seen_date: Optional[datetime] = None
    allow_duplicate: bool = False


class ApplicationUpdate(BaseModel):
    application_date: Optional[date] = None
    job_title: Optional[str] = Field(default=None, min_length=1, max_length=512)
    company: Optional[str] = Field(default=None, min_length=1, max_length=255)
    location: Optional[str] = None
    job_url: Optional[str] = None
    notes: Optional[str] = None
    source: Optional[str] = None
    resume_version_id: Optional[UUID] = None
    next_follow_up_date: Optional[date] = None
    recruiter_contact: Optional[str] = None
    interview_date: Optional[datetime] = None
    result: Optional[str] = None


class ApplicationStatusUpdate(BaseModel):
    status: str = Field(pattern="^(saved|preparing|applied|recruiter_contact|phone_screen|technical_interview|home_assignment|final_interview|offer|rejected|withdrawn|closed)$")
    note: Optional[str] = None


class ApplicationStatusHistoryOut(ORMModel):
    id: UUID
    previous_status: Optional[str]
    new_status: str
    note: Optional[str]
    changed_at: datetime


class ApplicationOut(ORMModel):
    id: UUID
    job_id: Optional[UUID]
    resume_version_id: Optional[UUID]
    job_title: str
    company: str
    location: Optional[str]
    job_url: Optional[str]
    match_score: Optional[float]
    match_score_100: Optional[float]
    notes: Optional[str]
    status: str
    source: Optional[str]
    application_date: date
    next_follow_up_date: Optional[date]
    recruiter_contact: Optional[str]
    interview_date: Optional[datetime]
    result: Optional[str]
    published_date: Optional[datetime]
    first_seen_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class ApplicationList(BaseModel):
    items: list[ApplicationOut]
    total: int
    page: int
    page_size: int
    pages: int


class GoogleSheetAppendRequest(BaseModel):
    spreadsheet_url: str
    tab_name: str = Field(default="Applications", min_length=1, max_length=100)
    application: ApplicationCreate


class GoogleSheetAppendResponse(BaseModel):
    message: str
    spreadsheet_id: str


# ── Dashboard ─────────────────────────────────────────────────────────────────


class DashboardStats(BaseModel):
    active_applications: int
    avg_match_score: Optional[float]
    upcoming_interviews: int
    new_relevant_jobs: int
    recent_resume_versions: int
    frequent_missing_skills: list[dict[str, Any]]


# ── Resume Tailoring ──────────────────────────────────────────────────────────


class TailorResumeRequest(BaseModel):
    language: str = "en"
    exclude_terms: list[str] = Field(default_factory=list)
    add_claims: list[str] = Field(default_factory=list)
    user_answers: dict[str, str] = Field(default_factory=dict)
    revision_notes: str = ""
    persist: bool = True


class ResumeVersionOut(BaseModel):
    id: UUID
    job_id: Optional[UUID] = None
    version_label: str
    status: Optional[str] = None
    generated_at: datetime
    content: dict[str, Any] = Field(default_factory=dict)
    differences: dict[str, Any] = Field(default_factory=dict)


class TailorResumeResponse(BaseModel):
    version_id: Optional[UUID] = None
    tailored: dict[str, Any]
