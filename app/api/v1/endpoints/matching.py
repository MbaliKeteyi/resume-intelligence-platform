"""
Matching endpoints: compute match scores, rank candidates,
retrieve recommendations and interview prep.
"""
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import Job, Resume, ResumeJobMatch, User
from app.schemas.schemas import (
    CandidateRanking,
    InterviewPrep,
    JobCandidateRankings,
    MatchRequest,
    MatchResponse,
    MatchScore,
    SkillGapAnalysis,
)
from app.worker import compute_match as compute_match_task

router = APIRouter(prefix="/matches", tags=["Matching"])


# ── Trigger Match ─────────────────────────────────────────────────────────────

@router.post("/compute", status_code=202)
async def trigger_match(
    payload: MatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Trigger async computation of a resume-job match score.
    Poll GET /matches/{resume_id}/{job_id} for the result.
    """
    # Verify ownership
    await _assert_resume_owned(payload.resume_id, current_user.id, db)
    await _assert_job_accessible(payload.job_id, db)

    if not payload.force_recompute:
        # Check if a fresh result already exists
        existing = await _get_match(payload.resume_id, payload.job_id, db)
        if existing:
            return {
                "message": "Existing match result available",
                "resume_id": payload.resume_id,
                "job_id": payload.job_id,
                "status": "cached",
            }

    compute_match_task.delay(payload.resume_id, payload.job_id)
    return {
        "message": "Match computation started",
        "resume_id": payload.resume_id,
        "job_id": payload.job_id,
        "status": "processing",
    }


# ── Get Match Result ──────────────────────────────────────────────────────────

@router.get("/{resume_id}/{job_id}", response_model=MatchResponse)
async def get_match(
    resume_id: str,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve computed match result between a resume and job."""
    await _assert_resume_owned(resume_id, current_user.id, db)

    match = await _get_match(resume_id, job_id, db)
    if not match:
        raise HTTPException(
            status_code=404,
            detail="Match not found. Trigger computation via POST /matches/compute first.",
        )

    return _to_schema(match)


# ── Rank All Candidates for a Job ─────────────────────────────────────────────

@router.get("/jobs/{job_id}/rankings", response_model=JobCandidateRankings)
async def get_candidate_rankings(
    job_id: str,
    top_k: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Rank all candidates that have been matched against this job,
    sorted by overall similarity score.
    """
    job_result = await db.execute(
        select(Job).where(Job.id == job_id, Job.owner_id == current_user.id)
    )
    job = job_result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    matches_result = await db.execute(
        select(ResumeJobMatch, Resume)
        .join(Resume, ResumeJobMatch.resume_id == Resume.id)
        .where(ResumeJobMatch.job_id == job_id)
        .order_by(ResumeJobMatch.overall_similarity.desc())
        .limit(top_k)
    )
    rows = matches_result.all()

    rankings = []
    for rank, (match, resume) in enumerate(rows, start=1):
        rankings.append(
            CandidateRanking(
                rank=rank,
                resume_id=str(resume.id),
                candidate_name=resume.candidate_name,
                overall_similarity=match.overall_similarity,
                percentage=round(match.overall_similarity * 100, 1),
                matched_skills_count=len(match.matched_skills or []),
                missing_skills_count=len(match.missing_skills or []),
                seniority_level=resume.seniority_level,
            )
        )

    return JobCandidateRankings(
        job_id=job_id,
        job_title=job.title,
        total_candidates=len(rankings),
        rankings=rankings,
    )


# ── Best Job Matches for a Resume ─────────────────────────────────────────────

@router.get("/resumes/{resume_id}/top-jobs")
async def get_top_jobs_for_resume(
    resume_id: str,
    top_k: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the top matching jobs for a given resume using semantic search."""
    await _assert_resume_owned(resume_id, current_user.id, db)

    resume_result = await db.execute(select(Resume).where(Resume.id == resume_id))
    resume = resume_result.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    if resume.parse_status != "done":
        raise HTTPException(status_code=409, detail="Resume not yet processed")

    from app.services.matching.embedding_service import EmbeddingService
    emb_svc = EmbeddingService()

    from app.services.matching.embedding_service import EmbeddingService
    resume_text = (
        f"{resume.candidate_name or ''} "
        + " ".join(s.get("name", "") for s in (resume.skills or []) if isinstance(s, dict))
        + " ".join(
            f"{e.get('title', '')} {e.get('company', '')}"
            for e in (resume.experience or [])
            if isinstance(e, dict)
        )
    )

    try:
        results = emb_svc.search_jobs(resume_text, top_k=top_k)
    except Exception:
        results = []

    return {"resume_id": resume_id, "top_jobs": results}


# ── Interview Prep ────────────────────────────────────────────────────────────

@router.get("/{resume_id}/{job_id}/interview-prep", response_model=InterviewPrep)
async def get_interview_prep(
    resume_id: str,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate interview preparation questions for a resume-job pair."""
    await _assert_resume_owned(resume_id, current_user.id, db)

    resume_result = await db.execute(select(Resume).where(Resume.id == resume_id))
    resume = resume_result.scalar_one_or_none()

    job_result = await db.execute(select(Job).where(Job.id == job_id))
    job = job_result.scalar_one_or_none()

    match = await _get_match(resume_id, job_id, db)
    matched_skills = match.matched_skills if match else []

    from app.services.recommendations.recommendation_engine import RecommendationEngine
    rec_engine = RecommendationEngine()
    prep = rec_engine.generate_interview_questions(resume, job, matched_skills)

    return InterviewPrep(
        resume_id=resume_id,
        job_id=job_id,
        behavioral_questions=prep.get("behavioral_questions", []),
        technical_questions=prep.get("technical_questions", []),
        role_specific_questions=prep.get("role_specific_questions", []),
        preparation_tips=prep.get("preparation_tips", []),
        star_examples=prep.get("star_examples", []),
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _assert_resume_owned(resume_id: str, owner_id: str, db: AsyncSession):
    r = await db.execute(
        select(Resume.id).where(Resume.id == resume_id, Resume.owner_id == owner_id)
    )
    if not r.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Resume not found")


async def _assert_job_accessible(job_id: str, db: AsyncSession):
    r = await db.execute(select(Job.id).where(Job.id == job_id))
    if not r.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Job not found")


async def _get_match(
    resume_id: str, job_id: str, db: AsyncSession
) -> Optional[ResumeJobMatch]:
    result = await db.execute(
        select(ResumeJobMatch).where(
            ResumeJobMatch.resume_id == resume_id,
            ResumeJobMatch.job_id == job_id,
        )
    )
    return result.scalar_one_or_none()


def _to_schema(m: ResumeJobMatch) -> MatchResponse:
    from datetime import datetime

    pct = round(m.overall_similarity * 100, 1)
    grade = (
        "Excellent" if pct >= 90 else
        "Strong" if pct >= 80 else
        "Good" if pct >= 70 else
        "Fair" if pct >= 60 else
        "Weak"
    )

    score = MatchScore(
        overall_similarity=m.overall_similarity,
        semantic_similarity=m.semantic_similarity or 0,
        skill_overlap_score=m.skill_overlap_score or 0,
        experience_match_score=m.experience_match_score or 0,
        education_match_score=m.education_match_score or 0,
        keyword_match_score=m.keyword_match_score or 0,
        percentage=pct,
        grade=grade,
    )

    skill_gap = SkillGapAnalysis(
        matched_skills=m.matched_skills or [],
        missing_skills=m.missing_skills or [],
        extra_skills=m.extra_skills or [],
        match_percentage=round(len(m.matched_skills or []) / max(len((m.matched_skills or []) + (m.missing_skills or [])), 1) * 100, 1),
        critical_missing=[],
    )

    from app.schemas.schemas import ATSReport
    ats = ATSReport(
        score=m.ats_compatibility_score or 0,
        grade="B" if (m.ats_compatibility_score or 0) >= 70 else "C",
        issues=m.ats_issues or [],
        suggestions=m.ats_suggestions or [],
        keyword_density=0,
        format_compliance=True,
        length_appropriate=True,
        contact_info_present=True,
        quantified_achievements=0,
    )

    return MatchResponse(
        id=str(m.id),
        resume_id=str(m.resume_id),
        job_id=str(m.job_id),
        score=score,
        skill_gap=skill_gap,
        match_explanation=m.match_explanation or "",
        improvement_suggestions=m.improvement_suggestions or [],
        learning_recommendations=m.learning_recommendations or [],
        interview_questions=m.interview_questions or [],
        ats_report=ats,
        computed_at=m.computed_at or datetime.utcnow(),
    )
