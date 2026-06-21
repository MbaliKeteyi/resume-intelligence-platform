"""
Job posting endpoints: create, list, get, search, update, delete.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import Job, User
from app.schemas.schemas import JobCreate, JobResponse, PaginatedResponse
from app.services.nlp.nlp_engine import NLPEngine
from app.services.matching.embedding_service import EmbeddingService

router = APIRouter(prefix="/jobs", tags=["Jobs"])
_nlp = NLPEngine()
_embedding = EmbeddingService()


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new job posting. NLP extraction runs synchronously (fast)."""
    # Extract structured data from description
    jd_parsed = _nlp.parse_job_description(
        f"{payload.description}\n{payload.requirements or ''}"
    )

    job = Job(
        owner_id=current_user.id,
        title=payload.title,
        company=payload.company,
        location=payload.location,
        remote=payload.remote,
        employment_type=payload.employment_type,
        description=payload.description,
        requirements=payload.requirements,
        responsibilities=payload.responsibilities,
        min_experience_years=payload.min_experience_years or jd_parsed.get("min_experience_years"),
        max_experience_years=payload.max_experience_years,
        education_requirement=payload.education_requirement or jd_parsed.get("education_requirement"),
        seniority_level=jd_parsed.get("seniority_level"),
        required_skills=jd_parsed.get("required_skills", []),
        preferred_skills=jd_parsed.get("preferred_skills", []),
        salary_min=payload.salary_min,
        salary_max=payload.salary_max,
        salary_currency=payload.salary_currency,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    # Generate and store embedding (non-blocking best-effort)
    try:
        emb_text = EmbeddingService.job_text_for_embedding(job)
        emb_id = _embedding.upsert_job(
            str(job.id),
            emb_text,
            {"owner_id": str(job.owner_id), "title": job.title},
        )
        job.embedding_id = emb_id
        await db.commit()
    except Exception:
        pass

    return _to_schema(job)


@router.get("", response_model=PaginatedResponse)
async def list_jobs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    active_only: bool = Query(True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List jobs owned by the current user."""
    query = select(Job).where(Job.owner_id == current_user.id)
    if active_only:
        query = query.where(Job.is_active == True)

    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    result = await db.execute(
        query.order_by(Job.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    jobs = result.scalars().all()

    return PaginatedResponse(
        total=total or 0,
        page=page,
        page_size=page_size,
        pages=((total or 0) + page_size - 1) // page_size,
        items=[_to_schema(j) for j in jobs],
    )


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _get_owned_job(job_id, current_user.id, db)
    return _to_schema(job)


@router.put("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: str,
    payload: JobCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a job posting."""
    job = await _get_owned_job(job_id, current_user.id, db)

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(job, field, value)

    # Re-parse skills from updated description
    jd_parsed = _nlp.parse_job_description(
        f"{payload.description}\n{payload.requirements or ''}"
    )
    job.required_skills = jd_parsed.get("required_skills", [])
    job.preferred_skills = jd_parsed.get("preferred_skills", [])

    await db.commit()
    await db.refresh(job)
    return _to_schema(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await _get_owned_job(job_id, current_user.id, db)
    try:
        _embedding.delete_job(job_id)
    except Exception:
        pass
    await db.delete(job)
    await db.commit()


# ── Semantic Search ───────────────────────────────────────────────────────────

@router.get("/search/semantic")
async def semantic_search_jobs(
    q: str = Query(..., min_length=3),
    top_k: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
):
    """Find jobs semantically similar to the query text."""
    results = _embedding.search_jobs(q, top_k=top_k)
    return {"query": q, "results": results}


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_owned_job(job_id: str, owner_id: str, db: AsyncSession) -> Job:
    result = await db.execute(
        select(Job).where(Job.id == job_id, Job.owner_id == owner_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _to_schema(j: Job) -> JobResponse:
    return JobResponse(
        id=str(j.id),
        title=j.title,
        company=j.company,
        location=j.location,
        remote=j.remote,
        employment_type=j.employment_type,
        description=j.description,
        required_skills=j.required_skills or [],
        preferred_skills=j.preferred_skills or [],
        min_experience_years=j.min_experience_years,
        max_experience_years=j.max_experience_years,
        seniority_level=j.seniority_level,
        salary_min=j.salary_min,
        salary_max=j.salary_max,
        salary_currency=j.salary_currency or "USD",
        is_active=j.is_active,
        created_at=j.created_at,
    )
