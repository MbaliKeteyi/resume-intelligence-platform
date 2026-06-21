"""
Unit tests for ResumeScoringEngine and JobMatchingEngine.
"""
import pytest
from unittest.mock import MagicMock, patch
from app.services.nlp.scoring_engine import ResumeScoringEngine
from app.services.nlp.nlp_engine import (
    ParsedResume, ExtractedSkill, ExtractedExperience, ExtractedEducation
)
from app.services.matching.matching_engine import JobMatchingEngine, MATCH_WEIGHTS


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def scorer():
    return ResumeScoringEngine()


@pytest.fixture
def strong_resume():
    return ParsedResume(
        raw_text="John Doe\njohn@example.com\n+1-555-0100\nlinkedin.com/in/johndoe\ngithub.com/johndoe\n"
                 "Senior Software Engineer with 6 years experience\n" * 30,
        candidate_name="John Doe",
        candidate_email="john@example.com",
        candidate_phone="+1-555-0100",
        candidate_linkedin="https://linkedin.com/in/johndoe",
        candidate_github="https://github.com/johndoe",
        skills=[
            ExtractedSkill("python", level="expert", category="programming"),
            ExtractedSkill("fastapi", level="advanced", category="framework"),
            ExtractedSkill("postgresql", level="advanced", category="database"),
            ExtractedSkill("docker", level="advanced", category="devops"),
            ExtractedSkill("kubernetes", level="intermediate", category="devops"),
            ExtractedSkill("aws", level="intermediate", category="cloud"),
            ExtractedSkill("pytorch", level="intermediate", category="ml"),
            ExtractedSkill("react", level="intermediate", category="framework"),
            ExtractedSkill("redis", level="intermediate", category="database"),
            ExtractedSkill("kafka", level="beginner", category="data"),
        ],
        experience=[
            ExtractedExperience(
                title="Senior Software Engineer",
                company="TechCorp",
                duration_months=48,
                is_current=True,
                achievements=[
                    "Reduced latency by 40% serving 1M req/day",
                    "Led team of 5 engineers",
                    "Deployed 12 microservices saving $200K/yr",
                ],
            ),
            ExtractedExperience(
                title="Software Engineer",
                company="StartupXYZ",
                duration_months=24,
                achievements=["Increased test coverage from 30% to 85%"],
            ),
        ],
        education=[
            ExtractedEducation(
                degree="Master's",
                field_of_study="Computer Science",
                institution="MIT",
                graduation_year=2018,
                gpa=3.9,
            )
        ],
        certifications=[
            {"name": "AWS Certified Solutions Architect", "date": "2022"},
            {"name": "CKA - Certified Kubernetes Administrator", "date": "2023"},
        ],
        languages=["English", "French"],
        total_experience_months=72,
        seniority_level="senior",
    )


@pytest.fixture
def weak_resume():
    return ParsedResume(
        raw_text="Jane Smith\njane@email.com",
        candidate_name="Jane Smith",
        candidate_email="jane@email.com",
        candidate_phone=None,
        candidate_linkedin=None,
        candidate_github=None,
        skills=[ExtractedSkill("python", category="programming")],
        experience=[],
        education=[],
        certifications=[],
        languages=["English"],
        total_experience_months=0,
        seniority_level="junior",
    )


# ── Scoring Tests ─────────────────────────────────────────────────────────────

class TestResumeScoringEngine:

    def test_strong_resume_high_score(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        assert result.overall_score >= 70

    def test_weak_resume_low_score(self, scorer, weak_resume):
        result = scorer.score(weak_resume)
        assert result.overall_score < 60

    def test_score_range(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        assert 0 <= result.overall_score <= 100
        assert 0 <= result.skills_score <= 100
        assert 0 <= result.experience_score <= 100
        assert 0 <= result.education_score <= 100
        assert 0 <= result.format_score <= 100
        assert 0 <= result.ats_score <= 100

    def test_grade_assigned(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        assert result.grade in ("A+", "A", "B+", "B", "C+", "C", "D", "F")

    def test_strengths_and_weaknesses_populated(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        assert isinstance(result.strengths, list)
        assert isinstance(result.weaknesses, list)

    def test_weak_resume_has_weaknesses(self, scorer, weak_resume):
        result = scorer.score(weak_resume)
        assert len(result.weaknesses) >= 2

    def test_strong_resume_has_strengths(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        assert len(result.strengths) >= 1

    def test_score_breakdown_structure(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        bd = result.score_breakdown
        assert "skills" in bd
        assert "experience" in bd
        assert "education" in bd
        assert "format" in bd
        assert bd["skills"]["weight"] == pytest.approx(0.35)
        assert bd["experience"]["weight"] == pytest.approx(0.30)

    def test_skills_score_increases_with_more_skills(self, scorer):
        few_skills = ParsedResume(
            raw_text="x", skills=[ExtractedSkill("python")],
            experience=[], education=[], certifications=[], languages=[],
            total_experience_months=0,
        )
        many_skills = ParsedResume(
            raw_text="x",
            skills=[ExtractedSkill(f"skill{i}", category="programming") for i in range(15)],
            experience=[], education=[], certifications=[], languages=[],
            total_experience_months=0,
        )
        assert scorer._score_skills(many_skills) > scorer._score_skills(few_skills)

    def test_experience_score_with_quantified_achievements(self, scorer):
        with_metrics = ParsedResume(
            raw_text="x",
            skills=[],
            experience=[
                ExtractedExperience(
                    title="Eng",
                    duration_months=36,
                    achievements=["Improved speed by 30%", "Saved $50K", "Led 4 engineers"],
                )
            ],
            education=[], certifications=[], languages=[],
            total_experience_months=36,
        )
        without_metrics = ParsedResume(
            raw_text="x",
            skills=[],
            experience=[
                ExtractedExperience(
                    title="Eng",
                    duration_months=36,
                    achievements=["Improved speed", "Saved money"],
                )
            ],
            education=[], certifications=[], languages=[],
            total_experience_months=36,
        )
        assert scorer._score_experience(with_metrics) >= scorer._score_experience(without_metrics)

    def test_education_phd_scores_higher_than_bachelors(self, scorer):
        phd_resume = ParsedResume(
            raw_text="x", skills=[], experience=[],
            education=[ExtractedEducation(degree="PhD")],
            certifications=[], languages=[], total_experience_months=0,
        )
        bach_resume = ParsedResume(
            raw_text="x", skills=[], experience=[],
            education=[ExtractedEducation(degree="Bachelor's")],
            certifications=[], languages=[], total_experience_months=0,
        )
        assert scorer._score_education(phd_resume) > scorer._score_education(bach_resume)

    def test_format_score_with_all_contact_info(self, scorer):
        full_contact = ParsedResume(
            raw_text="x " * 600,
            candidate_email="a@b.com",
            candidate_phone="555",
            candidate_name="John",
            candidate_linkedin="linkedin.com/in/j",
            candidate_github="github.com/j",
            skills=[], experience=[ExtractedExperience(title="Eng")],
            education=[ExtractedEducation(degree="BSc")],
            certifications=[], languages=[], total_experience_months=0,
        )
        assert scorer._score_format(full_contact) >= 80

    def test_ats_score_decreases_without_email(self, scorer, strong_resume):
        with_email = scorer._score_ats(strong_resume)
        strong_resume.candidate_email = None
        without_email = scorer._score_ats(strong_resume)
        assert with_email > without_email

    def test_weighted_sum_is_correct(self, scorer, strong_resume):
        result = scorer.score(strong_resume)
        from app.core.config import settings
        expected = (
            result.skills_score * settings.SCORE_SKILLS_WEIGHT
            + result.experience_score * settings.SCORE_EXPERIENCE_WEIGHT
            + result.education_score * settings.SCORE_EDUCATION_WEIGHT
            + result.format_score * settings.SCORE_FORMAT_WEIGHT
        )
        assert abs(result.overall_score - expected) < 0.5


# ── Job Matching Tests ────────────────────────────────────────────────────────

class TestJobMatchingEngine:

    @pytest.fixture
    def engine(self):
        # Mock the embedding service to avoid loading actual models
        mock_emb = MagicMock()
        mock_emb.compute_similarity.return_value = 0.75
        return JobMatchingEngine(embedding_service=mock_emb)

    @pytest.fixture
    def mock_resume(self):
        r = MagicMock()
        r.id = "resume-001"
        r.skills = [
            {"name": "python", "level": "expert"},
            {"name": "fastapi", "level": "advanced"},
            {"name": "postgresql", "level": "intermediate"},
            {"name": "docker", "level": "advanced"},
        ]
        r.experience = [
            {
                "title": "Senior Engineer",
                "company": "TechCorp",
                "duration_months": 48,
                "achievements": ["Reduced latency by 40%", "Led team of 5"],
            }
        ]
        r.education = [{"degree": "Bachelor's"}]
        r.total_experience_months = 60
        r.raw_text = "Python developer with FastAPI, PostgreSQL, Docker experience"
        return r

    @pytest.fixture
    def mock_job(self):
        j = MagicMock()
        j.id = "job-001"
        j.title = "Senior Backend Engineer"
        j.company = "Acme"
        j.description = "We need a Python developer with FastAPI and PostgreSQL skills."
        j.required_skills = ["python", "fastapi", "postgresql", "docker", "kubernetes"]
        j.preferred_skills = ["redis", "kafka"]
        j.min_experience_years = 4.0
        j.max_experience_years = 8.0
        j.education_requirement = "Bachelor's"
        return j

    def test_match_returns_result(self, engine, mock_resume, mock_job):
        result = engine.match(mock_resume, mock_job)
        assert result is not None
        assert result.resume_id == "resume-001"
        assert result.job_id == "job-001"

    def test_match_score_in_range(self, engine, mock_resume, mock_job):
        result = engine.match(mock_resume, mock_job)
        assert 0 <= result.overall_similarity <= 1

    def test_matched_skills_subset_of_required(self, engine, mock_resume, mock_job):
        result = engine.match(mock_resume, mock_job)
        required = set(mock_job.required_skills)
        assert all(s in required for s in result.matched_skills)

    def test_missing_skills_are_not_on_resume(self, engine, mock_resume, mock_job):
        result = engine.match(mock_resume, mock_job)
        resume_skills = {"python", "fastapi", "postgresql", "docker"}
        for skill in result.missing_skills:
            assert skill not in resume_skills

    def test_explanation_generated(self, engine, mock_resume, mock_job):
        result = engine.match(mock_resume, mock_job)
        assert len(result.match_explanation) > 50

    def test_ats_score_in_range(self, engine, mock_resume, mock_job):
        result = engine.match(mock_resume, mock_job)
        assert 0 <= result.ats_score <= 100

    def test_perfect_skill_match(self, engine, mock_resume, mock_job):
        # Give resume exactly the required skills
        mock_resume.skills = [{"name": s} for s in mock_job.required_skills]
        result = engine.match(mock_resume, mock_job)
        assert result.skill_overlap_score > 0.8

    def test_zero_skill_match(self, engine, mock_resume, mock_job):
        mock_resume.skills = [{"name": "cobol"}, {"name": "fortran"}]
        result = engine.match(mock_resume, mock_job)
        assert result.skill_overlap_score < 0.3

    def test_experience_match_qualified(self, engine, mock_resume, mock_job):
        mock_resume.total_experience_months = 72  # 6 years, req is 4
        score = engine._score_experience_match(mock_resume, mock_job)
        assert score == 1.0

    def test_experience_match_underqualified(self, engine, mock_resume, mock_job):
        mock_resume.total_experience_months = 12  # 1 year, req is 4
        score = engine._score_experience_match(mock_resume, mock_job)
        assert score < 0.5

    def test_education_match_meets_requirement(self, engine, mock_resume, mock_job):
        mock_resume.education = [{"degree": "Bachelor's"}]
        mock_job.education_requirement = "Bachelor's"
        score = engine._score_education_match(mock_resume, mock_job)
        assert score == 1.0

    def test_education_match_below_requirement(self, engine, mock_resume, mock_job):
        mock_resume.education = [{"degree": "Associate's"}]
        mock_job.education_requirement = "Master's"
        score = engine._score_education_match(mock_resume, mock_job)
        assert score < 0.8

    def test_jaccard_similarity_identical_sets(self, engine):
        s = {"python", "fastapi", "docker"}
        assert engine._jaccard_similarity(s, s) == 1.0

    def test_jaccard_similarity_disjoint_sets(self, engine):
        a = {"python", "fastapi"}
        b = {"java", "spring"}
        assert engine._jaccard_similarity(a, b) == 0.0

    def test_jaccard_similarity_partial_overlap(self, engine):
        a = {"python", "fastapi", "docker"}
        b = {"python", "fastapi", "java"}
        sim = engine._jaccard_similarity(a, b)
        # |intersection| = 2, |union| = 4
        assert abs(sim - 0.5) < 0.01

    def test_rank_candidates(self, engine, mock_resume, mock_job):
        from app.services.matching.matching_engine import MatchResult
        results = [
            MatchResult("r1", "j1", 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, [], [], [], [], "", {}, 70, [], []),
            MatchResult("r2", "j1", 0.9, 0.9, 0.9, 0.9, 0.9, 0.9, [], [], [], [], "", {}, 90, [], []),
            MatchResult("r3", "j1", 0.7, 0.7, 0.7, 0.7, 0.7, 0.7, [], [], [], [], "", {}, 80, [], []),
        ]
        ranked = engine.rank_candidates(results)
        assert ranked[0].resume_id == "r2"
        assert ranked[1].resume_id == "r3"
        assert ranked[2].resume_id == "r1"

    def test_critical_skills_identified(self, engine):
        missing = {"python", "kubernetes", "cobol", "fortran"}
        critical = engine._identify_critical_skills(missing)
        assert "python" in critical
        assert "kubernetes" in critical
        assert "cobol" not in critical

    def test_match_weights_sum_to_one(self):
        total = sum(MATCH_WEIGHTS.values())
        assert abs(total - 1.0) < 0.001
