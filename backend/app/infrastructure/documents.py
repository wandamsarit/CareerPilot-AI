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
        # Visible labels such as "LinkedIn" often hide their actual URL in a
        # PDF link annotation. Preserve those URIs as parseable evidence.
        for annotation in page.get("/Annots") or []:
            obj = annotation.get_object()
            action = obj.get("/A") or {}
            uri = action.get("/URI")
            if uri:
                parts.append(str(uri))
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
        "mysql": {"mysql", "my-sql", "my sql"},
        "my-sql": {"mysql", "my-sql"},
        "rest": {"rest", "restful", "rest api", "rest apis", "restful apis"},
        "restful": {"rest", "restful", "rest api", "rest apis"},
        "rest apis": {"rest", "restful", "rest api", "rest apis", "restful apis"},
        "rest api": {"rest", "restful", "rest api", "rest apis"},
        "mongodb": {"mongodb", "mongo"},
        "mongo": {"mongodb", "mongo"},
        "gcp": {"gcp", "google cloud", "google cloud platform"},
        "google cloud": {"gcp", "google cloud"},
        "c#": {"c#", "csharp", "c sharp"},
        "csharp": {"c#", "csharp", "c sharp"},
        ".net": {".net", "dotnet"},
        "express": {"express", "express.js", "expressjs"},
        "express.js": {"express", "express.js"},
        "javascript (es6+)": {"javascript", "js", "javascript (es6+)", "es6"},
        "ci/cd": {"cicd", "ci/cd", "ci-cd"},
    }
    if s in mapping:
        aliases |= mapping[s]
    # Also strip parenthetical qualifiers: "JavaScript (ES6+)" → javascript
    base = re.sub(r"\([^)]*\)", "", s).strip()
    if base and base != s:
        aliases.add(base)
        if base in mapping:
            aliases |= mapping[base]
    return aliases


def _token_in_text(token: str, text: str) -> bool:
    """Substring match with word-ish boundaries (avoid java∈javascript)."""
    if not token or len(token) < 2:
        return False
    return re.search(rf"(?<![a-z0-9#+]){re.escape(token)}(?![a-z0-9#+])", text) is not None


def skills_match(candidate_skills: list[str], required: str) -> bool:
    required_aliases = skill_aliases(required)
    for skill in candidate_skills:
        if skill_aliases(skill) & required_aliases:
            return True
    # Long JD sentences: treat as match if any evidenced skill appears inside
    if len(required.strip()) > 40 or required.count(" ") >= 3:
        req_norm = normalize_skill(required)
        for skill in candidate_skills:
            for alias in skill_aliases(skill):
                if _token_in_text(alias, req_norm):
                    return True
            if _token_in_text(normalize_skill(skill), req_norm):
                return True
    return False


# Common tech tokens used to explode sentence-style requirements into atomic skills
_ATOMIC_TECH = [
    "javascript", "typescript", "react", "react.js", "reactjs", "node.js", "nodejs",
    "node", "mongodb", "mysql", "postgresql", "postgres", "sql", "aws", "gcp",
    "azure", "docker", "kubernetes", "k8s", "terraform", "rest", "restful",
    "graphql", "python", "java", "c#", ".net", "express", "next.js", "vue",
    "angular", "redis", "kafka", "ci/cd", "linux", "git",
]


def extract_atomic_skills(texts: list[str]) -> list[str]:
    """Pull concrete skill tokens out of long requirement sentences."""
    found: list[str] = []
    seen: set[str] = set()
    for text in texts:
        if not text:
            continue
        # Short items are already skill-like
        if len(text.strip()) <= 40 and text.count(" ") <= 2:
            key = normalize_skill(text)
            if key and key not in seen:
                seen.add(key)
                found.append(text.strip())
            continue
        lower = normalize_skill(text)
        for token in _ATOMIC_TECH:
            if token not in seen and _token_in_text(token, lower):
                # Prefer canonical display names
                display = {
                    "nodejs": "Node.js",
                    "node": "Node.js",
                    "node.js": "Node.js",
                    "reactjs": "React",
                    "react.js": "React",
                    "postgres": "PostgreSQL",
                    "postgresql": "PostgreSQL",
                    "mysql": "MySQL",
                    "mongodb": "MongoDB",
                    "javascript": "JavaScript",
                    "typescript": "TypeScript",
                    "restful": "REST APIs",
                    "rest": "REST APIs",
                    "k8s": "Kubernetes",
                    "gcp": "GCP",
                    "aws": "AWS",
                    "ci/cd": "CI/CD",
                }.get(token, token.title() if token.islower() else token)
                seen.add(token)
                # Also mark aliases as seen
                for a in skill_aliases(token):
                    seen.add(a)
                found.append(display)
    return found
