"""Deterministic job match scoring — never ask the LLM to guess the score."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from app.infrastructure.documents import normalize_skill, skills_match


WEIGHTS = {
    "required_skills": 0.40,
    "technical_skills": 0.20,
    "experience": 0.15,
    "projects": 0.10,
    "education": 0.05,
    "languages": 0.05,
    "location": 0.05,
}


@dataclass
class MatchResult:
    score: float
    breakdown: dict[str, float]
    explanation: str
    keyword_analysis: dict[str, Any] = field(default_factory=dict)


def _ratio(matched: int, total: int) -> float:
    if total <= 0:
        return 1.0  # no requirements → full credit for that dimension
    return matched / total


def classify_keywords(
    *,
    required_skills: list[str],
    preferred_skills: list[str],
    candidate_skills: list[str],
    confirmed_facts: list[str],
) -> dict[str, Any]:
    """Classify each requirement as matched | unknown | missing."""
    known = set(normalize_skill(s) for s in candidate_skills)
    facts = set(normalize_skill(f) for f in confirmed_facts)
    results: list[dict[str, str]] = []

    for skill in required_skills + preferred_skills:
        if skills_match(candidate_skills, skill):
            results.append(
                {
                    "requirement": skill,
                    "status": "matched",
                    "evidence": "resume/skills",
                }
            )
        elif normalize_skill(skill) in facts or any(
            normalize_skill(skill) in f for f in facts
        ):
            results.append(
                {
                    "requirement": skill,
                    "status": "matched",
                    "evidence": "user_confirmation",
                }
            )
        else:
            # Unknown: AI must ask before declaring missing if skill is ambiguous
            # For deterministic Phase 1: mark clearly unmatched as missing,
            # and near-miss / related terms as unknown via simple heuristic.
            results.append(
                {
                    "requirement": skill,
                    "status": "missing",
                    "evidence": "",
                }
            )

    return {
        "items": results,
        "matched": sum(1 for r in results if r["status"] == "matched"),
        "unknown": sum(1 for r in results if r["status"] == "unknown"),
        "missing": sum(1 for r in results if r["status"] == "missing"),
    }


def score_required_skills(
    required: list[str], candidate_skills: list[str]
) -> tuple[float, int, int]:
    if not required:
        return 1.0, 0, 0
    matched = sum(1 for r in required if skills_match(candidate_skills, r))
    return _ratio(matched, len(required)), matched, len(required)


def score_technical_skills(
    technologies: list[str], preferred: list[str], candidate_skills: list[str]
) -> tuple[float, int, int]:
    pool = list(dict.fromkeys(technologies + preferred))
    if not pool:
        return 1.0, 0, 0
    matched = sum(1 for t in pool if skills_match(candidate_skills, t))
    return _ratio(matched, len(pool)), matched, len(pool)


def score_experience(
    job_seniority: Optional[str],
    candidate_seniority: Optional[str],
    years_experience: Optional[float],
) -> float:
    seniority_rank = {
        "intern": 0,
        "junior": 1,
        "mid": 2,
        "senior": 3,
        "lead": 4,
        "principal": 5,
        "executive": 6,
    }
    if not job_seniority:
        return 0.7
    job_rank = seniority_rank.get((job_seniority or "").lower(), 2)
    cand_rank = seniority_rank.get((candidate_seniority or "").lower(), 0)

    if years_experience is not None:
        # Rough mapping: years → rank proxy
        if years_experience < 1:
            cand_rank = max(cand_rank, 0)
        elif years_experience < 3:
            cand_rank = max(cand_rank, 1)
        elif years_experience < 5:
            cand_rank = max(cand_rank, 2)
        elif years_experience < 8:
            cand_rank = max(cand_rank, 3)
        else:
            cand_rank = max(cand_rank, 4)

    diff = cand_rank - job_rank
    if diff >= 0:
        return 1.0
    if diff == -1:
        return 0.7
    if diff == -2:
        return 0.4
    return 0.15


def score_projects(
    job_technologies: list[str],
    project_technologies: list[list[str]],
) -> float:
    if not job_technologies:
        return 0.8 if project_technologies else 0.5
    if not project_technologies:
        return 0.2
    best = 0.0
    for techs in project_technologies:
        matched = sum(1 for t in job_technologies if skills_match(techs, t))
        best = max(best, _ratio(matched, len(job_technologies)))
    return best


def score_education(has_education: bool, job_mentions_degree: bool) -> float:
    if not job_mentions_degree:
        return 1.0
    return 1.0 if has_education else 0.3


def score_languages(
    required_languages: list[str], candidate_languages: list[str]
) -> float:
    if not required_languages:
        return 1.0
    matched = sum(
        1
        for lang in required_languages
        if any(normalize_skill(lang) in normalize_skill(c) for c in candidate_languages)
    )
    return _ratio(matched, len(required_languages))


def score_location(
    job_location: Optional[str],
    preferred_locations: list[str],
    work_preference: Optional[str],
) -> float:
    if not job_location:
        return 0.8
    loc = job_location.lower()
    if "remote" in loc:
        if work_preference in (None, "any", "remote", "hybrid"):
            return 1.0
        return 0.6
    for pref in preferred_locations:
        if pref.lower() in loc or loc in pref.lower():
            return 1.0
    if work_preference == "remote" and "remote" not in loc:
        return 0.3
    return 0.5


def calculate_match_score(
    *,
    required_skills: list[str],
    preferred_skills: list[str],
    technologies: list[str],
    job_seniority: Optional[str],
    job_location: Optional[str],
    job_description: Optional[str],
    candidate_skills: list[str],
    candidate_seniority: Optional[str],
    years_experience: Optional[float],
    project_technologies: list[list[str]],
    has_education: bool,
    candidate_languages: list[str],
    preferred_locations: list[str],
    work_preference: Optional[str],
    confirmed_facts: list[str],
    required_languages: Optional[list[str]] = None,
) -> MatchResult:
    req_score, req_matched, req_total = score_required_skills(
        required_skills, candidate_skills
    )
    tech_score, tech_matched, tech_total = score_technical_skills(
        technologies, preferred_skills, candidate_skills
    )
    exp_score = score_experience(job_seniority, candidate_seniority, years_experience)
    proj_score = score_projects(technologies or required_skills, project_technologies)
    edu_mentions = bool(
        job_description
        and any(
            w in job_description.lower()
            for w in ("degree", "bachelor", "master", "phd", "ב.א", "תואר")
        )
    )
    edu_score = score_education(has_education, edu_mentions)
    lang_score = score_languages(required_languages or [], candidate_languages)
    loc_score = score_location(job_location, preferred_locations, work_preference)

    breakdown = {
        "required_skills": round(req_score * 10, 2),
        "technical_skills": round(tech_score * 10, 2),
        "experience": round(exp_score * 10, 2),
        "projects": round(proj_score * 10, 2),
        "education": round(edu_score * 10, 2),
        "languages": round(lang_score * 10, 2),
        "location": round(loc_score * 10, 2),
    }

    weighted = (
        req_score * WEIGHTS["required_skills"]
        + tech_score * WEIGHTS["technical_skills"]
        + exp_score * WEIGHTS["experience"]
        + proj_score * WEIGHTS["projects"]
        + edu_score * WEIGHTS["education"]
        + lang_score * WEIGHTS["languages"]
        + loc_score * WEIGHTS["location"]
    )
    # Scale to 1–10
    score = round(max(1.0, min(10.0, weighted * 10)), 1)

    keyword_analysis = classify_keywords(
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        candidate_skills=candidate_skills,
        confirmed_facts=confirmed_facts,
    )

    explanation = (
        f"Match score {score}/10. "
        f"Required skills: {req_matched}/{req_total} matched "
        f"({breakdown['required_skills']}/10 × 40%). "
        f"Technical overlap: {tech_matched}/{tech_total} "
        f"({breakdown['technical_skills']}/10 × 20%). "
        f"Experience fit: {breakdown['experience']}/10 × 15%. "
        f"Projects: {breakdown['projects']}/10 × 10%. "
        f"Education: {breakdown['education']}/10 × 5%. "
        f"Languages: {breakdown['languages']}/10 × 5%. "
        f"Location: {breakdown['location']}/10 × 5%."
    )

    return MatchResult(
        score=score,
        breakdown=breakdown,
        explanation=explanation,
        keyword_analysis=keyword_analysis,
    )
