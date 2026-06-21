"""
Resume endpoints: upload, parse status, scoring, listing, deletion.
"""
import os
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import Resume, User
from app.schemas.schemas import (
    ATSReport,
    PaginatedResponse,
    ResumeResponse,
    ResumeScore,
    ResumeUploadResponse,
)
from app.services.document_parser import DocumentParser
from app.worker import process_resume

router = APIRouter(prefix="/resumes", tags=["Resumes"])


# ── Upload ────────────────────────────────────────────────────────────────────

@router.post("/upload", response_model=ResumeUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_resume(
    file: UploadFile = File(..., description="Resume file (PDF, DOCX, TXT)"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a resume for processing.
    Returns immediately with a task ID; actual parsing runs asynchronously.
    Poll `/resumes/{id}` for parse_status == 'done'.
    """
    # Read and validate
    file_bytes = await file.read()
    file_size = len(file_bytes)

    try:
        DocumentParser.validate_file(file.filename or "upload.pdf", file_size)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Persist file
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    storage_filename = f"{uuid.uuid4()}_{file.filename}"
    storage_path = os.path.join(settings.UPLOAD_DIR, storage_filename)

    async with aiofiles.open(storage_path, "wb") as f:
        await f.write(file_bytes)

    # Create DB record
    ext = Path(file.filename or "upload.pdf").suffix.lower().lstrip(".")
    resume = Resume(
        owner_id=current_user.id,
        filename=file.filename or "upload",
        file_type=ext,
        file_size=file_size,
        storage_path=storage_path,
        parse_status="pending",
    )
    db.add(resume)
    await db.commit()
    await db.refresh(resume)

    # Dispatch async processing
    process_resume.delay(str(resume.id))

    return ResumeUploadResponse(
        id=str(resume.id),
        filename=resume.filename,
        file_type=resume.file_type,
        file_size=resume.file_size,
        parse_status=resume.parse_status,
        message="Resume uploaded. Processing started — poll this endpoint for status.",
    )


# ── List ──────────────────────────────────────────────────────────────────────

@router.get("", response_model=PaginatedResponse)
async def list_resumes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List the current user's resumes with pagination."""
    query = select(Resume).where(Resume.owner_id == current_user.id)
    if status_filter:
        query = query.where(Resume.parse_status == status_filter)

    total_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = total_result.scalar_one()

    query = query.order_by(Resume.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    resumes = result.scalars().all()

    return PaginatedResponse(
        total=total,
        page=page,
        page_size=page_size,
        pages=(total + page_size - 1) // page_size,
        items=[_resume_to_schema(r) for r in resumes],
    )


# ── Get Single ────────────────────────────────────────────────────────────────

@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get full resume details including NLP extraction results."""
    resume = await _get_owned_resume(resume_id, current_user.id, db)
    return _resume_to_schema(resume)


# ── Score ─────────────────────────────────────────────────────────────────────

@router.get("/{resume_id}/score", response_model=ResumeScore)
async def get_resume_score(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the detailed scoring breakdown for a processed resume."""
    resume = await _get_owned_resume(resume_id, current_user.id, db)

    if resume.parse_status != "done":
        raise HTTPException(
            status_code=409,
            detail=f"Resume is not yet processed (status: {resume.parse_status})",
        )
    if resume.overall_score is None:
        raise HTTPException(status_code=404, detail="Score not yet computed")

    breakdown = resume.score_breakdown or {}
    return ResumeScore(
        overall_score=resume.overall_score,
        skills_score=resume.skills_score or 0,
        experience_score=resume.experience_score or 0,
        education_score=resume.education_score or 0,
        format_score=resume.format_score or 0,
        ats_score=resume.ats_score or 0,
        grade=_score_to_grade(resume.overall_score),
        score_breakdown=breakdown,
        strengths=breakdown.get("strengths", []),
        weaknesses=breakdown.get("weaknesses", []),
    )


# ── ATS Report ────────────────────────────────────────────────────────────────

@router.get("/{resume_id}/ats", response_model=ATSReport)
async def get_ats_report(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return the ATS compatibility report for this resume."""
    resume = await _get_owned_resume(resume_id, current_user.id, db)

    if resume.parse_status != "done":
        raise HTTPException(status_code=409, detail="Resume not yet processed")

    raw_text = resume.raw_text or ""
    word_count = len(raw_text.split())

    return ATSReport(
        score=resume.ats_score or 0,
        grade=_score_to_grade(resume.ats_score or 0),
        issues=[],
        suggestions=[
            "Add more keywords matching common job descriptions in your target field.",
            "Ensure all section headers are standard (Experience, Education, Skills).",
            "Use bullet points consistently for experience descriptions.",
        ],
        keyword_density=len(resume.skills or []) / max(word_count, 1) * 100,
        format_compliance=resume.ats_score is not None and resume.ats_score >= 60,
        length_appropriate=400 <= word_count <= 1200,
        contact_info_present=bool(resume.candidate_email),
        quantified_achievements=sum(
            1 for exp in (resume.experience or [])
            for ach in (exp.get("achievements", []) if isinstance(exp, dict) else [])
            if any(c.isdigit() for c in str(ach))
        ),
    )


# ── Reprocess ─────────────────────────────────────────────────────────────────

@router.post("/{resume_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Re-trigger NLP processing for an existing resume."""
    resume = await _get_owned_resume(resume_id, current_user.id, db)
    resume.parse_status = "pending"
    await db.commit()
    process_resume.delay(str(resume.id))
    return {"message": "Reprocessing started", "resume_id": resume_id}


# ── Delete ────────────────────────────────────────────────────────────────────

@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Permanently delete a resume and its associated data."""
    resume = await _get_owned_resume(resume_id, current_user.id, db)

    # Clean up storage file
    if os.path.exists(resume.storage_path):
        os.remove(resume.storage_path)

    # Remove from ChromaDB
    try:
        from app.services.matching.embedding_service import EmbeddingService
        EmbeddingService().delete_resume(resume_id)
    except Exception:
        pass

    await db.delete(resume)
    await db.commit()


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_owned_resume(
    resume_id: str, owner_id: str, db: AsyncSession
) -> Resume:
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.owner_id == owner_id)
    )
    resume = result.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return resume


def _resume_to_schema(r: Resume) -> ResumeResponse:
    from app.schemas.schemas import SkillItem, ExperienceItem, EducationItem, CertificationItem

    def _skills(raw):
        out = []
        for s in (raw or []):
            if isinstance(s, dict):
                out.append(SkillItem(**{k: s.get(k) for k in SkillItem.model_fields}))
        return out

    def _experience(raw):
        out = []
        for e in (raw or []):
            if isinstance(e, dict):
                out.append(ExperienceItem(
                    title=e.get("title", ""),
                    company=e.get("company"),
                    location=e.get("location"),
                    start_date=e.get("start_date"),
                    end_date=e.get("end_date"),
                    duration_months=e.get("duration_months"),
                    is_current=e.get("is_current", False),
                    description=e.get("description"),
                    technologies=e.get("technologies", []),
                    achievements=e.get("achievements", []),
                ))
        return out

    def _education(raw):
        out = []
        for e in (raw or []):
            if isinstance(e, dict):
                out.append(EducationItem(**{k: e.get(k) for k in EducationItem.model_fields}))
        return out

    def _certs(raw):
        out = []
        for c in (raw or []):
            if isinstance(c, dict):
                out.append(CertificationItem(name=c.get("name", ""), date=c.get("date")))
        return out

    return ResumeResponse(
        id=str(r.id),
        filename=r.filename,
        file_type=r.file_type,
        parse_status=r.parse_status,
        candidate_name=r.candidate_name,
        candidate_email=r.candidate_email,
        candidate_phone=r.candidate_phone,
        candidate_location=r.candidate_location,
        candidate_linkedin=r.candidate_linkedin,
        candidate_github=r.candidate_github,
        skills=_skills(r.skills),
        experience=_experience(r.experience),
        education=_education(r.education),
        certifications=_certs(r.certifications),
        languages=r.languages or [],
        total_experience_months=r.total_experience_months or 0,
        seniority_level=r.seniority_level,
        overall_score=r.overall_score,
        ats_score=r.ats_score,
        ocr_used=r.ocr_used or False,
        created_at=r.created_at,
    )


def _score_to_grade(score: float) -> str:
    thresholds = [(95, "A+"), (90, "A"), (85, "B+"), (80, "B"), (75, "C+"), (70, "C"), (60, "D")]
    for t, g in thresholds:
        if score >= t:
            return g
    return "F"
