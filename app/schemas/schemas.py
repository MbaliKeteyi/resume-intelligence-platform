"""
Pydantic v2 schemas for request/response validation and serialisation.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


# ─── Common ───────────────────────────────────────────────────────────────────

class PaginatedResponse(BaseModel):
    total: int
    page: int
    page_size: int
    pages: int
    items: List[Any]


# ─── Auth Schemas ─────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    is_superuser: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


# ─── Skill Schemas ────────────────────────────────────────────────────────────

class SkillItem(BaseModel):
    name: str
    level: Optional[str] = None          # beginner|intermediate|advanced|expert
    years: Optional[float] = None
    category: Optional[str] = None
    confidence: Optional[float] = None   # NLP extraction confidence 0-1


class ExperienceItem(BaseModel):
    title: str
    company: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_months: Optional[int] = None
    is_current: bool = False
    description: Optional[str] = None
    technologies: List[str] = []
    achievements: List[str] = []


class EducationItem(BaseModel):
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    institution: Optional[str] = None
    graduation_year: Optional[int] = None
    gpa: Optional[float] = None
    honors: Optional[str] = None


class CertificationItem(BaseModel):
    name: str
    issuer: Optional[str] = None
    date: Optional[str] = None
    credential_id: Optional[str] = None


# ─── Resume Schemas ───────────────────────────────────────────────────────────

class ResumeUploadResponse(BaseModel):
    id: str
    filename: str
    file_type: str
    file_size: int
    parse_status: str
    message: str


class ResumeScore(BaseModel):
    overall_score: float = Field(..., ge=0, le=100)
    skills_score: float = Field(..., ge=0, le=100)
    experience_score: float = Field(..., ge=0, le=100)
    education_score: float = Field(..., ge=0, le=100)
    format_score: float = Field(..., ge=0, le=100)
    ats_score: float = Field(..., ge=0, le=100)
    grade: str                # A+|A|B+|B|C+|C|D|F
    score_breakdown: Dict[str, Any]
    strengths: List[str]
    weaknesses: List[str]


class ResumeResponse(BaseModel):
    id: str
    filename: str
    file_type: str
    parse_status: str
    candidate_name: Optional[str]
    candidate_email: Optional[str]
    candidate_phone: Optional[str]
    candidate_location: Optional[str]
    candidate_linkedin: Optional[str]
    candidate_github: Optional[str]
    skills: List[SkillItem]
    experience: List[ExperienceItem]
    education: List[EducationItem]
    certifications: List[CertificationItem]
    languages: List[str]
    total_experience_months: int
    seniority_level: Optional[str]
    overall_score: Optional[float]
    ats_score: Optional[float]
    ocr_used: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ATSReport(BaseModel):
    score: float
    grade: str
    issues: List[Dict[str, str]]
    suggestions: List[str]
    keyword_density: float
    format_compliance: bool
    length_appropriate: bool
    contact_info_present: bool
    quantified_achievements: int


# ─── Job Schemas ──────────────────────────────────────────────────────────────

class JobCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=512)
    company: Optional[str] = None
    location: Optional[str] = None
    remote: bool = False
    employment_type: Optional[str] = None
    description: str = Field(..., min_length=50)
    requirements: Optional[str] = None
    responsibilities: Optional[str] = None
    min_experience_years: Optional[float] = None
    max_experience_years: Optional[float] = None
    education_requirement: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    salary_currency: str = "USD"


class JobResponse(BaseModel):
    id: str
    title: str
    company: Optional[str]
    location: Optional[str]
    remote: bool
    employment_type: Optional[str]
    description: str
    required_skills: List[str]
    preferred_skills: List[str]
    min_experience_years: Optional[float]
    max_experience_years: Optional[float]
    seniority_level: Optional[str]
    salary_min: Optional[int]
    salary_max: Optional[int]
    salary_currency: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Matching Schemas ─────────────────────────────────────────────────────────

class MatchRequest(BaseModel):
    resume_id: str
    job_id: str
    force_recompute: bool = False


class MatchScore(BaseModel):
    overall_similarity: float = Field(..., ge=0, le=1)
    semantic_similarity: float
    skill_overlap_score: float
    experience_match_score: float
    education_match_score: float
    keyword_match_score: float
    percentage: float           # overall * 100 for display
    grade: str


class SkillGapAnalysis(BaseModel):
    matched_skills: List[str]
    missing_skills: List[str]
    extra_skills: List[str]
    match_percentage: float
    critical_missing: List[str]    # high-demand missing skills


class MatchResponse(BaseModel):
    id: str
    resume_id: str
    job_id: str
    score: MatchScore
    skill_gap: SkillGapAnalysis
    match_explanation: str
    improvement_suggestions: List[Dict[str, Any]]
    learning_recommendations: List[Dict[str, Any]]
    interview_questions: List[str]
    ats_report: ATSReport
    computed_at: datetime

    model_config = {"from_attributes": True}


class CandidateRanking(BaseModel):
    rank: int
    resume_id: str
    candidate_name: Optional[str]
    overall_similarity: float
    percentage: float
    matched_skills_count: int
    missing_skills_count: int
    seniority_level: Optional[str]


class JobCandidateRankings(BaseModel):
    job_id: str
    job_title: str
    total_candidates: int
    rankings: List[CandidateRanking]


# ─── Search Schemas ───────────────────────────────────────────────────────────

class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=3)
    top_k: int = Field(default=10, ge=1, le=50)
    filters: Optional[Dict[str, Any]] = None


class SearchResult(BaseModel):
    id: str
    score: float
    title: Optional[str]
    snippet: str
    metadata: Dict[str, Any]


# ─── Recommendation Schemas ───────────────────────────────────────────────────

class ImprovementSuggestion(BaseModel):
    category: str      # skills|experience|format|keywords|achievements
    priority: str      # high|medium|low
    issue: str
    suggestion: str
    example: Optional[str] = None
    impact_score: float   # estimated score improvement 0-100


class LearningRecommendation(BaseModel):
    skill: str
    reason: str
    priority: str
    resources: List[Dict[str, str]]   # [{name, url, type, duration}]
    estimated_time_weeks: Optional[int]
    market_demand: str   # high|medium|low


class InterviewPrep(BaseModel):
    resume_id: str
    job_id: Optional[str]
    behavioral_questions: List[str]
    technical_questions: List[str]
    role_specific_questions: List[str]
    preparation_tips: List[str]
    star_examples: List[Dict[str, str]]   # suggested STAR-format answers


# ─── Analytics Schemas ────────────────────────────────────────────────────────

class ResumeAnalytics(BaseModel):
    total_resumes: int
    avg_score: float
    score_distribution: Dict[str, int]
    top_skills: List[Dict[str, Any]]
    seniority_distribution: Dict[str, int]
    file_type_distribution: Dict[str, int]


class SkillMarketAnalysis(BaseModel):
    skill: str
    demand_score: float
    avg_salary_impact: Optional[float]
    trending: bool
    related_skills: List[str]
    job_count: int
