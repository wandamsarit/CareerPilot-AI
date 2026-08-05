from __future__ import annotations

import io
import re
from typing import Optional


def extract_text_from_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        parts.append(text)
    return "\n".join(parts).strip()


def extract_text_from_docx(data: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()


def extract_text(data: bytes, content_type: str, filename: str) -> str:
    name = filename.lower()
    ct = content_type.lower()
    if "pdf" in ct or name.endswith(".pdf"):
        return extract_text_from_pdf(data)
    if (
        "word" in ct
        or "officedocument" in ct
        or name.endswith(".docx")
        or name.endswith(".doc")
    ):
        return extract_text_from_docx(data)
    # Plain text fallback
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1", errors="ignore")


def normalize_skill(skill: str) -> str:
    return re.sub(r"\s+", " ", skill.strip().lower())


def skill_aliases(skill: str) -> set[str]:
    """Expand common aliases for deterministic matching."""
    s = normalize_skill(skill)
    aliases = {s}
    mapping = {
        "js": {"javascript"},
        "javascript": {"js", "javascript"},
        "ts": {"typescript"},
        "typescript": {"ts", "typescript"},
        "py": {"python"},
        "python": {"py", "python"},
        "node": {"nodejs", "node.js", "node"},
        "nodejs": {"node", "node.js", "nodejs"},
        "node.js": {"node", "nodejs", "node.js"},
        "react.js": {"react", "reactjs", "react.js"},
        "react": {"react.js", "reactjs", "react"},
        "postgres": {"postgresql", "postgres"},
        "postgresql": {"postgres", "postgresql"},
        "k8s": {"kubernetes", "k8s"},
        "kubernetes": {"k8s", "kubernetes"},
        "ml": {"machine learning", "ml"},
        "machine learning": {"ml", "machine learning"},
        "ai": {"artificial intelligence", "ai"},
        "ci/cd": {"cicd", "ci/cd", "ci-cd"},
    }
    if s in mapping:
        aliases |= mapping[s]
    return aliases


def skills_match(candidate_skills: list[str], required: str) -> bool:
    required_aliases = skill_aliases(required)
    for skill in candidate_skills:
        if skill_aliases(skill) & required_aliases:
            return True
    return False
