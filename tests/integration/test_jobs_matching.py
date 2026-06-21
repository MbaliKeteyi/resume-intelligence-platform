"""
Integration tests for Job and Matching API endpoints.
"""
import pytest
from unittest.mock import patch, MagicMock
from httpx import AsyncClient


class TestJobEndpoints:

    @pytest.mark.asyncio
    async def test_create_job(self, client: AsyncClient, auth_headers):
        with patch("app.api.v1.endpoints.jobs._embedding") as mock_emb:
            mock_emb.upsert_job.return_value = "emb-id-001"
            response = await client.post(
                "/api/v1/jobs",
                headers=auth_headers,
                json={
                    "title": "Senior Python Engineer",
                    "company": "Acme Corp",
                    "location": "Remote",
                    "remote": True,
                    "employment_type": "full-time",
                    "description": (
                        "We need an experienced Python developer with FastAPI "
                        "and PostgreSQL skills. Minimum 5 years experience required. "
                        "Experience with Docker and Kubernetes is essential."
                    ),
                    "min_experience_years": 5.0,
                },
            )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Senior Python Engineer"
        assert data["company"] == "Acme Corp"
        assert data["remote"] is True
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_job_requires_auth(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/jobs",
            json={"title": "Dev", "description": "A long enough description for the job posting."},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_create_job_description_too_short(self, client: AsyncClient, auth_headers):
        response = await client.post(
            "/api/v1/jobs",
            headers=auth_headers,
            json={"title": "Dev", "description": "Short"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_list_jobs(self, client: AsyncClient, auth_headers, sample_job):
        response = await client.get("/api/v1/jobs", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] >= 1
        assert any(item["id"] == str(sample_job.id) for item in data["items"])

    @pytest.mark.asyncio
    async def test_get_job_by_id(self, client: AsyncClient, auth_headers, sample_job):
        response = await client.get(
            f"/api/v1/jobs/{sample_job.id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["title"] == sample_job.title
        assert data["company"] == sample_job.company

    @pytest.mark.asyncio
    async def test_get_job_not_found(self, client: AsyncClient, auth_headers):
        response = await client.get(
            "/api/v1/jobs/nonexistent-id",
            headers=auth_headers,
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_update_job(self, client: AsyncClient, auth_headers, sample_job):
        with patch("app.api.v1.endpoints.jobs._embedding") as mock_emb:
            response = await client.put(
                f"/api/v1/jobs/{sample_job.id}",
                headers=auth_headers,
                json={
                    "title": "Updated Title",
                    "description": (
                        "Updated description with Python, FastAPI, and Docker requirements. "
                        "Looking for a senior engineer with 5+ years experience."
                    ),
                },
            )
        assert response.status_code == 200
        assert response.json()["title"] == "Updated Title"

    @pytest.mark.asyncio
    async def test_delete_job(self, client: AsyncClient, auth_headers, db_session):
        import uuid
        from app.models.models import Job

        job = Job(
            id=str(uuid.uuid4()),
            owner_id="test-user-id-0001",
            title="Job to Delete",
            description="A job that will be deleted in this test case for cleanup.",
            is_active=True,
        )
        db_session.add(job)
        await db_session.commit()

        with patch("app.api.v1.endpoints.jobs._embedding"):
            response = await client.delete(
                f"/api/v1/jobs/{job.id}",
                headers=auth_headers,
            )
        assert response.status_code == 204

    @pytest.mark.asyncio
    async def test_job_skills_extracted_from_description(self, client: AsyncClient, auth_headers):
        with patch("app.api.v1.endpoints.jobs._embedding") as mock_emb:
            mock_emb.upsert_job.return_value = "emb-001"
            response = await client.post(
                "/api/v1/jobs",
                headers=auth_headers,
                json={
                    "title": "Backend Engineer",
                    "description": (
                        "Required: Python, FastAPI, PostgreSQL, Docker, Kubernetes. "
                        "You will build microservices and deploy to AWS. "
                        "Redis experience is a bonus. Minimum 3 years experience."
                    ),
                },
            )
        assert response.status_code == 201
        data = response.json()
        # NLP should have extracted at least some skills
        assert len(data["required_skills"]) >= 2


class TestMatchingEndpoints:

    @pytest.mark.asyncio
    async def test_trigger_match_compute(
        self, client: AsyncClient, auth_headers, sample_resume, sample_job
    ):
        with patch("app.api.v1.endpoints.matching.compute_match_task") as mock_task:
            mock_task.delay = MagicMock()
            response = await client.post(
                "/api/v1/matches/compute",
                headers=auth_headers,
                json={
                    "resume_id": str(sample_resume.id),
                    "job_id": str(sample_job.id),
                    "force_recompute": True,
                },
            )
        assert response.status_code == 202
        data = response.json()
        assert data["status"] in ("processing", "cached")

    @pytest.mark.asyncio
    async def test_get_match_not_found(
        self, client: AsyncClient, auth_headers, sample_resume, sample_job
    ):
        response = await client.get(
            f"/api/v1/matches/{sample_resume.id}/{sample_job.id}",
            headers=auth_headers,
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_match_result_after_compute(
        self, client: AsyncClient, auth_headers, db_session, sample_resume, sample_job
    ):
        """Seed a match directly and verify endpoint returns it."""
        import uuid
        from app.models.models import ResumeJobMatch

        match = ResumeJobMatch(
            id=str(uuid.uuid4()),
            resume_id=str(sample_resume.id),
            job_id=str(sample_job.id),
            overall_similarity=0.78,
            semantic_similarity=0.80,
            skill_overlap_score=0.75,
            experience_match_score=1.0,
            education_match_score=1.0,
            keyword_match_score=0.60,
            matched_skills=["python", "fastapi", "postgresql", "docker"],
            missing_skills=["kubernetes"],
            extra_skills=["aws"],
            match_explanation="Strong match — 78% overall compatibility.",
            score_breakdown={},
            improvement_suggestions=[],
            learning_recommendations=[],
            interview_questions=["Tell me about a challenging project."],
            ats_compatibility_score=82.0,
            ats_issues=[],
            ats_suggestions=[],
        )
        db_session.add(match)
        await db_session.commit()

        response = await client.get(
            f"/api/v1/matches/{sample_resume.id}/{sample_job.id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["score"]["percentage"] == pytest.approx(78.0, abs=0.5)
        assert "python" in data["skill_gap"]["matched_skills"]
        assert "kubernetes" in data["skill_gap"]["missing_skills"]

    @pytest.mark.asyncio
    async def test_get_candidate_rankings(
        self, client: AsyncClient, auth_headers, sample_job
    ):
        response = await client.get(
            f"/api/v1/matches/jobs/{sample_job.id}/rankings",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "rankings" in data
        assert "total_candidates" in data
        assert data["job_title"] == sample_job.title

    @pytest.mark.asyncio
    async def test_get_interview_prep(
        self, client: AsyncClient, auth_headers, sample_resume, sample_job
    ):
        response = await client.get(
            f"/api/v1/matches/{sample_resume.id}/{sample_job.id}/interview-prep",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "behavioral_questions" in data
        assert "technical_questions" in data
        assert "preparation_tips" in data
        assert len(data["behavioral_questions"]) >= 3
        assert len(data["technical_questions"]) >= 3

    @pytest.mark.asyncio
    async def test_match_resume_not_owned_fails(
        self, client: AsyncClient, admin_headers, sample_resume, sample_job
    ):
        """Admin user cannot trigger match for resume they don't own."""
        with patch("app.api.v1.endpoints.matching.compute_match_task") as mock_task:
            mock_task.delay = MagicMock()
            response = await client.post(
                "/api/v1/matches/compute",
                headers=admin_headers,
                json={
                    "resume_id": str(sample_resume.id),
                    "job_id": str(sample_job.id),
                },
            )
        assert response.status_code == 404


class TestAnalyticsEndpoints:

    @pytest.mark.asyncio
    async def test_analytics_overview(self, client: AsyncClient, auth_headers, sample_resume):
        response = await client.get("/api/v1/analytics/overview", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "total_resumes" in data
        assert "avg_score" in data
        assert "top_skills" in data
        assert data["total_resumes"] >= 1

    @pytest.mark.asyncio
    async def test_match_summary(self, client: AsyncClient, auth_headers):
        response = await client.get(
            "/api/v1/analytics/matches/summary",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "total_matches" in data
        assert "avg_similarity" in data

    @pytest.mark.asyncio
    async def test_skill_market_analysis(self, client: AsyncClient, auth_headers):
        response = await client.get(
            "/api/v1/analytics/skills/market?skills=python,kubernetes,docker",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 3
        skill_names = [item["skill"] for item in data]
        assert "python" in skill_names

    @pytest.mark.asyncio
    async def test_semantic_search_resumes(self, client: AsyncClient, auth_headers):
        with patch("app.api.v1.endpoints.analytics.EmbeddingService") as mock_cls:
            mock_svc = MagicMock()
            mock_svc.search_resumes.return_value = []
            mock_cls.return_value = mock_svc

            response = await client.post(
                "/api/v1/analytics/search/resumes",
                headers=auth_headers,
                json={"query": "senior python engineer", "top_k": 5},
            )
        assert response.status_code == 200
        assert "results" in response.json()

    @pytest.mark.asyncio
    async def test_semantic_search_jobs(self, client: AsyncClient, auth_headers):
        with patch("app.api.v1.endpoints.analytics.EmbeddingService") as mock_cls:
            mock_svc = MagicMock()
            mock_svc.search_jobs.return_value = []
            mock_cls.return_value = mock_svc

            response = await client.post(
                "/api/v1/analytics/search/jobs",
                headers=auth_headers,
                json={"query": "machine learning engineer pytorch", "top_k": 10},
            )
        assert response.status_code == 200
