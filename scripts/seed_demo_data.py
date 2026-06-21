#!/usr/bin/env python3
"""
Seed script: creates demo users, jobs, and resume records for showcase/testing.
Run: python scripts/seed_demo_data.py
"""
import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.security import hash_password
from app.core.database import Base
from app.models.models import User, Resume, Job, ResumeJobMatch


DEMO_USERS = [
    {
        "id": "demo-user-0001",
        "email": "recruiter@demo.com",
        "full_name": "Alex Recruiter",
        "password": "Demo1234!",
    },
    {
        "id": "demo-user-0002",
        "email": "hiring@techcorp.com",
        "full_name": "Sam Hiring Manager",
        "password": "Demo1234!",
    },
]

DEMO_JOBS = [
    {
        "id": "demo-job-0001",
        "owner_id": "demo-user-0001",
        "title": "Senior Python / FastAPI Engineer",
        "company": "TechCorp",
        "location": "San Francisco, CA",
        "remote": True,
        "employment_type": "full-time",
        "description": (
            "We are looking for a Senior Python Engineer to build our next-generation "
            "microservices platform. You will work with FastAPI, PostgreSQL, Redis, and "
            "deploy to Kubernetes on AWS. 5+ years of Python required."
        ),
        "required_skills": ["python", "fastapi", "postgresql", "docker", "kubernetes", "aws"],
        "preferred_skills": ["redis", "kafka", "terraform"],
        "min_experience_years": 5.0,
        "seniority_level": "senior",
        "salary_min": 140000,
        "salary_max": 180000,
    },
    {
        "id": "demo-job-0002",
        "owner_id": "demo-user-0001",
        "title": "ML Engineer — Recommendations",
        "company": "DataAI Inc",
        "location": "New York, NY",
        "remote": True,
        "employment_type": "full-time",
        "description": (
            "Join our ML team building recommendation systems at scale. "
            "Required: Python, PyTorch, scikit-learn, MLflow, and experience "
            "deploying ML models to production. Kafka and Spark experience a bonus."
        ),
        "required_skills": ["python", "pytorch", "scikit-learn", "mlflow", "docker"],
        "preferred_skills": ["kafka", "apache spark", "kubernetes"],
        "min_experience_years": 3.0,
        "seniority_level": "mid",
        "salary_min": 120000,
        "salary_max": 160000,
    },
    {
        "id": "demo-job-0003",
        "owner_id": "demo-user-0002",
        "title": "DevOps / Platform Engineer",
        "company": "CloudBase",
        "location": "Austin, TX",
        "remote": False,
        "employment_type": "full-time",
        "description": (
            "We need a Platform Engineer to own our Kubernetes infrastructure on AWS. "
            "You'll manage CI/CD pipelines, Terraform infrastructure-as-code, "
            "Prometheus/Grafana observability stack, and developer tooling."
        ),
        "required_skills": ["kubernetes", "aws", "terraform", "docker", "prometheus"],
        "preferred_skills": ["ansible", "helm", "grafana", "python"],
        "min_experience_years": 4.0,
        "seniority_level": "senior",
        "salary_min": 130000,
        "salary_max": 165000,
    },
]

DEMO_RESUMES = [
    {
        "id": "demo-resume-0001",
        "owner_id": "demo-user-0001",
        "filename": "alice_chen_resume.pdf",
        "file_type": "pdf",
        "file_size": 185344,
        "storage_path": "/tmp/uploads/demo_alice.pdf",
        "parse_status": "done",
        "candidate_name": "Alice Chen",
        "candidate_email": "alice.chen@email.com",
        "candidate_phone": "+1-415-555-0101",
        "candidate_location": "San Francisco, CA",
        "candidate_linkedin": "https://linkedin.com/in/alicechen",
        "candidate_github": "https://github.com/alicechen",
        "skills": [
            {"name": "python", "level": "expert", "category": "programming"},
            {"name": "fastapi", "level": "expert", "category": "framework"},
            {"name": "postgresql", "level": "advanced", "category": "database"},
            {"name": "docker", "level": "advanced", "category": "devops"},
            {"name": "kubernetes", "level": "advanced", "category": "devops"},
            {"name": "aws", "level": "intermediate", "category": "cloud"},
            {"name": "redis", "level": "advanced", "category": "database"},
            {"name": "kafka", "level": "intermediate", "category": "data"},
        ],
        "experience": [
            {
                "title": "Senior Software Engineer",
                "company": "FinTech Co",
                "start_date": "Mar 2020",
                "end_date": None,
                "duration_months": 57,
                "is_current": True,
                "description": "Led microservices team building real-time payment processing.",
                "technologies": ["python", "fastapi", "postgresql", "redis", "kafka"],
                "achievements": [
                    "Reduced p99 API latency from 2.1s to 340ms (83% improvement)",
                    "Led team of 6 engineers across 2 time zones",
                    "Processed $2B+ in transactions with 99.98% uptime",
                ],
            },
            {
                "title": "Software Engineer",
                "company": "Startup Labs",
                "start_date": "Jun 2017",
                "end_date": "Feb 2020",
                "duration_months": 32,
                "is_current": False,
                "description": "Backend APIs for SaaS product serving 50K+ customers.",
                "technologies": ["python", "django", "postgresql", "docker"],
                "achievements": [
                    "Built CI/CD pipeline reducing deployment time by 60%",
                    "Increased test coverage from 20% to 91%",
                ],
            },
        ],
        "education": [
            {
                "degree": "Master's",
                "field_of_study": "Computer Science",
                "institution": "Stanford University",
                "graduation_year": 2017,
                "gpa": 3.9,
            }
        ],
        "certifications": [
            {"name": "AWS Certified Solutions Architect — Professional", "date": "2022"},
            {"name": "CKA — Certified Kubernetes Administrator", "date": "2023"},
        ],
        "languages": ["English", "Mandarin"],
        "total_experience_months": 89,
        "seniority_level": "senior",
        "overall_score": 91.5,
        "skills_score": 92.0,
        "experience_score": 95.0,
        "education_score": 90.0,
        "format_score": 88.0,
        "ats_score": 89.0,
        "score_breakdown": {},
        "raw_text": "Alice Chen\nSenior Software Engineer\nalice.chen@email.com",
    },
    {
        "id": "demo-resume-0002",
        "owner_id": "demo-user-0001",
        "filename": "bob_kumar_resume.pdf",
        "file_type": "pdf",
        "file_size": 142000,
        "storage_path": "/tmp/uploads/demo_bob.pdf",
        "parse_status": "done",
        "candidate_name": "Bob Kumar",
        "candidate_email": "bob.kumar@email.com",
        "candidate_phone": "+1-212-555-0102",
        "candidate_location": "New York, NY",
        "candidate_linkedin": "https://linkedin.com/in/bobkumar",
        "candidate_github": "https://github.com/bobkumar",
        "skills": [
            {"name": "python", "level": "expert", "category": "programming"},
            {"name": "fastapi", "level": "advanced", "category": "framework"},
            {"name": "postgresql", "level": "advanced", "category": "database"},
            {"name": "docker", "level": "intermediate", "category": "devops"},
        ],
        "experience": [
            {
                "title": "Backend Engineer",
                "company": "MediaStream",
                "start_date": "Jan 2021",
                "end_date": None,
                "duration_months": 41,
                "is_current": True,
                "description": "Developed REST APIs for video streaming platform.",
                "technologies": ["python", "fastapi", "postgresql"],
                "achievements": [
                    "Served 5M daily active users",
                    "Reduced database query time by 45% through indexing",
                ],
            },
        ],
        "education": [
            {
                "degree": "Bachelor's",
                "field_of_study": "Computer Engineering",
                "institution": "NYU",
                "graduation_year": 2020,
                "gpa": 3.6,
            }
        ],
        "certifications": [],
        "languages": ["English", "Hindi"],
        "total_experience_months": 41,
        "seniority_level": "mid",
        "overall_score": 74.5,
        "skills_score": 72.0,
        "experience_score": 70.0,
        "education_score": 75.0,
        "format_score": 82.0,
        "ats_score": 71.0,
        "score_breakdown": {},
        "raw_text": "Bob Kumar\nBackend Engineer\nbob.kumar@email.com",
    },
]

DEMO_MATCHES = [
    {
        "id": "demo-match-0001",
        "resume_id": "demo-resume-0001",
        "job_id": "demo-job-0001",
        "overall_similarity": 0.915,
        "semantic_similarity": 0.92,
        "skill_overlap_score": 0.93,
        "experience_match_score": 1.0,
        "education_match_score": 1.0,
        "keyword_match_score": 0.82,
        "matched_skills": ["python", "fastapi", "postgresql", "docker", "kubernetes", "aws"],
        "missing_skills": [],
        "extra_skills": ["redis", "kafka"],
        "match_explanation": "Match Score: 91% (Excellent)\n\nThis candidate matches all 6 required skills. Strong match.",
        "improvement_suggestions": [],
        "learning_recommendations": [],
        "interview_questions": [
            "Describe your experience with high-throughput Kafka consumers.",
            "How did you achieve the 83% latency reduction at FinTech Co?",
        ],
        "ats_compatibility_score": 89.0,
        "ats_issues": [],
        "ats_suggestions": [],
        "rank": 1,
    },
    {
        "id": "demo-match-0002",
        "resume_id": "demo-resume-0002",
        "job_id": "demo-job-0001",
        "overall_similarity": 0.742,
        "semantic_similarity": 0.76,
        "skill_overlap_score": 0.67,
        "experience_match_score": 0.70,
        "education_match_score": 1.0,
        "keyword_match_score": 0.60,
        "matched_skills": ["python", "fastapi", "postgresql", "docker"],
        "missing_skills": ["kubernetes", "aws"],
        "extra_skills": [],
        "match_explanation": "Match Score: 74% (Good)\n\nMissing 2 required skills: kubernetes, aws.",
        "improvement_suggestions": [
            {
                "category": "skills",
                "priority": "high",
                "issue": "Missing kubernetes and aws",
                "suggestion": "Add these skills if you have any project experience with them",
                "impact_score": 18.0,
            }
        ],
        "learning_recommendations": [
            {
                "skill": "kubernetes",
                "reason": "Required by the target role",
                "priority": "high",
                "market_demand": "high",
                "resources": [{"name": "CKA Certification", "url": "https://training.linuxfoundation.org/certification/cka"}],
                "estimated_time_weeks": 12,
            }
        ],
        "interview_questions": [
            "How would you containerise a Python application for production?",
            "Explain your database indexing strategy at MediaStream.",
        ],
        "ats_compatibility_score": 71.0,
        "ats_issues": [{"type": "missing_keywords", "severity": "high", "message": "Missing kubernetes, aws"}],
        "ats_suggestions": ["Add kubernetes and aws to your skills section"],
        "rank": 2,
    },
]


async def seed():
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        print("Seeding users...")
        for u in DEMO_USERS:
            existing = await session.get(User, u["id"])
            if not existing:
                user = User(
                    id=u["id"],
                    email=u["email"],
                    full_name=u["full_name"],
                    hashed_password=hash_password(u["password"]),
                )
                session.add(user)
        await session.commit()

        print("Seeding jobs...")
        for j in DEMO_JOBS:
            existing = await session.get(Job, j["id"])
            if not existing:
                job = Job(**{k: v for k, v in j.items()})
                session.add(job)
        await session.commit()

        print("Seeding resumes...")
        for r in DEMO_RESUMES:
            existing = await session.get(Resume, r["id"])
            if not existing:
                resume = Resume(**{k: v for k, v in r.items()})
                session.add(resume)
        await session.commit()

        print("Seeding matches...")
        for m in DEMO_MATCHES:
            existing = await session.get(ResumeJobMatch, m["id"])
            if not existing:
                match = ResumeJobMatch(**{k: v for k, v in m.items()})
                session.add(match)
        await session.commit()

        print("\n✅ Demo data seeded successfully!")
        print("\nDemo credentials:")
        for u in DEMO_USERS:
            print(f"  Email: {u['email']}  Password: {u['password']}")
        print("\nLogin at: http://localhost:8000/docs")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
