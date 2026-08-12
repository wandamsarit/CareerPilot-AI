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
async def test_questions_include_missing_soft_requirements_but_not_role_technologies():
    job = {
        "company": "hms",
        "title": "Junior Intelligent Automation Engineer",
        "location": "Center District, Israel",
        "responsibilities": ["Develop automation solutions using Low-Code and RPA"],
        "required_skills": [
            "Bachelor's degree in Computer Science or Software Engineering.",
            "Knowledge of JavaScript or TypeScript.",
            "Understanding of APIs and asynchronous programming.",
            "Hands-on experience through a personal, academic, freelance, or volunteer project.",
            "Ability to independently learn new technologies.",
            "Analytical thinking, curiosity, and a desire to grow.",
        ],
        "preferred_skills": [],
        "seniority": "junior",
        "keywords": ["Low-Code platforms", "RPA"],
        "technologies": ["JavaScript", "TypeScript", "REST APIs", "Low-Code platforms", "RPA"],
        "description": "Junior automation role",
    }
    resume = {
        **SAMPLE_RESUME,
        "summary": "Computer Science graduate, analytical and fast learner.",
        "skills": [*SAMPLE_RESUME["skills"], "JavaScript", "REST APIs"],
    }
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en", job=job, resume=resume,
        profile_skills=resume["skills"], projects=resume["projects"],
        github_repos=[], confirmed_facts=[],
    )

    assert output.status == "needs_clarification"
    question_topics = {q.topic for q in output.pending_questions}
    assert "Ability to independently learn new technologies." in question_topics
    assert "Analytical thinking, curiosity, and a desire to grow." in question_topics
    assert "Low-Code platforms" not in question_topics
    assert "RPA" not in question_topics
    assert all(
        q.related_requirement in job["required_skills"]
        for q in output.pending_questions
    )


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


@pytest.mark.asyncio
async def test_all_resume_projects_are_kept():
    """Tailoring reorders projects for relevance but never drops the user's own."""
    many_projects = [
        {
            "name": f"Project {i}",
            "description": f"Side project number {i} built for practice",
            "technologies": ["JavaScript"],
            "url": "",
        }
        for i in range(6)
    ]
    resume = {**SAMPLE_RESUME, "projects": many_projects}
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume=resume,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=many_projects,
        github_repos=[],
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
    )
    assert output.status == "draft_ready"
    kept = {p.name for p in output.resume.projects}
    assert kept == {p["name"] for p in many_projects}


@pytest.mark.asyncio
async def test_github_repos_supplement_but_do_not_replace_resume_projects():
    repos = [
        {
            "name": f"repo-{i}",
            "full_name": f"jane/repo-{i}",
            "description": "FastAPI service with Docker deployment",
            "language": "Python",
            "technologies": ["FastAPI", "Docker"],
            "topics": [],
            "frameworks": [],
            "libraries": [],
            "html_url": f"https://github.com/jane/repo-{i}",
            "readme_excerpt": "",
        }
        for i in range(5)
    ]
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume=SAMPLE_RESUME,
        profile_skills=SAMPLE_RESUME["skills"],
        projects=SAMPLE_RESUME["projects"],
        github_repos=repos,
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
    )
    names = [p.name for p in output.resume.projects]
    assert "Books Store" in names
    assert len([n for n in names if n.startswith("repo-")]) == 3


@pytest.mark.asyncio
async def test_sections_outside_job_scope_are_preserved():
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume={
            **SAMPLE_RESUME,
            "certifications": [
                {"name": "AWS Solutions Architect", "issuer": "AWS", "date": "2023"}
            ],
        },
        profile_skills=SAMPLE_RESUME["skills"],
        projects=SAMPLE_RESUME["projects"],
        github_repos=[],
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
    )
    assert [e.institution for e in output.resume.education] == ["Tel Aviv University"]
    assert output.resume.languages == ["English", "Hebrew"]
    assert [c.name for c in output.resume.certifications] == [
        "AWS Solutions Architect"
    ]
    assert len(output.resume.experience) == len(SAMPLE_RESUME["experience"])
    assert len(output.resume.experience[0].achievements) == len(
        SAMPLE_RESUME["experience"][0]["achievements"]
    )


@pytest.mark.asyncio
async def test_sections_without_a_schema_field_survive_tailoring():
    agent = ResumeTailoringAgent(openai=None)
    output = await agent.tailor(
        language="en",
        job=SAMPLE_JOB,
        resume={
            **SAMPLE_RESUME,
            "additional_sections": [
                {
                    "title": "MILITARY SERVICE",
                    "content": ["Signal Corps, Encryption Operator (2015-2017)"],
                },
                {"title": "VOLUNTEERING", "content": ["Tutored maths and English"]},
            ],
        },
        profile_skills=SAMPLE_RESUME["skills"],
        projects=SAMPLE_RESUME["projects"],
        github_repos=[],
        confirmed_facts=[],
        user_answers={"gap_kubernetes": "no"},
    )
    assert [s.title for s in output.resume.additional_sections] == [
        "MILITARY SERVICE",
        "VOLUNTEERING",
    ]
    assert output.resume.additional_sections[0].content == [
        "Signal Corps, Encryption Operator (2015-2017)"
    ]


def test_rephrasing_keeps_every_achievement_bullet():
    """A short LLM rewrite must not shrink the bullet list."""
    from app.agents.resume_tailoring import ResumeTailoringAgent as Agent
    from app.agents.schemas import (
        LLMTailorDraft,
        ParsedResume,
        TailoredExperience,
    )

    resume = ParsedResume.model_validate(SAMPLE_RESUME)
    experience = [
        TailoredExperience(
            company="Acme Ltd",
            title="Backend Engineer",
            start_date="2020",
            end_date="2024",
            description="Built REST APIs",
            achievements=list(SAMPLE_RESUME["experience"][0]["achievements"]),
            technologies=["FastAPI"],
        )
    ]
    phrased = LLMTailorDraft(
        summary="",
        experience_achievements=[["Built REST APIs with FastAPI and PostgreSQL"]],
        project_descriptions=[],
        project_bullets=[],
    )
    _, merged, _ = Agent(openai=None)._merge_phrasing(
        phrased,
        "original summary",
        experience,
        [],
        ["FastAPI", "PostgreSQL", "Docker"],
        resume,
    )
    assert len(merged[0].achievements) == 2
    assert "Containerized services with Docker" in merged[0].achievements


def test_summary_uses_requirements_and_structured_evidence_not_source_claims():
    from app.agents.resume_tailoring import ResumeTailoringAgent as Agent
    from app.agents.schemas import ParsedJob, ParsedResume

    resume = ParsedResume.model_validate({
        **SAMPLE_RESUME,
        "summary": "Candidate with professional experience in software development.",
        "skills": [*SAMPLE_RESUME["skills"], "JavaScript", "Python"],
    })
    job = ParsedJob.model_validate({
        **SAMPLE_JOB,
        "required_skills": [
            "Bachelor's degree in Computer Science.",
            "Knowledge of JavaScript or TypeScript.",
            "Understanding of APIs and asynchronous programming.",
            "Hands-on experience through a personal or academic project.",
        ],
        "technologies": ["C#", "RPA", "Low-Code platforms"],
    })
    summary = Agent(openai=None)._requirements_only_summary(
        resume, job, [*resume.skills, "TypeScript", "REST APIs"], "en"
    )

    assert "professional experience in software development" not in summary.lower()
    assert "B.Sc. Computer Science graduate" in summary
    assert "hands-on project experience" in summary
    assert "JavaScript" in summary or "TypeScript" in summary
    assert "C#" not in summary
    assert "RPA" not in summary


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
