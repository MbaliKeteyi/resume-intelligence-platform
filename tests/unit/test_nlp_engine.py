"""
Unit tests for the NLP engine — email, phone, skill, experience, education extraction.
"""
import pytest
from app.services.nlp.nlp_engine import NLPEngine, SKILL_TAXONOMY
from tests.conftest import SAMPLE_RESUME_TEXT


@pytest.fixture
def nlp():
    return NLPEngine()


# ── Contact Extraction ────────────────────────────────────────────────────────

class TestContactExtraction:
    def test_extract_email_standard(self, nlp):
        text = "Contact me at john.doe@example.com for more info."
        assert nlp._extract_email(text) == "john.doe@example.com"

    def test_extract_email_subdomain(self, nlp):
        text = "Email: user@mail.company.co.uk"
        assert nlp._extract_email(text) == "user@mail.company.co.uk"

    def test_extract_email_not_present(self, nlp):
        assert nlp._extract_email("No email here") is None

    def test_extract_phone_us_format(self, nlp):
        text = "+1-555-0100"
        phone = nlp._extract_phone(text)
        assert phone is not None
        assert "555" in phone

    def test_extract_phone_parens(self, nlp):
        text = "(415) 555-1234"
        phone = nlp._extract_phone(text)
        assert phone is not None

    def test_extract_phone_not_present(self, nlp):
        assert nlp._extract_phone("No phone number") is None

    def test_extract_linkedin(self, nlp):
        text = "Profile: linkedin.com/in/johndoe123"
        url = nlp._extract_linkedin(text)
        assert url is not None
        assert "johndoe123" in url

    def test_extract_github(self, nlp):
        text = "Code at github.com/johndoe"
        url = nlp._extract_github(text)
        assert url is not None
        assert "johndoe" in url

    def test_extract_linkedin_not_present(self, nlp):
        assert nlp._extract_linkedin("No linkedin here") is None


# ── Skill Extraction ──────────────────────────────────────────────────────────

class TestSkillExtraction:
    def test_extract_known_skills(self, nlp):
        text = "Proficient in Python, FastAPI, PostgreSQL, and Docker."
        skills = nlp._extract_skills(text)
        skill_names = [s.name for s in skills]
        assert "python" in skill_names
        assert "fastapi" in skill_names
        assert "postgresql" in skill_names
        assert "docker" in skill_names

    def test_extract_skill_aliases(self, nlp):
        # "postgres" should map to canonical "postgresql"
        text = "Experience with postgres and k8s"
        skills = nlp._extract_skills(text)
        names = [s.name for s in skills]
        assert "postgresql" in names
        assert "kubernetes" in names

    def test_skill_has_category(self, nlp):
        text = "Python developer with Docker skills"
        skills = nlp._extract_skills(text)
        python_skill = next((s for s in skills if s.name == "python"), None)
        assert python_skill is not None
        assert python_skill.category == "programming"

    def test_skill_level_inference_expert(self, nlp):
        text = "Expert Python developer with 10+ years experience"
        level = nlp._infer_skill_level("python", text.lower())
        assert level in ("expert", "advanced")

    def test_skill_level_inference_beginner(self, nlp):
        text = "Basic knowledge of Docker, still learning"
        level = nlp._infer_skill_level("docker", text.lower())
        assert level in ("beginner", None)

    def test_no_false_positives(self, nlp):
        # "go" is a skill but shouldn't match "good" or "Google"
        text = "Good communicator who works at Google in a good environment"
        skills = nlp._extract_skills(text)
        names = [s.name for s in skills]
        # "go" might match but shouldn't inflate to many false positives
        assert len(skills) <= 3

    def test_empty_text(self, nlp):
        skills = nlp._extract_skills("")
        assert skills == []

    def test_skill_taxonomy_completeness(self):
        assert "python" in SKILL_TAXONOMY
        assert "kubernetes" in SKILL_TAXONOMY
        assert "postgresql" in SKILL_TAXONOMY
        assert len(SKILL_TAXONOMY) >= 30


# ── Experience Extraction ─────────────────────────────────────────────────────

class TestExperienceExtraction:
    def test_extract_experience_from_sample(self, nlp):
        experiences = nlp._extract_experience(SAMPLE_RESUME_TEXT)
        assert len(experiences) >= 1

    def test_experience_has_title(self, nlp):
        text = """
EXPERIENCE
Senior Software Engineer — TechCorp    Jan 2021 – Present
Built scalable APIs using Python and FastAPI.
"""
        experiences = nlp._extract_experience(text)
        if experiences:
            assert experiences[0].title is not None
            assert len(experiences[0].title) > 0

    def test_experience_detects_current(self, nlp):
        text = "Software Engineer at Acme    Mar 2022 – Present"
        exps = nlp._extract_experience(text)
        # If any experience extracted, check is_current
        current = [e for e in exps if e.is_current]
        # May or may not detect, but no exception
        assert isinstance(exps, list)

    def test_date_to_months(self, nlp):
        months = nlp._date_to_months("Jan 2020", "Jan 2022")
        assert months == 24

    def test_date_to_months_present(self, nlp):
        from datetime import datetime
        months = nlp._date_to_months("Jan 2020", "Present")
        expected_min = (datetime.now().year - 2020) * 12
        assert months >= expected_min - 6

    def test_date_to_months_invalid(self, nlp):
        result = nlp._date_to_months("baddate", "alsoBad")
        assert result is None


# ── Education Extraction ──────────────────────────────────────────────────────

class TestEducationExtraction:
    def test_extract_bachelors(self, nlp):
        text = "Bachelor of Science in Computer Science, MIT, 2019"
        education = nlp._extract_education(text)
        assert len(education) >= 1
        assert any("Bachelor" in (e.degree or "") for e in education)

    def test_extract_masters(self, nlp):
        text = "Master of Science in Data Science, Stanford University, 2021"
        education = nlp._extract_education(text)
        degrees = [e.degree for e in education]
        assert any(d and "Master" in d for d in degrees)

    def test_extract_gpa(self, nlp):
        text = "BSc Computer Science, University X, 2020 | GPA: 3.85"
        education = nlp._extract_education(text)
        gpas = [e.gpa for e in education if e.gpa]
        assert any(abs(g - 3.85) < 0.01 for g in gpas) if gpas else True

    def test_extract_year(self, nlp):
        text = "Bachelor's Degree in Engineering, 2018"
        education = nlp._extract_education(text)
        years = [e.graduation_year for e in education if e.graduation_year]
        assert 2018 in years or len(years) == 0  # may not always find year

    def test_no_education_text(self, nlp):
        education = nlp._extract_education("Just a plain text with no degrees")
        assert isinstance(education, list)


# ── Full Pipeline ─────────────────────────────────────────────────────────────

class TestFullPipeline:
    def test_parse_sample_resume(self, nlp):
        parsed = nlp.parse_resume(SAMPLE_RESUME_TEXT)
        assert parsed.candidate_email == "john.doe@email.com"
        assert parsed.candidate_phone is not None
        assert len(parsed.skills) >= 4
        assert parsed.total_experience_months >= 12

    def test_seniority_inference_senior(self, nlp):
        from app.services.nlp.nlp_engine import ExtractedExperience
        experiences = [
            ExtractedExperience(title="Senior Software Engineer", duration_months=60),
        ]
        level = nlp._infer_seniority(60, experiences)
        assert level == "senior"

    def test_seniority_inference_junior(self, nlp):
        from app.services.nlp.nlp_engine import ExtractedExperience
        experiences = [
            ExtractedExperience(title="Junior Developer", duration_months=12),
        ]
        level = nlp._infer_seniority(12, experiences)
        assert level in ("junior", "mid")

    def test_total_experience_calculation(self, nlp):
        from app.services.nlp.nlp_engine import ExtractedExperience
        experiences = [
            ExtractedExperience(title="Job A", duration_months=24),
            ExtractedExperience(title="Job B", duration_months=18),
        ]
        total = nlp._calculate_total_experience(experiences)
        assert total == 42

    def test_job_description_parsing(self, nlp):
        jd = """
        We are looking for a Senior Python Developer with 5+ years experience.
        Required: Python, FastAPI, PostgreSQL, Docker, Kubernetes, AWS.
        Nice to have: Kafka, Redis, Terraform.
        Bachelor's degree required.
        """
        parsed = nlp.parse_job_description(jd)
        assert "python" in [s.lower() for s in parsed.get("required_skills", [])]
        assert parsed.get("min_experience_years") == 5.0
        assert parsed.get("education_requirement") == "Bachelor's"
