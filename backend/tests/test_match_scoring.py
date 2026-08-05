"""Unit tests for deterministic match scoring."""

from app.application.match_scoring import calculate_match_score
from app.infrastructure.documents import normalize_skill, skills_match


def test_skills_match_aliases():
    assert skills_match(["JavaScript", "Python"], "js")
    assert skills_match(["TypeScript"], "ts")
    assert not skills_match(["Python"], "java")


def test_normalize_skill():
    assert normalize_skill("  React.js  ") == "react.js"


def test_perfect_match_scores_high():
    result = calculate_match_score(
        required_skills=["Python", "FastAPI", "PostgreSQL"],
        preferred_skills=["Redis"],
        technologies=["Docker", "Kubernetes"],
        job_seniority="senior",
        job_location="Tel Aviv / Remote",
        job_description="Looking for a senior Python engineer. Bachelor degree preferred.",
        candidate_skills=["Python", "FastAPI", "PostgreSQL", "Redis", "Docker", "Kubernetes"],
        candidate_seniority="senior",
        years_experience=6,
        project_technologies=[["Python", "FastAPI", "Docker"]],
        has_education=True,
        candidate_languages=["English", "Hebrew"],
        preferred_locations=["Tel Aviv", "Remote"],
        work_preference="hybrid",
        confirmed_facts=[],
    )
    assert result.score >= 8.0
    assert "Match score" in result.explanation
    assert result.keyword_analysis["missing"] == 0


def test_poor_match_scores_low():
    result = calculate_match_score(
        required_skills=["Java", "Spring", "Kafka"],
        preferred_skills=["AWS"],
        technologies=["Java"],
        job_seniority="senior",
        job_location="New York",
        job_description="Senior Java engineer",
        candidate_skills=["Python", "Django"],
        candidate_seniority="junior",
        years_experience=1,
        project_technologies=[["Python"]],
        has_education=False,
        candidate_languages=["Hebrew"],
        preferred_locations=["Tel Aviv"],
        work_preference="remote",
        confirmed_facts=[],
    )
    assert result.score <= 5.0
    assert result.keyword_analysis["missing"] >= 2


def test_score_is_deterministic():
    kwargs = dict(
        required_skills=["Python"],
        preferred_skills=[],
        technologies=["Python"],
        job_seniority="mid",
        job_location="Remote",
        job_description="Python role",
        candidate_skills=["Python"],
        candidate_seniority="mid",
        years_experience=3,
        project_technologies=[["Python"]],
        has_education=True,
        candidate_languages=["English"],
        preferred_locations=["Remote"],
        work_preference="remote",
        confirmed_facts=[],
    )
    a = calculate_match_score(**kwargs)
    b = calculate_match_score(**kwargs)
    assert a.score == b.score
    assert a.breakdown == b.breakdown
