"""
API v1 router — mounts all endpoint sub-routers.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import auth, resumes, jobs, matching, analytics

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(resumes.router)
api_router.include_router(jobs.router)
api_router.include_router(matching.router)
api_router.include_router(analytics.router)
