# API Documentation — Resume Intelligence Platform

**Base URL:** `http://localhost:8000/api/v1`  
**Auth:** Bearer JWT token (obtain via `/auth/login`)  
**Format:** All requests/responses use `application/json` unless noted  
**Versioning:** All endpoints under `/api/v1`

---

## Authentication

### POST /auth/register
Create a new user account.

**Request Body:**
```json
{
  "email": "jane@example.com",
  "full_name": "Jane Smith",
  "password": "securePassword123"
}
```

**Response 201:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "email": "jane@example.com",
  "full_name": "Jane Smith",
  "is_active": true,
  "is_superuser": false,
  "created_at": "2025-01-15T10:30:00Z"
}
```

**Errors:**
| Code | Description |
|------|-------------|
| 400 | Email already registered |
| 422 | Validation error (invalid email, password too short) |

---

### POST /auth/login
OAuth2 password flow — returns JWT tokens.

**Request:** `application/x-www-form-urlencoded`
```
username=jane@example.com&password=securePassword123
```

**Response 200:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

**Errors:**
| Code | Description |
|------|-------------|
| 401 | Incorrect email or password |
| 400 | Account is disabled |

---

### POST /auth/refresh
Obtain a new access token using a refresh token.

**Request Body:**
```json
{ "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..." }
```

**Response 200:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

---

### GET /auth/me
Return the authenticated user's profile.

**Headers:** `Authorization: Bearer <token>`

**Response 200:**
```json
{
  "id": "550e8400-...",
  "email": "jane@example.com",
  "full_name": "Jane Smith",
  "is_active": true,
  "is_superuser": false,
  "created_at": "2025-01-15T10:30:00Z"
}
```

---

## Resumes

### POST /resumes/upload
Upload a resume for async NLP processing.

**Auth:** Required  
**Content-Type:** `multipart/form-data`

**Parameters:**
| Name | Type | Required | Description |
|------|------|----------|-------------|
| file | file | ✅ | Resume file (PDF, DOCX, TXT, max 10 MB) |

**Response 202:**
```json
{
  "id": "resume-uuid-here",
  "filename": "john_doe_cv.pdf",
  "file_type": "pdf",
  "file_size": 204800,
  "parse_status": "pending",
  "message": "Resume uploaded. Processing started — poll this endpoint for status."
}
```

**Processing States:** `pending → processing → done | failed`

**Errors:**
| Code | Description |
|------|-------------|
| 400 | Unsupported file type or file too large |
| 401 | Not authenticated |
| 422 | No file provided |

---

### GET /resumes
List the authenticated user's resumes with pagination.

**Auth:** Required

**Query Parameters:**
| Name | Type | Default | Description |
|------|------|---------|-------------|
| page | integer | 1 | Page number |
| page_size | integer | 20 | Items per page (max 100) |
| status | string | - | Filter by parse_status |

**Response 200:**
```json
{
  "total": 42,
  "page": 1,
  "page_size": 20,
  "pages": 3,
  "items": [
    {
      "id": "resume-uuid",
      "filename": "john_doe_cv.pdf",
      "file_type": "pdf",
      "parse_status": "done",
      "candidate_name": "John Doe",
      "candidate_email": "john@example.com",
      "candidate_phone": "+1-555-0100",
      "candidate_location": "San Francisco, CA",
      "candidate_linkedin": "https://linkedin.com/in/johndoe",
      "candidate_github": "https://github.com/johndoe",
      "skills": [
        {"name": "python", "level": "expert", "category": "programming"},
        {"name": "fastapi", "level": "advanced", "category": "framework"},
        {"name": "kubernetes", "level": "intermediate", "category": "devops"}
      ],
      "experience": [
        {
          "title": "Senior Software Engineer",
          "company": "TechCorp",
          "start_date": "Jan 2021",
          "end_date": null,
          "duration_months": 30,
          "is_current": true,
          "achievements": [
            "Reduced API latency by 40%",
            "Led team of 5 engineers"
          ],
          "technologies": ["python", "fastapi", "postgresql"]
        }
      ],
      "education": [
        {
          "degree": "Bachelor's",
          "field_of_study": "Computer Science",
          "institution": "MIT",
          "graduation_year": 2019,
          "gpa": 3.8
        }
      ],
      "certifications": [
        {"name": "AWS Certified Solutions Architect", "date": "2022"}
      ],
      "languages": ["English", "French"],
      "total_experience_months": 54,
      "seniority_level": "senior",
      "overall_score": 82.5,
      "ats_score": 78.0,
      "ocr_used": false,
      "created_at": "2025-01-15T10:30:00Z"
    }
  ]
}
```

---

### GET /resumes/{resume_id}
Get full details of a specific resume.

**Auth:** Required (must own the resume)

**Path Parameters:**
| Name | Type | Description |
|------|------|-------------|
| resume_id | uuid | Resume identifier |

**Response 200:** (same schema as item in list above)

**Errors:**
| Code | Description |
|------|-------------|
| 404 | Resume not found or not owned by user |
| 401 | Not authenticated |

---

### GET /resumes/{resume_id}/score
Get detailed scoring breakdown for a processed resume.

**Auth:** Required

**Response 200:**
```json
{
  "overall_score": 82.5,
  "skills_score": 85.0,
  "experience_score": 80.0,
  "education_score": 75.0,
  "format_score": 90.0,
  "ats_score": 78.0,
  "grade": "B+",
  "score_breakdown": {
    "skills": {
      "score": 85.0,
      "weight": 0.35,
      "weighted": 29.75,
      "details": {
        "skill_count": 12,
        "technical_skills": 10,
        "soft_skills": 2,
        "skill_diversity": 0.83
      }
    },
    "experience": {
      "score": 80.0,
      "weight": 0.30,
      "weighted": 24.0,
      "details": {
        "total_years": 4.5,
        "positions_count": 2,
        "quantified_achievements": 4,
        "seniority_level": "senior"
      }
    },
    "education": {
      "score": 75.0,
      "weight": 0.20,
      "weighted": 15.0,
      "details": {
        "highest_degree": "Bachelor's",
        "certifications": 2
      }
    },
    "format": {
      "score": 90.0,
      "weight": 0.15,
      "weighted": 13.5,
      "details": {
        "has_contact_email": true,
        "has_contact_phone": true,
        "has_linkedin": true,
        "has_github": true,
        "word_count": 612
      }
    }
  },
  "strengths": [
    "Strong skill portfolio (12 skills across 5 categories)",
    "LinkedIn profile linked",
    "4 quantified achievements demonstrating measurable impact"
  ],
  "weaknesses": [
    "No certifications listed beyond AWS",
    "Resume could benefit from a professional summary"
  ]
}
```

**Errors:**
| Code | Description |
|------|-------------|
| 409 | Resume not yet processed |
| 404 | Score not computed |

---

### GET /resumes/{resume_id}/ats
Get ATS (Applicant Tracking System) compatibility report.

**Auth:** Required

**Response 200:**
```json
{
  "score": 78.0,
  "grade": "B",
  "issues": [
    {
      "type": "missing_keywords",
      "severity": "high",
      "message": "Missing 3 commonly scanned keywords",
      "details": "kubernetes, terraform, ci/cd"
    }
  ],
  "suggestions": [
    "Add 'Kubernetes' to your skills section",
    "Use standard section headers: Experience, Education, Skills",
    "Include measurable metrics in all achievement bullets"
  ],
  "keyword_density": 2.3,
  "format_compliance": true,
  "length_appropriate": true,
  "contact_info_present": true,
  "quantified_achievements": 4
}
```

---

### POST /resumes/{resume_id}/reprocess
Re-trigger NLP processing (useful after model updates).

**Auth:** Required

**Response 202:**
```json
{"message": "Reprocessing started", "resume_id": "resume-uuid"}
```

---

### DELETE /resumes/{resume_id}
Permanently delete a resume and all associated data.

**Auth:** Required

**Response 204:** No content

---

## Jobs

### POST /jobs
Create a new job posting. Skills are auto-extracted via NLP.

**Auth:** Required

**Request Body:**
```json
{
  "title": "Senior Python Engineer",
  "company": "Acme Corp",
  "location": "San Francisco, CA",
  "remote": true,
  "employment_type": "full-time",
  "description": "We are looking for an experienced Python developer to join our platform team. Required: Python, FastAPI, PostgreSQL, Docker, Kubernetes. 5+ years experience.",
  "requirements": "Bachelor's degree in CS or equivalent. 5+ years Python.",
  "responsibilities": "Design and build scalable microservices...",
  "min_experience_years": 5.0,
  "max_experience_years": 10.0,
  "education_requirement": "Bachelor's",
  "salary_min": 140000,
  "salary_max": 180000,
  "salary_currency": "USD"
}
```

**Response 201:**
```json
{
  "id": "job-uuid",
  "title": "Senior Python Engineer",
  "company": "Acme Corp",
  "location": "San Francisco, CA",
  "remote": true,
  "employment_type": "full-time",
  "description": "...",
  "required_skills": ["python", "fastapi", "postgresql", "docker", "kubernetes"],
  "preferred_skills": ["redis", "kafka"],
  "min_experience_years": 5.0,
  "max_experience_years": 10.0,
  "seniority_level": "senior",
  "salary_min": 140000,
  "salary_max": 180000,
  "salary_currency": "USD",
  "is_active": true,
  "created_at": "2025-01-15T10:30:00Z"
}
```

---

### GET /jobs
List all active jobs owned by the current user.

**Auth:** Required

**Query Parameters:**
| Name | Type | Default | Description |
|------|------|---------|-------------|
| page | integer | 1 | Page number |
| page_size | integer | 20 | Items per page |
| active_only | boolean | true | Filter active jobs only |

**Response 200:** Paginated list of job objects.

---

### GET /jobs/{job_id}
Get a specific job posting.

**Auth:** Required

**Response 200:** Single job object.

---

### PUT /jobs/{job_id}
Update a job posting (full replace).

**Auth:** Required

**Request Body:** Same as POST /jobs

**Response 200:** Updated job object.

---

### DELETE /jobs/{job_id}
Delete a job posting.

**Auth:** Required  
**Response 204:** No content.

---

### GET /jobs/search/semantic
Semantic search over all job postings using natural language.

**Auth:** Required

**Query Parameters:**
| Name | Type | Required | Description |
|------|------|----------|-------------|
| q | string | ✅ | Natural language query (min 3 chars) |
| top_k | integer | 10 | Number of results (max 50) |

**Example:** `GET /jobs/search/semantic?q=machine+learning+engineer+pytorch&top_k=5`

**Response 200:**
```json
{
  "query": "machine learning engineer pytorch",
  "results": [
    {
      "doc_id": "job_job-uuid",
      "similarity": 0.8721,
      "document": "ML Engineer at DataCorp...",
      "metadata": {
        "job_id": "job-uuid",
        "title": "ML Engineer",
        "owner_id": "user-uuid"
      }
    }
  ]
}
```

---

## Matching

### POST /matches/compute
Trigger async computation of a resume-job match score.

**Auth:** Required

**Request Body:**
```json
{
  "resume_id": "resume-uuid",
  "job_id": "job-uuid",
  "force_recompute": false
}
```

**Response 202:**
```json
{
  "message": "Match computation started",
  "resume_id": "resume-uuid",
  "job_id": "job-uuid",
  "status": "processing"
}
```

---

### GET /matches/{resume_id}/{job_id}
Retrieve a computed match result.

**Auth:** Required

**Response 200:**
```json
{
  "id": "match-uuid",
  "resume_id": "resume-uuid",
  "job_id": "job-uuid",
  "score": {
    "overall_similarity": 0.78,
    "semantic_similarity": 0.81,
    "skill_overlap_score": 0.75,
    "experience_match_score": 1.0,
    "education_match_score": 1.0,
    "keyword_match_score": 0.62,
    "percentage": 78.0,
    "grade": "Strong"
  },
  "skill_gap": {
    "matched_skills": ["python", "fastapi", "postgresql", "docker"],
    "missing_skills": ["kubernetes", "kafka"],
    "extra_skills": ["aws", "redis"],
    "match_percentage": 66.7,
    "critical_missing": ["kubernetes"]
  },
  "match_explanation": "Match Score: 78% (Strong)\n\nThis candidate matches 4 of 6 required skills...",
  "improvement_suggestions": [
    {
      "category": "skills",
      "priority": "high",
      "issue": "Missing 2 required skills",
      "suggestion": "Add kubernetes and kafka to your resume if you have experience with them",
      "impact_score": 20.0
    },
    {
      "category": "format",
      "priority": "medium",
      "issue": "No professional summary",
      "suggestion": "Add a 2-3 sentence summary highlighting your Python and FastAPI expertise",
      "impact_score": 8.0
    }
  ],
  "learning_recommendations": [
    {
      "skill": "kubernetes",
      "reason": "Required by the target role",
      "priority": "high",
      "market_demand": "high",
      "resources": [
        {
          "name": "CKA Certification",
          "url": "https://training.linuxfoundation.org/certification/cka",
          "type": "certification",
          "duration_weeks": 12,
          "provider": "CNCF"
        }
      ],
      "estimated_time_weeks": 12
    }
  ],
  "interview_questions": [
    "Describe a Kubernetes deployment you've managed in production.",
    "How do you handle database migrations without downtime?",
    "Tell me about a time you improved system performance significantly."
  ],
  "ats_report": {
    "score": 82.0,
    "grade": "B",
    "issues": [],
    "suggestions": ["Add 'kubernetes' to your skills section"],
    "keyword_density": 2.1,
    "format_compliance": true,
    "length_appropriate": true,
    "contact_info_present": true,
    "quantified_achievements": 3
  },
  "computed_at": "2025-01-15T11:00:00Z"
}
```

**Errors:**
| Code | Description |
|------|-------------|
| 404 | Match not yet computed — call POST /matches/compute first |
| 404 | Resume not owned by current user |

---

### GET /matches/jobs/{job_id}/rankings
Rank all candidates matched against a specific job.

**Auth:** Required (must own the job)

**Query Parameters:**
| Name | Type | Default | Description |
|------|------|---------|-------------|
| top_k | integer | 20 | Max candidates to return |

**Response 200:**
```json
{
  "job_id": "job-uuid",
  "job_title": "Senior Python Engineer",
  "total_candidates": 15,
  "rankings": [
    {
      "rank": 1,
      "resume_id": "resume-uuid-1",
      "candidate_name": "Alice Chen",
      "overall_similarity": 0.91,
      "percentage": 91.0,
      "matched_skills_count": 6,
      "missing_skills_count": 0,
      "seniority_level": "senior"
    },
    {
      "rank": 2,
      "resume_id": "resume-uuid-2",
      "candidate_name": "Bob Kumar",
      "overall_similarity": 0.78,
      "percentage": 78.0,
      "matched_skills_count": 4,
      "missing_skills_count": 2,
      "seniority_level": "mid"
    }
  ]
}
```

---

### GET /matches/resumes/{resume_id}/top-jobs
Find the top matching jobs for a given resume using semantic search.

**Auth:** Required

**Query Parameters:**
| Name | Type | Default | Description |
|------|------|---------|-------------|
| top_k | integer | 10 | Number of jobs to return |

**Response 200:**
```json
{
  "resume_id": "resume-uuid",
  "top_jobs": [
    {
      "doc_id": "job_job-uuid",
      "similarity": 0.89,
      "metadata": {"job_id": "job-uuid", "title": "Senior Python Engineer"}
    }
  ]
}
```

---

### GET /matches/{resume_id}/{job_id}/interview-prep
Generate interview preparation questions for a resume-job pair.

**Auth:** Required

**Response 200:**
```json
{
  "resume_id": "resume-uuid",
  "job_id": "job-uuid",
  "behavioral_questions": [
    "Tell me about a time you had to meet a tight deadline while maintaining code quality.",
    "Describe a situation where you disagreed with a technical decision. How did you handle it?"
  ],
  "technical_questions": [
    "Explain the GIL and its implications for multi-threading in Python.",
    "How would you design a URL shortener that handles 1 million requests per day?",
    "What's the difference between async def and def endpoints in FastAPI?"
  ],
  "role_specific_questions": [
    "Why are you interested in the Senior Python Engineer role specifically?",
    "What are the biggest challenges you anticipate in this role?"
  ],
  "preparation_tips": [
    "Research the company's tech stack before the interview",
    "Prepare 3-5 concrete examples using the STAR framework",
    "Practice system design questions"
  ],
  "star_examples": [
    {
      "type": "STAR Framework",
      "situation": "Describe the background and context",
      "task": "Explain your specific responsibility",
      "action": "Detail the steps you took",
      "result": "Quantify the outcome achieved"
    }
  ]
}
```

---

## Analytics

### GET /analytics/overview
Platform analytics for the current user's data.

**Auth:** Required

**Response 200:**
```json
{
  "total_resumes": 42,
  "avg_score": 74.3,
  "score_distribution": {
    "A (80-100)": 12,
    "B (60-79)": 18,
    "C (40-59)": 8,
    "D (0-39)": 4
  },
  "top_skills": [
    {"skill": "python", "count": 38},
    {"skill": "docker", "count": 31},
    {"skill": "aws", "count": 28}
  ],
  "seniority_distribution": {
    "senior": 15,
    "mid": 20,
    "junior": 7
  },
  "file_type_distribution": {
    "pdf": 35,
    "docx": 7
  }
}
```

---

### GET /analytics/matches/summary
Summary statistics for all computed matches.

**Auth:** Required

**Response 200:**
```json
{
  "total_matches": 156,
  "avg_similarity": 67.4,
  "max_similarity": 94.2,
  "min_similarity": 12.1
}
```

---

### POST /analytics/search/resumes
Semantic search over the user's resume collection.

**Auth:** Required

**Request Body:**
```json
{"query": "senior python microservices developer", "top_k": 10}
```

**Response 200:**
```json
{
  "query": "senior python microservices developer",
  "results": [
    {"doc_id": "resume_...", "similarity": 0.87, "metadata": {"resume_id": "..."}}
  ]
}
```

---

### POST /analytics/search/jobs
Semantic search over all active job postings.

**Auth:** Required

**Request Body:**
```json
{"query": "remote machine learning engineer pytorch", "top_k": 5}
```

---

### GET /analytics/skills/market
Market demand analysis for specified skills.

**Auth:** Required

**Query Parameters:**
| Name | Type | Required | Description |
|------|------|----------|-------------|
| skills | string | ✅ | Comma-separated skill names |

**Example:** `GET /analytics/skills/market?skills=python,kubernetes,kafka`

**Response 200:**
```json
[
  {
    "skill": "python",
    "demand_score": 1.0,
    "avg_salary_impact": null,
    "trending": true,
    "related_skills": [],
    "job_count": 0
  },
  {
    "skill": "kubernetes",
    "demand_score": 1.0,
    "trending": true,
    "related_skills": [],
    "job_count": 0
  }
]
```

---

## Health

### GET /health
Basic liveness probe.

**Response 200:**
```json
{
  "status": "healthy",
  "service": "Resume Intelligence Platform",
  "version": "1.0.0",
  "environment": "production"
}
```

---

### GET /health/ready
Deep readiness check — verifies DB, Redis, Elasticsearch.

**Response 200 (all healthy):**
```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "elasticsearch": "ok"
  }
}
```

**Response 503 (degraded):**
```json
{
  "status": "degraded",
  "checks": {
    "database": "ok",
    "redis": "error: Connection refused",
    "elasticsearch": "ok"
  }
}
```

---

## Error Response Format

All errors follow a consistent format:

```json
{
  "detail": "Human-readable error message"
}
```

For validation errors (422):
```json
{
  "detail": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    }
  ]
}
```

## Rate Limiting

Default: **60 requests/minute** per authenticated user.  
Burst: Up to **20 additional** requests in a 1-second window.

Rate limit headers returned on every response:
```
X-RateLimit-Limit: 60
X-RateLimit-Remaining: 47
X-RateLimit-Reset: 1705315200
```

When exceeded:
```
HTTP 429 Too Many Requests
{"detail": "Rate limit exceeded. Try again in 13 seconds."}
```
