# Security Documentation
## Resume Intelligence Platform — v1.0

---

## 1. Authentication

### JWT Token Architecture

| Token Type | Algorithm | Expiry | Storage |
|------------|-----------|--------|---------|
| Access Token | HS256 (dev), RS256 (prod) | 30 minutes | Client memory / Authorization header |
| Refresh Token | HS256 (dev), RS256 (prod) | 7 days | httpOnly cookie (recommended) |

**Token payload:**
```json
{
  "sub": "user-uuid",
  "type": "access",
  "iat": 1705315200,
  "exp": 1705316800
}
```

### Password Security
- Algorithm: **bcrypt** with cost factor 12
- Minimum length: 8 characters (enforced at API level)
- No password reuse tracking in v1.0 (planned for v1.1)
- Password reset: time-limited signed URL (24-hour expiry)

### Session Management
- Stateless JWT — no server-side session store
- Access tokens cannot be revoked before expiry (30-min window accepted)
- Logout should clear tokens client-side; optionally maintain a token deny list in Redis for sensitive deployments

---

## 2. Authorization

### Row-Level Security
Every database query for user-owned resources includes an `owner_id` filter:

```python
# Example: resume access control
SELECT * FROM resumes 
WHERE id = $1 AND owner_id = $current_user_id
```

This prevents horizontal privilege escalation (User A accessing User B's data) even if a resume ID is guessed.

### Role Hierarchy
| Role | Permissions |
|------|-------------|
| User | Own resumes, own jobs, compute matches for own data |
| Superuser | All user permissions + admin endpoints |

### Endpoint Authorization Matrix
| Endpoint | Auth Required | Role |
|----------|--------------|------|
| POST /auth/register | None | — |
| POST /auth/login | None | — |
| GET /resumes | Bearer JWT | Any user |
| DELETE /resumes/{id} | Bearer JWT | Owner only |
| GET /analytics/overview | Bearer JWT | Any user |
| Admin endpoints | Bearer JWT | Superuser |

---

## 3. Input Validation

### File Upload Validation
```python
# Extension allowlist (not blocklist)
ALLOWED_EXTENSIONS = ["pdf", "docx", "doc", "txt"]

# Size limit enforced before reading content
MAX_FILE_SIZE_MB = 10

# MIME type verification
# (python-magic used in production for content-type verification)
```

### API Input Validation (Pydantic v2)
```python
class UserCreate(BaseModel):
    email: EmailStr           # RFC 5322 compliant email validation
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8)
    
class JobCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=512)
    description: str = Field(..., min_length=50)  # Prevents empty job descriptions
```

### SQL Injection Prevention
- All database queries use SQLAlchemy ORM with parameterised bindings
- Raw SQL is never constructed from user input
- Example of safe parameterised query:
```python
result = await db.execute(
    select(Resume).where(Resume.id == resume_id, Resume.owner_id == owner_id)
)
```

### XSS Prevention
- All API responses are `application/json` (no HTML rendering)
- Text fields stored and returned as-is (no HTML sanitisation needed for JSON APIs)
- Frontend clients should sanitise before rendering in HTML context

---

## 4. Encryption

### Data at Rest
- PostgreSQL: Disk-level encryption via OS or cloud provider (AWS EBS encrypted volumes)
- Resume files in `/tmp/uploads`: encrypted if stored on encrypted EBS
- ChromaDB vectors: no PII stored directly in vector space
- Redis: in-memory only; enable Redis AUTH + TLS for production

### Data in Transit
- HTTPS/TLS 1.3 required in production (handled by load balancer / reverse proxy)
- Internal service communication within Docker network (not encrypted by default; use mTLS for Kubernetes)

### Sensitive Field Handling
| Field | Storage | Retention |
|-------|---------|-----------|
| Hashed password | PostgreSQL (bcrypt) | Indefinite |
| Resume file bytes | Filesystem | 24 hours |
| Raw text | PostgreSQL | Until resume deleted |
| Email address | PostgreSQL | Until user deleted |
| Phone number | PostgreSQL | Until resume deleted |
| JWT tokens | Client-side only | 30min / 7 days |

---

## 5. Rate Limiting

### Rate Limit Configuration
```python
RATE_LIMIT_PER_MINUTE = 60   # Standard users
RATE_LIMIT_BURST = 20        # Short burst allowance
```

### Implementation
Redis sliding-window counter per user:
```python
async def is_rate_limited(identifier: str, limit: int, window: int) -> bool:
    key = f"rl:{identifier}"
    count = await redis.incr(key)
    await redis.expire(key, window)
    return count > limit
```

### Rate Limit Tiers (Planned)
| Tier | Requests/min | Use Case |
|------|-------------|---------|
| Free | 30 | Trial users |
| Standard | 60 | Default |
| Pro | 300 | High-volume recruiters |
| Enterprise | 1000 | Custom SLA |

### Rate Limit Response
```
HTTP 429 Too Many Requests
Retry-After: 13
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 0
X-RateLimit-Reset: 1705315213
```

---

## 6. Threat Model

### STRIDE Analysis

| Threat | Mitigation |
|--------|-----------|
| **Spoofing** (fake identity) | JWT signature verification; bcrypt password hashing |
| **Tampering** (modifying data) | SQLAlchemy parameterised queries; input validation |
| **Repudiation** (deny actions) | Audit log in PostgreSQL with user_id, IP, action |
| **Information Disclosure** | Row-level security; HTTPS; no PII in logs |
| **Denial of Service** | Rate limiting; file size limits; async processing |
| **Elevation of Privilege** | Role checks; superuser flag; no auto-admin creation |

### Known Attack Vectors & Mitigations

**Malicious File Upload:**
- Extension allowlist enforced
- File size limit (10MB)
- Files processed in isolated Celery worker
- OCR processing in separate process

**Credential Stuffing:**
- Rate limiting on /auth/login (60 req/min)
- bcrypt makes password comparison slow (~100ms)
- Account lockout planned for v1.1

**JWT Token Theft:**
- Short access token expiry (30 minutes)
- Refresh tokens should be stored in httpOnly cookies
- TLS required in production

**Large Language Model Injection via Resume Content:**
- Resume text is processed programmatically, not fed directly to an LLM in v1.0
- Text displayed in UI should be HTML-escaped by the frontend

---

## 7. Security Scanning

### Automated Scanning in CI/CD

```yaml
# Bandit — Python SAST
bandit -r app/ -ll -ii

# Safety — dependency CVE check
safety check --file requirements.txt

# Trivy — container image scan
trivy image resume-intelligence-platform:latest --severity CRITICAL,HIGH
```

### Dependency Updates
- Dependabot configured for weekly dependency PRs
- Critical CVEs trigger immediate patch release
- `pip audit` run locally before each release

---

## 8. Compliance Considerations

### GDPR (EU Users)
- Right to erasure: `DELETE /resumes/{id}` removes all data including files
- Data portability: `GET /resumes/{id}` returns all extracted data in JSON
- Data minimisation: Only fields necessary for functionality are stored
- Audit logging: All access events logged with timestamps

### CCPA (California Users)
- "Do not sell my data": Platform does not sell user data
- Data deletion: Supported via delete endpoints
- Data access: All user data retrievable via API

### SOC 2 Readiness Checklist
- [x] Encryption at rest (disk-level)
- [x] Encryption in transit (TLS)
- [x] Access logging (audit_logs table)
- [x] Authentication (JWT + bcrypt)
- [x] Rate limiting
- [ ] Penetration testing (planned pre-launch)
- [ ] Security incident response plan
- [ ] Employee access controls
