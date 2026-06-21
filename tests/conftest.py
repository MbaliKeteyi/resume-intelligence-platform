"""
Pytest configuration with async DB, Redis mock, and shared fixtures.
"""
import asyncio
import pytest
import pytest_asyncio
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.models.models import User, Resume, Job
from app.main import create_app

# ── Test Database ─────────────────────────────────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test.db"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    poolclass=NullPool,
    echo=False,
)

TestSessionLocal = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="session")
async def setup_db():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session(setup_db) -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture
async def app(db_session: AsyncSession) -> FastAPI:
    application = create_app()

    async def override_get_db():
        yield db_session

    application.dependency_overrides[get_db] = override_get_db

    # Mock Celery tasks so they don't actually run
    with patch("app.api.v1.endpoints.resumes.process_resume") as mock_task:
        mock_task.delay = MagicMock()
        with patch("app.api.v1.endpoints.matching.compute_match_task") as mock_match:
            mock_match.delay = MagicMock()
            yield application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


# ── User Fixtures ─────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    user = User(
        id="test-user-id-0001",
        email="test@example.com",
        full_name="Test User",
        hashed_password=hash_password("testpassword123"),
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest_asyncio.fixture
async def superuser(db_session: AsyncSession) -> User:
    user = User(
        id="admin-user-id-0001",
        email="admin@example.com",
        full_name="Admin User",
        hashed_password=hash_password("adminpassword123"),
        is_active=True,
        is_superuser=True,
    )
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.fixture
def auth_headers(test_user: User) -> dict:
    token = create_access_token(test_user.id)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(superuser: User) -> dict:
    token = create_access_token(superuser.id)
    return {"Authorization": f"Bearer {token}"}


# ── Resume Fixtures ───────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def sample_resume(db_session: AsyncSession, test_user: User) -> Resume:
    resume = Resume(
        id="resume-id-0001",
        owner_id=test_user.id,
        filename="john_doe_resume.pdf",
        file_type="pdf",
        file_size=102400,
        storage_path="/tmp/test_resume.pdf",
        parse_status="done",
        candidate_name="John Doe",
        candidate_email="john.doe@email.com",
        candidate_phone="+1-555-0100",
        candidate_location="San Francisco, CA",
        candidate_linkedin="https://linkedin.com/in/johndoe",
        candidate_github="https://github.com/johndoe",
        skills=[
            {"name": "python", "level": "expert", "category": "programming"},
            {"name": "fastapi", "level": "advanced", "category": "framework"},
            {"name": "postgresql", "level": "intermediate", "category": "database"},
            {"name": "docker", "level": "advanced", "category": "devops"},
            {"name": "kubernetes", "level": "intermediate", "category": "devops"},
            {"name": "aws", "level": "intermediate", "category": "cloud"},
        ],
        experience=[
            {
                "title": "Senior Software Engineer",
                "company": "TechCorp",
                "start_date": "Jan 2021",
                "end_date": "Present",
                "duration_months": 30,
                "is_current": True,
                "description": "Led development of microservices platform",
                "technologies": ["python", "fastapi", "postgresql"],
                "achievements": [
                    "Reduced API latency by 40% through query optimisation",
                    "Led team of 5 engineers",
                    "Deployed 12 microservices to Kubernetes",
                ],
            },
            {
                "title": "Software Engineer",
                "company": "StartupXYZ",
                "start_date": "Jun 2019",
                "end_date": "Dec 2020",
                "duration_months": 18,
                "is_current": False,
                "description": "Built backend APIs with Python",
                "technologies": ["python", "django"],
                "achievements": ["Increased test coverage from 30% to 85%"],
            },
        ],
        education=[
            {
                "degree": "Bachelor's",
                "field_of_study": "Computer Science",
                "institution": "State University",
                "graduation_year": 2019,
                "gpa": 3.7,
            }
        ],
        certifications=[
            {"name": "AWS Certified Solutions Architect", "date": "2022"}
        ],
        languages=["English"],
        total_experience_months=48,
        seniority_level="senior",
        overall_score=82.5,
        skills_score=85.0,
        experience_score=80.0,
        education_score=75.0,
        format_score=90.0,
        ats_score=78.0,
        score_breakdown={},
        raw_text="John Doe\nSenior Software Engineer\njohn.doe@email.com",
    )
    db_session.add(resume)
    await db_session.commit()
    await db_session.refresh(resume)
    return resume


@pytest_asyncio.fixture
async def sample_job(db_session: AsyncSession, test_user: User) -> Job:
    job = Job(
        id="job-id-0001",
        owner_id=test_user.id,
        title="Senior Backend Engineer",
        company="Acme Corp",
        location="San Francisco, CA",
        remote=True,
        employment_type="full-time",
        description=(
            "We are looking for a Senior Backend Engineer to join our platform team. "
            "You will build scalable APIs and services using Python, FastAPI, and PostgreSQL. "
            "Experience with Kubernetes, Docker, and AWS is required."
        ),
        requirements="5+ years Python. Experience with FastAPI, PostgreSQL, Docker, Kubernetes.",
        required_skills=["python", "fastapi", "postgresql", "docker", "kubernetes", "aws"],
        preferred_skills=["redis", "kafka", "terraform"],
        min_experience_years=5.0,
        seniority_level="senior",
        salary_min=140000,
        salary_max=180000,
        salary_currency="USD",
        is_active=True,
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)
    return job


# ── Shared Sample Text ────────────────────────────────────────────────────────

SAMPLE_RESUME_TEXT = """
John Doe
Senior Software Engineer
john.doe@email.com | +1-555-0100 | San Francisco, CA
linkedin.com/in/johndoe | github.com/johndoe

SUMMARY
Experienced software engineer with 4+ years building scalable backend systems.
Proficient in Python, FastAPI, PostgreSQL, Docker, and Kubernetes.

EXPERIENCE

Senior Software Engineer — TechCorp                      Jan 2021 – Present
- Reduced API latency by 40% through query optimisation
- Led team of 5 engineers across 3 time zones
- Deployed 12 microservices to Kubernetes cluster handling 1M req/day

Software Engineer — StartupXYZ                           Jun 2019 – Dec 2020
- Built REST APIs serving 50K daily active users
- Increased test coverage from 30% to 85%

EDUCATION
Bachelor of Science in Computer Science
State University, 2019 | GPA: 3.7

SKILLS
Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS, Redis, SQLAlchemy

CERTIFICATIONS
AWS Certified Solutions Architect – Associate (2022)
"""
