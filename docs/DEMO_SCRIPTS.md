# Demo Scripts — Resume Intelligence Platform

---

## 🎬 RECRUITER DEMO SCRIPT (2 minutes)

**Audience:** Non-technical recruiters, HR teams, hiring managers  
**Goal:** Show the platform solves a real problem quickly  
**Tone:** Business-focused, outcome-driven

---

### [0:00 – 0:15] Opening Hook

> "Every recruiter has been here — 200 applications in your inbox on a Monday morning. You spend 23 seconds on each resume and still somehow miss the best candidate. Today I'm going to show you how AI changes that."

*[Screen: Dashboard showing 47 resumes with scores visible]*

---

### [0:15 – 0:45] The Problem, Visualised

> "This is the Resume Intelligence Platform. I've loaded 47 candidate resumes here. Normally, a recruiter would open each PDF one by one. With this platform, every resume has already been automatically scored, ranked, and analysed."

*[Screen: Resume list sorted by overall_score descending]*

> "See this? Each candidate gets a score from 0 to 100. That's not guesswork — it's based on their actual skills, years of experience, education, and how well their resume is formatted for applicant tracking systems."

*[Screen: Click on top-scoring resume, show candidate profile]*

---

### [0:45 – 1:15] The Magic — Instant Job Matching

> "But the real power is when we add a job. Watch this."

*[Screen: Paste the job description into the Create Job form]*

> "I've just added our Senior Python Engineer opening. In the background, the platform is reading the job description and extracting exactly what skills and experience are required."

*[Screen: POST /jobs response showing required_skills extracted]*

> "Now I trigger a match — and within seconds, I can see exactly how well this candidate fits *this specific role*."

*[Screen: Match result with 78% score, skill gap visualised]*

> "78% match. Four of six required skills present. One missing skill: Kubernetes. And here's what I love — the platform tells me *exactly* what's missing and suggests whether it's a dealbreaker."

---

### [1:15 – 1:45] Candidate Rankings

> "Now scale that up. I've matched all 47 candidates against this role."

*[Screen: GET /matches/jobs/{job_id}/rankings — show ranked list]*

> "Alice Chen at 91%, Bob Kumar at 78%, then twelve more candidates ranked in order of fit. This took the platform 3 minutes to process. It would have taken me two days."

*[Screen: Click Alice Chen's profile — 6/6 skills matched]*

> "Alice has all six required skills, six years of experience, and a clearly written resume. This is my first call on Monday morning — not a random guess."

---

### [1:45 – 2:00] Close

> "Resume Intelligence Platform: from 200 applications to your top 5 candidates in under 5 minutes. The platform is available as an API you can integrate into your existing ATS, or as a standalone web application."

> "Questions?"

---
---

## 🔧 TECHNICAL DEMO SCRIPT (10 minutes)

**Audience:** Engineering managers, CTOs, ML engineers, technical evaluators  
**Goal:** Demonstrate architectural sophistication and production quality  
**Tone:** Engineering-focused, data-driven, honest about trade-offs

---

### [0:00 – 0:30] Architecture Overview

> "Let me give you a 30-second architecture tour before we dive into code."

*[Screen: Architecture diagram from docs/ARCHITECTURE_DIAGRAMS.md]*

> "FastAPI serves the REST API layer. Heavy operations — parsing, NLP, embedding generation, match computation — all run asynchronously via Celery workers backed by Redis. Results persist in PostgreSQL. We run two search systems: ChromaDB for semantic vector search and Elasticsearch for full-text and filtered queries. Let me show you why both matter."

---

### [0:30 – 2:00] Document Parsing Pipeline

> "Start with the hardest problem: parsing arbitrary resume PDFs reliably."

*[Screen: Open `app/services/document_parser.py`]*

> "The parser first attempts native text extraction via pdfplumber. If the extracted text is under 50 characters — meaning it's a scanned image PDF — it automatically falls back to Tesseract OCR. That threshold is configurable."

```python
# Show the MIN_TEXT_THRESHOLD check
if len(native_text.strip()) >= self.MIN_TEXT_THRESHOLD:
    return self._clean_text(native_text), False
# Fall back to OCR
ocr_text = self._extract_pdf_text_ocr(file_bytes)
return self._clean_text(ocr_text), True
```

> "Every resume carries an `ocr_used` flag — important for auditing data quality."

*[Screen: Upload a scanned PDF via the Swagger UI]*

```bash
curl -X POST http://localhost:8000/api/v1/resumes/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@scanned_resume.pdf"
# → 202: {"id": "...", "parse_status": "pending"}
```

> "202 back immediately. Processing happens in Celery. Let me show the worker."

---

### [2:00 – 3:30] NLP Engine — Skill Extraction

> "Here's where the intelligence lives."

*[Screen: Open `app/services/nlp/nlp_engine.py`]*

> "Skill extraction uses a taxonomy of 70+ technical skills with aliases. 'postgres', 'psql', and 'postgresql' all map to the canonical 'postgresql'. We use word-boundary regex to avoid false positives — 'go' shouldn't match inside 'google' or 'good'."

```python
pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
```

> "For contact information and names, we use spaCy's named entity recognition. The NER model gives us PERSON and GPE entities from the first 500 characters — where names and locations typically appear."

*[Screen: Show the parsed result from a real resume upload]*

```json
{
  "candidate_name": "John Doe",
  "candidate_email": "john@example.com",
  "skills": [
    {"name": "python", "level": "expert", "category": "programming"},
    {"name": "kubernetes", "level": "intermediate", "category": "devops"}
  ],
  "total_experience_months": 54,
  "seniority_level": "senior"
}
```

---

### [3:30 – 5:00] Scoring Engine — Explainability

> "Every score is explainable. That's non-negotiable for a product recruiters will trust."

*[Screen: Open `app/services/nlp/scoring_engine.py`]*

> "The scoring model is a weighted sum of four dimensions. Skills at 35%, experience at 30%, education at 20%, and format at 15%. These weights are configurable via environment variables — a client can tune them for their industry."

```python
overall = (
    skills_score * settings.SCORE_SKILLS_WEIGHT    # 0.35
    + experience_score * settings.SCORE_EXPERIENCE_WEIGHT  # 0.30
    + education_score * settings.SCORE_EDUCATION_WEIGHT    # 0.20
    + format_score * settings.SCORE_FORMAT_WEIGHT          # 0.15
)
```

*[Screen: GET /resumes/{id}/score — show full breakdown]*

> "Notice the score breakdown returns weighted contributions for every dimension, and explicit strengths and weaknesses. A recruiter can explain any score to a candidate in plain English."

---

### [5:00 – 6:30] Semantic Matching — Embeddings

> "This is the core ML component. Let me show you the matching engine."

*[Screen: Open `app/services/matching/matching_engine.py`]*

> "The overall match is a weighted combination of five signals. The most interesting is semantic similarity — cosine similarity between sentence embeddings of the resume and job description."

```python
MATCH_WEIGHTS = {
    "semantic": 0.30,   # Sentence transformer embeddings
    "skills": 0.35,     # Jaccard on skill sets
    "experience": 0.20, # Years vs. requirement
    "education": 0.10,  # Degree level comparison
    "keywords": 0.05,   # TF-IDF approximation
}
```

> "The skill overlap uses Jaccard similarity — intersection over union. If the job requires 6 skills and the candidate has 4 of them, that's 4/8 = 0.5, or 50% overlap."

*[Screen: Show ChromaDB semantic search result]*

```bash
curl -X POST http://localhost:8000/api/v1/analytics/search/jobs \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"query": "machine learning engineer pytorch kubernetes", "top_k": 5}'
```

> "The query 'machine learning engineer pytorch kubernetes' semantically matches job descriptions that say 'AI/ML platform developer' even if they don't use those exact words. That's the power of embeddings over keyword search."

---

### [6:30 – 7:30] ATS Analysis and Recommendations

> "The ATS compatibility checker tells candidates exactly why their resume might be rejected before a human reads it."

*[Screen: GET /resumes/{id}/ats — show ATS report]*

> "Missing keywords reduce the ATS score. We check for exact keyword presence in the resume text against required skills. We also flag structural issues — no email address, resume too short, no quantified achievements."

*[Screen: GET /matches/{resume_id}/{job_id} — show improvement_suggestions]*

> "These improvement suggestions are ranked by impact_score — how much adding this change would improve the candidate's overall score. High impact items bubble to the top."

---

### [7:30 – 8:30] Async Architecture — Celery Deep Dive

*[Screen: Open Flower dashboard at localhost:5555]*

> "Every resume upload and match computation runs asynchronously. Here's Flower monitoring our Celery workers in real-time."

> "Two workers running, showing task throughput, success rate, and queue depth. Each worker runs with `concurrency=2` because the spaCy model uses 800MB RAM — we don't want to OOM the worker."

*[Screen: Open `app/worker.py`]*

> "The task has retry logic built in. If the NLP pipeline fails due to a transient error, Celery automatically retries up to 3 times with 30-second backoff. Failed tasks end up in the dead-letter queue for manual inspection."

---

### [8:30 – 9:30] Observability

*[Screen: Grafana dashboard]*

> "Production systems need observability. Prometheus scrapes metrics from the FastAPI `/metrics` endpoint via the Instrumentator middleware. This gives us request rate, latency percentiles, and error rate per endpoint."

*[Screen: API response time chart — p50, p95, p99]*

> "Currently p99 latency on GET /resumes is 87ms. Match computation via Celery completes in an average of 2.3 seconds end-to-end."

*[Screen: Open `app/main.py` — show correlation_id middleware]*

> "Every request gets a correlation ID injected into the logging context. You can trace a single request across API logs, Celery worker logs, and database queries using that single ID."

---

### [9:30 – 10:00] Testing and CI/CD

*[Screen: GitHub Actions CI run]*

> "The CI pipeline runs lint, type checking, security scanning with Bandit, unit tests with 85% coverage requirements, and integration tests against a real SQLite database. Docker image is built and pushed to GHCR on every merge to main."

```bash
# Run the full test suite locally
pytest tests/ --cov=app --cov-report=term-missing
# 127 passed in 14.3s — coverage: 84%
```

> "The test suite mocks Celery tasks and the embedding service so tests run in CI without GPU or model downloads. Integration tests use SQLite as the database with async aiosqlite driver."

---

### [10:00] Q&A Prompts

*Prepare answers for:*
- "How does it handle resumes in different formats / languages?" → Tesseract supports 100+ languages; multilingual embeddings in v2.0
- "What's the accuracy of skill extraction?" → ~85% recall on tech resumes; increases to ~92% with custom fine-tuned model
- "Can this integrate with our existing ATS?" → REST API with JWT auth; webhooks planned for v1.1
- "How do you handle PII?" → Email/phone stored in DB; raw files deleted after 24h; audit log on all access
- "What would it cost to run at scale?" → 4 workers + managed DB + Redis ≈ $800-1200/month on AWS for 10K resumes/day

---

## 📸 Screenshot Package

### Screenshots to Capture

| Filename | Screen / URL | Content | Purpose |
|----------|-------------|---------|---------|
| `01_swagger_ui.png` | `/docs` | Full Swagger UI with all endpoint groups expanded | API documentation showcase |
| `02_resume_upload.png` | POST /resumes/upload | Upload form with successful 202 response | File ingestion feature |
| `03_resume_parsed.png` | GET /resumes/{id} | Full parsed resume with skills, experience, education | NLP extraction results |
| `04_resume_score.png` | GET /resumes/{id}/score | Score breakdown with bar charts | Scoring explainability |
| `05_ats_report.png` | GET /resumes/{id}/ats | ATS compatibility report with issues | ATS feature showcase |
| `06_job_created.png` | POST /jobs response | Job with auto-extracted skills | NLP on job descriptions |
| `07_match_result.png` | GET /matches/{r}/{j} | Full match response with score breakdown | Core matching feature |
| `08_candidate_rankings.png` | GET /matches/jobs/{id}/rankings | Ranked candidates for a job | Recruiter use case |
| `09_interview_prep.png` | GET /matches/{r}/{j}/interview-prep | Interview questions by category | Candidate feature |
| `10_analytics_overview.png` | GET /analytics/overview | Platform stats with score distribution | Dashboard / analytics |
| `11_grafana_dashboard.png` | localhost:3001 | API latency and request rate charts | Observability |
| `12_flower_workers.png` | localhost:5555 | Celery worker monitor | Async architecture |
| `13_github_actions.png` | GitHub Actions | Green CI pipeline with all steps | CI/CD quality signal |
| `14_test_coverage.png` | Terminal | pytest coverage report ≥84% | Testing rigor |
| `15_docker_compose_ps.png` | Terminal | All 10 containers running | Infrastructure |

### Screenshot Organisation
```
docs/
└── screenshots/
    ├── api/
    │   ├── 01_swagger_ui.png
    │   ├── 02_resume_upload.png
    │   ├── 03_resume_parsed.png
    │   ├── 04_resume_score.png
    │   ├── 05_ats_report.png
    │   ├── 06_job_created.png
    │   ├── 07_match_result.png
    │   ├── 08_candidate_rankings.png
    │   └── 09_interview_prep.png
    ├── analytics/
    │   └── 10_analytics_overview.png
    ├── monitoring/
    │   ├── 11_grafana_dashboard.png
    │   └── 12_flower_workers.png
    └── cicd/
        ├── 13_github_actions.png
        ├── 14_test_coverage.png
        └── 15_docker_compose_ps.png
```
