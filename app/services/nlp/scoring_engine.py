"""
Resume Scoring Engine.
Produces weighted composite scores with explainable breakdowns.
"""
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.logging import get_logger
from app.services.nlp.nlp_engine import ParsedResume

logger = get_logger(__name__)


@dataclass
class ScoringResult:
    overall_score: float          # 0-100
    skills_score: float
    experience_score: float
    education_score: float
    format_score: float
    ats_score: float
    grade: str
    score_breakdown: Dict[str, Any]
    strengths: List[str]
    weaknesses: List[str]


class ResumeScoringEngine:
    """
    Weighted scoring across five dimensions:
    - Skills (35%)
    - Experience (30%)
    - Education (20%)
    - Format/Structure (15%)
    """

    GRADE_THRESHOLDS = [
        (95, "A+"), (90, "A"), (85, "B+"), (80, "B"),
        (75, "C+"), (70, "C"), (60, "D"), (0, "F"),
    ]

    def score(self, parsed: ParsedResume) -> ScoringResult:
        skills_score = self._score_skills(parsed)
        experience_score = self._score_experience(parsed)
        education_score = self._score_education(parsed)
        format_score = self._score_format(parsed)
        ats_score = self._score_ats(parsed)

        overall = (
            skills_score * settings.SCORE_SKILLS_WEIGHT
            + experience_score * settings.SCORE_EXPERIENCE_WEIGHT
            + education_score * settings.SCORE_EDUCATION_WEIGHT
            + format_score * settings.SCORE_FORMAT_WEIGHT
        )
        overall = round(min(100.0, max(0.0, overall)), 1)

        strengths, weaknesses = self._identify_strengths_weaknesses(
            skills_score, experience_score, education_score, format_score, ats_score, parsed
        )

        return ScoringResult(
            overall_score=overall,
            skills_score=round(skills_score, 1),
            experience_score=round(experience_score, 1),
            education_score=round(education_score, 1),
            format_score=round(format_score, 1),
            ats_score=round(ats_score, 1),
            grade=self._to_grade(overall),
            score_breakdown={
                "skills": {
                    "score": round(skills_score, 1),
                    "weight": settings.SCORE_SKILLS_WEIGHT,
                    "weighted": round(skills_score * settings.SCORE_SKILLS_WEIGHT, 1),
                    "details": {
                        "skill_count": len(parsed.skills),
                        "technical_skills": sum(1 for s in parsed.skills if s.category != "soft"),
                        "soft_skills": sum(1 for s in parsed.skills if s.category == "soft"),
                        "skill_diversity": self._skill_diversity(parsed),
                    },
                },
                "experience": {
                    "score": round(experience_score, 1),
                    "weight": settings.SCORE_EXPERIENCE_WEIGHT,
                    "weighted": round(experience_score * settings.SCORE_EXPERIENCE_WEIGHT, 1),
                    "details": {
                        "total_years": round(parsed.total_experience_months / 12, 1),
                        "positions_count": len(parsed.experience),
                        "quantified_achievements": self._count_quantified(parsed),
                        "seniority_level": parsed.seniority_level,
                    },
                },
                "education": {
                    "score": round(education_score, 1),
                    "weight": settings.SCORE_EDUCATION_WEIGHT,
                    "weighted": round(education_score * settings.SCORE_EDUCATION_WEIGHT, 1),
                    "details": {
                        "highest_degree": self._highest_degree(parsed),
                        "certifications": len(parsed.certifications),
                    },
                },
                "format": {
                    "score": round(format_score, 1),
                    "weight": settings.SCORE_FORMAT_WEIGHT,
                    "weighted": round(format_score * settings.SCORE_FORMAT_WEIGHT, 1),
                    "details": {
                        "has_contact_email": parsed.candidate_email is not None,
                        "has_contact_phone": parsed.candidate_phone is not None,
                        "has_linkedin": parsed.candidate_linkedin is not None,
                        "has_github": parsed.candidate_github is not None,
                        "word_count": len(parsed.raw_text.split()),
                    },
                },
                "ats": {
                    "score": round(ats_score, 1),
                    "note": "ATS compatibility; not included in overall weighted score",
                },
            },
            strengths=strengths,
            weaknesses=weaknesses,
        )

    # ── Skills Scoring ────────────────────────────────────────────────────────

    def _score_skills(self, parsed: ParsedResume) -> float:
        count = len(parsed.skills)
        technical = sum(1 for s in parsed.skills if s.category != "soft")
        diversity = self._skill_diversity(parsed)

        # Base: 5 pts per skill up to 15 skills → 75 max
        base = min(75, count * 5)
        # Diversity bonus: up to 15 pts for varied categories
        diversity_bonus = diversity * 15
        # Advanced skills bonus: up to 10 pts
        advanced_count = sum(1 for s in parsed.skills if s.level in ("advanced", "expert"))
        advanced_bonus = min(10, advanced_count * 2)

        return min(100.0, base + diversity_bonus + advanced_bonus)

    def _skill_diversity(self, parsed: ParsedResume) -> float:
        """0-1 score for category diversity."""
        categories = {s.category for s in parsed.skills if s.category}
        total_categories = len({"programming", "framework", "database", "cloud", "devops", "ml"})
        return min(1.0, len(categories) / total_categories)

    # ── Experience Scoring ────────────────────────────────────────────────────

    def _score_experience(self, parsed: ParsedResume) -> float:
        years = parsed.total_experience_months / 12.0

        # Years curve: 2 pts per year, capped at 60 for 10 years
        years_score = min(60, years * 6)

        # Positions: 5 pts each, max 20
        position_score = min(20, len(parsed.experience) * 5)

        # Quantified achievements: 2 pts each, max 20
        qa = self._count_quantified(parsed)
        achievement_score = min(20, qa * 2)

        return min(100.0, years_score + position_score + achievement_score)

    def _count_quantified(self, parsed: ParsedResume) -> int:
        """Count achievements with numbers/metrics."""
        count = 0
        for exp in parsed.experience:
            for achievement in exp.achievements:
                if any(c.isdigit() for c in achievement):
                    count += 1
        return count

    # ── Education Scoring ─────────────────────────────────────────────────────

    _DEGREE_SCORES = {
        "PhD": 100,
        "Master's": 85,
        "Bachelor's": 70,
        "Associate's": 50,
        "Diploma/Certificate": 40,
    }

    def _score_education(self, parsed: ParsedResume) -> float:
        highest = self._highest_degree(parsed)
        base = self._DEGREE_SCORES.get(highest, 30)

        # Certification bonus: 5 pts each, max 20
        cert_bonus = min(20, len(parsed.certifications) * 5)

        return min(100.0, base + cert_bonus)

    def _highest_degree(self, parsed: ParsedResume) -> Optional[str]:
        if not parsed.education:
            return None
        priority = list(self._DEGREE_SCORES.keys())
        for degree_name in priority:
            for edu in parsed.education:
                if edu.degree and degree_name.lower() in edu.degree.lower():
                    return degree_name
        return parsed.education[0].degree if parsed.education else None

    # ── Format Scoring ────────────────────────────────────────────────────────

    def _score_format(self, parsed: ParsedResume) -> float:
        score = 0.0
        max_score = 100.0

        checks = {
            "email present": (parsed.candidate_email is not None, 20),
            "phone present": (parsed.candidate_phone is not None, 15),
            "name present": (parsed.candidate_name is not None, 15),
            "linkedin present": (parsed.candidate_linkedin is not None, 10),
            "github present": (parsed.candidate_github is not None, 10),
            "appropriate length": (400 <= len(parsed.raw_text.split()) <= 1200, 15),
            "has experience": (len(parsed.experience) > 0, 10),
            "has education": (len(parsed.education) > 0, 5),
        }

        for check_name, (passed, points) in checks.items():
            if passed:
                score += points

        return min(100.0, score)

    # ── ATS Scoring ───────────────────────────────────────────────────────────

    def _score_ats(self, parsed: ParsedResume) -> float:
        score = 100.0
        deductions = 0.0

        word_count = len(parsed.raw_text.split())

        # Too short or too long
        if word_count < 300:
            deductions += 15
        elif word_count > 1500:
            deductions += 10

        # Missing contact info
        if not parsed.candidate_email:
            deductions += 20
        if not parsed.candidate_phone:
            deductions += 10

        # No quantified achievements
        if self._count_quantified(parsed) == 0:
            deductions += 15

        # No skills
        if len(parsed.skills) < 3:
            deductions += 15

        # No experience
        if not parsed.experience:
            deductions += 15

        return max(0.0, score - deductions)

    # ── Strengths & Weaknesses ────────────────────────────────────────────────

    def _identify_strengths_weaknesses(
        self,
        skills_score: float,
        experience_score: float,
        education_score: float,
        format_score: float,
        ats_score: float,
        parsed: ParsedResume,
    ) -> tuple[List[str], List[str]]:
        strengths = []
        weaknesses = []

        if skills_score >= 80:
            strengths.append(f"Strong skill portfolio ({len(parsed.skills)} skills across multiple categories)")
        elif skills_score < 50:
            weaknesses.append("Limited technical skills listed — expand your skills section")

        if experience_score >= 75:
            years = parsed.total_experience_months / 12
            strengths.append(f"Solid experience profile ({years:.1f} years across {len(parsed.experience)} roles)")
        elif experience_score < 40:
            weaknesses.append("Limited experience depth — add more detail and quantified achievements")

        if parsed.candidate_linkedin:
            strengths.append("LinkedIn profile linked — increases recruiter engagement")
        else:
            weaknesses.append("No LinkedIn URL — add it to improve discoverability")

        if parsed.candidate_github:
            strengths.append("GitHub profile linked — demonstrates active coding")
        else:
            weaknesses.append("No GitHub URL — add it to showcase your projects")

        qa = self._count_quantified(parsed)
        if qa >= 3:
            strengths.append(f"{qa} quantified achievements — demonstrates measurable impact")
        elif qa == 0:
            weaknesses.append("No quantified achievements — add metrics (%, $, numbers) to bullets")

        if ats_score < 60:
            weaknesses.append("Low ATS compatibility — review formatting and keywords")

        if len(parsed.certifications) >= 2:
            strengths.append(f"{len(parsed.certifications)} certifications listed")

        return strengths[:5], weaknesses[:5]

    def _to_grade(self, score: float) -> str:
        for threshold, grade in self.GRADE_THRESHOLDS:
            if score >= threshold:
                return grade
        return "F"
