"""Resume Tailoring Agent — evidence-grounded, never invents experience.

Phases:
  A Understand the job
  B Inventory candidate evidence
  C Resolve gaps (ask before adding)
  D Draft tailored resume (tailorable sections only)
  E Self-audit every claim
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.agents.evidence import EvidenceAgent
from app.agents.schemas import (
    EvidenceClaim,
    JobFitItem,
    LLMTailorDraft,
    MatchImprovement,
    ParsedCertification,
    ParsedEducation,
    ParsedExperience,
    ParsedJob,
    ParsedProject,
    ParsedResume,
    ParsedSection,
    PendingQuestion,
    SectionDifference,
    SuggestedResumeGap,
    TAILOR_PHRASE_PROMPT,
    TAILOR_PHRASE_SYSTEM,
    TAILOR_TASK_PROMPT,
    TailoredExperience,
    TailoredProject,
    TailoredResumeContent,
    TailoredResumeOutput,
    TailoredSkill,
    format_tailor_task_prompt,
)
from app.infrastructure.documents import normalize_skill, skill_aliases, skills_match
from app.infrastructure.openai_client import OpenAIClient

# GitHub repositories are extra evidence, not résumé content, so only the most
# relevant few are appended after the candidate's own projects.
GITHUB_PROJECT_SUPPLEMENT_LIMIT = 3

_SOFT_TRAIT_TERMS = (
    "independently learn", "learn new technolog", "analytical thinking",
    "curiosity", "desire to grow",
)


def _is_soft_trait(text: str) -> bool:
    lower = normalize_skill(text)
    return any(term in lower for term in _SOFT_TRAIT_TERMS)


def _contains_excluded(text: str, excluded: list[str]) -> bool:
    lower = text.lower()
    return any(ex.lower() in lower for ex in excluded if ex.strip())


def _filter_excluded(items: list[str], excluded: list[str]) -> list[str]:
    return [i for i in items if not _contains_excluded(i, excluded)]


def _canonical_skill_name(name: str, pool: list[str]) -> str:
    """Prefer the exact evidenced spelling from the candidate pool."""
    aliases = skill_aliases(name)
    for p in pool:
        if skill_aliases(p) & aliases:
            return p
    return name


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zA-Z0-9+#./-]{2,}", text.lower())}


def _text_grounded(candidate: str, sources: list[str], allowed_skills: list[str]) -> bool:
    """Heuristic: rewritten text must not introduce unknown tech tokens."""
    known = set()
    for s in sources:
        known |= _tokenize(s)
    for skill in allowed_skills:
        known |= skill_aliases(skill)
        known |= _tokenize(skill)

    # Common stopwords / verbs that are fine in bullets
    stop = {
        "the", "and", "for", "with", "from", "into", "using", "built", "build",
        "developed", "designed", "implemented", "created", "managed", "led",
        "improved", "optimized", "deployed", "maintained", "collaborated",
        "team", "service", "services", "api", "apis", "data", "system",
        "systems", "application", "applications", "project", "projects",
        "role", "based", "across", "within", "including", "via", "over",
        "years", "year", "experience", "production", "code", "feature",
        "features", "user", "users", "platform", "backend", "frontend",
        "full", "stack", "engineer", "engineering", "software", "senior",
        "junior", "mid", "strong", "focus", "focused", "relevant", "job",
    }
    unknown = []
    for token in _tokenize(candidate):
        if token in stop or len(token) <= 2:
            continue
        if any(token in k or k in token for k in known):
            continue
        # Allow tokens that appear as substrings of allowed skill names
        if skills_match(allowed_skills, token):
            continue
        unknown.append(token)
    # Permit mild unknown language; block if many novel tech-looking tokens
    techish = [u for u in unknown if any(c.isupper() for c in u) or u in {
        "kubernetes", "k8s", "terraform", "ansible", "kafka", "spark",
        "hadoop", "mongodb", "cassandra", "graphql", "grpc", "scala",
        "golang", "rust", "swift", "kotlin", "azure", "gcp", "lambda",
    }]
    return len(techish) == 0


class ResumeTailoringAgent(BaseAgent):
    name = "resume_tailoring"

    def __init__(
        self,
        openai: OpenAIClient | None = None,
        evidence: EvidenceAgent | None = None,
    ) -> None:
        super().__init__()
        self.openai = openai
        self.evidence = evidence or EvidenceAgent()

    async def run(self, ctx: AgentContext, **kwargs: Any) -> AgentResult:
        try:
            output = await self.tailor(
                language=kwargs.get("language", "en"),
                job=kwargs["job"],
                resume=kwargs["resume"],
                profile_skills=kwargs.get("profile_skills") or [],
                projects=kwargs.get("projects") or [],
                github_repos=kwargs.get("github_repos") or [],
                confirmed_facts=kwargs.get("confirmed_facts") or [],
                exclude_terms=kwargs.get("exclude_terms") or [],
                add_claims=kwargs.get("add_claims") or [],
                user_answers=kwargs.get("user_answers") or {},
                revision_notes=kwargs.get("revision_notes") or "",
            )
            return AgentResult(
                success=True,
                data={"tailored": output.model_dump()},
                audit=[
                    {
                        "action": "resume_tailor",
                        "ai_model": (
                            self.openai.model
                            if self.openai and self.openai.available
                            else "deterministic"
                        ),
                        "evidence_source": "mixed",
                        "status": output.status,
                    }
                ],
            )
        except KeyError as exc:
            return AgentResult(success=False, errors=[f"Missing required input: {exc}"])
        except Exception as exc:
            self.log.exception("tailoring_failed")
            return AgentResult(success=False, errors=[str(exc)])

    async def tailor(
        self,
        *,
        language: str,
        job: dict[str, Any] | ParsedJob,
        resume: dict[str, Any] | ParsedResume,
        profile_skills: list[dict[str, Any]] | list[str],
        projects: list[dict[str, Any]],
        github_repos: list[dict[str, Any]],
        confirmed_facts: list[str],
        exclude_terms: list[str] | None = None,
        add_claims: list[str] | None = None,
        user_answers: dict[str, str] | None = None,
        revision_notes: str = "",
        user_instructions: str = "",
        base_language: str | None = None,
        profile_skills_raw: list[dict[str, Any]] | None = None,
        projects_raw: list[dict[str, Any]] | None = None,
        github_repos_raw: list[dict[str, Any]] | None = None,
    ) -> TailoredResumeOutput:
        exclude_terms = list(exclude_terms or [])
        add_claims = list(add_claims or [])
        user_answers = dict(user_answers or {})
        user_instructions = (user_instructions or revision_notes or "").strip()
        base_language = (base_language or language).lower()

        # Honor removals immediately from revision notes / answers
        exclude_terms.extend(self._extract_exclusions(user_instructions, user_answers))
        exclude_terms = list(dict.fromkeys(ex.strip() for ex in exclude_terms if ex.strip()))

        job_m = ParsedJob.model_validate(job) if isinstance(job, dict) else job
        resume_m = (
            ParsedResume.model_validate(resume) if isinstance(resume, dict) else resume
        )

        # Keep raw packs for the exact task prompt template
        skills_for_prompt = profile_skills_raw if profile_skills_raw is not None else profile_skills
        projects_for_prompt = projects_raw if projects_raw is not None else projects
        repos_for_prompt = github_repos_raw if github_repos_raw is not None else github_repos

        task_prompt = format_tailor_task_prompt(
            job_title=job_m.title,
            job_company=job_m.company,
            job_location=job_m.location,
            job_seniority=job_m.seniority,
            required_skills=job_m.required_skills,
            preferred_skills=job_m.preferred_skills,
            responsibilities=job_m.responsibilities,
            keywords=list(job_m.keywords) + list(job_m.technologies),
            job_description=job_m.description,
            parsed_resume=resume_m.model_dump(),
            profile_skills=skills_for_prompt,
            projects=projects_for_prompt,
            github_repos=repos_for_prompt,
            confirmed_facts=confirmed_facts,
            output_language=language,
            base_language=base_language,
            user_instructions=user_instructions,
            clarification_answers=user_answers,
        )
        self.log.info(
            "tailor_task_prompt_ready",
            chars=len(task_prompt),
            language=language,
            has_answers=bool(user_answers),
        )

        # Phase B — inventory evidence
        evidenced_skills, skill_meta = self._inventory_skills(
            resume_m, profile_skills, github_repos, confirmed_facts, exclude_terms
        )
        project_pool = self._inventory_projects(
            resume_m, projects, github_repos, exclude_terms
        )

        # Apply confirmed user answers as confirmation evidence
        for qid, answer in user_answers.items():
            confirmed = self._parse_confirmation(answer)
            if confirmed is True:
                # Extract related claim from answer or prior gap topic
                claim = self._claim_from_answer(answer, qid)
                if claim and not _contains_excluded(claim, exclude_terms):
                    if not skills_match(evidenced_skills, claim):
                        evidenced_skills.append(claim)
                        skill_meta[normalize_skill(claim)] = {
                            "name": claim,
                            "evidence_source": "user_confirmation",
                            "evidence_ref": f"user_answer:{qid}",
                        }
                    confirmed_facts = list(confirmed_facts) + [claim]

        # Explicit add_claims must pass evidence check (resume/github/confirmation)
        for claim in add_claims:
            if _contains_excluded(claim, exclude_terms):
                continue
            verified = await self.evidence.run(
                AgentContext(),
                claim=claim,
                resume_skills=evidenced_skills,
                github_technologies=self._github_techs(github_repos),
                confirmed_facts=confirmed_facts,
            )
            if verified.data.get("allowed"):
                canon = _canonical_skill_name(claim, evidenced_skills)
                if not skills_match(evidenced_skills, claim):
                    evidenced_skills.append(canon)
                skill_meta[normalize_skill(claim)] = {
                    "name": canon,
                    "evidence_source": verified.data["evidence_source"],
                    "evidence_ref": verified.data.get("evidence_ref")
                    or verified.data.get("evidence_source", ""),
                }
            # else: will become pending question in Phase C

        # Phase A — job fit map
        job_fit_map = self._build_job_fit_map(
            job_m, evidenced_skills, project_pool, resume_m
        )

        # Phase C — gaps → questions (do not invent)
        pending, gaps, clarification = await self._resolve_gaps(
            ctx=AgentContext(),
            job_fit_map=job_fit_map,
            evidenced_skills=evidenced_skills,
            github_repos=github_repos,
            confirmed_facts=confirmed_facts,
            add_claims=add_claims,
            exclude_terms=exclude_terms,
            user_answers=user_answers,
        )

        unanswered = [q for q in pending if q.id not in user_answers]

        # Protocol: unanswered pending questions → questions only, no draft
        if unanswered:
            primary = clarification if clarification and clarification.id in {
                q.id for q in unanswered
            } else unanswered[0]
            return TailoredResumeOutput(
                status="needs_clarification",
                language=language,
                resume=TailoredResumeContent(),
                job_fit_map=job_fit_map,
                evidence_audit=[],
                pending_questions=unanswered,
                suggested_resume_gaps=gaps,
                match_improvements=[],
                differences=[],
                clarification_question=primary,
                excluded_terms=exclude_terms,
                notes_to_user=(
                    "Evidence gaps block a stronger tailored draft. "
                    "Answer the pending questions (yes/no + where, if yes). "
                    "Nothing unverified was added to the resume."
                ),
            )

        # Refresh task prompt with any newly confirmed facts before drafting
        task_prompt = format_tailor_task_prompt(
            job_title=job_m.title,
            job_company=job_m.company,
            job_location=job_m.location,
            job_seniority=job_m.seniority,
            required_skills=job_m.required_skills,
            preferred_skills=job_m.preferred_skills,
            responsibilities=job_m.responsibilities,
            keywords=list(job_m.keywords) + list(job_m.technologies),
            job_description=job_m.description,
            parsed_resume=resume_m.model_dump(),
            profile_skills=skills_for_prompt,
            projects=projects_for_prompt,
            github_repos=repos_for_prompt,
            confirmed_facts=confirmed_facts,
            output_language=language,
            base_language=base_language,
            user_instructions=user_instructions,
            clarification_answers=user_answers,
        )

        # Phase D — draft only when gaps are resolved or none remain
        draft = await self._draft(
            language=language,
            job=job_m,
            resume=resume_m,
            evidenced_skills=evidenced_skills,
            skill_meta=skill_meta,
            project_pool=project_pool,
            exclude_terms=exclude_terms,
            revision_notes=user_instructions,
            task_prompt=task_prompt,
        )

        # Phase E — self-audit
        draft = self._self_audit(draft, evidenced_skills, skill_meta, exclude_terms)

        differences = self._compute_differences(resume_m, draft)
        match_improvements = self._match_improvements(job_fit_map, draft)

        notes = (
            "Draft ready — uses only verified evidence. "
            "Every skill and claim cites evidence_source."
        )
        if exclude_terms:
            notes += f" Excluded terms honored: {', '.join(exclude_terms)}."
        if gaps:
            notes += (
                f" Optional preferred gaps remain informational only "
                f"({len(gaps)} suggested)."
            )

        return TailoredResumeOutput(
            status="draft_ready",
            language=language,
            resume=draft,
            job_fit_map=job_fit_map,
            evidence_audit=self._flatten_audit(draft),
            pending_questions=[],
            suggested_resume_gaps=gaps,
            match_improvements=match_improvements,
            differences=differences,
            clarification_question=None,
            excluded_terms=exclude_terms,
            notes_to_user=notes,
        )

    # ── Phase helpers ─────────────────────────────────────────────────────────

    def _inventory_skills(
        self,
        resume: ParsedResume,
        profile_skills: list[dict[str, Any]] | list[str],
        github_repos: list[dict[str, Any]],
        confirmed_facts: list[str],
        exclude_terms: list[str],
    ) -> tuple[list[str], dict[str, dict[str, str]]]:
        meta: dict[str, dict[str, str]] = {}
        names: list[str] = []

        def add(name: str, source: str, ref: str) -> None:
            if not name or _contains_excluded(name, exclude_terms):
                return
            key = normalize_skill(name)
            if key in meta:
                return
            names.append(name)
            meta[key] = {
                "name": name,
                "evidence_source": source,
                "evidence_ref": ref,
            }

        for s in resume.skills:
            add(s, "resume", "parsed_resume.skills")

        for item in profile_skills:
            if isinstance(item, str):
                add(item, "resume", "profile.skills")
            else:
                add(
                    str(item.get("name", "")),
                    str(item.get("evidence_source") or "resume"),
                    str(item.get("evidence_ref") or "profile.skills"),
                )

        for repo in github_repos:
            for tech in list(repo.get("technologies") or []) + list(
                repo.get("frameworks") or []
            ) + list(repo.get("libraries") or []):
                add(str(tech), "github", f"repo:{repo.get('full_name') or repo.get('name')}")
            lang = repo.get("language")
            if lang:
                add(str(lang), "github", f"repo:{repo.get('full_name') or repo.get('name')}")

        for fact in confirmed_facts:
            add(fact, "user_confirmation", "confirmed_facts")

        for exp in resume.experience:
            for tech in exp.technologies:
                add(tech, "resume", f"experience:{exp.company}")

        for proj in resume.projects:
            for tech in proj.technologies:
                add(tech, "resume", f"project:{proj.name}")

        return names, meta

    def _inventory_projects(
        self,
        resume: ParsedResume,
        projects: list[dict[str, Any]],
        github_repos: list[dict[str, Any]],
        exclude_terms: list[str],
    ) -> list[dict[str, Any]]:
        pool: list[dict[str, Any]] = []
        seen: set[str] = set()

        def push(item: dict[str, Any]) -> None:
            name = (item.get("name") or "").strip()
            if not name or name.lower() in seen:
                return
            if _contains_excluded(name, exclude_terms):
                return
            if _contains_excluded(item.get("description") or "", exclude_terms):
                item = {**item, "description": ""}
            seen.add(name.lower())
            pool.append(item)

        for p in resume.projects:
            push(
                {
                    "name": p.name,
                    "description": p.description,
                    "technologies": list(p.technologies or []),
                    "url": p.url,
                    "source": "resume",
                    "bullets": [],
                }
            )
        for p in projects:
            push(
                {
                    "name": p.get("name", ""),
                    "description": p.get("description") or "",
                    "technologies": list(p.get("technologies") or []),
                    "url": p.get("url") or "",
                    "source": p.get("evidence_source") or "resume",
                    "bullets": [],
                }
            )
        for repo in github_repos:
            techs = list(
                dict.fromkeys(
                    ([repo.get("language")] if repo.get("language") else [])
                    + list(repo.get("technologies") or [])
                    + list(repo.get("topics") or [])
                )
            )
            push(
                {
                    "name": repo.get("name") or "",
                    "description": repo.get("description")
                    or repo.get("readme_excerpt")
                    or "",
                    "technologies": [t for t in techs if t],
                    "url": repo.get("html_url") or "",
                    "source": "github",
                    "bullets": [],
                }
            )
        return pool

    def _github_techs(self, github_repos: list[dict[str, Any]]) -> list[str]:
        techs: list[str] = []
        for repo in github_repos:
            if repo.get("language"):
                techs.append(str(repo["language"]))
            techs.extend(str(t) for t in (repo.get("technologies") or []))
            techs.extend(str(t) for t in (repo.get("topics") or []))
        return techs

    def _build_job_fit_map(
        self,
        job: ParsedJob,
        evidenced_skills: list[str],
        projects: list[dict[str, Any]],
        resume: ParsedResume,
    ) -> list[JobFitItem]:
        items: list[JobFitItem] = []
        project_techs = []
        for p in projects:
            project_techs.extend(p.get("technologies") or [])

        def covered_item(
            req: str,
            category: str,
            *,
            section: str,
            evidence_ref: str,
            notes: str = "",
        ) -> JobFitItem:
            return JobFitItem(
                requirement=req,
                category=category,
                status="covered",
                evidence=[
                    EvidenceClaim(
                        claim=req,
                        evidence_source="resume",
                        evidence_ref=evidence_ref,
                        section=section,
                    )
                ],
                notes=notes,
            )

        def classify(req: str, category: str) -> JobFitItem:
            evidence: list[EvidenceClaim] = []
            lower = normalize_skill(req)

            # Requirements can be evidenced by structured resume sections, not
            # only by the flat skill list.
            if any(token in lower for token in ("degree", "bachelor", "b.sc", "bsc")):
                if resume.education:
                    return covered_item(
                        req, category, section="education", evidence_ref="education"
                    )
            if any(
                token in lower
                for token in ("personal project", "academic", "freelance", "volunteer project")
            ) and projects:
                return covered_item(
                    req, category, section="projects", evidence_ref="projects"
                )
            if "api" in lower and any(
                "api" in normalize_skill(skill)
                for skill in list(evidenced_skills) + project_techs
            ):
                return covered_item(
                    req, category, section="projects", evidence_ref="api_project"
                )
            if skills_match(evidenced_skills, req):
                matched = _canonical_skill_name(req, evidenced_skills)
                evidence.append(
                    EvidenceClaim(
                        claim=matched,
                        evidence_source="resume",
                        evidence_ref="skills",
                        section="skills",
                    )
                )
                return JobFitItem(
                    requirement=req,
                    category=category,
                    status="covered",
                    evidence=evidence,
                )
            if skills_match(project_techs, req):
                return JobFitItem(
                    requirement=req,
                    category=category,
                    status="partial",
                    evidence=[
                        EvidenceClaim(
                            claim=req,
                            evidence_source="github" if any(
                                skills_match(p.get("technologies") or [], req)
                                and p.get("source") == "github"
                                for p in projects
                            )
                            else "resume",
                            evidence_ref="projects",
                            section="projects",
                        )
                    ],
                    notes="Present in projects but not listed as a top skill",
                )
            # Partial if mentioned in experience text
            exp_text = " ".join(
                " ".join([e.description, *e.achievements, *e.technologies])
                for e in resume.experience
            )
            if skills_match([exp_text], req) or normalize_skill(req) in normalize_skill(
                exp_text
            ):
                return JobFitItem(
                    requirement=req,
                    category=category,
                    status="partial",
                    evidence=[
                        EvidenceClaim(
                            claim=req,
                            evidence_source="resume",
                            evidence_ref="experience",
                            section="experience",
                        )
                    ],
                    notes="Mentioned in experience text",
                )
            return JobFitItem(
                requirement=req, category=category, status="gap", evidence=[]
            )

        seen: set[str] = set()
        for req in job.required_skills:
            key = normalize_skill(req)
            if key in seen:
                continue
            seen.add(key)
            items.append(classify(req, "skill"))
        for req in job.preferred_skills:
            key = normalize_skill(req)
            if key in seen:
                continue
            seen.add(key)
            items.append(classify(req, "preferred"))
        for req in job.technologies + job.keywords:
            key = normalize_skill(req)
            if key in seen or len(req) < 2:
                continue
            seen.add(key)
            items.append(classify(req, "technology"))
        return items

    async def _resolve_gaps(
        self,
        *,
        ctx: AgentContext,
        job_fit_map: list[JobFitItem],
        evidenced_skills: list[str],
        github_repos: list[dict[str, Any]],
        confirmed_facts: list[str],
        add_claims: list[str],
        exclude_terms: list[str],
        user_answers: dict[str, str],
    ) -> tuple[list[PendingQuestion], list[SuggestedResumeGap], PendingQuestion | None]:
        pending: list[PendingQuestion] = []
        gaps: list[SuggestedResumeGap] = []
        clarification: PendingQuestion | None = None

        # Clarification is reserved for missing mandatory requirements. Role
        # technologies and preferred skills may inform suggestions, but they
        # must not block tailoring or ask the user repetitive questions.
        gap_items = [
            i for i in job_fit_map if i.status == "gap" and i.category == "skill"
        ][:8]
        preferred_gaps: list[JobFitItem] = []

        for item in gap_items + preferred_gaps:
            req = item.requirement
            if _contains_excluded(req, exclude_terms):
                continue
            qid = f"gap_{normalize_skill(req).replace(' ', '_')}"
            if qid in user_answers:
                continue

            # Nearby evidence hint (e.g. Docker present, K8s missing)
            related = ""
            for skill in evidenced_skills:
                if skill.lower()[:3] == req.lower()[:3] and not skills_match(
                    [skill], req
                ):
                    related = skill
                    break

            soft_requirement = any(
                token in normalize_skill(req)
                for token in (
                    "independently learn", "learn new technolog", "analytical thinking",
                    "curiosity", "desire to grow",
                )
            )
            if soft_requirement:
                question = (
                    f"The job explicitly requires {req}, but I cannot verify it from "
                    "your evidence. Does this describe you? If yes, give one short "
                    "example from work, studies, or a project that I can cite honestly."
                )
            elif item.category == "preferred":
                question = (
                    f"The job lists {req} as preferred. I cannot verify it from your "
                    f"evidence. Have you used {req}? If yes, where?"
                )
            elif related:
                question = (
                    f"The job requires {req}. I see {related} in your evidence but not "
                    f"{req}. Have you used {req}? If yes, where (resume role, project, "
                    f"or GitHub repo)?"
                )
            else:
                gh_hint = None
                for repo in github_repos:
                    blob = " ".join(
                        [
                            str(repo.get("name") or ""),
                            str(repo.get("description") or ""),
                            " ".join(repo.get("topics") or []),
                        ]
                    )
                    if normalize_skill(req) in normalize_skill(blob):
                        gh_hint = repo.get("full_name") or repo.get("name")
                        break
                if gh_hint:
                    question = (
                        f"Your GitHub shows repo {gh_hint} that may relate to {req}. "
                        f"Should I highlight this project for this role? "
                        f"Confirm only if {req} is truly part of your experience."
                    )
                else:
                    question = (
                        f"The job requires {req}, which I cannot verify from your "
                        f"resume or GitHub. Have you used {req}? If yes, where should "
                        f"I cite the evidence?"
                    )

            gaps.append(
                SuggestedResumeGap(
                    requirement=req,
                    why_it_helps=f"Confirming {req} would strengthen job alignment",
                    ask_user=question,
                )
            )

            # Preferred gaps are informational only — do not block draft
            if item.category == "preferred":
                continue

            pq = PendingQuestion(
                id=qid,
                topic=req,
                question=question,
                related_requirement=req,
                suggested_if_confirmed=f"Add {req} with user_confirmation evidence",
            )
            pending.append(pq)
            if clarification is None:
                clarification = pq

        # Unverified explicit add_claims
        for claim in add_claims:
            if skills_match(evidenced_skills, claim):
                continue
            if _contains_excluded(claim, exclude_terms):
                continue
            qid = f"add_{normalize_skill(claim).replace(' ', '_')}"
            if qid in user_answers:
                continue
            pq = PendingQuestion(
                id=qid,
                topic=claim,
                question=(
                    f"You asked to add '{claim}', but I found no resume/GitHub evidence. "
                    f"Can you confirm you have used {claim}, and where?"
                ),
                related_requirement=claim,
                suggested_if_confirmed=f"Add {claim} after confirmation",
            )
            pending.append(pq)
            if clarification is None:
                clarification = pq

        return pending, gaps, clarification

    async def _draft(
        self,
        *,
        language: str,
        job: ParsedJob,
        resume: ParsedResume,
        evidenced_skills: list[str],
        skill_meta: dict[str, dict[str, str]],
        project_pool: list[dict[str, Any]],
        exclude_terms: list[str],
        revision_notes: str,
        task_prompt: str = "",
    ) -> TailoredResumeContent:
        # Skills: job-relevant first, only evidenced, exact names
        job_terms = (
            list(job.required_skills)
            + list(job.preferred_skills)
            + list(job.technologies)
            + list(job.keywords)
        )

        def skill_rank(name: str) -> tuple[int, str]:
            for i, term in enumerate(job_terms):
                if skills_match([name], term):
                    return (i, name.lower())
            return (10_000, name.lower())

        ordered_skills = sorted(evidenced_skills, key=skill_rank)
        tailored_skills = [
            TailoredSkill(
                name=skill_meta.get(normalize_skill(s), {}).get("name", s),
                evidence_source=skill_meta.get(normalize_skill(s), {}).get(
                    "evidence_source", "resume"
                ),
                evidence_ref=skill_meta.get(normalize_skill(s), {}).get(
                    "evidence_ref", ""
                ),
            )
            for s in ordered_skills
            if not _contains_excluded(s, exclude_terms) and not _is_soft_trait(s)
        ]

        # Experience: immutable identity fields; reorder bullets by job relevance
        tailored_experience: list[TailoredExperience] = []
        for exp in resume.experience:
            bullets = _filter_excluded(list(exp.achievements or []), exclude_terms)
            bullets = sorted(
                bullets,
                key=lambda b: min(
                    (
                        i
                        for i, term in enumerate(job_terms)
                        if normalize_skill(term) in normalize_skill(b)
                    ),
                    default=10_000,
                ),
            )
            techs = [
                _canonical_skill_name(t, evidenced_skills)
                for t in (exp.technologies or [])
                if skills_match(evidenced_skills, t)
                and not _contains_excluded(t, exclude_terms)
            ]
            audit = [
                EvidenceClaim(
                    claim=b,
                    evidence_source="resume",
                    evidence_ref=f"experience:{exp.company}",
                    section="experience",
                )
                for b in bullets
            ]
            tailored_experience.append(
                TailoredExperience(
                    company=exp.company,
                    title=exp.title,
                    location=exp.location,
                    start_date=exp.start_date,
                    end_date=exp.end_date,
                    description=exp.description
                    if not _contains_excluded(exp.description, exclude_terms)
                    else "",
                    achievements=bullets,
                    technologies=techs,
                    evidence_audit=audit,
                )
            )

        # Projects: every project the candidate already wrote down is kept — only
        # the ordering changes. GitHub repos are supplements, so those are capped.
        def project_score(p: dict[str, Any]) -> int:
            return sum(
                1
                for term in job_terms
                if skills_match(p.get("technologies") or [], term)
                or normalize_skill(term) in normalize_skill(p.get("description") or "")
            )

        def by_relevance(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
            return sorted(items, key=lambda p: (-project_score(p), p.get("name") or ""))

        own_projects = by_relevance(
            [p for p in project_pool if (p.get("source") or "resume") != "github"]
        )
        github_projects = by_relevance(
            [p for p in project_pool if (p.get("source") or "resume") == "github"]
        )
        relevant_github = [p for p in github_projects if project_score(p) > 0]
        if not own_projects and not relevant_github:
            relevant_github = github_projects
        selected = own_projects + relevant_github[:GITHUB_PROJECT_SUPPLEMENT_LIMIT]

        tailored_projects: list[TailoredProject] = []
        for p in selected:
            techs = [
                _canonical_skill_name(t, evidenced_skills)
                for t in (p.get("technologies") or [])
                if not _contains_excluded(str(t), exclude_terms)
            ]
            # Keep only techs that are evidenced somewhere
            techs = [t for t in techs if skills_match(evidenced_skills, t) or t in (p.get("technologies") or [])]
            desc = p.get("description") or ""
            if _contains_excluded(desc, exclude_terms):
                desc = ""
            bullets = []
            if desc:
                # Split long description into outcome-ish sentences without inventing
                parts = [s.strip() for s in re.split(r"[.\n]", desc) if len(s.strip()) > 20]
                bullets = parts[:3]
            tailored_projects.append(
                TailoredProject(
                    name=p.get("name") or "",
                    description=desc,
                    bullets=bullets,
                    technologies=list(dict.fromkeys(techs)),
                    url=p.get("url") or "",
                    evidence_audit=[
                        EvidenceClaim(
                            claim=p.get("name") or "",
                            evidence_source=p.get("source") or "resume",
                            evidence_ref=f"project:{p.get('name')}",
                            section="projects",
                        )
                    ],
                )
            )

        # Deterministic summary from evidenced facts
        top_skills = [s.name for s in tailored_skills[:6]]
        role = job.title or "the target role"
        company = job.company or "the company"
        summary = self._requirements_only_summary(
            resume, job, evidenced_skills, language
        )

        # Optional LLM phrasing (still audited)
        if self.openai and self.openai.available:
            try:
                phrased = await self._llm_phrase(
                    language=language,
                    job=job,
                    resume=resume,
                    tailored_experience=tailored_experience,
                    tailored_projects=tailored_projects,
                    top_skills=top_skills,
                    revision_notes=revision_notes,
                    task_prompt=task_prompt,
                )
                summary, tailored_experience, tailored_projects = self._merge_phrasing(
                    phrased,
                    summary,
                    tailored_experience,
                    tailored_projects,
                    evidenced_skills,
                    resume,
                )
            except Exception:
                self.log.warning("llm_phrasing_skipped")

        # Education / languages / certifications / personal_info and any section
        # without a dedicated field are carried over untouched.
        education = [
            ParsedEducation.model_validate(e.model_dump())
            for e in resume.education
        ]
        certifications = [
            ParsedCertification.model_validate(c.model_dump())
            for c in resume.certifications
        ]
        additional_sections = [
            ParsedSection.model_validate(s.model_dump())
            for s in resume.additional_sections
        ]

        return TailoredResumeContent(
            personal_info=dict(resume.personal_info or {}),
            summary=summary,
            skills=tailored_skills,
            experience=tailored_experience,
            projects=tailored_projects,
            education=education,
            languages=list(resume.languages or []),
            certifications=certifications,
            additional_sections=additional_sections,
        )

    def _requirements_only_summary(
        self,
        resume: ParsedResume,
        job: ParsedJob,
        evidenced_skills: list[str],
        language: str,
    ) -> str:
        """Build a summary only from structured evidence relevant to requirements."""
        requirement_text = " ".join(job.required_skills)
        evidence_pool = list(
            dict.fromkeys(
                list(resume.skills)
                + [s for p in resume.projects for s in p.technologies]
                + [s for e in resume.experience for s in e.technologies]
                + list(evidenced_skills)
            )
        )
        relevant: list[str] = []
        for skill in evidence_pool:
            if _is_soft_trait(skill):
                continue
            if skills_match([skill], requirement_text) or (
                "api" in requirement_text.lower()
                and "api" in normalize_skill(skill)
            ):
                if not skills_match(relevant, skill):
                    relevant.append(skill)

        education = next(
            (
                item for item in resume.education
                if "computer science" in f"{item.degree} {item.field}".lower()
            ),
            resume.education[0] if resume.education else None,
        )
        if education:
            degree = " ".join(
                part for part in (education.degree, education.field) if part
            ).strip()
            opening = f"{degree or 'Computer Science'} graduate"
        else:
            opening = "Candidate"

        requires_project = any(
            token in requirement_text.lower()
            for token in ("project", "academic", "freelance", "volunteer")
        )
        if requires_project and resume.projects:
            opening += " with hands-on project experience"
        if relevant:
            opening += f" using {', '.join(relevant[:6])}"
        parts = [opening + "."]

        confirmed_traits = list(
            dict.fromkeys(s for s in evidenced_skills if _is_soft_trait(s))
        )
        if confirmed_traits:
            parts.append(
                f"Confirmed strengths include {', '.join(confirmed_traits)}."
            )
        return " ".join(parts)[:800]

    def _deterministic_summary(
        self,
        resume: ParsedResume,
        role: str,
        company: str,
        top_skills: list[str],
        language: str,
    ) -> str:
        base = (resume.summary or "").strip()
        skills_clause = ", ".join(top_skills[:5]) if top_skills else ""
        if language.lower().startswith("he"):
            parts = []
            if base:
                parts.append(base)
            if skills_clause:
                parts.append(
                    f"פרופיל מותאם לתפקיד {role} ב-{company}, עם דגש על {skills_clause}."
                )
            elif role:
                parts.append(f"פרופיל מותאם לתפקיד {role} ב-{company}.")
            return " ".join(parts)[:800]

        parts = []
        if base:
            # Keep source summary; do not invent. Optionally append fit sentence.
            parts.append(base)
        if skills_clause:
            parts.append(
                f"Profile aligned to {role} at {company}, emphasizing verified strengths in {skills_clause}."
            )
        elif role:
            parts.append(f"Profile aligned to {role} at {company}.")
        return " ".join(parts)[:800]

    async def _llm_phrase(
        self,
        *,
        language: str,
        job: ParsedJob,
        resume: ParsedResume,
        tailored_experience: list[TailoredExperience],
        tailored_projects: list[TailoredProject],
        top_skills: list[str],
        revision_notes: str,
        task_prompt: str = "",
    ) -> LLMTailorDraft:
        assert self.openai is not None
        pack_lines = [
            f"Source summary: {resume.summary}",
            f"Verified skills: {', '.join(top_skills)}",
            f"Revision notes from user (honor removals): {revision_notes or 'none'}",
            "Experience (immutable employer/dates/title):",
        ]
        for exp in tailored_experience:
            pack_lines.append(
                f"- {exp.title} @ {exp.company} ({exp.start_date}-{exp.end_date}); "
                f"bullets={exp.achievements}; techs={exp.technologies}"
            )
        pack_lines.append("Selected projects:")
        for p in tailored_projects:
            pack_lines.append(
                f"- {p.name}: {p.description}; techs={p.technologies}; bullets={p.bullets}"
            )
        keywords = ", ".join(
            list(job.required_skills)[:8] + list(job.technologies)[:8]
        )
        # Prefer the full task brief (filled TAILOR_TASK_PROMPT); fall back to pack
        user_prompt = (
            f"{task_prompt}\n\n"
            f"=== PHRASING CONSTRAINTS ===\n"
            f"{TAILOR_PHRASE_PROMPT.format(language=language, job_title=job.title, company=job.company, keywords=keywords, evidence_pack=chr(10).join(pack_lines))}"
            if task_prompt
            else TAILOR_PHRASE_PROMPT.format(
                language=language,
                job_title=job.title,
                company=job.company,
                keywords=keywords,
                evidence_pack="\n".join(pack_lines),
            )
        )
        return await self.openai.structured(
            system=TAILOR_PHRASE_SYSTEM + "\n\n" + TAILOR_TASK_PROMPT.split("=== TASK ===")[-1],
            user=user_prompt,
            response_model=LLMTailorDraft,
            temperature=0.2,
        )

    def _merge_phrasing(
        self,
        phrased: LLMTailorDraft,
        summary: str,
        experience: list[TailoredExperience],
        projects: list[TailoredProject],
        evidenced_skills: list[str],
        resume: ParsedResume,
    ) -> tuple[str, list[TailoredExperience], list[TailoredProject]]:
        sources = [resume.summary or ""] + [
            a for e in resume.experience for a in (e.achievements or [])
        ] + [e.description for e in resume.experience] + [
            p.description for p in resume.projects
        ] + [p.description for p in projects]

        # Keep the summary deterministic. A broad claim copied from an old
        # source summary is not sufficient evidence for a tailored claim.

        for idx, exp in enumerate(experience):
            if idx >= len(phrased.experience_achievements):
                break
            rephrased = phrased.experience_achievements[idx]
            # Rephrasing may reword a bullet but must never remove one, so each
            # original bullet is kept whenever its rewrite is missing or ungrounded.
            new_bullets = []
            for b_idx, original_bullet in enumerate(exp.achievements):
                candidate = rephrased[b_idx].strip() if b_idx < len(rephrased) else ""
                if candidate and _text_grounded(
                    candidate,
                    exp.achievements + [exp.description] + evidenced_skills,
                    evidenced_skills,
                ):
                    new_bullets.append(candidate)
                else:
                    new_bullets.append(original_bullet)
            if new_bullets:
                exp.achievements = new_bullets
                exp.evidence_audit = [
                    EvidenceClaim(
                        claim=b,
                        evidence_source="resume",
                        evidence_ref=f"experience:{exp.company}",
                        section="experience",
                    )
                    for b in new_bullets
                ]

        for idx, proj in enumerate(projects):
            if idx < len(phrased.project_descriptions):
                desc = phrased.project_descriptions[idx].strip()
                if desc and _text_grounded(
                    desc,
                    [proj.description, *proj.bullets] + evidenced_skills,
                    evidenced_skills,
                ):
                    proj.description = desc
            if idx < len(phrased.project_bullets):
                rephrased = phrased.project_bullets[idx]
                bullets = []
                for b_idx, original_bullet in enumerate(proj.bullets):
                    candidate = rephrased[b_idx].strip() if b_idx < len(rephrased) else ""
                    if candidate and _text_grounded(
                        candidate,
                        [proj.description, *proj.bullets] + evidenced_skills,
                        evidenced_skills,
                    ):
                        bullets.append(candidate)
                    else:
                        bullets.append(original_bullet)
                if bullets:
                    proj.bullets = bullets
        return summary, experience, projects

    def _self_audit(
        self,
        draft: TailoredResumeContent,
        evidenced_skills: list[str],
        skill_meta: dict[str, dict[str, str]],
        exclude_terms: list[str],
    ) -> TailoredResumeContent:
        # Drop skills without evidence
        clean_skills: list[TailoredSkill] = []
        for s in draft.skills:
            if _contains_excluded(s.name, exclude_terms):
                continue
            if skills_match(evidenced_skills, s.name) or normalize_skill(
                s.name
            ) in skill_meta:
                meta = skill_meta.get(normalize_skill(s.name), {})
                clean_skills.append(
                    TailoredSkill(
                        name=meta.get("name", s.name),
                        evidence_source=s.evidence_source
                        or meta.get("evidence_source", "resume"),
                        evidence_ref=s.evidence_ref or meta.get("evidence_ref", ""),
                    )
                )
        draft.skills = clean_skills

        # Strip excluded content from summary/experience/projects
        if _contains_excluded(draft.summary, exclude_terms):
            for term in exclude_terms:
                draft.summary = re.sub(
                    re.escape(term), "", draft.summary, flags=re.IGNORECASE
                )
            draft.summary = re.sub(r"\s{2,}", " ", draft.summary).strip(" ,.")

        for exp in draft.experience:
            exp.achievements = _filter_excluded(exp.achievements, exclude_terms)
            exp.technologies = [
                t
                for t in exp.technologies
                if skills_match(evidenced_skills, t)
                and not _contains_excluded(t, exclude_terms)
            ]

        for proj in draft.projects:
            if _contains_excluded(proj.description, exclude_terms):
                proj.description = ""
            proj.bullets = _filter_excluded(proj.bullets, exclude_terms)
            proj.technologies = [
                t for t in proj.technologies if not _contains_excluded(t, exclude_terms)
            ]
        return draft

    def _compute_differences(
        self, original: ParsedResume, draft: TailoredResumeContent
    ) -> list[SectionDifference]:
        diffs: list[SectionDifference] = []
        if (original.summary or "") != (draft.summary or ""):
            diffs.append(
                SectionDifference(
                    section="summary",
                    before=original.summary or "",
                    after=draft.summary or "",
                    change_reason="Rewrote summary for job fit using verified strengths only",
                )
            )
        before_skills = ", ".join(original.skills or [])
        after_skills = ", ".join(s.name for s in draft.skills)
        if before_skills != after_skills:
            diffs.append(
                SectionDifference(
                    section="skills",
                    before=before_skills,
                    after=after_skills,
                    change_reason="Reordered and filtered to evidenced, job-relevant skills",
                )
            )
        before_projects = ", ".join(p.name for p in (original.projects or []))
        after_projects = ", ".join(p.name for p in draft.projects)
        if before_projects != after_projects or any(
            p.description for p in draft.projects
        ):
            diffs.append(
                SectionDifference(
                    section="projects",
                    before=before_projects,
                    after=after_projects,
                    change_reason="Kept all your projects, ordered the most job-relevant first, and reframed descriptions from source",
                )
            )
        for idx, exp in enumerate(draft.experience):
            orig = original.experience[idx] if idx < len(original.experience) else None
            if not orig:
                continue
            if list(orig.achievements or []) != list(exp.achievements or []):
                diffs.append(
                    SectionDifference(
                        section=f"experience:{exp.company}",
                        before="; ".join(orig.achievements or []),
                        after="; ".join(exp.achievements or []),
                        change_reason="Reordered/rephrased existing bullets for job keywords; dates/employer unchanged",
                    )
                )
        return diffs

    def _match_improvements(
        self, job_fit_map: list[JobFitItem], draft: TailoredResumeContent
    ) -> list[MatchImprovement]:
        skill_names = [s.name for s in draft.skills]
        improvements: list[MatchImprovement] = []
        for item in job_fit_map:
            if item.status == "covered" and skills_match(skill_names, item.requirement):
                improvements.append(
                    MatchImprovement(
                        requirement=item.requirement,
                        how_addressed=f"Surfaced '{_canonical_skill_name(item.requirement, skill_names)}' early in skills",
                        section="skills",
                    )
                )
            elif item.status == "partial":
                improvements.append(
                    MatchImprovement(
                        requirement=item.requirement,
                        how_addressed="Emphasized related project/experience evidence; awaiting confirmation to list as skill",
                        section="projects",
                    )
                )
        return improvements

    def _flatten_audit(self, draft: TailoredResumeContent) -> list[EvidenceClaim]:
        audit: list[EvidenceClaim] = []
        for s in draft.skills:
            audit.append(
                EvidenceClaim(
                    claim=s.name,
                    evidence_source=s.evidence_source,
                    evidence_ref=s.evidence_ref,
                    section="skills",
                )
            )
        if draft.summary:
            audit.append(
                EvidenceClaim(
                    claim=draft.summary[:200],
                    evidence_source="resume",
                    evidence_ref="summary",
                    section="summary",
                )
            )
        for exp in draft.experience:
            audit.extend(exp.evidence_audit)
        for proj in draft.projects:
            audit.extend(proj.evidence_audit)
        return audit

    def _extract_exclusions(
        self, revision_notes: str, user_answers: dict[str, str]
    ) -> list[str]:
        texts = [revision_notes] + list(user_answers.values())
        found: list[str] = []
        patterns = [
            r"don't mention\s+([A-Za-z0-9+.#/\- ]{1,40})",
            r"do not mention\s+([A-Za-z0-9+.#/\- ]{1,40})",
            r"remove\s+([A-Za-z0-9+.#/\- ]{1,40})",
            r"אל תזכיר(?:י|ו)?\s+([^\n,.]+)",
            r"תסיר(?:י)?\s+([^\n,.]+)",
        ]
        for text in texts:
            if not text:
                continue
            for pat in patterns:
                for m in re.finditer(pat, text, flags=re.IGNORECASE):
                    term = m.group(1).strip(" .,\"'")
                    if term:
                        found.append(term)
        return found

    def _parse_confirmation(self, answer: str) -> bool | None:
        a = answer.strip().lower()
        if not a:
            return None
        if a in {"y", "yes", "true", "confirm", "confirmed", "כן", "מאשר", "מאשרת"}:
            return True
        if a.startswith("yes") or a.startswith("כן"):
            return True
        if a in {"n", "no", "false", "לא"}:
            return False
        # Longer answers that affirm use
        if re.search(r"\b(yes|i have|i used|worked with|כן|השתמש)\b", a):
            return True
        return None

    def _claim_from_answer(self, answer: str, qid: str) -> str | None:
        # Prefer topic encoded in question id: gap_kubernetes / add_graphql
        if qid.startswith("gap_") or qid.startswith("add_"):
            raw = qid.split("_", 1)[1].replace("_", " ")
            return raw
        # Fallback: first capitalized token sequence
        m = re.search(r"\b([A-Z][A-Za-z0-9+.#/\-]{1,30})\b", answer)
        return m.group(1) if m else None
