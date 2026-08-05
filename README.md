# CareerPilot AI

Evidence-grounded AI career assistant. Never invents experience.

## What's included (Phase 1)

- JWT authentication & user onboarding
- Dual resume upload (EN + HE) with parse → structured profile merge
- Job analysis from URL or description
- Deterministic match scoring (1–10) with keyword classification
- Multi-agent skeleton: Orchestrator, Resume Parser, Job Analyzer, Evidence
- Full production DB schema (pgvector) for Phases 2–5
- Next.js dashboard + Docker Compose stack

## Stack

| Layer | Tech |
|-------|------|
| Frontend | Next.js 15, React 19, TypeScript, Tailwind, React Query |
| Backend | FastAPI, SQLAlchemy, Alembic, Gemini structured outputs |
| Data | PostgreSQL + pgvector, Redis, MinIO (S3) |
| Workers | APScheduler job-discovery stub (45 min interval) |

## Quick start

### 1. Environment

```bash
cp .env.example .env
# Set GEMINI_API_KEY for full AI parsing (heuristic fallback works without it)
```

### 2. Run with Docker

```bash
docker compose up --build
```

- API: http://localhost:8000/docs  
- App: http://localhost:3000  
- MinIO console: http://localhost:9001  

### 3. Local backend (optional)

```bash
# Start infra only
docker compose up db redis minio minio-init -d

cd backend
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 4. Local frontend

```bash
cd frontend
npm install
npm run dev
```

### 5. Tests

```bash
cd backend
pytest -q
```

## Core principle

Every skill, technology, or claim must be backed by:

1. Resume evidence  
2. GitHub evidence  
3. Explicit user confirmation  

If evidence is missing, the Evidence Agent requires confirmation before use.

## Match score weights

| Dimension | Weight |
|-----------|--------|
| Required skills | 40% |
| Technical skills | 20% |
| Experience | 15% |
| Projects | 10% |
| Education | 5% |
| Languages | 5% |
| Location | 5% |

Scores are computed in `app/application/match_scoring.py` — never by LLM guess.

## Roadmap

| Phase | Status |
|-------|--------|
| 1 Auth, resume, profile, job analysis, match | ✅ Implemented |
| 2 Tailoring, GitHub, versioning (PDF/DOCX) | Schema ready |
| 3 Application tracker + Google Sheets | Schema ready |
| 4 Interview prep & simulation | Schema ready |
| 5 Job discovery (Greenhouse/Lever/Ashby) + notifications | Worker stub |

## API overview

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v1/auth/register` | Create account |
| POST | `/api/v1/auth/login` | Login |
| GET | `/api/v1/auth/me` | Current user |
| POST | `/api/v1/onboarding` | Preferences |
| POST | `/api/v1/resumes` | Upload EN/HE resume (once each) |
| GET | `/api/v1/profile` | Structured candidate profile |
| POST | `/api/v1/jobs/analyze` | Analyze job URL/description |
| POST | `/api/v1/jobs/{id}/match` | Deterministic match score |
| GET | `/api/v1/dashboard` | Dashboard stats |

## Project layout

```
backend/app/
  agents/          # Multi-agent system
  api/             # FastAPI routes + DI
  application/     # Use cases (match scoring, services)
  domain/          # Models + schemas
  infrastructure/  # DB, S3, Gemini, security
  workers/         # Job discovery scheduler
frontend/src/      # Next.js App Router UI
```
