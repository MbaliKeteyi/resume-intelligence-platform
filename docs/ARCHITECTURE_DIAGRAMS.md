# Architecture Diagrams — Resume Intelligence Platform

All diagrams are provided in Mermaid syntax (renderable on GitHub, Notion, draw.io) and PlantUML.

---

## 1. System Architecture

```mermaid
graph TB
    subgraph Clients["Client Layer"]
        WEB[Web Application]
        MOB[Mobile App]
        API_CLIENT[API Client / SDK]
    end

    subgraph API["API Layer — FastAPI"]
        GW[API Gateway :8000]
        AUTH[Auth Endpoints]
        RES[Resume Endpoints]
        JOBS[Job Endpoints]
        MATCH[Match Endpoints]
        ANALYTICS[Analytics Endpoints]
    end

    subgraph Workers["Async Processing — Celery"]
        CW1[Worker: Resume NLP]
        CW2[Worker: Match Compute]
        BEAT[Celery Beat Scheduler]
    end

    subgraph NLP["AI/ML Services"]
        PARSER[Document Parser\nPDF/DOCX/OCR]
        NLP_ENGINE[NLP Engine\nspaCy + Transformers]
        SCORER[Resume Scorer]
        MATCHER[Matching Engine]
        RECOMMENDER[Recommendation Engine]
        EMBEDDER[Embedding Service\nSentence Transformers]
    end

    subgraph Storage["Data Layer"]
        PG[(PostgreSQL\nPrimary Store)]
        REDIS[(Redis\nCache + Broker)]
        ES[(Elasticsearch\nFull-text Search)]
        CHROMA[(ChromaDB\nVector Store)]
    end

    subgraph Observability["Observability"]
        PROM[Prometheus]
        GRAF[Grafana]
        SENTRY[Sentry]
        FLOWER[Flower\nCelery Monitor]
    end

    Clients --> GW
    GW --> AUTH & RES & JOBS & MATCH & ANALYTICS
    RES --> REDIS
    MATCH --> REDIS
    REDIS --> CW1 & CW2
    CW1 --> PARSER --> NLP_ENGINE --> SCORER --> EMBEDDER
    CW2 --> MATCHER --> RECOMMENDER
    EMBEDDER --> CHROMA
    NLP_ENGINE --> PG
    MATCHER --> PG
    RES --> ES
    JOBS --> ES
    ANALYTICS --> PG & CHROMA
    GW --> PROM
    PROM --> GRAF
    GW --> SENTRY
    CW1 & CW2 --> FLOWER

    style API fill:#009688,color:#fff
    style Workers fill:#FF6F00,color:#fff
    style NLP fill:#7B1FA2,color:#fff
    style Storage fill:#1565C0,color:#fff
    style Observability fill:#388E3C,color:#fff
```

---

## 2. Database Entity Relationship Diagram

```mermaid
erDiagram
    USERS {
        uuid id PK
        string email UK
        string full_name
        string hashed_password
        boolean is_active
        boolean is_superuser
        timestamp created_at
        timestamp updated_at
    }

    RESUMES {
        uuid id PK
        uuid owner_id FK
        string filename
        string file_type
        integer file_size
        string storage_path
        text raw_text
        boolean ocr_used
        string parse_status
        string candidate_name
        string candidate_email
        string candidate_phone
        string candidate_location
        json skills
        json experience
        json education
        json certifications
        integer total_experience_months
        string seniority_level
        float overall_score
        float skills_score
        float experience_score
        float education_score
        float format_score
        float ats_score
        json score_breakdown
        string embedding_id
        timestamp created_at
    }

    JOBS {
        uuid id PK
        uuid owner_id FK
        string title
        string company
        string location
        boolean remote
        text description
        json required_skills
        json preferred_skills
        float min_experience_years
        string education_requirement
        string seniority_level
        integer salary_min
        integer salary_max
        string embedding_id
        boolean is_active
        timestamp created_at
    }

    RESUME_JOB_MATCHES {
        uuid id PK
        uuid resume_id FK
        uuid job_id FK
        float overall_similarity
        float semantic_similarity
        float skill_overlap_score
        float experience_match_score
        float education_match_score
        json matched_skills
        json missing_skills
        json extra_skills
        text match_explanation
        json score_breakdown
        json improvement_suggestions
        json learning_recommendations
        json interview_questions
        float ats_compatibility_score
        json ats_issues
        integer rank
        timestamp computed_at
    }

    SKILL_TAXONOMY {
        integer id PK
        string name UK
        string category
        json aliases
        json related_skills
        float market_demand_score
        boolean is_technical
    }

    AUDIT_LOGS {
        uuid id PK
        uuid user_id FK
        string action
        string resource_type
        string resource_id
        json details
        string ip_address
        timestamp created_at
    }

    USERS ||--o{ RESUMES : "owns"
    USERS ||--o{ JOBS : "owns"
    RESUMES ||--o{ RESUME_JOB_MATCHES : "has"
    JOBS ||--o{ RESUME_JOB_MATCHES : "has"
    USERS ||--o{ AUDIT_LOGS : "generates"
```

---

## 3. Resume Processing Request Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Q as Redis Queue
    participant W as Celery Worker
    participant NLP as NLP Engine
    participant EMB as Embedding Service
    participant ES as Elasticsearch
    participant VDB as ChromaDB

    C->>API: POST /api/v1/resumes/upload (multipart)
    API->>API: Validate file type & size
    API->>API: Write bytes to /tmp/uploads/
    API->>DB: INSERT resume (status=pending)
    API->>Q: enqueue process_resume(resume_id)
    API-->>C: 202 Accepted {id, parse_status: "pending"}

    Note over W: Async processing begins

    W->>Q: dequeue task
    W->>DB: UPDATE status="processing"
    W->>W: Read file bytes
    W->>NLP: parse_document(bytes, filename)
    NLP->>NLP: PDF/DOCX/OCR extraction
    NLP-->>W: raw_text, ocr_used
    W->>NLP: parse_resume(raw_text)
    NLP->>NLP: Email/Phone/Name NER
    NLP->>NLP: Skill extraction (taxonomy)
    NLP->>NLP: Experience segmentation
    NLP->>NLP: Education extraction
    NLP-->>W: ParsedResume object
    W->>NLP: score(parsed_resume)
    NLP-->>W: ScoringResult (scores + breakdown)
    W->>EMB: encode(resume_text)
    EMB-->>W: embedding vector [384-dim]
    W->>VDB: upsert(resume_id, vector, metadata)
    VDB-->>W: embedding_id
    W->>ES: index(resume_id, searchable_doc)
    W->>DB: UPDATE resume (status=done, all fields)
    DB-->>W: OK

    C->>API: GET /api/v1/resumes/{id}
    API->>DB: SELECT resume WHERE id=? AND owner=?
    DB-->>API: Resume row
    API-->>C: 200 {candidate_name, skills, score, ...}
```

---

## 4. Matching Engine Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Q as Redis
    participant W as Celery Worker
    participant ME as Matching Engine
    participant EMB as Embedding Service
    participant VDB as ChromaDB
    participant REC as Recommendation Engine
    participant DB as PostgreSQL

    C->>API: POST /api/v1/matches/compute
    API->>API: Verify resume ownership
    API->>Q: enqueue compute_match(resume_id, job_id)
    API-->>C: 202 {status: "processing"}

    W->>DB: SELECT resume, job
    W->>ME: match(resume, job)
    ME->>EMB: compute_similarity(resume_text, job_text)
    EMB->>VDB: cosine_similarity(vec_a, vec_b)
    VDB-->>EMB: similarity_score
    EMB-->>ME: semantic_sim=0.78
    ME->>ME: jaccard_skill_overlap(resume_skills, required_skills)
    ME->>ME: score_experience_match(candidate_years, req_years)
    ME->>ME: score_education_match(degree, requirement)
    ME->>ME: keyword_overlap(resume_text, job_text)
    ME->>ME: weighted_sum → overall_similarity
    ME->>ME: generate_explanation()
    ME->>ME: ats_analysis()
    ME-->>W: MatchResult
    W->>REC: generate_improvement_suggestions(resume, match)
    REC-->>W: List[ImprovementSuggestion]
    W->>REC: generate_learning_recommendations(missing_skills)
    REC-->>W: List[LearningRecommendation]
    W->>REC: generate_interview_questions(resume, job)
    REC-->>W: {behavioral, technical, role_specific}
    W->>DB: UPSERT resume_job_matches
    DB-->>W: OK

    C->>API: GET /api/v1/matches/{resume_id}/{job_id}
    API->>DB: SELECT match
    API-->>C: 200 MatchResponse
```

---

## 5. Deployment Architecture Diagram

```mermaid
graph LR
    subgraph Internet
        USR[User Browser]
        API_CLIENT[API Client]
    end

    subgraph Docker Compose / Kubernetes
        subgraph Ingress
            LB[Load Balancer / Nginx]
        end

        subgraph App Tier
            API1[FastAPI :8000]
            API2[FastAPI :8000]
        end

        subgraph Worker Tier
            W1[Celery Worker 1]
            W2[Celery Worker 2]
            BEAT[Celery Beat]
        end

        subgraph Data Tier
            PG[(PostgreSQL\n:5432)]
            REDIS[(Redis\n:6379)]
            ES[(Elasticsearch\n:9200)]
            CHROMA[(ChromaDB\n:8001)]
            VOL[/Persistent\nVolumes/]
        end

        subgraph Observability
            PROM[Prometheus :9090]
            GRAF[Grafana :3001]
            FLOWER[Flower :5555]
        end
    end

    USR --> LB
    API_CLIENT --> LB
    LB --> API1 & API2
    API1 & API2 --> PG & REDIS & ES & CHROMA
    REDIS --> W1 & W2 & BEAT
    W1 & W2 --> PG & CHROMA & ES
    PG & REDIS & ES & CHROMA --> VOL
    API1 --> PROM
    W1 & W2 --> FLOWER
    PROM --> GRAF

    style App Tier fill:#E3F2FD
    style Worker Tier fill:#FFF3E0
    style Data Tier fill:#E8F5E9
    style Observability fill:#F3E5F5
```

---

## PlantUML: Component Diagram

```plantuml
@startuml Resume Intelligence Platform

skinparam componentStyle rectangle
skinparam backgroundColor #FAFAFA
skinparam ArrowColor #555555

package "API Layer" {
  [FastAPI Application] as API
  [JWT Middleware] as JWT
  [Rate Limiter] as RL
  API --> JWT
  API --> RL
}

package "NLP Pipeline" {
  [Document Parser\n(PDF/DOCX/OCR)] as PARSER
  [NLP Engine\n(spaCy + Transformers)] as NLP
  [Resume Scorer] as SCORER
  [Matching Engine] as MATCHER
  [Recommendation Engine] as REC
  [Embedding Service\n(Sentence Transformers)] as EMB
  PARSER --> NLP
  NLP --> SCORER
  NLP --> MATCHER
  MATCHER --> REC
  NLP --> EMB
}

package "Data Stores" {
  database "PostgreSQL" as PG
  database "Redis" as REDIS
  database "ChromaDB\n(Vector)" as CHROMA
  database "Elasticsearch" as ES
}

package "Async Processing" {
  [Celery Workers] as WORKERS
  [Celery Beat] as BEAT
}

cloud "AI/ML Models" {
  [all-MiniLM-L6-v2\n(Embeddings)] as EMBED_MODEL
  [en_core_web_lg\n(spaCy NER)] as SPACY
  [JobBERT\n(Skill NER)] as JOBBERT
}

API --> PG : "Read/Write"
API --> REDIS : "Cache/Queue"
WORKERS --> NLP
WORKERS --> EMB
EMB --> CHROMA
NLP --> ES
NLP --> PG
EMB --> EMBED_MODEL
NLP --> SPACY
NLP --> JOBBERT

@enduml
```

---

## PlantUML: Sequence — Auth Flow

```plantuml
@startuml Authentication Flow

actor Client
participant "FastAPI API" as API
participant "Security Module" as SEC
database "PostgreSQL" as DB
participant "Redis Cache" as REDIS

== Registration ==
Client -> API: POST /auth/register {email, password}
API -> SEC: hash_password(password)
SEC --> API: bcrypt_hash
API -> DB: INSERT user(email, hashed_password)
DB --> API: user_row
API --> Client: 201 {id, email, is_active}

== Login ==
Client -> API: POST /auth/login {username, password}
API -> DB: SELECT user WHERE email=?
DB --> API: user_row
API -> SEC: verify_password(plain, hashed)
SEC --> API: True
API -> SEC: create_access_token(user_id, exp=30min)
API -> SEC: create_refresh_token(user_id, exp=7d)
SEC --> API: JWT tokens
API --> Client: 200 {access_token, refresh_token}

== Authenticated Request ==
Client -> API: GET /resumes (Authorization: Bearer <token>)
API -> SEC: decode_token(token)
SEC --> API: {sub: user_id, type: access}
API -> DB: SELECT user WHERE id=user_id
DB --> API: user (active=True)
API --> Client: 200 {resume data}

== Token Refresh ==
Client -> API: POST /auth/refresh {refresh_token}
API -> SEC: decode_token(refresh_token)
SEC --> API: {sub: user_id, type: refresh}
API -> SEC: create_access_token(user_id)
SEC --> API: new_access_token
API --> Client: 200 {access_token}

@enduml
```
