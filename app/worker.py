"""
Celery tasks for async background processing.
Heavy operations (NLP parsing, embedding generation, match computation)
run asynchronously so API endpoints remain fast.
"""
from celery import Celery
from celery.utils.log import get_task_logger

from app.core.config import settings

celery_app = Celery(
    "resume_intelligence",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.worker"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,      # one task at a time (NLP is memory-heavy)
    task_soft_time_limit=300,          # 5 min soft limit
    task_time_limit=360,               # 6 min hard limit
    result_expires=86400,              # 24 hours
    beat_schedule={
        "cleanup-expired-uploads": {
            "task": "app.worker.cleanup_expired_uploads",
            "schedule": 3600.0,        # hourly
        },
    },
)

logger = get_task_logger(__name__)


# ── Resume Processing Tasks ───────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="app.worker.process_resume",
    max_retries=3,
    default_retry_delay=30,
)
def process_resume(self, resume_id: str) -> dict:
    """
    Full async resume processing pipeline:
    1. Load resume file bytes from storage
    2. Parse document (PDF/DOCX/OCR)
    3. Run NLP extraction
    4. Score resume
    5. Generate embeddings
    6. Index in Elasticsearch
    7. Update DB record
    """
    import asyncio
    from app.core.database import get_db_context
    from app.models.models import Resume
    from app.services.document_parser import DocumentParser
    from app.services.nlp.nlp_engine import NLPEngine
    from app.services.nlp.scoring_engine import ResumeScoringEngine
    from app.services.matching.embedding_service import EmbeddingService
    from app.services.elasticsearch_service import ElasticsearchService
    from sqlalchemy import select
    import aiofiles

    logger.info(f"Processing resume {resume_id}")

    async def _run():
        async with get_db_context() as db:
            result = await db.execute(select(Resume).where(Resume.id == resume_id))
            resume = result.scalar_one_or_none()
            if not resume:
                logger.error(f"Resume {resume_id} not found")
                return {"status": "error", "message": "Resume not found"}

            resume.parse_status = "processing"
            await db.commit()

            try:
                # 1. Read file
                async with aiofiles.open(resume.storage_path, "rb") as f:
                    file_bytes = await f.read()

                # 2. Parse document
                parser = DocumentParser()
                raw_text, ocr_used = await parser.parse(file_bytes, resume.filename)

                # 3. NLP extraction
                nlp = NLPEngine()
                parsed = nlp.parse_resume(raw_text)

                # 4. Score
                scorer = ResumeScoringEngine()
                scoring = scorer.score(parsed)

                # 5. Embeddings
                embedding_svc = EmbeddingService()
                embedding_text = EmbeddingService.resume_text_for_embedding(parsed)
                embedding_id = embedding_svc.upsert_resume(
                    resume_id=resume_id,
                    text=embedding_text,
                    metadata={
                        "owner_id": resume.owner_id,
                        "seniority_level": parsed.seniority_level or "",
                        "skills": [s.name for s in parsed.skills[:20]],
                    },
                )

                # 6. Elasticsearch index
                es = ElasticsearchService()
                await es.index_resume(
                    resume_id,
                    {
                        "resume_id": resume_id,
                        "owner_id": resume.owner_id,
                        "candidate_name": parsed.candidate_name,
                        "candidate_email": parsed.candidate_email,
                        "raw_text": raw_text[:5000],
                        "skills": [s.name for s in parsed.skills],
                        "seniority_level": parsed.seniority_level,
                        "total_experience_months": parsed.total_experience_months,
                        "overall_score": scoring.overall_score,
                    },
                )

                # 7. Update DB
                resume.raw_text = raw_text
                resume.ocr_used = ocr_used
                resume.candidate_name = parsed.candidate_name
                resume.candidate_email = parsed.candidate_email
                resume.candidate_phone = parsed.candidate_phone
                resume.candidate_location = parsed.candidate_location
                resume.candidate_linkedin = parsed.candidate_linkedin
                resume.candidate_github = parsed.candidate_github
                resume.skills = [
                    {"name": s.name, "level": s.level, "years": s.years, "category": s.category}
                    for s in parsed.skills
                ]
                resume.experience = [
                    {
                        "title": e.title,
                        "company": e.company,
                        "start_date": e.start_date,
                        "end_date": e.end_date,
                        "duration_months": e.duration_months,
                        "is_current": e.is_current,
                        "description": e.description,
                        "technologies": e.technologies,
                        "achievements": e.achievements,
                    }
                    for e in parsed.experience
                ]
                resume.education = [
                    {
                        "degree": e.degree,
                        "field_of_study": e.field_of_study,
                        "institution": e.institution,
                        "graduation_year": e.graduation_year,
                        "gpa": e.gpa,
                        "honors": e.honors,
                    }
                    for e in parsed.education
                ]
                resume.certifications = parsed.certifications
                resume.languages = parsed.languages
                resume.total_experience_months = parsed.total_experience_months
                resume.seniority_level = parsed.seniority_level
                resume.overall_score = scoring.overall_score
                resume.skills_score = scoring.skills_score
                resume.experience_score = scoring.experience_score
                resume.education_score = scoring.education_score
                resume.format_score = scoring.format_score
                resume.ats_score = scoring.ats_score
                resume.score_breakdown = scoring.score_breakdown
                resume.embedding_id = embedding_id
                resume.parse_status = "done"

                await db.commit()
                logger.info(f"Resume {resume_id} processed successfully")
                return {"status": "done", "resume_id": resume_id, "score": scoring.overall_score}

            except Exception as e:
                resume.parse_status = "failed"
                resume.parse_error = str(e)
                await db.commit()
                logger.error(f"Resume processing failed: {e}")
                raise self.retry(exc=e)

    return asyncio.run(_run())


@celery_app.task(
    bind=True,
    name="app.worker.compute_match",
    max_retries=2,
    default_retry_delay=10,
)
def compute_match(self, resume_id: str, job_id: str) -> dict:
    """Compute and persist resume-job match score."""
    import asyncio
    from app.core.database import get_db_context
    from app.models.models import Resume, Job, ResumeJobMatch
    from app.services.matching.matching_engine import JobMatchingEngine
    from app.services.recommendations.recommendation_engine import RecommendationEngine
    from app.services.matching.embedding_service import EmbeddingService
    from sqlalchemy import select

    logger.info(f"Computing match resume={resume_id} job={job_id}")

    async def _run():
        async with get_db_context() as db:
            res = await db.execute(select(Resume).where(Resume.id == resume_id))
            resume = res.scalar_one_or_none()

            job_res = await db.execute(select(Job).where(Job.id == job_id))
            job = job_res.scalar_one_or_none()

            if not resume or not job:
                return {"status": "error", "message": "Resume or job not found"}

            engine = JobMatchingEngine(EmbeddingService())
            match_result = engine.match(resume, job)

            rec_engine = RecommendationEngine()
            suggestions = rec_engine.generate_improvement_suggestions(resume, match_result, job)
            learning = rec_engine.generate_learning_recommendations(match_result.missing_skills)
            interview = rec_engine.generate_interview_questions(
                resume, job, match_result.matched_skills
            )

            # Upsert match record
            match_res = await db.execute(
                select(ResumeJobMatch).where(
                    ResumeJobMatch.resume_id == resume_id,
                    ResumeJobMatch.job_id == job_id,
                )
            )
            existing = match_res.scalar_one_or_none()

            if existing:
                obj = existing
            else:
                obj = ResumeJobMatch(resume_id=resume_id, job_id=job_id)
                db.add(obj)

            obj.overall_similarity = match_result.overall_similarity
            obj.semantic_similarity = match_result.semantic_similarity
            obj.skill_overlap_score = match_result.skill_overlap_score
            obj.experience_match_score = match_result.experience_match_score
            obj.education_match_score = match_result.education_match_score
            obj.keyword_match_score = match_result.keyword_match_score
            obj.matched_skills = match_result.matched_skills
            obj.missing_skills = match_result.missing_skills
            obj.extra_skills = match_result.extra_skills
            obj.match_explanation = match_result.match_explanation
            obj.score_breakdown = match_result.score_breakdown
            obj.improvement_suggestions = suggestions
            obj.learning_recommendations = learning
            obj.interview_questions = interview.get("technical_questions", []) + interview.get("behavioral_questions", [])
            obj.ats_compatibility_score = match_result.ats_score
            obj.ats_issues = match_result.ats_issues
            obj.ats_suggestions = match_result.ats_suggestions

            await db.commit()
            return {"status": "done", "score": match_result.overall_similarity}

    return asyncio.run(_run())


@celery_app.task(name="app.worker.cleanup_expired_uploads")
def cleanup_expired_uploads() -> dict:
    """Remove uploaded files older than 24h from temp storage."""
    import os
    import time
    from pathlib import Path

    cutoff = time.time() - 86400
    removed = 0
    upload_dir = Path(settings.UPLOAD_DIR)

    if upload_dir.exists():
        for f in upload_dir.iterdir():
            if f.is_file() and f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1

    logger.info(f"Cleaned up {removed} expired upload files")
    return {"removed": removed}
