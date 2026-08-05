from typing import Optional

from pydantic import BaseModel, Field


class ParsedExperience(BaseModel):
    company: str = ""
    title: str = ""
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class ParsedEducation(BaseModel):
    institution: str = ""
    degree: str = ""
    field: str = ""
    start_date: str = ""
    end_date: str = ""


class ParsedProject(BaseModel):
    name: str = ""
    description: str = ""
    technologies: list[str] = Field(default_factory=list)
    url: str = ""


class ParsedCertification(BaseModel):
    name: str = ""
    issuer: str = ""
    date: str = ""


class ParsedSection(BaseModel):
    """A résumé section that has no dedicated field (military service, volunteering...)."""

    title: str = ""
    content: list[str] = Field(default_factory=list)


class ParsedResume(BaseModel):
    """Structured resume extraction — must only contain text grounded in the source."""

    personal_info: dict = Field(default_factory=dict)
    summary: str = ""
    experience: list[ParsedExperience] = Field(default_factory=list)
    education: list[ParsedEducation] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    certifications: list[ParsedCertification] = Field(default_factory=list)
    projects: list[ParsedProject] = Field(default_factory=list)
    additional_sections: list[ParsedSection] = Field(default_factory=list)


class ParsedJob(BaseModel):
    company: str = ""
    title: str = ""
    location: str = ""
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    seniority: str = ""
    keywords: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    description: str = ""


# ── Resume Tailoring output schema ────────────────────────────────────────────


class EvidenceClaim(BaseModel):
    claim: str
    evidence_source: str  # resume | github | user_confirmation
    evidence_ref: str = ""
    section: str = ""


class JobFitItem(BaseModel):
    requirement: str
    category: str = "skill"  # skill | preferred | keyword | technology | responsibility
    status: str  # covered | partial | gap
    evidence: list[EvidenceClaim] = Field(default_factory=list)
    notes: str = ""


class PendingQuestion(BaseModel):
    id: str
    topic: str
    question: str
    related_requirement: str = ""
    suggested_if_confirmed: str = ""


class SuggestedResumeGap(BaseModel):
    requirement: str
    why_it_helps: str
    ask_user: str


class MatchImprovement(BaseModel):
    requirement: str
    how_addressed: str
    section: str


class SectionDifference(BaseModel):
    section: str
    before: str
    after: str
    change_reason: str


class TailoredExperience(BaseModel):
    company: str
    title: str
    location: str = ""
    start_date: str = ""
    end_date: str = ""
    description: str = ""
    achievements: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    evidence_audit: list[EvidenceClaim] = Field(default_factory=list)


class TailoredProject(BaseModel):
    name: str
    description: str = ""
    bullets: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    url: str = ""
    evidence_audit: list[EvidenceClaim] = Field(default_factory=list)


class TailoredSkill(BaseModel):
    name: str
    evidence_source: str
    evidence_ref: str = ""


class TailoredResumeContent(BaseModel):
    personal_info: dict = Field(default_factory=dict)
    summary: str = ""
    skills: list[TailoredSkill] = Field(default_factory=list)
    experience: list[TailoredExperience] = Field(default_factory=list)
    projects: list[TailoredProject] = Field(default_factory=list)
    education: list[ParsedEducation] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    certifications: list[ParsedCertification] = Field(default_factory=list)
    additional_sections: list[ParsedSection] = Field(default_factory=list)


class TailoredResumeOutput(BaseModel):
    """Exact structured output for Resume Tailoring Agent."""

    status: str = "draft_ready"  # needs_clarification | draft_ready
    language: str = "en"
    resume: TailoredResumeContent = Field(default_factory=TailoredResumeContent)
    job_fit_map: list[JobFitItem] = Field(default_factory=list)
    evidence_audit: list[EvidenceClaim] = Field(default_factory=list)
    pending_questions: list[PendingQuestion] = Field(default_factory=list)
    suggested_resume_gaps: list[SuggestedResumeGap] = Field(default_factory=list)
    match_improvements: list[MatchImprovement] = Field(default_factory=list)
    differences: list[SectionDifference] = Field(default_factory=list)
    clarification_question: Optional[PendingQuestion] = None
    excluded_terms: list[str] = Field(default_factory=list)
    notes_to_user: str = ""


class LLMTailorDraft(BaseModel):
    """Narrow schema for LLM phrasing only — agent still evidence-audits."""

    summary: str = ""
    experience_achievements: list[list[str]] = Field(default_factory=list)
    project_descriptions: list[str] = Field(default_factory=list)
    project_bullets: list[list[str]] = Field(default_factory=list)


EVIDENCE_SYSTEM_PROMPT = """You are the Evidence Agent for CareerPilot AI.

CORE RULE — NEVER INVENT EXPERIENCE:
- Extract ONLY information explicitly present in the source text.
- Do NOT invent skills, technologies, achievements, dates, or employers.
- Do NOT inflate years of experience.
- If something is unclear, omit it or leave the field empty.
- Prefer incomplete accurate data over complete invented data.
"""

RESUME_PARSE_PROMPT = """Parse the following resume into structured JSON.
Extract only facts present in the text. Do not invent anything.

Every section of the source must end up somewhere in the output — nothing may be
dropped. Sections that do not fit a dedicated field (military service,
volunteering, activities, awards, publications...) go into `additional_sections`
as {{"title": <heading>, "content": [<lines>]}}.

Resume language hint: {language}

Resume text:
---
{text}
---
"""

JOB_PARSE_PROMPT = """Analyze the following job posting and extract structured fields.
Do not invent requirements that are not in the text.

Job text / URL context:
---
{text}
---
"""

TAILOR_PHRASE_SYSTEM = """You are CareerPilot AI Resume Tailoring Agent — phrasing only.

NON-NEGOTIABLE:
- Rephrase ONLY facts provided in the evidence pack.
- Never invent skills, metrics, employers, dates, tools, or achievements.
- Never add technologies not listed in the evidence pack.
- Prefer incomplete accurate text over complete invented text.
- Professional, concise, ATS-friendly tone.
- Do not use first person in summary unless the source summary already does.
- Mirror job language only when it accurately describes existing evidence.
"""

TAILOR_PHRASE_PROMPT = """Rewrite resume sections for this job using ONLY the evidence pack.

Language: {language}
Job title: {job_title}
Company: {company}
Job keywords to mirror when factually true: {keywords}

Evidence pack (immutable facts):
---
{evidence_pack}
---

Return JSON with:
- summary: 2–4 sentences, role fit + strongest evidenced strengths for THIS job
- experience_achievements: one list of bullets per experience role (same order), rephrased from source bullets only
- project_descriptions: one rewritten description per selected project (same order)
- project_bullets: 1–3 outcome bullets per project, grounded only in source text
"""

TAILOR_TASK_PROMPT = """Tailor the candidate's resume for the following job.

=== TARGET JOB ===
Title: {job_title}
Company: {job_company}
Location: {job_location}
Seniority: {job_seniority}

Required skills: {required_skills}
Preferred skills: {preferred_skills}
Key responsibilities: {responsibilities}
Keywords / technologies: {keywords}
Full job description:
---
{job_description}
---

=== CANDIDATE EVIDENCE (verified sources only) ===

Parsed resume (structured):
{parsed_resume_json}

Profile skills (with evidence):
{profile_skills_json}

Projects (with evidence):
{projects_json}

GitHub repositories:
{github_repos_json}

User-confirmed facts:
{confirmed_facts_json}

=== SESSION CONTEXT ===
Output language: {output_language}
Base resume language: {base_language}
User instructions (optional): {user_instructions}
Previous clarification answers (if any): {clarification_answers_json}

=== TASK ===
1. Build job_fit_map (requirement → evidence mapping).
2. List pending_questions for any gap you cannot fill from evidence.
3. If pending_questions is non-empty AND user has not yet answered them:
   return status "needs_clarification" with questions only (no draft yet).
4. Otherwise return status "draft_ready" with full tailored resume output.

Do not invent any data. Every claim must cite evidence_source.
"""


def format_tailor_task_prompt(
    *,
    job_title: str,
    job_company: str,
    job_location: str,
    job_seniority: str,
    required_skills: list | str,
    preferred_skills: list | str,
    responsibilities: list | str,
    keywords: list | str,
    job_description: str,
    parsed_resume: dict | str,
    profile_skills: list | str,
    projects: list | str,
    github_repos: list | str,
    confirmed_facts: list | str,
    output_language: str,
    base_language: str,
    user_instructions: str = "",
    clarification_answers: dict | str | None = None,
) -> str:
    """Fill TAILOR_TASK_PROMPT placeholders from verified job + evidence inputs."""
    import json

    def _json(value: object) -> str:
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False, indent=2, default=str)

    def _list(value: list | str) -> str:
        if isinstance(value, str):
            return value
        return ", ".join(str(v) for v in value) if value else "(none)"

    return TAILOR_TASK_PROMPT.format(
        job_title=job_title or "(unknown)",
        job_company=job_company or "(unknown)",
        job_location=job_location or "(unspecified)",
        job_seniority=job_seniority or "(unspecified)",
        required_skills=_list(required_skills),
        preferred_skills=_list(preferred_skills),
        responsibilities=_list(responsibilities),
        keywords=_list(keywords),
        job_description=job_description or "(none)",
        parsed_resume_json=_json(parsed_resume),
        profile_skills_json=_json(profile_skills),
        projects_json=_json(projects),
        github_repos_json=_json(github_repos),
        confirmed_facts_json=_json(confirmed_facts),
        output_language=output_language,
        base_language=base_language,
        user_instructions=user_instructions or "(none)",
        clarification_answers_json=_json(clarification_answers or {}),
    )
