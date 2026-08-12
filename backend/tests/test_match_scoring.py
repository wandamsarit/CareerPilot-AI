"""Unit tests for deterministic match scoring."""

from app.application.match_scoring import calculate_match_score
from app.infrastructure.documents import normalize_skill, skills_match


def test_skills_match_aliases():
    assert skills_match(["JavaScript", "Python"], "js")
    assert skills_match(["TypeScript"], "ts")
    assert not skills_match(["Python"], "java")
    assert not skills_match(["C#"], ".NET")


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


def test_empty_requirements_never_receive_a_high_score():
    result = calculate_match_score(
        required_skills=[], preferred_skills=[], technologies=[],
        job_seniority=None, job_location=None,
        job_description="LinkedIn Login, Sign in | LinkedIn",
        candidate_skills=["Python", "SQL"], candidate_seniority="mid",
        years_experience=3, project_technologies=[["Python"]],
        has_education=True, candidate_languages=["English"],
        preferred_locations=["Tel Aviv"], work_preference="hybrid",
        confirmed_facts=[],
    )
    assert result.score <= 3.0
    assert result.breakdown["required_skills"] == 0


def test_required_skill_gaps_cap_otherwise_strong_dimensions():
    result = calculate_match_score(
        required_skills=["C#", ".NET Core", "SQL Server", "MongoDB", "AKKA", "Orleans"],
        preferred_skills=["AWS"], technologies=["C#", ".NET", "MongoDB", "AWS"],
        job_seniority="mid", job_location="Israel",
        job_description="Backend role requiring 3+ years and event-driven microservices.",
        candidate_skills=["C#", "Python", "SQL"], candidate_seniority="mid",
        years_experience=3, project_technologies=[["Python", "SQL"]],
        has_education=True, candidate_languages=["English", "Hebrew"],
        preferred_locations=["Israel"], work_preference="hybrid",
        confirmed_facts=[],
    )
    assert result.keyword_analysis["matched"] < result.keyword_analysis["missing"]
    assert result.score <= 5.5


def test_role_technologies_are_not_promoted_to_mandatory_requirements():
    result = calculate_match_score(
        required_skills=[
            "Bachelor's degree in Computer Science or Software Engineering.",
            "Knowledge of JavaScript or TypeScript.",
            "Understanding of APIs and asynchronous programming.",
            "Hands-on experience through a personal, academic, freelance, or volunteer project.",
            "Ability to independently learn new technologies.",
            "Analytical thinking, curiosity, and a desire to grow.",
        ],
        preferred_skills=[],
        technologies=[
            "JavaScript", "TypeScript", "C#", "REST APIs", "Webhooks",
            "JSON", "LLMs", "Low-Code platforms", "RPA",
        ],
        job_seniority="junior", job_location="Center District, Israel",
        job_description="Junior Intelligent Automation Engineer",
        candidate_skills=["JavaScript", "REST APIs", "JSON", "LLMs"],
        candidate_seniority="junior", years_experience=1,
        project_technologies=[["JavaScript", "REST APIs", "JSON", "LLMs"]],
        has_education=True, candidate_languages=["English", "Hebrew"],
        preferred_locations=["Center District, Israel"], work_preference="any",
        confirmed_facts=[],
    )
    assert result.breakdown["required_skills"] == 10.0
    assert result.keyword_analysis["atomic_required"] == ["JavaScript", "TypeScript"]
    assert all(
        item["requirement"] not in {"RPA", "Low-Code platforms", "Webhooks"}
        for item in result.keyword_analysis["items"]
    )
    assert result.score >= 8.5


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


def test_sentence_requirements_match_atomic_skills():
    """JD often stores long requirement sentences — score against tech tokens."""
    result = calculate_match_score(
        required_skills=[
            "Strong hands-on experience with JavaScript/TypeScript, React, Node.js, MongoDB and/or MySQL, RESTful APIs, and cloud platforms (GCP or AWS).",
            "Experience with infrastructure or automation tooling such as Terraform (or equivalent IaC/automation tools).",
            "Clear communicator who collaborates effectively with both technical and non-technical stakeholders.",
        ],
        preferred_skills=[],
        technologies=[
            "Node.js",
            "React",
            "MongoDB",
            "MySQL",
            "GCP",
            "JavaScript",
            "TypeScript",
            "RESTful APIs",
            "AWS",
            "Terraform",
        ],
        job_seniority="mid",
        job_location="Tel Aviv",
        job_description="Full Stack Developer SaaS",
        candidate_skills=[
            "JavaScript (ES6+)",
            "React",
            "Node.js",
            "MongoDB",
            "REST APIs",
            "SQL",
            "Git",
            "Express",
        ],
        candidate_seniority="mid",
        years_experience=3,
        project_technologies=[["React", "Node.js", "MongoDB"]],
        has_education=True,
        candidate_languages=["English", "Hebrew"],
        preferred_locations=["Tel Aviv"],
        work_preference="hybrid",
        confirmed_facts=[],
    )
    assert result.score >= 6.0
    assert result.keyword_analysis["matched"] >= 5
    assert result.recommendations["matched_strengths"]
    assert "learn" in result.recommendations
    assert "Terraform" in result.recommendations["priority_gaps"] or any(
        "Terraform" in x.get("skill", "") for x in result.recommendations["learn"]
    )


def test_java_does_not_false_match_javascript_sentence():
    assert not skills_match(
        ["Java"],
        "Strong hands-on experience with JavaScript/TypeScript and React.",
    )
    assert skills_match(
        ["JavaScript"],
        "Strong hands-on experience with JavaScript/TypeScript and React.",
    )
