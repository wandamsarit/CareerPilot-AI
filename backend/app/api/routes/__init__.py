from fastapi import APIRouter

from app.api.routes import applications, auth, jobs, profile, system, tailoring

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(jobs.router)
api_router.include_router(tailoring.router)
api_router.include_router(applications.router)
api_router.include_router(system.router)
