# Engineering Design Document
## Resume Intelligence Platform — v1.0

**Authors:** Platform Engineering Team  
**Status:** Production  
**Last Updated:** June 2025

---

## 1. System Goals

### Primary Goals
1. **Parse resumes accurately** — Handle PDF (native + image-based via OCR), DOCX, and TXT with ≥95% field extraction accuracy on standard resume formats
2. **Match at scale** — Compute semantic similarity between candidates and jobs in <5 seconds (async), support 10,000+ resumes
3. **Explain recommendations** — Every score and recommendation must be explainable to a non-technical recruiter
4. **Production-grade reliability** — 99.5% uptime SLA, <200ms p99 latency for API reads, graceful degradation when ML services are unavailable

### Non-Goals (v1.0)
- Real-time WebSocket notifications (planned for v1.1)
- Multi-language resume support (planned for v2.0)
- Billing / multi-tenant isolation (planned for v1.5)

---

## 2. Design Decisions

### 2.1 Async Processing via Celery

**Decision:** Resume parsing and match computation run asynchronously via Celery workers, not inline with API requests.

**Rationale:**
- NLP model loading takes 2–8 seconds on first invocation
- OCR processing can take 15–60 seconds per page
- Sentence transformer encoding takes 0.5–2 seconds per document
- Users should not wait synchronously for these operations

**Trade-off:** Adds complexity (Redis broker, worker management, polling). Accepted because user experience of a fast 202 response beats waiting 30+ seconds.

**Alternative Considered:** FastAPI `BackgroundTasks` — rejected because it doesn't survive server restarts and lacks retry logic.

---

### 2.2 Dual Search Infrastructure (ChromaDB + Elasticsearch)

**Decision:** Use ChromaDB for semantic/vector search and Elasticsearch for full-text and filtered queries. Run both in parallel.

**Rationale:**
- Semantic search finds conceptually similar candidates even without exact keyword matches ("ML Engineer" matches "Data Scientist with Python")
- Elasticsearch is superior for structured filters (location, seniority, salary range), keyword highlighting, and faceted search
- Different query types are served by the optimal engine

**Trade-off:** Two search systems to maintain, data must be kept in sync. Accepted because hybrid search quality is measurably better than either alone.

---

### 2.3 Heuristic NLP vs. Fine-tuned Models

**Decision:** Use a combination of spaCy (NER), regex patterns (contact info, dates), and taxonomy-based skill matching rather than fine-tuning a custom model.

**Rationale:**
- Fine-tuned models require labelled training data we don't have at v1.0
- Taxonomy-based matching with 70+ skills + aliases achieves ~85% recall on standard tech resumes
- Regex patterns for email, phone, dates are more reliable than neural models for structured fields
- spaCy's pre-trained `en_core_web_lg` handles name/location NER adequately

**Trade-off:** Taxonomy must be maintained manually. Misses skills not in the taxonomy. Accepted as pragmatic v1.0 approach; custom JobBERT model planned for v2.0.

---

### 2.4 PostgreSQL as Primary Store with JSON Columns

**Decision:** Store extracted skills, experience, and education as PostgreSQL JSON columns rather than normalised tables.

**Rationale:**
- Resume structure varies significantly — not all resumes have the same fields
- JSON columns allow flexible schema evolution without migrations
- Querying individual skills is done via ChromaDB/Elasticsearch, not SQL `->` operators
- Avoids 5+ join tables for a v1.0 system

**Trade-off:** Cannot do efficient SQL aggregations on nested JSON. Accepted because analytical queries go to Elasticsearch, not PostgreSQL JSON.

---

### 2.5 JWT Stateless Authentication

**Decision:** Use JWT access tokens (30-min expiry) + refresh tokens (7-day expiry) stored client-side.

**Rationale:**
- Stateless — no server-side session store required
- Refresh tokens enable long-lived sessions without permanent access exposure
- Industry standard for API authentication

**Trade-off:** Cannot immediately revoke access tokens (must wait for expiry). Mitigated by short 30-minute window.

---

## 3. Scoring Model Design

### Resume Scoring Weights

| Dimension | Weight | Rationale |
|-----------|--------|-----------|
| Skills | 35% | Most actionable signal; directly maps to job requirements |
| Experience | 30% | Strongest predictor of role fit |
| Education | 20% | Important but less differentiated at senior levels |
| Format/ATS | 15% | Affects discoverability before a human sees it |

### Skill Score Formula
```
skill_score = min(100, skill_count * 5) [max 75]
            + skill_diversity * 15 [up to 15]
            + advanced_skill_count * 2 [up to 10]
```

### Matching Weights

| Component | Weight | Method |
|-----------|--------|--------|
| Semantic similarity | 30% | Cosine similarity of sentence embeddings |
| Skill overlap | 35% | Jaccard similarity on required skill sets |
| Experience match | 20% | Years vs. min/max requirement |
| Education match | 10% | Degree level comparison |
| Keyword overlap | 5% | TF-IDF approximation via word sets |

---

## 4. NLP Pipeline Architecture

```
Raw File Bytes
      │
      ▼
┌─────────────────┐
│ Document Parser │  ← PDF native → pdfplumber
│                 │  ← PDF image  → Tesseract OCR
│                 │  ← DOCX       → python-docx
└────────┬────────┘
         │ raw_text
         ▼
┌─────────────────┐
│   NLP Engine    │
│                 │
│ ┌─────────────┐ │  Email, phone, URLs → regex
│ │ Contact NER │ │  Name, location    → spaCy PERSON/GPE
│ └─────────────┘ │
│ ┌─────────────┐ │
│ │Skill Extract│ │  70+ skills × aliases → taxonomy match
│ └─────────────┘ │
│ ┌─────────────┐ │
│ │  Exp Parse  │ │  Date ranges → regex, titles → keyword match
│ └─────────────┘ │
│ ┌─────────────┐ │
│ │  Edu Parse  │ │  Degree patterns → regex + spaCy ORG
│ └─────────────┘ │
└────────┬────────┘
         │ ParsedResume
         ▼
┌─────────────────┐
│ Scoring Engine  │  Multi-dimensional weighted score
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│Embedding Service│  Sentence transformer → 384-dim vector
└────────┬────────┘
         │
    ┌────┴────┐
    ▼         ▼
ChromaDB   PostgreSQL
(vectors)  (structured data)
```

---

## 5. Scalability Considerations

### Vertical Scaling Limits

| Component | Bottleneck | Mitigation |
|-----------|-----------|------------|
| Celery workers | RAM per worker (~2GB for models) | Limit `--concurrency=2`; scale horizontally |
| spaCy `en_core_web_lg` | 788MB RAM per process | Use `en_core_web_sm` in resource-constrained environments |
| Sentence transformer | 90MB RAM, GPU-optional | GPU accelerates 10x; CPU acceptable for <100 req/min |
| PostgreSQL | Connection pool exhaustion | AsyncPG with pool_size=20; pgBouncer for 1000+ req/s |

### Horizontal Scaling Strategy

```
Load Balancer
    │
    ├── API Server 1 (stateless)
    ├── API Server 2 (stateless)
    └── API Server N (stateless)
              │
              └── Redis (single broker → Redis Cluster for HA)
                      │
          ┌───────────┼───────────┐
          ▼           ▼           ▼
    Worker 1      Worker 2    Worker N
    (NLP, 2GB)   (NLP, 2GB)  (NLP, 2GB)
```

**Target throughput at 4 workers:** ~200 resume parses/hour, ~1000 match computations/hour.

---

## 6. Security Architecture

### Authentication & Authorization
- **JWT RS256** (production) / HS256 (development)
- Access tokens: 30-minute expiry
- Refresh tokens: 7-day expiry, stored httpOnly cookie or secure client storage
- All routes require authentication except `/health` and `/docs`
- Row-level security: all queries filter by `owner_id = current_user.id`

### Input Validation
- File type: extension + MIME type check
- File size: 10 MB hard limit enforced before reading
- Text fields: Pydantic v2 validators with min/max lengths
- SQL injection: prevented by SQLAlchemy ORM parameterised queries
- Rate limiting: Redis sliding-window counter per user

### Secrets Management
- Production secrets via environment variables or Kubernetes Secrets
- Never committed to version control (`.env` in `.gitignore`)
- `SECRET_KEY` minimum 32 characters enforced at startup

### Data Privacy
- Resume files stored in `/tmp/uploads` (ephemeral), purged after 24h
- Raw text stored in PostgreSQL (encrypted at rest in production via disk encryption)
- Embeddings stored in ChromaDB — no PII in vector space
- Audit log captures all data access events

---

## 7. Observability Strategy

### Metrics (Prometheus)
- `http_requests_total` — by method, path, status
- `http_request_duration_seconds` — p50, p95, p99 by endpoint
- `celery_task_duration_seconds` — by task name
- `resume_parse_success_total` / `resume_parse_failure_total`
- `match_score_histogram` — distribution of match scores

### Logging (structlog → JSON)
- Every request: correlation_id, user_id, method, path, duration, status
- Every task: task_id, resume_id, start, end, error
- Log levels: DEBUG (dev), INFO (staging), WARNING (prod default)

### Alerting Rules (Prometheus AlertManager)
```yaml
- alert: HighAPIErrorRate
  expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
  for: 2m
  severity: critical

- alert: CeleryWorkerDown
  expr: celery_workers_active < 1
  for: 1m
  severity: critical

- alert: SlowAPIResponse
  expr: http_request_duration_seconds{quantile="0.99"} > 2
  for: 5m
  severity: warning
```

---

## 8. Testing Strategy

| Test Type | Scope | Tools | Target Coverage |
|-----------|-------|-------|----------------|
| Unit | NLP, Scoring, Matching | pytest | ≥85% |
| Integration | API endpoints + DB | pytest + httpx | ≥80% |
| End-to-End | Full workflow | pytest | Key user journeys |
| Performance | Throughput, latency | Locust | P99 < 500ms reads |
| Security | SAST, dep scan | Bandit, Safety | 0 critical issues |

---

## 9. Dependency Risk Assessment

| Dependency | Risk | Mitigation |
|------------|------|-----------|
| ChromaDB | Medium — evolving API | Pin to minor version; abstract behind service class |
| Elasticsearch | Low — mature, stable | Official client; version pinned |
| Sentence Transformers | Low — stable HuggingFace lib | Model cached locally after first download |
| spaCy | Low — mature | Model downloaded at build time |
| Celery | Low — widely adopted | Flower monitoring; dead letter queues |
| pdfplumber + Tesseract | Medium — OCR quality varies | Fallback pipeline; OCR flag on records |
