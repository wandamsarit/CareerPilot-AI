"""Minimal PDF export for tailored resume versions (reportlab)."""

from __future__ import annotations

import io
import html
import re
from typing import Any, Optional

from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
)


def _clean(text: Any) -> str:
    if text is None:
        return ""
    s = str(text).strip()
    # Escape XML special chars for reportlab Paragraph
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _link(label: str, target: str) -> str:
    target = str(target or "").strip()
    if not target:
        return ""
    if target.startswith("mailto:"):
        href = target
    elif "@" in target and not target.startswith(("http://", "https://")):
        href = f"mailto:{target}"
    else:
        href = target if target.startswith(("http://", "https://")) else f"https://{target}"
    return f'<a href="{html.escape(href, quote=True)}" color="#111111">{html.escape(label)}</a>'


def _join_dates(start: str = "", end: str = "") -> str:
    start = (start or "").strip()
    end = (end or "").strip() or "Present"
    if start and end:
        return f"{start} – {end}"
    return start or end or ""


def _name_from_raw(raw_text: Optional[str]) -> str:
    if not raw_text:
        return ""
    for line in raw_text.splitlines():
        line = line.strip()
        if len(line) >= 3 and not line.upper().startswith(("ABOUT", "SKILL", "EXPER", "EDUC", "PROJ")):
            # Likely the name line at top of resume
            if re.match(r"^[A-Za-zא-ת][A-Za-zא-ת\s.'-]{1,60}$", line):
                return line
    return ""


def merge_resume_for_pdf(
    *,
    tailored_content: dict[str, Any],
    full_name: Optional[str] = None,
    email: Optional[str] = None,
    personal_info: Optional[dict[str, Any]] = None,
    profile_languages: Optional[list[str]] = None,
    structured_profile: Optional[dict[str, Any]] = None,
    raw_resume_text: Optional[str] = None,
    github_url: Optional[str] = None,
) -> dict[str, Any]:
    """
    Build a flat resume dict for PDF: tailored sections win;
    immutable / missing contact & education fall back to profile / original.
    """
    resume = dict((tailored_content or {}).get("resume") or {})
    personal = dict(resume.get("personal_info") or {})
    profile_pi = dict(personal_info or {})
    structured = dict(structured_profile or {})

    name = (
        personal.get("full_name")
        or personal.get("name")
        or profile_pi.get("full_name")
        or profile_pi.get("name")
        or _name_from_raw(raw_resume_text)
        or (full_name if full_name and full_name.lower() not in {"sarit", "user"} else "")
        or "Candidate"
    )
    # Prefer full name from original PDF text when account name is incomplete
    raw_name = _name_from_raw(raw_resume_text)
    if raw_name and (len(name.split()) < 2 or name.lower() in {"sarit", "user"}):
        name = raw_name

    contact_bits = {
        "full_name": name,
        "email": personal.get("email") or profile_pi.get("email") or email or "",
        "phone": personal.get("phone") or profile_pi.get("phone") or "",
        "location": personal.get("location")
        or personal.get("address")
        or profile_pi.get("location")
        or profile_pi.get("address")
        or "",
        "linkedin": personal.get("linkedin")
        or personal.get("linkedin_url")
        or profile_pi.get("linkedin")
        or profile_pi.get("linkedin_url")
        or "",
        "github": personal.get("github")
        or personal.get("github_url")
        or profile_pi.get("github")
        or profile_pi.get("github_url")
        or github_url
        or "",
        "website": personal.get("website")
        or personal.get("portfolio_url")
        or profile_pi.get("website")
        or profile_pi.get("portfolio_url")
        or "",
    }

    education = resume.get("education") or structured.get("education") or []
    languages = resume.get("languages") or profile_languages or structured.get("languages") or []
    certifications = resume.get("certifications") or structured.get("certifications") or []
    additional_sections = (
        resume.get("additional_sections") or structured.get("additional_sections") or []
    )

    return {
        "personal_info": contact_bits,
        "summary": resume.get("summary") or structured.get("summary_en") or "",
        "skills": resume.get("skills") or [],
        "experience": resume.get("experience") or structured.get("experience") or [],
        "projects": resume.get("projects") or structured.get("projects") or [],
        "education": education,
        "languages": languages,
        "certifications": certifications,
        "additional_sections": additional_sections,
        "language": (tailored_content or {}).get("language") or "en",
        "job_label": (tailored_content or {}).get("notes_to_user") or "",
    }


def build_resume_pdf(data: dict[str, Any]) -> bytes:
    """Render a very basic single-column A4 resume PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=data.get("personal_info", {}).get("full_name") or "Resume",
    )

    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "Name",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        alignment=TA_CENTER,
        spaceAfter=4,
    )
    contact_style = ParagraphStyle(
        "Contact",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        alignment=TA_CENTER,
        spaceAfter=8,
        leading=12,
    )
    section_style = ParagraphStyle(
        "Section",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        spaceBefore=10,
        spaceAfter=4,
        alignment=TA_LEFT,
    )
    body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        alignment=TA_JUSTIFY,
        spaceAfter=4,
    )
    job_title = ParagraphStyle(
        "JobTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        spaceBefore=6,
        spaceAfter=1,
    )
    meta = ParagraphStyle(
        "Meta",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        spaceAfter=2,
    )
    bullet = ParagraphStyle(
        "Bullet",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        leftIndent=8,
    )

    story: list[Any] = []
    pi = data.get("personal_info") or {}

    story.append(Paragraph(_clean(pi.get("full_name") or "Resume"), name_style))
    contact_parts = [
        p
        for p in [
            pi.get("email"),
            pi.get("phone"),
            pi.get("location"),
            pi.get("linkedin"),
            pi.get("github"),
            pi.get("website"),
        ]
        if p
    ]
    contact_markup = [
        part for part in [
            _link(str(pi.get("email") or ""), str(pi.get("email") or "")),
            _clean(pi.get("phone")) if pi.get("phone") else "",
            _clean(pi.get("location")) if pi.get("location") else "",
            _link("LinkedIn", str(pi.get("linkedin") or "")),
            _link("GitHub", str(pi.get("github") or "")),
            _link("Portfolio", str(pi.get("website") or "")),
        ] if part
    ]
    if contact_markup:
        story.append(Paragraph(" &nbsp;|&nbsp; ".join(contact_markup), contact_style))
    contact_parts = []  # rendered above with labeled, clickable links
    if contact_parts:
        story.append(Paragraph(_clean("  ·  ".join(contact_parts)), contact_style))

    story.append(HRFlowable(width="100%", thickness=1, color="#333333", spaceAfter=6))

    def section(title: str) -> None:
        story.append(Paragraph(_clean(title.upper()), section_style))
        story.append(HRFlowable(width="100%", thickness=0.4, color="#999999", spaceAfter=4))

    if data.get("summary"):
        section("Summary")
        story.append(Paragraph(_clean(data["summary"]), body))

    skills = data.get("skills") or []
    if skills:
        section("Skills")
        names: list[str] = []
        for s in skills:
            if isinstance(s, dict):
                names.append(str(s.get("name") or ""))
            else:
                names.append(str(s))
        names = [n for n in names if n]
        story.append(Paragraph(_clean(", ".join(names)), body))

    experience = data.get("experience") or []
    if experience:
        section("Experience")
        for exp in experience:
            title = exp.get("title") or ""
            company = exp.get("company") or ""
            header = " — ".join([p for p in [title, company] if p])
            story.append(Paragraph(_clean(header), job_title))
            loc = exp.get("location") or ""
            dates = _join_dates(exp.get("start_date") or "", exp.get("end_date") or "")
            meta_line = "  ·  ".join([p for p in [loc, dates] if p])
            if meta_line:
                story.append(Paragraph(_clean(meta_line), meta))
            if exp.get("description"):
                story.append(Paragraph(_clean(exp["description"]), body))
            ach = exp.get("achievements") or []
            if ach:
                items = [
                    ListItem(Paragraph(_clean(a), bullet), leftIndent=12, value="•")
                    for a in ach
                    if a
                ]
                if items:
                    story.append(
                        ListFlowable(items, bulletType="bullet", start="•", leftIndent=10)
                    )
            techs = exp.get("technologies") or []
            if techs:
                story.append(
                    Paragraph(_clean("Technologies: " + ", ".join(techs)), meta)
                )

    projects = data.get("projects") or []
    if projects:
        section("Projects")
        for proj in projects:
            name = proj.get("name") or "Project"
            story.append(Paragraph(_clean(name), job_title))
            if proj.get("url"):
                story.append(Paragraph(_clean(proj["url"]), meta))
            if proj.get("description"):
                story.append(Paragraph(_clean(proj["description"]), body))
            bullets = proj.get("bullets") or []
            if bullets:
                items = [
                    ListItem(Paragraph(_clean(b), bullet), leftIndent=12, value="•")
                    for b in bullets
                    if b
                ]
                if items:
                    story.append(
                        ListFlowable(items, bulletType="bullet", start="•", leftIndent=10)
                    )
            techs = proj.get("technologies") or []
            if techs:
                story.append(
                    Paragraph(_clean("Technologies: " + ", ".join(techs)), meta)
                )

    education = data.get("education") or []
    if education:
        section("Education")
        for edu in education:
            degree = edu.get("degree") or ""
            field = edu.get("field") or ""
            inst = edu.get("institution") or ""
            line = ", ".join([p for p in [degree, field] if p])
            if inst:
                line = f"{line} — {inst}" if line else inst
            story.append(Paragraph(_clean(line), job_title))
            dates = _join_dates(edu.get("start_date") or "", edu.get("end_date") or "")
            if dates and dates != "Present":
                story.append(Paragraph(_clean(dates), meta))

    languages = data.get("languages") or []
    if languages:
        section("Languages")
        story.append(Paragraph(_clean(", ".join(str(x) for x in languages)), body))

    certs = data.get("certifications") or []
    if certs:
        section("Certifications")
        for cert in certs:
            if isinstance(cert, dict):
                label = cert.get("name") or cert.get("title") or str(cert)
            else:
                label = str(cert)
            story.append(Paragraph(_clean(f"• {label}"), bullet))

    for extra in data.get("additional_sections") or []:
        lines = [str(c) for c in (extra.get("content") or []) if str(c).strip()]
        if not lines:
            continue
        section(extra.get("title") or "Additional")
        story.append(Paragraph(_clean(" ".join(lines)), body))

    story.append(Spacer(1, 8))
    doc.build(story)
    return buf.getvalue()
