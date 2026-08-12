"""Deterministic job match scoring — never ask the LLM to guess the score."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from app.infrastructure.documents import (
    extract_atomic_skills,
    normalize_skill,
    skills_match,
)


WEIGHTS = {
    "required_skills": 0.60,
    "technical_skills": 0.10,
    "experience": 0.15,
    "projects": 0.05,
    "education": 0.03,
    "languages": 0.03,
    "location": 0.04,
}

# Soft-skill / non-learnable requirement patterns — recommend practice, not a course
_SOFT_PATTERNS = (
    "ownership",
    "accountability",
    "communicat",
    "collaborat",
    "team-oriented",
    "critical thinker",
    "product-aware",
    "customer-focused",
    "ambiguity",
    "assertive",
    "independently learn",
    "learn new technolog",
    "analytical thinking",
    "curiosity",
    "desire to grow",
)


@dataclass
class MatchResult:
    score: float
    breakdown: dict[str, float]
    explanation: str
    keyword_analysis: dict[str, Any] = field(default_factory=dict)
    recommendations: dict[str, Any] = field(default_factory=dict)


def _ratio(matched: int, total: int) -> float:
    if total <= 0:
        return 1.0  # no requirements → full credit for that dimension
    return matched / total


def _is_sentence_requirement(text: str) -> bool:
    return len(text.strip()) > 40 or text.count(" ") >= 4


def normalize_requirement_pool(
    required_skills: list[str],
    preferred_skills: list[str],
    technologies: list[str],
) -> tuple[list[str], list[str]]:
    """
    Return (required_atomic, preferred_atomic).
    When JD requirements are long sentences, prefer technologies + extracted tokens
    so scoring compares skill-to-skill instead of skill-to-paragraph.
    """
    sentence_reqs = [r for r in required_skills if _is_sentence_requirement(r)]
    short_reqs = [r for r in required_skills if not _is_sentence_requirement(r)]

    if sentence_reqs:
        extracted = extract_atomic_skills(required_skills + preferred_skills)
        required_atomic = list(dict.fromkeys(short_reqs + extracted))
    else:
        required_atomic = list(dict.fromkeys(required_skills))

    preferred_atomic = list(
        dict.fromkeys(
            [p for p in preferred_skills if not _is_sentence_requirement(p)]
            + extract_atomic_skills(
                [p for p in preferred_skills if _is_sentence_requirement(p)]
            )
        )
    )
    # Drop preferred items already covered in required
    preferred_atomic = [
        p for p in preferred_atomic if not skills_match(required_atomic, p)
    ]
    return required_atomic, preferred_atomic


def classify_keywords(
    *,
    required_skills: list[str],
    preferred_skills: list[str],
    candidate_skills: list[str],
    confirmed_facts: list[str],
) -> dict[str, Any]:
    """Classify each requirement as matched | unknown | missing."""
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
        return 0.0, 0, 0
    matched = sum(1 for r in required if skills_match(candidate_skills, r))
    return _ratio(matched, len(required)), matched, len(required)


def score_required_requirements(
    required: list[str],
    candidate_skills: list[str],
    *,
    has_education: bool,
    has_projects: bool,
    confirmed_facts: list[str],
) -> tuple[float, int, int]:
    """Score true requirement clauses, preserving OR semantics in sentences."""
    scorable = [item for item in required if not _is_soft_requirement(item)]
    if not scorable:
        return 0.0, 0, 0

    evidence = list(candidate_skills) + list(confirmed_facts)
    matched = 0
    for requirement in scorable:
        lower = requirement.lower()
        if any(word in lower for word in ("degree", "bachelor", "b.sc", "bsc")):
            covered = has_education
        elif any(word in lower for word in ("personal project", "academic", "freelance", "volunteer project")):
            covered = has_projects
        elif "api" in lower:
            covered = any("api" in normalize_skill(skill) for skill in evidence)
        else:
            # Long clauses such as "JavaScript or TypeScript" match when any
            # evidenced skill satisfies the clause.
            covered = skills_match(evidence, requirement)
        matched += int(covered)
    return _ratio(matched, len(scorable)), matched, len(scorable)


def score_technical_skills(
    technologies: list[str], preferred: list[str], candidate_skills: list[str]
) -> tuple[float, int, int]:
    pool = list(dict.fromkeys(technologies + preferred))
    if not pool:
        return 0.0, 0, 0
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


def _is_soft_requirement(text: str) -> bool:
    lower = text.lower()
    return any(p in lower for p in _SOFT_PATTERNS)


def build_recommendations(
    *,
    score: float,
    required_atomic: list[str],
    preferred_atomic: list[str],
    original_requirements: list[str],
    candidate_skills: list[str],
    keyword_analysis: dict[str, Any],
) -> dict[str, Any]:
    """Actionable 'what to learn / do' plan for this specific job."""
    missing_tech = [
        s for s in required_atomic if not skills_match(candidate_skills, s)
    ]
    # Dedupe alias duplicates (My-SQL / MySQL)
    deduped: list[str] = []
    for s in missing_tech:
        if not skills_match(deduped, s):
            deduped.append(s)
    missing_tech = deduped
    missing_preferred = [
        s for s in preferred_atomic if not skills_match(candidate_skills, s)
    ]
    matched_tech = [s for s in required_atomic if skills_match(candidate_skills, s)]
    matched_deduped: list[str] = []
    for s in matched_tech:
        if not skills_match(matched_deduped, s):
            matched_deduped.append(s)
    matched_tech = matched_deduped

    learn: list[dict[str, str]] = []
    for skill in missing_tech[:8]:
        learn.append(
            {
                "skill": skill,
                "priority": "high",
                "why": f"Required for this role and not evidenced in your profile yet.",
                "action": (
                    f"Learn {skill} with a small production-style project, "
                    f"then confirm it in CareerPilot so it can appear on tailored resumes."
                ),
            }
        )
    for skill in missing_preferred[:4]:
        learn.append(
            {
                "skill": skill,
                "priority": "medium",
                "why": "Preferred by the employer — strengthens your match.",
                "action": f"Add a focused project or course using {skill}.",
            }
        )

    do_now: list[str] = []
    if matched_tech:
        do_now.append(
            "Tailor your resume to lead with: "
            + ", ".join(matched_tech[:6])
            + " — these already match the job."
        )
    if missing_tech:
        do_now.append(
            "Fill evidence gaps for: "
            + ", ".join(missing_tech[:5])
            + " (learn, project, or confirm if you already used them)."
        )
    soft = [r for r in original_requirements if _is_soft_requirement(r)]
    if soft:
        do_now.append(
            "Prepare STAR stories that prove ownership, communication, and "
            "end-to-end delivery — this JD emphasizes soft/ownership skills."
        )
    do_now.append(
        "Use Resume Tailoring so the summary and skill order mirror this JD "
        "without inventing experience."
    )
    if score < 6:
        do_now.append(
            "Consider applying after closing 1–2 high-priority skill gaps, "
            "or highlight transferable evidence (related stacks) in the tailor step."
        )
    elif score >= 7.5:
        do_now.append(
            "Strong fit — tailor + apply soon, and prepare interview answers "
            "around your strongest overlapping tech."
        )

    confirm: list[str] = []
    for item in keyword_analysis.get("items", []):
        if item.get("status") == "missing" and not _is_sentence_requirement(
            item.get("requirement", "")
        ):
            confirm.append(item["requirement"])

    return {
        "summary_he": _he_summary(score, matched_tech, missing_tech),
        "summary_en": _en_summary(score, matched_tech, missing_tech),
        "learn": learn,
        "do_now": do_now,
        "confirm_if_true": confirm[:6],
        "matched_strengths": matched_tech[:10],
        "priority_gaps": missing_tech[:8],
    }


def _en_summary(score: float, matched: list[str], missing: list[str]) -> str:
    if score >= 7.5:
        return (
            f"Strong match ({score}/10). Lead with {', '.join(matched[:4]) or 'your core stack'}. "
            f"{('Close gaps in ' + ', '.join(missing[:3]) + '.') if missing else 'Apply with a tailored resume.'}"
        )
    if score >= 5:
        return (
            f"Partial match ({score}/10). You already cover {', '.join(matched[:4]) or 'some areas'}. "
            f"Prioritize learning/confirming: {', '.join(missing[:4]) or 'remaining gaps'}."
        )
    return (
        f"Low match ({score}/10). Focus learning on {', '.join(missing[:5]) or 'core required skills'} "
        "before heavy application volume — or tailor only if you can honestly evidence overlap."
    )


def _he_summary(score: float, matched: list[str], missing: list[str]) -> str:
    if score >= 7.5:
        return (
            f"התאמה חזקה ({score}/10). הדגישי בקורות החיים: "
            f"{', '.join(matched[:4]) or 'הסטאק המרכזי שלך'}. "
            f"{('להשלים: ' + ', '.join(missing[:3]) + '.') if missing else 'מומלץ להתאים קורות חיים ולהגיש.'}"
        )
    if score >= 5:
        return (
            f"התאמה חלקית ({score}/10). כבר יש לך: "
            f"{', '.join(matched[:4]) or 'חלק מהדרישות'}. "
            f"כדאי ללמוד/לאשר: {', '.join(missing[:4]) or 'את הפערים שנותרו'}."
        )
    return (
        f"התאמה נמוכה ({score}/10). מומלץ להתמקד בלמידת "
        f"{', '.join(missing[:5]) or 'הכישורים הנדרשים'} "
        "לפני הגשות מרובות — או להתאים קורות חיים רק אם יש ראיות אמיתיות לחפיפה."
    )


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
    evidenced_skills = list(
        dict.fromkeys(
            list(candidate_skills)
            + [skill for project in project_technologies for skill in project]
        )
    )
    required_atomic, preferred_atomic = normalize_requirement_pool(
        required_skills, preferred_skills, technologies
    )

    requirement_units = list(required_skills or required_atomic)
    req_score, req_matched, req_total = score_required_requirements(
        requirement_units,
        evidenced_skills,
        has_education=has_education,
        has_projects=bool(project_technologies),
        confirmed_facts=confirmed_facts,
    )
    tech_score, tech_matched, tech_total = score_technical_skills(
        list(dict.fromkeys(list(technologies or []) + required_atomic)),
        preferred_atomic,
        evidenced_skills,
    )
    exp_score = score_experience(job_seniority, candidate_seniority, years_experience)
    proj_score = score_projects(
        required_atomic or list(technologies or []), project_technologies
    )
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
    raw_score = weighted * 10
    # Required qualifications are gates: secondary strengths cannot hide
    # a large required-skill gap.
    if req_total == 0:
        score_ceiling = 3.0
    elif req_score < 0.25:
        score_ceiling = 4.0
    elif req_score < 0.50:
        score_ceiling = 5.5
    elif req_score < 0.70:
        score_ceiling = 7.0
    elif req_score < 0.85:
        score_ceiling = 8.5
    else:
        score_ceiling = 10.0
    score = round(max(1.0, min(score_ceiling, raw_score)), 1)

    keyword_analysis = classify_keywords(
        required_skills=required_atomic,
        preferred_skills=preferred_atomic,
        candidate_skills=evidenced_skills,
        confirmed_facts=confirmed_facts,
    )
    keyword_analysis["atomic_required"] = required_atomic
    keyword_analysis["atomic_preferred"] = preferred_atomic
    keyword_analysis["original_requirement_count"] = len(required_skills)

    recommendations = build_recommendations(
        score=score,
        required_atomic=required_atomic,
        preferred_atomic=preferred_atomic,
        original_requirements=required_skills,
        candidate_skills=evidenced_skills,
        keyword_analysis=keyword_analysis,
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

    explanation = (
        f"Match score {score}/10. "
        f"Required skills: {req_matched}/{req_total} matched "
        f"({breakdown['required_skills']}/10 x 60%). "
        f"Technical overlap: {tech_matched}/{tech_total} "
        f"({breakdown['technical_skills']}/10 x 10%). "
        f"Experience fit: {breakdown['experience']}/10 x 15%. "
        f"Projects: {breakdown['projects']}/10 x 5%. "
        f"Education: {breakdown['education']}/10 x 3%. "
        f"Languages: {breakdown['languages']}/10 x 3%. "
        f"Location: {breakdown['location']}/10 x 4%."
    )

    return MatchResult(
        score=score,
        breakdown=breakdown,
        explanation=explanation,
        keyword_analysis=keyword_analysis,
        recommendations=recommendations,
    )
