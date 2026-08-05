"""Tests for Resume Tailoring Agent — evidence rules and output shape."""

import pytest

from app.agents.base import AgentContext
from app.agents.resume_tailoring import ResumeTailoringAgent
from app.agents.schemas import TailoredResumeOutput


SAMPLE_RESUME = {
    "personal_info": {"email": "jane@example.com", "name": "Jane Roe"},
    "summary": "Backend engineer building APIs and data services.",
    "experience": [
        {
            "company": "Acme Ltd",
            "title": "Backend Engineer",
            "location": "Tel Aviv",
            "start_date": "2020",
            "end_date": "2024",
            "description": "Built REST APIs",
            "achievements": [
                "Built REST APIs with FastAPI and PostgreSQL",
                "Containerized services with Docker",
            ],
            "technologies": ["FastAPI", "PostgreSQL", "Docker"],
        }
    ],
    "education": [
        {
            "institution": "Tel Aviv University",
            "degree": "B.Sc.",
            "field": "Computer Science",
            "start_date": "",
            "end_date": "",
        }
    ],
    "skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "React"],
    "languages": ["English", "Hebrew"],
    "certifications": [],
    "projects": [
        {
            "name": "Books Store",
            "description": "MERN bookstore with Node and MongoDB",
            "technologies": ["JavaScript", "Node", "MongoDB"],
            "url": "",
        }
    ],
}

SAMPLE_JOB = {
    "company": "Nimbus Tech",
    "title": "Senior Backend Engineer",
    "location": "Tel Aviv",
    "responsibilities": ["Build APIs", "Operate services"],
    "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes"],
    "preferred_skills": ["Redis"],
    "seniority": "senior",
    "keywords": ["Python", "FastAPI", "Kubernetes"],
    "technologies": ["Python", "Docker", "Kubernetes"],
    "description": "Senior backend role requiring Python FastAPI PostgreSQL Docker Kubernetes",
}


@pytest.mark.asyncio
async def test_needs_clarification_returns_questions_only():
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume=SAMPLE_RESUME,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=SAMPLE_RESUME["projects"],
        github_repos=[],
        confirmed_facts=[],
    )
    assert output.status == "needs_clarification"
    assert output.pending_questions
    assert any(q.topic.lower() == "kubernetes" for q in output.pending_questions)
    # No draft yet
    assert output.resume.summary == ""
    assert output.resume.skills == []
    assert output.resume.experience == []
    assert output.clarification_question is not None
    assert output.job_fit_map


@pytest.mark.asyncio
async def test_never_adds_unverifiable_skill_in_draft():
    agent = ResumeTailoringAgent(openai=None)
    # Decline Kubernetes so gap is answered without inventing
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume=SAMPLE_RESUME,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=SAMPLE_RESUME["projects"],
        github_repos=[],
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
    )
    assert output.status == "draft_ready"
    skill_names = [s.name.lower() for s in output.resume.skills]
    assert "kubernetes" not in skill_names
    assert any("python" in s for s in skill_names)
    assert output.resume.experience[0].company == "Acme Ltd"
    assert output.resume.experience[0].start_date == "2020"
    assert output.resume.education[0].institution == "Tel Aviv University"
    assert output.resume.personal_info["email"] == "jane@example.com"


@pytest.mark.asyncio
async def test_exclusion_honored_immediately():
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume=SAMPLE_RESUME,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=[],
        github_repos=[],
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
        revision_notes="don't mention React",
    )
    assert output.status == "draft_ready"
    assert "React" in output.excluded_terms or any(
        "react" in t.lower() for t in output.excluded_terms
    )
    assert all("react" not in s.name.lower() for s in output.resume.skills)


@pytest.mark.asyncio
async def test_user_confirmation_adds_skill():
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume=SAMPLE_RESUME,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=[],
        github_repos=[],
        confirmed_facts=[],
        user_answers={
            "gap_kubernetes": "Yes, I used Kubernetes in production at Acme on the Docker workloads"
        },
    )
    assert output.status == "draft_ready"
    skill_names = [s.name.lower() for s in output.resume.skills]
    assert any("kubernetes" in s for s in skill_names)


@pytest.mark.asyncio
async def test_add_claim_without_evidence_asks():
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job={
            **SAMPLE_JOB,
            "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
            "keywords": ["Python", "FastAPI"],
            "technologies": ["Python", "Docker"],
        },
        resume=SAMPLE_RESUME,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=[],
        github_repos=[],
        confirmed_facts=[],
        add_claims=["Terraform"],
    )
    assert output.status == "needs_clarification"
    assert all(s.name.lower() != "terraform" for s in output.resume.skills)
    assert any("terraform" in q.topic.lower() for q in output.pending_questions)
    assert output.resume.summary == ""


@pytest.mark.asyncio
async def test_output_schema_sections_and_audit():
    agent = ResumeTailoringAgent(openai=None)
    result = await agent.run(
        AgentContext(),
        language="en",
        job=SAMPLE_JOB,
        resume=SAMPLE_RESUME,
        profile_skills=[{"name": "Python", "evidence_source": "resume"}],
        projects=[],
        github_repos=[],
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
    )
    assert result.success
    data = TailoredResumeOutput.model_validate(result.data["tailored"])
    assert data.status == "draft_ready"
    assert data.job_fit_map
    assert data.evidence_audit
    assert data.differences
    assert data.resume.summary
    assert data.resume.skills[0].name.lower() in {
        "python",
        "fastapi",
        "postgresql",
        "docker",
    }


def test_format_tailor_task_prompt_fills_placeholders():
    from app.agents.schemas import format_tailor_task_prompt

    prompt = format_tailor_task_prompt(
        job_title="Backend Engineer",
        job_company="Nimbus",
        job_location="Tel Aviv",
        job_seniority="senior",
        required_skills=["Python", "Docker"],
        preferred_skills=["Redis"],
        responsibilities=["Build APIs"],
        keywords=["Python"],
        job_description="Need Python and Docker",
        parsed_resume=SAMPLE_RESUME,
        profile_skills=[{"name": "Python", "evidence_source": "resume"}],
        projects=[],
        github_repos=[],
        confirmed_facts=[],
        output_language="en",
        base_language="en",
        user_instructions="don't mention React",
        clarification_answers={"gap_kubernetes": "no"},
    )
    assert "Backend Engineer" in prompt
    assert "Nimbus" in prompt
    assert "Python" in prompt
    assert "don't mention React" in prompt
    assert "needs_clarification" in prompt
    assert "draft_ready" in prompt
    assert "{job_title}" not in prompt
