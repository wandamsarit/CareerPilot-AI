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
