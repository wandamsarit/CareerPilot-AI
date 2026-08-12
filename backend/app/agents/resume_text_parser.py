"""Deterministic résumé parser used when the LLM is unavailable or incomplete.

The guiding rule is that no content from the source may be lost: sections that
do not map onto a dedicated field are preserved verbatim in
``additional_sections`` rather than dropped.
"""

from __future__ import annotations

import re

from app.agents.schemas import (
    ParsedCertification,
    ParsedEducation,
    ParsedExperience,
    ParsedProject,
    ParsedResume,
    ParsedSection,
)

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "about me",
        "about",
        "profile",
        "summary",
        "professional summary",
        "personal summary",
        "objective",
        "career objective",
        "אודות",
        "על עצמי",
        "תקציר",
        "פרופיל",
    ),
    "skills": (
        "skills",
        "technical skills",
        "core skills",
        "technologies",
        "tech stack",
        "competencies",
        "כישורים",
        "מיומנויות",
        "טכנולוגיות",
    ),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "employment history",
        "work history",
        "career history",
        "ניסיון",
        "ניסיון תעסוקתי",
        "ניסיון מקצועי",
        "תעסוקה",
    ),
    "education": (
        "education",
        "academic background",
        "academic education",
        "השכלה",
        "לימודים",
    ),
    "projects": (
        "projects",
        "personal projects",
        "selected projects",
        "side projects",
        "portfolio",
        "פרויקטים",
        "פרוייקטים",
    ),
    "languages": ("languages", "language skills", "שפות"),
    "certifications": (
        "certifications",
        "certificates",
        "certification",
        "courses",
        "licenses",
        "licenses & certifications",
        "תעודות",
        "הסמכות",
        "קורסים",
    ),
}

_HEADER_LOOKUP = {
    alias: field for field, aliases in SECTION_ALIASES.items() for alias in aliases
}

_DATE_RANGE = re.compile(
    r"(?:(?:19|20)\d{2})\s*(?:[-–—]|to|until|עד)\s*(?:(?:19|20)\d{2}|present|current|today|now|היום|כיום)",
    re.IGNORECASE,
)
_YEAR_PAREN = re.compile(r"\(\s*((?:19|20)\d{2})(?:\s*[-–—]\s*((?:19|20)\d{2}|present|current))?\s*\)", re.IGNORECASE)
_BULLET = re.compile(r"^[\u2022\u25cf\u25aa\u00b7*\-–—]\s*")
_BULLET_GLYPH = re.compile(r"^[\u2022\u25cf\u25aa\u00b7*]\s*")
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.\w+")
_PHONE = re.compile(r"(?:\+\d{1,3}[\s-]?)?(?:\(?0\d{1,2}\)?[\s-]?)?\d{3}[\s-]?\d{4}")
_LINKEDIN = re.compile(r"(?:https?://)?(?:[\w-]+\.)?linkedin\.com/\S+", re.IGNORECASE)
_GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/\S+", re.IGNORECASE)
_URL = re.compile(r"https?://\S+", re.IGNORECASE)
_HEBREW = re.compile(r"[\u0590-\u05FF]")


def _strip_bullet(line: str) -> str:
    return _BULLET.sub("", line).strip()


def _join_wrapped(lines: list[str]) -> str:
    """Join PDF-wrapped lines back into a paragraph."""
    text = " ".join(line.strip() for line in lines if line.strip())
    text = re.sub(r"\s{2,}", " ", text)
    # A word split across lines keeps its hyphen glued: "real- world" -> "real-world"
    return re.sub(r"(\w)-\s+(\w)", r"\1-\2", text).strip()


def _is_contact_line(line: str) -> bool:
    """A trailing contact strip is already captured in personal_info."""
    text = line.strip()
    if not (_EMAIL.search(text) or _LINKEDIN.search(text) or _GITHUB.search(text)):
        return False
    remainder = _URL.sub("", _EMAIL.sub("", text))
    remainder = _LINKEDIN.sub("", _GITHUB.sub("", remainder))
    remainder = _PHONE.sub("", remainder)
    return len(re.sub(r"[^\w]", "", remainder)) < 10


def _is_header(line: str) -> bool:
    text = line.strip().strip(":").strip()
    if not text or len(text) > 45:
        return False
    if _BULLET_GLYPH.match(text):
        return False
    if _EMAIL.search(text) or _URL.search(text):
        return False
    if text.lower().lstrip("&").strip() in _HEADER_LOOKUP:
        return True
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 3:
        return False
    if _HEBREW.search(text):
        # Hebrew has no letter case, so only known headings count.
        return False
    if any(c.isdigit() for c in text):
        return False
    return sum(1 for c in letters if c.isupper()) / len(letters) >= 0.85


def _canonical_field(title: str) -> str | None:
    key = title.lower().strip().strip(":").lstrip("&").strip()
    if key in _HEADER_LOOKUP:
        return _HEADER_LOOKUP[key]
    for alias, field in _HEADER_LOOKUP.items():
        if key.startswith(alias) or alias in key:
            return field
    return None


def _split_sections(lines: list[str]) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """Return the preamble lines plus (heading, body) pairs in document order."""
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    current: tuple[str, list[str]] | None = None

    for line in lines:
        if _is_header(line):
            title = line.strip().strip(":").strip()
            # PDF layouts often break one heading over two lines ("VOLUNTEERING"
            # / "&ACTIVITIES"); an empty previous section means it continues.
            if current and not current[1]:
                current = (f"{current[0]} {title}".strip(), [])
                sections[-1] = current
                continue
            current = (title, [])
            sections.append(current)
            continue
        if current is None:
            preamble.append(line)
        else:
            current[1].append(line)
    return preamble, sections


def _parse_personal_info(preamble: list[str], full_text: str) -> dict[str, str]:
    info: dict[str, str] = {}
    if m := _EMAIL.search(full_text):
        info["email"] = m.group(0)
    if m := _LINKEDIN.search(full_text):
        info["linkedin"] = m.group(0).rstrip(".,;")
    if m := _GITHUB.search(full_text):
        info["github"] = m.group(0).rstrip(".,;")
    contact_zone = "\n".join(preamble) + "\n" + "\n".join(full_text.splitlines()[-12:])
    contact_zone = re.sub(r"(?<=\d)\s*-\s*(?=\d)", "-", contact_zone)
    contact_zone = re.sub(r"(?<=\d)\s+(?=\d)", "", contact_zone)
    for m in _PHONE.finditer(contact_zone):
        candidate = m.group(0).strip()
        if sum(c.isdigit() for c in candidate) >= 9:
            info["phone"] = candidate
            break

    for line in preamble:
        text = line.strip()
        if not text or _EMAIL.search(text) or _URL.search(text):
            continue
        if any(c.isdigit() for c in text):
            continue
        if 1 <= len(text.split()) <= 4:
            info["full_name"] = text
            break
    return info


def _parse_skills(body: list[str]) -> list[str]:
    # Bullets are kept as separators: a bullet group wrapped over several lines
    # would otherwise glue its last skill to the next group's first one.
    blob = " ".join(_BULLET.sub("\u2022 ", line.strip()) for line in body)
    blob = re.sub(r"\s{2,}", " ", blob)
    parts = re.split(r"[\u2022,;|·]+", blob)
    skills: list[str] = []
    for part in parts:
        item = part.strip(" .-–—\t")
        if 1 < len(item) <= 45:
            skills.append(item)
    return list(dict.fromkeys(skills))


def _parse_languages(body: list[str]) -> list[str]:
    out: list[str] = []
    for line in body:
        for chunk in re.split(r"[\u2022,;|]+", _strip_bullet(line)):
            item = chunk.strip(" .\t")
            if item:
                out.append(item)
    return list(dict.fromkeys(out))


def _parse_education(body: list[str]) -> list[ParsedEducation]:
    entries: list[ParsedEducation] = []
    buffer: list[str] = []

    def flush() -> None:
        if not buffer:
            return
        text = _join_wrapped(buffer)
        buffer.clear()
        if not text:
            return
        start = end = ""
        if m := _YEAR_PAREN.search(text):
            start, end = m.group(1), (m.group(2) or "")
            if not end:
                start, end = "", m.group(1)
            text = text.replace(m.group(0), "").strip(" ,-–—")
        degree = field = institution = ""
        if "," in text:
            head, _, tail = text.partition(",")
            degree, institution = head.strip(), tail.strip()
        elif re.search(r"\s[-–—]\s", text):
            head, tail = re.split(r"\s[-–—]\s", text, maxsplit=1)
            institution, degree = head.strip(), tail.strip()
        else:
            institution = text
        if m := re.match(r"(.+?)\s+in\s+(.+)", degree, flags=re.IGNORECASE):
            degree, field = m.group(1).strip(), m.group(2).strip()
        entries.append(
            ParsedEducation(
                institution=institution,
                degree=degree,
                field=field,
                start_date=start,
                end_date=end,
            )
        )

    for line in body:
        buffer.append(_strip_bullet(line))
        if _YEAR_PAREN.search(line) or _DATE_RANGE.search(line):
            flush()
    flush()
    return entries


def _parse_projects(body: list[str]) -> list[ParsedProject]:
    projects: list[ParsedProject] = []
    current: dict[str, object] | None = None

    def flush() -> None:
        nonlocal current
        if current is None:
            return
        desc = _join_wrapped(list(current["desc"]))  # type: ignore[arg-type]
        url = ""
        if m := _URL.search(desc):
            url = m.group(0).rstrip(".,;")
        projects.append(
            ParsedProject(
                name=str(current["name"]).strip(" -–—|"),
                description=desc,
                technologies=list(current["techs"]),  # type: ignore[arg-type]
                url=url,
            )
        )
        current = None

    for raw in body:
        line = _strip_bullet(raw)
        if not line:
            continue
        pipe = line.find("|")
        dash = re.search(r"\s[–—]\s|\s-\s", line)
        if pipe > 0 and pipe <= 80:
            flush()
            name, _, tail = line.partition("|")
            techs = [t.strip() for t in re.split(r"[,/;]+", tail) if t.strip()]
            current = {"name": name, "techs": techs, "desc": []}
            continue
        if dash and dash.start() <= 60 and current is not None:
            flush()
        if dash and dash.start() <= 60 and current is None:
            name = line[: dash.start()]
            current = {"name": name, "techs": [], "desc": [line[dash.end() :]]}
            continue
        if current is None:
            current = {"name": line, "techs": [], "desc": []}
            continue
        current["desc"].append(line)  # type: ignore[union-attr]
    flush()
    return [p for p in projects if p.name]


def _parse_experience(body: list[str]) -> list[ParsedExperience]:
    entries: list[ParsedExperience] = []
    current: ParsedExperience | None = None
    desc_lines: list[str] = []

    def flush() -> None:
        nonlocal current, desc_lines
        if current is not None:
            current.description = _join_wrapped(desc_lines)
            entries.append(current)
        current = None
        desc_lines = []

    for raw in body:
        line = raw.strip()
        if not line:
            continue
        date_match = _DATE_RANGE.search(line) or _YEAR_PAREN.search(line)
        if date_match and not _BULLET.match(raw):
            flush()
            start, end = "", ""
            if range_m := _DATE_RANGE.search(line):
                parts = re.split(r"\s*(?:[-–—]|to|until|עד)\s*", range_m.group(0))
                start, end = parts[0].strip(), parts[-1].strip()
            elif year_m := _YEAR_PAREN.search(line):
                start, end = year_m.group(1), (year_m.group(2) or "")
            header = line.replace(date_match.group(0), "").strip(" ,|()-–—")
            company = title = ""
            if re.search(r"\s[|,–—]\s|\s-\s|\bat\b", header):
                first, rest = re.split(r"\s[|,–—]\s|\s-\s|\s+at\s+", header, maxsplit=1)
                title, company = first.strip(), rest.strip()
            else:
                company = header
            current = ParsedExperience(
                company=company, title=title, start_date=start, end_date=end
            )
            continue
        if current is None:
            continue
        if _BULLET.match(raw):
            current.achievements.append(_strip_bullet(raw))
        else:
            desc_lines.append(line)
    flush()
    return entries


def _parse_certifications(body: list[str]) -> list[ParsedCertification]:
    out: list[ParsedCertification] = []
    for raw in body:
        line = _strip_bullet(raw)
        if not line:
            continue
        date = ""
        if m := _YEAR_PAREN.search(line):
            date = m.group(1)
            line = line.replace(m.group(0), "").strip(" ,-–—")
        name, issuer = line, ""
        if "," in line:
            head, _, tail = line.partition(",")
            name, issuer = head.strip(), tail.strip()
        elif re.search(r"\s[-–—]\s", line):
            head, tail = re.split(r"\s[-–—]\s", line, maxsplit=1)
            name, issuer = head.strip(), tail.strip()
        if name:
            out.append(ParsedCertification(name=name, issuer=issuer, date=date))
    return out


def parse_resume_text(text: str) -> ParsedResume:
    """Best-effort structured parse that never discards a section."""
    lines = [ln.rstrip() for ln in (text or "").splitlines()]
    non_empty = [ln for ln in lines if ln.strip() and not _is_contact_line(ln)]
    preamble, sections = _split_sections(non_empty)

    resume = ParsedResume(personal_info=_parse_personal_info(preamble, text or ""))
    seen_fields: set[str] = set()

    for title, body in sections:
        if not body:
            continue
        field = _canonical_field(title)
        if field is None or field in seen_fields:
            resume.additional_sections.append(
                ParsedSection(title=title, content=[_strip_bullet(b) for b in body])
            )
            continue
        seen_fields.add(field)
        if field == "summary":
            resume.summary = _join_wrapped(body)
        elif field == "skills":
            resume.skills = _parse_skills(body)
        elif field == "languages":
            resume.languages = _parse_languages(body)
        elif field == "education":
            resume.education = _parse_education(body)
        elif field == "projects":
            resume.projects = _parse_projects(body)
        elif field == "experience":
            resume.experience = _parse_experience(body)
        elif field == "certifications":
            resume.certifications = _parse_certifications(body)

    if not resume.summary and preamble:
        tail = [ln for ln in preamble[1:] if not _EMAIL.search(ln) and not _URL.search(ln)]
        resume.summary = _join_wrapped(tail)
    return resume
