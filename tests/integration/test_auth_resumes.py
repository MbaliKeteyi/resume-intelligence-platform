"""
Integration tests for Auth and Resume API endpoints.
Uses the test database via conftest fixtures.
"""
import io
import pytest
from httpx import AsyncClient


# ── Auth Endpoints ────────────────────────────────────────────────────────────

class TestAuthEndpoints:

    @pytest.mark.asyncio
    async def test_register_new_user(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@example.com",
                "full_name": "New User",
                "password": "securepass123",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["full_name"] == "New User"
        assert "hashed_password" not in data
        assert "id" in data

    @pytest.mark.asyncio
    async def test_register_duplicate_email_fails(self, client: AsyncClient, test_user):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "test@example.com",  # already used by test_user
                "full_name": "Duplicate",
                "password": "password123",
            },
        )
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_login_valid_credentials(self, client: AsyncClient, test_user):
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "test@example.com", "password": "testpassword123"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    @pytest.mark.asyncio
    async def test_login_wrong_password(self, client: AsyncClient, test_user):
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "test@example.com", "password": "wrongpassword"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_login_unknown_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/login",
            data={"username": "nobody@nowhere.com", "password": "password"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_get_me_authenticated(self, client: AsyncClient, test_user, auth_headers):
        response = await client.get("/api/v1/auth/me", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email

    @pytest.mark.asyncio
    async def test_get_me_unauthenticated(self, client: AsyncClient):
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_refresh_token(self, client: AsyncClient, test_user):
        # First login to get tokens
        login_response = await client.post(
            "/api/v1/auth/login",
            data={"username": "test@example.com", "password": "testpassword123"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        refresh_token = login_response.json()["refresh_token"]

        # Use refresh token to get new access token
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert response.status_code == 200
        assert "access_token" in response.json()

    @pytest.mark.asyncio
    async def test_refresh_with_invalid_token(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid.token.here"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_access_token_used_as_refresh_fails(self, client: AsyncClient, auth_headers):
        # Extract access token
        token = auth_headers["Authorization"].split(" ")[1]
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": token},
        )
        assert response.status_code == 401


# ── Resume Endpoints ──────────────────────────────────────────────────────────

class TestResumeEndpoints:

    @pytest.mark.asyncio
    async def test_upload_pdf_resume(self, client: AsyncClient, auth_headers):
        fake_pdf = b"%PDF-1.4 fake pdf content for testing purposes only"
        response = await client.post(
            "/api/v1/resumes/upload",
            headers=auth_headers,
            files={"file": ("test_resume.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        )
        assert response.status_code == 202
        data = response.json()
        assert "id" in data
        assert data["parse_status"] in ("pending", "processing")
        assert data["filename"] == "test_resume.pdf"

    @pytest.mark.asyncio
    async def test_upload_requires_auth(self, client: AsyncClient):
        fake_pdf = b"%PDF-1.4 content"
        response = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("test.pdf", io.BytesIO(fake_pdf), "application/pdf")},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_upload_invalid_file_type_rejected(self, client: AsyncClient, auth_headers):
        response = await client.post(
            "/api/v1/resumes/upload",
            headers=auth_headers,
            files={"file": ("malware.exe", io.BytesIO(b"MZ..."), "application/octet-stream")},
        )
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_list_resumes_empty(self, client: AsyncClient, auth_headers):
        response = await client.get("/api/v1/resumes", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "items" in data
        assert isinstance(data["items"], list)

    @pytest.mark.asyncio
    async def test_list_resumes_pagination(self, client: AsyncClient, auth_headers, sample_resume):
        response = await client.get(
            "/api/v1/resumes?page=1&page_size=10",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 10

    @pytest.mark.asyncio
    async def test_get_resume_by_id(self, client: AsyncClient, auth_headers, sample_resume):
        response = await client.get(
            f"/api/v1/resumes/{sample_resume.id}",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(sample_resume.id)
        assert data["candidate_name"] == "John Doe"
        assert data["candidate_email"] == "john.doe@email.com"

    @pytest.mark.asyncio
    async def test_get_resume_not_found(self, client: AsyncClient, auth_headers):
        response = await client.get(
            "/api/v1/resumes/00000000-0000-0000-0000-000000000000",
            headers=auth_headers,
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_resume_wrong_user(self, client: AsyncClient, superuser, admin_headers, sample_resume):
        # sample_resume belongs to test_user, admin should not see it
        response = await client.get(
            f"/api/v1/resumes/{sample_resume.id}",
            headers=admin_headers,
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_get_resume_score(self, client: AsyncClient, auth_headers, sample_resume):
        response = await client.get(
            f"/api/v1/resumes/{sample_resume.id}/score",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "overall_score" in data
        assert "grade" in data
        assert "skills_score" in data
        assert 0 <= data["overall_score"] <= 100

    @pytest.mark.asyncio
    async def test_get_ats_report(self, client: AsyncClient, auth_headers, sample_resume):
        response = await client.get(
            f"/api/v1/resumes/{sample_resume.id}/ats",
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "score" in data
        assert "issues" in data
        assert "suggestions" in data
        assert isinstance(data["suggestions"], list)

    @pytest.mark.asyncio
    async def test_delete_resume(self, client: AsyncClient, auth_headers, db_session):
        from app.models.models import Resume
        from app.core.security import hash_password

        # Create a disposable resume to delete
        import uuid
        resume = Resume(
            id=str(uuid.uuid4()),
            owner_id="test-user-id-0001",
            filename="delete_me.pdf",
            file_type="pdf",
            file_size=1024,
            storage_path="/tmp/nonexistent_file.pdf",
            parse_status="done",
        )
        db_session.add(resume)
        await db_session.commit()

        response = await client.delete(
            f"/api/v1/resumes/{resume.id}",
            headers=auth_headers,
        )
        assert response.status_code == 204

        # Verify it's gone
        get_response = await client.get(
            f"/api/v1/resumes/{resume.id}",
            headers=auth_headers,
        )
        assert get_response.status_code == 404

    @pytest.mark.asyncio
    async def test_score_unprocessed_resume_returns_409(
        self, client: AsyncClient, auth_headers, db_session
    ):
        import uuid
        from app.models.models import Resume

        resume = Resume(
            id=str(uuid.uuid4()),
            owner_id="test-user-id-0001",
            filename="pending.pdf",
            file_type="pdf",
            file_size=1024,
            storage_path="/tmp/pending.pdf",
            parse_status="pending",
        )
        db_session.add(resume)
        await db_session.commit()

        response = await client.get(
            f"/api/v1/resumes/{resume.id}/score",
            headers=auth_headers,
        )
        assert response.status_code == 409
