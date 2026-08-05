"""The deterministic parser must never lose a section of the source résumé."""

from app.agents.resume_parser import _backfill, _heuristic_parse
from app.agents.resume_text_parser import parse_resume_text
from app.agents.schemas import ParsedResume, ParsedSection

# Mirrors a real two-column PDF export: hard-wrapped lines, bullet skills,
# headings in caps, and sections with no dedicated schema field.
TWO_COLUMN_CV = """Sarit Wandam

ABOUT ME
Computer Science graduate
from Reichman University with
hands-on experience building
full-stack applications using the
MERN stack (MongoDB,
Express, React, Node.js).

SKILLS
• JavaScript (ES6+),
Python, C#, Java, SQL
• React, HTML5, CSS3
• Node.js, Express,
MongoDB, REST APIs
• OOP, MVC, JWT
Authentication, CRUD

LANGUAGES
Hebrew - Native
English - Fluent

PROJECTS

E-Commerce Web Application | React, Node.js, Express, MongoDB
Developed an end-to-end full-stack application simulating a real-world
product, including authentication, cart management, and responsive UI.

AI Video Analysis System – Designed and developed a full-stack web
application using React/Next.js and Python, enabling real-time video stream
analysis.

EDUCATION

B.Sc. in Computer Science, Reichman University "Keren Or" Program (2025)
"Amit" K.M High School - Biology Major (2011-2014)

MILITARY SERVICE

Signal Corps - 858th Battalion "Eitanim", Beer Sheva (2015-2017).
Data communications & Encryption Operator.

VOLUNTEERING
&ACTIVITIES

VOLUNTEERING | iSchool Tutoring Volunteer (COVID-19): Tutored 5th-6th
grade girls in math and English.

053-3350383    saritwandam5@gmail.com   http://linkedin.com/in/sarit-wandam   https://github.com/wandamsarit
"""


def test_contact_details_are_extracted():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    assert parsed.personal_info["full_name"] == "Sarit Wandam"
    assert parsed.personal_info["email"] == "saritwandam5@gmail.com"
    assert "linkedin.com/in/sarit-wandam" in parsed.personal_info["linkedin"]
    assert "github.com/wandamsarit" in parsed.personal_info["github"]
    assert parsed.personal_info["phone"] == "053-3350383"


def test_summary_is_unwrapped_into_one_paragraph():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    assert parsed.summary.startswith("Computer Science graduate from Reichman")
    assert "\n" not in parsed.summary
    assert "MERN stack" in parsed.summary


def test_bullet_groups_do_not_bleed_into_each_other():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    assert "SQL" in parsed.skills
    assert "React" in parsed.skills
    # A wrapped bullet group used to glue its last skill to the next group's first
    assert not any(s.startswith("SQL React") for s in parsed.skills)
    assert "JWT Authentication" in parsed.skills
    assert "OOP" in parsed.skills


def test_bullet_line_is_not_mistaken_for_a_heading():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    titles = [s.title for s in parsed.additional_sections]
    assert not any(t.startswith("•") for t in titles)


def test_projects_keep_name_technologies_and_description():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    names = [p.name for p in parsed.projects]
    assert names == ["E-Commerce Web Application", "AI Video Analysis System"]
    ecommerce = parsed.projects[0]
    assert ecommerce.technologies == ["React", "Node.js", "Express", "MongoDB"]
    assert "cart management" in ecommerce.description
    assert "React/Next.js" in parsed.projects[1].description


def test_education_entries_are_split_with_dates():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    assert len(parsed.education) == 2
    degree = parsed.education[0]
    assert degree.degree == "B.Sc."
    assert degree.field == "Computer Science"
    assert "Reichman University" in degree.institution
    assert degree.end_date == "2025"
    school = parsed.education[1]
    assert school.start_date == "2011"
    assert school.end_date == "2014"


def test_languages_preserve_proficiency():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    assert parsed.languages == ["Hebrew - Native", "English - Fluent"]


def test_unmapped_sections_are_preserved_verbatim():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    titles = [s.title for s in parsed.additional_sections]
    assert "MILITARY SERVICE" in titles
    assert any("VOLUNTEERING" in t and "ACTIVITIES" in t for t in titles)
    military = next(s for s in parsed.additional_sections if s.title == "MILITARY SERVICE")
    assert any("Signal Corps" in line for line in military.content)


def test_trailing_contact_strip_is_not_section_content():
    parsed = parse_resume_text(TWO_COLUMN_CV)
    for section in parsed.additional_sections:
        assert not any("saritwandam5@gmail.com" in line for line in section.content)


def test_experience_section_is_parsed_when_present():
    cv = """Jane Roe

EXPERIENCE

Backend Engineer - Acme Ltd (2020-2024)
Owned the payments platform.
• Built REST APIs with FastAPI
• Containerized services with Docker
"""
    parsed = parse_resume_text(cv)
    assert len(parsed.experience) == 1
    exp = parsed.experience[0]
    assert exp.title == "Backend Engineer"
    assert exp.company == "Acme Ltd"
    assert exp.start_date == "2020"
    assert exp.end_date == "2024"
    assert exp.description == "Owned the payments platform."
    assert exp.achievements == [
        "Built REST APIs with FastAPI",
        "Containerized services with Docker",
    ]


def test_hebrew_headings_are_recognized():
    cv = """ישראל ישראלי

תקציר
מפתחת תוכנה עם ניסיון בפיתוח מערכות.

כישורים
Python, FastAPI, Docker

שפות
עברית - שפת אם
"""
    parsed = parse_resume_text(cv)
    assert "מפתחת תוכנה" in parsed.summary
    assert "FastAPI" in parsed.skills
    assert parsed.languages == ["עברית - שפת אם"]


def test_backfill_restores_sections_the_llm_left_empty():
    """A partial LLM extraction must not erase sections the text clearly has."""
    fallback = _heuristic_parse(TWO_COLUMN_CV)
    partial = ParsedResume(summary="Tailored summary from the model", skills=["Python"])
    merged = _backfill(partial, fallback)
    assert merged.summary == "Tailored summary from the model"
    assert merged.skills == ["Python"]
    assert len(merged.education) == 2
    assert len(merged.projects) == 2
    assert merged.languages == ["Hebrew - Native", "English - Fluent"]
    assert [s.title for s in merged.additional_sections] == [
        s.title for s in fallback.additional_sections
    ]
    assert merged.personal_info["email"] == "saritwandam5@gmail.com"


def test_backfill_keeps_llm_sections_when_present():
    fallback = _heuristic_parse(TWO_COLUMN_CV)
    primary = ParsedResume(
        summary="Model summary",
        additional_sections=[ParsedSection(title="AWARDS", content=["Dean's list"])],
    )
    merged = _backfill(primary, fallback)
    assert [s.title for s in merged.additional_sections] == ["AWARDS"]


def test_language_entries_are_deduped_keeping_proficiency():
    from app.application.auth_service import _dedupe_languages

    assert _dedupe_languages(
        ["Hebrew - Native", "English - Fluent", "English", "Hebrew"]
    ) == ["Hebrew - Native", "English - Fluent"]
    assert _dedupe_languages(["Hebrew", "Hebrew - Native"]) == ["Hebrew - Native"]
    assert _dedupe_languages(["", "  ", "French"]) == ["French"]


def test_empty_text_does_not_raise():
    parsed = parse_resume_text("")
    assert parsed.summary == ""
    assert parsed.skills == []
    assert parsed.additional_sections == []
