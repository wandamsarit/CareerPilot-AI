"""Tests for basic tailored-resume PDF export."""

from app.infrastructure.pdf_resume import build_resume_pdf, merge_resume_for_pdf


def test_merge_prefers_tailored_summary_and_falls_back_name():
    merged = merge_resume_for_pdf(
        tailored_content={
            "status": "draft_ready",
            "language": "en",
            "resume": {
                "summary": "Tailored summary mentioning TypeScript.",
                "skills": [{"name": "React", "evidence_source": "resume"}],
                "experience": [],
                "projects": [],
                "education": [],
                "languages": [],
                "personal_info": {},
            },
        },
        full_name="sarit",
        email="sarit@example.com",
        personal_info={},
        profile_languages=["Hebrew", "English"],
        structured_profile={
            "education": [
                {
                    "institution": "Reichman University",
                    "degree": "B.Sc.",
                    "field": "Computer Science",
                }
            ]
        },
        raw_resume_text="Sarit Wandam\n\nABOUT ME\nComputer Science graduate",
    )
    assert merged["personal_info"]["full_name"] == "Sarit Wandam"
    assert merged["personal_info"]["email"] == "sarit@example.com"
    assert "TypeScript" in merged["summary"]
    assert merged["education"][0]["institution"] == "Reichman University"
    assert "Hebrew" in merged["languages"]


def test_build_resume_pdf_returns_pdf_bytes():
    data = merge_resume_for_pdf(
        tailored_content={
            "resume": {
                "summary": "Full-stack developer.",
                "skills": [{"name": "Node.js"}, {"name": "React"}],
                "experience": [
                    {
                        "title": "Operator",
                        "company": "Signal Corps",
                        "start_date": "2015",
                        "end_date": "2017",
                        "location": "Beer Sheva",
                        "achievements": ["Certificate of Excellence"],
                    }
                ],
                "projects": [
                    {
                        "name": "E-Commerce",
                        "description": "MERN app",
                        "bullets": ["Auth and cart"],
                        "technologies": ["React", "MongoDB"],
                    }
                ],
                "education": [
                    {
                        "institution": "Reichman University",
                        "degree": "B.Sc.",
                        "field": "CS",
                        "end_date": "2025",
                    }
                ],
                "languages": ["English", "Hebrew"],
                "personal_info": {"full_name": "Sarit Wandam", "email": "a@b.com"},
            }
        },
        full_name="Sarit Wandam",
        email="a@b.com",
    )
    pdf = build_resume_pdf(data)
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 500


def test_pdf_header_contains_phone_and_clickable_profile_links():
    import io
    from pypdf import PdfReader

    data = merge_resume_for_pdf(
        tailored_content={"resume": {"personal_info": {}}},
        full_name="Chen Asraf",
        email="chen@example.com",
        personal_info={
            "phone": "052-3059991",
            "linkedin": "https://linkedin.com/in/chen-asraf",
            "github_url": "https://github.com/chenasraf",
        },
    )
    pdf = build_resume_pdf(data)
    reader = PdfReader(io.BytesIO(pdf))
    text = "".join(page.extract_text() or "" for page in reader.pages)
    uris = [
        annotation.get_object().get("/A", {}).get("/URI")
        for page in reader.pages
        for annotation in (page.get("/Annots") or [])
    ]
    assert "052-3059991" in text
    assert "LinkedIn" in text
    assert "GitHub" in text
    assert "https://linkedin.com/in/chen-asraf" in uris
    assert "https://github.com/chenasraf" in uris
