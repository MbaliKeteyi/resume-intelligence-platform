"""
End-to-end tests: full resume-upload → match → recommendations workflow.
Performance tests: response time budgets for critical paths.
"""
import io
import time
import pytest
import asyncio
from unittest.mock import MagicMock, patch, AsyncMock
from httpx import AsyncClient


# ── E2E: Full Workflow ────────────────────────────────────────────────────────

class TestFullWorkflow:
    """
    End-to-end: Register → Upload Resume → Create Job → Match → View Results
    """

    @pytest.mark.asyncio
    async def test_complete_resume_matching_workflow(self, client: AsyncClient):
        """
        Full happy-path test covering all major platform features.
        """
        # ── Step 1: Register ──────────────────────────────────────────────────
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "e2e_user@test.com",
                "full_name": "E2E Test User",
                "password": "e2epassword123",
            },
        )
        assert reg.status_code == 201, f"Registration failed: {reg.text}"

        # ── Step 2: Login ──────────────────────────────────────────────────────
        login = await client.post(
            "/api/v1/auth/login",
            data={"username": "e2e_user@test.com", "password": "e2epassword123"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert login.status_code == 200
        access_token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}

        # ── Step 3: Upload Resume ──────────────────────────────────────────────
        resume_content = b"Fake PDF bytes for testing"
        upload = await client.post(
            "/api/v1/resumes/upload",
            headers=headers,
            files={"file": ("e2e_resume.pdf", io.BytesIO(resume_content), "application/pdf")},
        )
        assert upload.status_code == 202
        resume_id = upload.json()["id"]

        # ── Step 4: Create Job ─────────────────────────────────────────────────
        with patch("app.api.v1.endpoints.jobs._embedding") as mock_emb:
            mock_emb.upsert_job.return_value = "emb-e2e-001"
            job_create = await client.post(
                "/api/v1/jobs",
                headers=headers,
                json={
                    "title": "E2E Test Job",
                    "company": "E2E Company",
                    "description": (
                        "We need a Python developer with FastAPI and PostgreSQL experience. "
                        "Docker and Kubernetes are required. Minimum 3 years experience."
                    ),
                    "min_experience_years": 3.0,
                },
            )
        assert job_create.status_code == 201
        job_id = job_create.json()["id"]

        # ── Step 5: List Resumes ───────────────────────────────────────────────
        list_res = await client.get("/api/v1/resumes", headers=headers)
        assert list_res.status_code == 200
        assert any(r["id"] == resume_id for r in list_res.json()["items"])

        # ── Step 6: List Jobs ──────────────────────────────────────────────────
        list_jobs = await client.get("/api/v1/jobs", headers=headers)
        assert list_jobs.status_code == 200
        assert any(j["id"] == job_id for j in list_jobs.json()["items"])

        # ── Step 7: Trigger Match ──────────────────────────────────────────────
        with patch("app.api.v1.endpoints.matching.compute_match_task") as mock_task:
            mock_task.delay = MagicMock()
            match_trigger = await client.post(
                "/api/v1/matches/compute",
                headers=headers,
                json={"resume_id": resume_id, "job_id": job_id, "force_recompute": True},
            )
        assert match_trigger.status_code == 202

        # ── Step 8: Analytics Overview ─────────────────────────────────────────
        analytics = await client.get("/api/v1/analytics/overview", headers=headers)
        assert analytics.status_code == 200
        assert analytics.json()["total_resumes"] >= 1

        # ── Step 9: Cleanup ────────────────────────────────────────────────────
        with patch("app.api.v1.endpoints.jobs._embedding"):
            await client.delete(f"/api/v1/jobs/{job_id}", headers=headers)

        await client.delete(f"/api/v1/resumes/{resume_id}", headers=headers)

    @pytest.mark.asyncio
    async def test_skill_gap_drives_recommendations(
        self, client: AsyncClient, auth_headers, db_session, sample_resume, sample_job
    ):
        """Verify that a match with skill gaps yields learning recommendations."""
        import uuid
        from app.models.models import ResumeJobMatch

        match = ResumeJobMatch(
            id=str(uuid.uuid4()),
            resume_id=str(sample_resume.id),
            job_id=str(sample_job.id),
            overall_similarity=0.65,
            semantic_similarity=0.70,
            skill_overlap_score=0.60,
            experience_match_score=0.90,
            education_match_score=1.0,
            keyword_match_score=0.55,
            matched_skills=["python", "fastapi", "postgresql"],
            missing_skills=["kubernetes", "kafka", "terraform"],
            extra_skills=["aws"],
            match_explanation="Good match with some skill gaps.",
            score_breakdown={},
            improvement_suggestions=[
                {
                    "category": "skills",
                    "priority": "high",
                    "issue": "Missing kubernetes",
                    "suggestion": "Learn Kubernetes",
                    "impact_score": 15.0,
                }
            ],
            learning_recommendations=[
                {
                    "skill": "kubernetes",
                    "reason": "Required by the role",
                    "priority": "high",
                    "market_demand": "high",
                    "resources": [{"name": "K8s Course", "url": "https://example.com"}],
                    "estimated_time_weeks": 6,
                }
            ],
            interview_questions=["Describe a Kubernetes deployment you've managed."],
            ats_compatibility_score=75.0,
            ats_issues=[],
            ats_suggestions=["Add kubernetes to your skills section"],
        )
        db_session.add(match)
        await db_session.commit()

        response = await client.get(
            f"/api/v1/matches/{sample_resume.id}/{sample_job.id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()

        # Verify skill gap data
        assert "kubernetes" in data["skill_gap"]["missing_skills"]
        assert "python" in data["skill_gap"]["matched_skills"]

        # Verify recommendations are present
        assert len(data["improvement_suggestions"]) >= 1
        assert len(data["learning_recommendations"]) >= 1
        assert any(
            "kubernetes" in str(r).lower()
            for r in data["learning_recommendations"]
        )


# ── Performance Tests ─────────────────────────────────────────────────────────

class TestResponseTimeBudgets:
    """
    Verify that endpoints respond within acceptable time budgets.
    These are soft limits — CI may be slower than production.
    """

    @pytest.mark.asyncio
    async def test_health_endpoint_fast(self, client: AsyncClient):
        start = time.perf_counter()
        response = await client.get("/health")
        elapsed = time.perf_counter() - start
        assert response.status_code == 200
        assert elapsed < 0.5, f"Health check too slow: {elapsed:.3f}s"

    @pytest.mark.asyncio
    async def test_list_resumes_fast(self, client: AsyncClient, auth_headers):
        start = time.perf_counter()
        response = await client.get("/api/v1/resumes", headers=auth_headers)
        elapsed = time.perf_counter() - start
        assert response.status_code == 200
        assert elapsed < 1.0, f"List resumes too slow: {elapsed:.3f}s"

    @pytest.mark.asyncio
    async def test_list_jobs_fast(self, client: AsyncClient, auth_headers):
        start = time.perf_counter()
        response = await client.get("/api/v1/jobs", headers=auth_headers)
        elapsed = time.perf_counter() - start
        assert response.status_code == 200
        assert elapsed < 1.0, f"List jobs too slow: {elapsed:.3f}s"

    @pytest.mark.asyncio
    async def test_concurrent_requests_handled(self, client: AsyncClient, auth_headers):
        """10 concurrent GET /resumes requests should all succeed."""
        tasks = [
            client.get("/api/v1/resumes", headers=auth_headers)
            for _ in range(10)
        ]
        responses = await asyncio.gather(*tasks)
        for r in responses:
            assert r.status_code == 200

    @pytest.mark.asyncio
    async def test_analytics_overview_fast(self, client: AsyncClient, auth_headers):
        start = time.perf_counter()
        response = await client.get("/api/v1/analytics/overview", headers=auth_headers)
        elapsed = time.perf_counter() - start
        assert response.status_code == 200
        assert elapsed < 2.0, f"Analytics too slow: {elapsed:.3f}s"


# ── Locust Load Test File ─────────────────────────────────────────────────────
# Run with: locust -f tests/performance/locustfile.py --host http://localhost:8000

LOCUST_FILE_CONTENT = '''"""
Locust load testing configuration.
Run: locust -f locustfile.py --host http://localhost:8000
"""
from locust import HttpUser, task, between
import json
import random


class ResumeIntelligenceUser(HttpUser):
    wait_time = between(1, 3)
    token = None

    def on_start(self):
        """Login before starting tasks."""
        response = self.client.post(
            "/api/v1/auth/login",
            data={"username": "loadtest@example.com", "password": "loadtest123"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code == 200:
            self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    @task(5)
    def list_resumes(self):
        self.client.get("/api/v1/resumes", headers=self.headers)

    @task(5)
    def list_jobs(self):
        self.client.get("/api/v1/jobs", headers=self.headers)

    @task(3)
    def analytics_overview(self):
        self.client.get("/api/v1/analytics/overview", headers=self.headers)

    @task(2)
    def skill_market_analysis(self):
        skills = random.choice(["python,docker", "kubernetes,aws", "fastapi,postgresql"])
        self.client.get(
            f"/api/v1/analytics/skills/market?skills={skills}",
            headers=self.headers,
        )

    @task(1)
    def health_check(self):
        self.client.get("/health")
'''
