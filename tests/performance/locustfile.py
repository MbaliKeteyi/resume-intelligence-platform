"""
Locust load testing configuration.
Run: locust -f tests/performance/locustfile.py --host http://localhost:8000 --users 50 --spawn-rate 5

Scenarios:
  - Normal load:   50 users,  5/s spawn  → baseline throughput
  - Stress test:  200 users, 20/s spawn  → find breaking point
  - Spike test:   500 users, 50/s spawn  → recovery behaviour
"""
from locust import HttpUser, task, between, events
import random
import json


RESUME_IDS = []   # populated after seeding
JOB_IDS = []


class ResumeIntelligenceUser(HttpUser):
    """Simulates a typical platform user."""

    wait_time = between(1, 3)
    token = None

    def on_start(self):
        """Authenticate before running tasks."""
        response = self.client.post(
            "/api/v1/auth/login",
            data={
                "username": "loadtest@example.com",
                "password": "LoadTest!123",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code == 200:
            self.token = response.json().get("access_token")
        self.headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}

    # ── Read-heavy tasks (most traffic) ──────────────────────────────────────

    @task(10)
    def list_resumes(self):
        page = random.randint(1, 3)
        self.client.get(
            f"/api/v1/resumes?page={page}&page_size=20",
            headers=self.headers,
            name="GET /api/v1/resumes",
        )

    @task(10)
    def list_jobs(self):
        self.client.get(
            "/api/v1/jobs",
            headers=self.headers,
            name="GET /api/v1/jobs",
        )

    @task(5)
    def analytics_overview(self):
        self.client.get(
            "/api/v1/analytics/overview",
            headers=self.headers,
            name="GET /api/v1/analytics/overview",
        )

    @task(3)
    def skill_market_analysis(self):
        skill_combos = [
            "python,docker,kubernetes",
            "aws,terraform,ansible",
            "fastapi,postgresql,redis",
            "pytorch,tensorflow,scikit-learn",
            "react,typescript,nextjs",
        ]
        skills = random.choice(skill_combos)
        self.client.get(
            f"/api/v1/analytics/skills/market?skills={skills}",
            headers=self.headers,
            name="GET /api/v1/analytics/skills/market",
        )

    # ── Write tasks (lower frequency) ────────────────────────────────────────

    @task(2)
    def create_job(self):
        titles = [
            "Senior Python Engineer",
            "ML Engineer",
            "Platform Engineer",
            "Backend Developer",
            "DevOps Engineer",
        ]
        self.client.post(
            "/api/v1/jobs",
            headers={**self.headers, "Content-Type": "application/json"},
            json={
                "title": random.choice(titles),
                "company": f"Company-{random.randint(1, 100)}",
                "description": (
                    "Looking for an experienced engineer with Python, FastAPI, "
                    "PostgreSQL, Docker, and Kubernetes skills. "
                    "5+ years of professional experience required. "
                    "AWS certification is a plus."
                ),
                "min_experience_years": random.choice([2.0, 3.0, 5.0]),
                "remote": random.choice([True, False]),
            },
            name="POST /api/v1/jobs",
        )

    # ── Health check ──────────────────────────────────────────────────────────

    @task(1)
    def health_check(self):
        self.client.get("/health", name="GET /health")

    # ── Match trigger (expensive — low weight) ────────────────────────────────

    @task(1)
    def trigger_match(self):
        if not RESUME_IDS or not JOB_IDS:
            return
        self.client.post(
            "/api/v1/matches/compute",
            headers={**self.headers, "Content-Type": "application/json"},
            json={
                "resume_id": random.choice(RESUME_IDS),
                "job_id": random.choice(JOB_IDS),
                "force_recompute": False,
            },
            name="POST /api/v1/matches/compute",
        )


class AdminUser(HttpUser):
    """Simulates an admin user doing analytics queries."""

    wait_time = between(2, 5)
    token = None

    def on_start(self):
        response = self.client.post(
            "/api/v1/auth/login",
            data={"username": "admin@example.com", "password": "AdminPass!123"},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code == 200:
            self.token = response.json().get("access_token")
        self.headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @task(3)
    def analytics_overview(self):
        self.client.get("/api/v1/analytics/overview", headers=self.headers)

    @task(2)
    def match_summary(self):
        self.client.get("/api/v1/analytics/matches/summary", headers=self.headers)

    @task(1)
    def semantic_search(self):
        queries = [
            "senior python engineer microservices",
            "machine learning tensorflow pytorch",
            "kubernetes devops platform engineer",
        ]
        self.client.post(
            "/api/v1/analytics/search/jobs",
            headers={**self.headers, "Content-Type": "application/json"},
            json={"query": random.choice(queries), "top_k": 5},
            name="POST /api/v1/analytics/search/jobs",
        )
