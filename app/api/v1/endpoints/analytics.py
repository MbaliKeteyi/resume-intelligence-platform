"""
Analytics endpoints: resume statistics, skill market analysis,
platform-wide insights, and semantic search.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import Resume, Job, ResumeJobMatch, User
from app.schemas.schemas import ResumeAnalytics, SemanticSearchRequest

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=ResumeAnalytics)
async def get_analytics_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Platform analytics for the current user's data."""
    # Total resumes
    total = await db.scalar(
        select(func.count(Resume.id)).where(Resume.owner_id == current_user.id)
    )

    # Avg score
    avg_score = await db.scalar(
        select(func.avg(Resume.overall_score)).where(
            Resume.owner_id == current_user.id,
            Resume.overall_score.isnot(None),
        )
    )

    # Score distribution
    resumes = await db.execute(
        select(Resume.overall_score).where(
            Resume.owner_id == current_user.id,
            Resume.overall_score.isnot(None),
        )
    )
    scores = [row[0] for row in resumes.all()]
    dist = {"A (80-100)": 0, "B (60-79)": 0, "C (40-59)": 0, "D (0-39)": 0}
    for s in scores:
        if s >= 80:
            dist["A (80-100)"] += 1
        elif s >= 60:
            dist["B (60-79)"] += 1
        elif s >= 40:
            dist["C (40-59)"] += 1
        else:
            dist["D (0-39)"] += 1

    # Seniority distribution
    seniority_res = await db.execute(
        select(Resume.seniority_level, func.count(Resume.id))
        .where(Resume.owner_id == current_user.id)
        .group_by(Resume.seniority_level)
    )
    seniority_dist = {row[0] or "unknown": row[1] for row in seniority_res.all()}

    # File type distribution
    filetype_res = await db.execute(
        select(Resume.file_type, func.count(Resume.id))
        .where(Resume.owner_id == current_user.id)
        .group_by(Resume.file_type)
    )
    filetype_dist = {row[0]: row[1] for row in filetype_res.all()}

    # Top skills (flatten from all resumes)
    skills_res = await db.execute(
        select(Resume.skills).where(
            Resume.owner_id == current_user.id,
            Resume.skills.isnot(None),
        )
    )
    skill_counts: dict = {}
    for row in skills_res.all():
        for skill in (row[0] or []):
            name = skill.get("name", "") if isinstance(skill, dict) else str(skill)
            skill_counts[name] = skill_counts.get(name, 0) + 1

    top_skills = sorted(
        [{"skill": k, "count": v} for k, v in skill_counts.items()],
        key=lambda x: x["count"],
        reverse=True,
    )[:15]

    return ResumeAnalytics(
        total_resumes=total or 0,
        avg_score=round(avg_score or 0, 1),
        score_distribution=dist,
        top_skills=top_skills,
        seniority_distribution=seniority_dist,
        file_type_distribution=filetype_dist,
    )


@router.get("/matches/summary")
async def get_match_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Summary stats for all computed matches owned by the user."""
    result = await db.execute(
        select(
            func.count(ResumeJobMatch.id),
            func.avg(ResumeJobMatch.overall_similarity),
            func.max(ResumeJobMatch.overall_similarity),
            func.min(ResumeJobMatch.overall_similarity),
        )
        .join(Resume, ResumeJobMatch.resume_id == Resume.id)
        .where(Resume.owner_id == current_user.id)
    )
    row = result.one()
    return {
        "total_matches": row[0] or 0,
        "avg_similarity": round((row[1] or 0) * 100, 1),
        "max_similarity": round((row[2] or 0) * 100, 1),
        "min_similarity": round((row[3] or 0) * 100, 1),
    }


@router.post("/search/resumes")
async def semantic_search_resumes(
    payload: SemanticSearchRequest,
    current_user: User = Depends(get_current_user),
):
    """Semantic search over the current user's resumes."""
    from app.services.matching.embedding_service import EmbeddingService
    svc = EmbeddingService()
    results = svc.search_resumes(
        payload.query,
        top_k=payload.top_k,
        where={"owner_id": current_user.id},
    )
    return {"query": payload.query, "results": results}


@router.post("/search/jobs")
async def semantic_search_jobs(
    payload: SemanticSearchRequest,
    current_user: User = Depends(get_current_user),
):
    """Semantic search across all active job postings."""
    from app.services.matching.embedding_service import EmbeddingService
    svc = EmbeddingService()
    results = svc.search_jobs(payload.query, top_k=payload.top_k)
    return {"query": payload.query, "results": results}


@router.get("/skills/market")
async def skill_market_analysis(
    skills: str = Query(..., description="Comma-separated skill names"),
    current_user: User = Depends(get_current_user),
):
    """Return market demand analysis for given skills."""
    from app.services.recommendations.recommendation_engine import SKILL_DEMAND, LEARNING_RESOURCES
    from app.schemas.schemas import SkillMarketAnalysis

    skill_list = [s.strip().lower() for s in skills.split(",")][:10]
    results = []
    for skill in skill_list:
        demand = SKILL_DEMAND.get(skill, "medium")
        resources = LEARNING_RESOURCES.get(skill, [])
        results.append(
            SkillMarketAnalysis(
                skill=skill,
                demand_score=1.0 if demand == "high" else 0.6 if demand == "medium" else 0.3,
                avg_salary_impact=None,
                trending=demand == "high",
                related_skills=[],
                job_count=0,
            )
        )
    return results
