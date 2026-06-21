"""
Job Matching Engine.
Computes multi-dimensional similarity between resumes and job descriptions.
Produces explainable scores, skill gap analysis, and candidate rankings.
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from app.core.logging import get_logger
from app.services.matching.embedding_service import EmbeddingService
from app.services.nlp.nlp_engine import ParsedResume, SKILL_TAXONOMY

logger = get_logger(__name__)


@dataclass
class MatchResult:
    resume_id: str
    job_id: str
    overall_similarity: float          # 0-1
    semantic_similarity: float
    skill_overlap_score: float
    experience_match_score: float
    education_match_score: float
    keyword_match_score: float
    matched_skills: List[str]
    missing_skills: List[str]
    extra_skills: List[str]
    critical_missing: List[str]
    match_explanation: str
    score_breakdown: Dict[str, Any]
    ats_score: float
    ats_issues: List[Dict[str, str]]
    ats_suggestions: List[str]
    improvement_suggestions: List[Dict[str, Any]] = field(default_factory=list)
    learning_recommendations: List[Dict[str, Any]] = field(default_factory=list)
    interview_questions: List[str] = field(default_factory=list)


# ── Match Weights ─────────────────────────────────────────────────────────────

MATCH_WEIGHTS = {
    "semantic": 0.30,
    "skills": 0.35,
    "experience": 0.20,
    "education": 0.10,
    "keywords": 0.05,
}


class JobMatchingEngine:

    def __init__(self, embedding_service: Optional[EmbeddingService] = None):
        self.embedding_svc = embedding_service or EmbeddingService()

    # ── Public Interface ──────────────────────────────────────────────────────

    def match(
        self,
        resume: Any,          # Resume ORM model (with skills as list[dict])
        job: Any,             # Job ORM model
        parsed_resume: Optional[ParsedResume] = None,
    ) -> MatchResult:
        """
        Full match computation between a resume and a job posting.
        """
        # ── Skill Analysis ────────────────────────────────────────────────────
        resume_skills = self._extract_skill_names(resume.skills or [])
        job_required = set(s.lower() for s in (job.required_skills or []))
        job_preferred = set(s.lower() for s in (job.preferred_skills or []))
        job_all_skills = job_required | job_preferred

        matched = resume_skills & job_all_skills
        missing = job_required - resume_skills
        extra = resume_skills - job_all_skills
        critical_missing = self._identify_critical_skills(missing)

        skill_overlap = self._jaccard_similarity(resume_skills, job_required) if job_required else 0.5

        # ── Semantic Similarity ───────────────────────────────────────────────
        try:
            resume_text = self._resume_to_text(resume)
            job_text = self._job_to_text(job)
            semantic_sim = self.embedding_svc.compute_similarity(resume_text, job_text)
        except Exception as e:
            logger.warning("Semantic similarity failed, using heuristic", error=str(e))
            semantic_sim = skill_overlap * 0.9

        # ── Experience Match ──────────────────────────────────────────────────
        experience_score = self._score_experience_match(resume, job)

        # ── Education Match ───────────────────────────────────────────────────
        education_score = self._score_education_match(resume, job)

        # ── Keyword Match ─────────────────────────────────────────────────────
        keyword_score = self._score_keyword_overlap(resume, job)

        # ── Overall Score ─────────────────────────────────────────────────────
        overall = (
            semantic_sim * MATCH_WEIGHTS["semantic"]
            + skill_overlap * MATCH_WEIGHTS["skills"]
            + experience_score * MATCH_WEIGHTS["experience"]
            + education_score * MATCH_WEIGHTS["education"]
            + keyword_score * MATCH_WEIGHTS["keywords"]
        )
        overall = round(min(1.0, max(0.0, overall)), 4)

        # ── ATS Analysis ──────────────────────────────────────────────────────
        ats_score, ats_issues, ats_suggestions = self._ats_analysis(resume, job)

        # ── Explainability ────────────────────────────────────────────────────
        explanation = self._generate_explanation(
            overall, skill_overlap, semantic_sim,
            matched, missing, extra, resume, job,
        )

        score_breakdown = {
            "semantic_similarity": {
                "score": round(semantic_sim, 4),
                "weight": MATCH_WEIGHTS["semantic"],
                "weighted": round(semantic_sim * MATCH_WEIGHTS["semantic"], 4),
                "description": "Contextual semantic similarity via sentence embeddings",
            },
            "skill_overlap": {
                "score": round(skill_overlap, 4),
                "weight": MATCH_WEIGHTS["skills"],
                "weighted": round(skill_overlap * MATCH_WEIGHTS["skills"], 4),
                "matched_count": len(matched),
                "required_count": len(job_required),
                "description": "Jaccard similarity over required skill sets",
            },
            "experience_match": {
                "score": round(experience_score, 4),
                "weight": MATCH_WEIGHTS["experience"],
                "weighted": round(experience_score * MATCH_WEIGHTS["experience"], 4),
                "description": "Candidate experience vs job requirements",
            },
            "education_match": {
                "score": round(education_score, 4),
                "weight": MATCH_WEIGHTS["education"],
                "weighted": round(education_score * MATCH_WEIGHTS["education"], 4),
                "description": "Degree level match",
            },
            "keyword_overlap": {
                "score": round(keyword_score, 4),
                "weight": MATCH_WEIGHTS["keywords"],
                "weighted": round(keyword_score * MATCH_WEIGHTS["keywords"], 4),
                "description": "Lexical keyword overlap",
            },
        }

        return MatchResult(
            resume_id=str(resume.id),
            job_id=str(job.id),
            overall_similarity=overall,
            semantic_similarity=round(semantic_sim, 4),
            skill_overlap_score=round(skill_overlap, 4),
            experience_match_score=round(experience_score, 4),
            education_match_score=round(education_score, 4),
            keyword_match_score=round(keyword_score, 4),
            matched_skills=sorted(matched),
            missing_skills=sorted(missing),
            extra_skills=sorted(extra),
            critical_missing=critical_missing,
            match_explanation=explanation,
            score_breakdown=score_breakdown,
            ats_score=ats_score,
            ats_issues=ats_issues,
            ats_suggestions=ats_suggestions,
        )

    def rank_candidates(
        self,
        matches: List[MatchResult],
    ) -> List[MatchResult]:
        """Sort candidates by overall_similarity descending."""
        return sorted(matches, key=lambda m: m.overall_similarity, reverse=True)

    # ── Scoring Sub-Components ────────────────────────────────────────────────

    def _score_experience_match(self, resume: Any, job: Any) -> float:
        candidate_years = (resume.total_experience_months or 0) / 12.0
        min_req = getattr(job, "min_experience_years", None) or 0
        max_req = getattr(job, "max_experience_years", None) or 99

        if candidate_years < min_req:
            # Underqualified: score proportionally
            return max(0.0, candidate_years / min_req) * 0.7 if min_req > 0 else 0.5
        elif candidate_years > max_req * 1.5:
            # Overqualified
            return 0.75
        else:
            return 1.0

    def _score_education_match(self, resume: Any, job: Any) -> float:
        degree_rank = {
            "phd": 5, "doctorate": 5,
            "master's": 4, "masters": 4, "msc": 4, "mba": 4,
            "bachelor's": 3, "bachelors": 3, "bsc": 3, "beng": 3,
            "associate's": 2, "associates": 2,
            "diploma/certificate": 1, "diploma": 1, "certificate": 1,
        }

        req = (getattr(job, "education_requirement", None) or "").lower()
        if not req:
            return 0.8  # no requirement → neutral score

        req_rank = 0
        for key, rank in degree_rank.items():
            if key in req:
                req_rank = rank
                break

        candidate_rank = 0
        for edu in (resume.education or []):
            degree = (edu.get("degree") or "").lower() if isinstance(edu, dict) else ""
            for key, rank in degree_rank.items():
                if key in degree:
                    candidate_rank = max(candidate_rank, rank)
                    break

        if candidate_rank >= req_rank:
            return 1.0
        elif candidate_rank == req_rank - 1:
            return 0.7
        elif candidate_rank == req_rank - 2:
            return 0.4
        return 0.2

    def _score_keyword_overlap(self, resume: Any, job: Any) -> float:
        resume_text = self._resume_to_text(resume).lower()
        job_text = self._job_to_text(job).lower()

        import re
        resume_words = set(re.findall(r"\b[a-z][a-z0-9+#.]{2,}\b", resume_text))
        job_words = set(re.findall(r"\b[a-z][a-z0-9+#.]{2,}\b", job_text))

        # Filter stopwords
        stopwords = {
            "the", "and", "for", "are", "with", "you", "will", "have",
            "our", "this", "that", "from", "your", "they", "their",
            "who", "what", "when", "where", "how", "been", "has",
        }
        resume_words -= stopwords
        job_words -= stopwords

        return self._jaccard_similarity(resume_words, job_words)

    # ── ATS Analysis ──────────────────────────────────────────────────────────

    def _ats_analysis(
        self,
        resume: Any,
        job: Any,
    ) -> Tuple[float, List[Dict[str, str]], List[str]]:
        issues = []
        suggestions = []
        score = 100.0

        resume_text = self._resume_to_text(resume).lower()
        job_text = self._job_to_text(job).lower()

        # Check keyword presence
        import re
        job_skills = set(s.lower() for s in (job.required_skills or []))
        missing_in_text = {s for s in job_skills if s not in resume_text}
        if missing_in_text:
            deduction = min(30, len(missing_in_text) * 5)
            score -= deduction
            issues.append({
                "type": "missing_keywords",
                "severity": "high",
                "message": f"Missing {len(missing_in_text)} required keywords",
                "details": ", ".join(list(missing_in_text)[:5]),
            })
            suggestions.append(
                f"Add these missing keywords naturally: {', '.join(list(missing_in_text)[:5])}"
            )

        # Check contact information
        if not getattr(resume, "candidate_email", None):
            score -= 15
            issues.append({"type": "no_email", "severity": "high", "message": "No email address found"})
            suggestions.append("Add a professional email address to the header")

        # Check job title alignment
        job_title_words = set(job.title.lower().split())
        resume_text_words = set(resume_text.split())
        title_overlap = len(job_title_words & resume_text_words) / max(len(job_title_words), 1)
        if title_overlap < 0.3:
            score -= 10
            issues.append({
                "type": "title_mismatch",
                "severity": "medium",
                "message": "Your resume doesn't reflect the target job title",
            })
            suggestions.append(f"Use the exact job title '{job.title}' in your resume summary")

        # Quantified achievements
        quant_count = sum(
            1 for exp in (resume.experience or [])
            for ach in (exp.get("achievements", []) if isinstance(exp, dict) else [])
            if any(c.isdigit() for c in str(ach))
        )
        if quant_count == 0:
            score -= 15
            issues.append({
                "type": "no_metrics",
                "severity": "medium",
                "message": "No quantified achievements found",
            })
            suggestions.append(
                "Add metrics to your achievements (e.g., 'Reduced latency by 40%', 'Led team of 5')"
            )

        return round(max(0.0, score), 1), issues, suggestions

    # ── Explainability ────────────────────────────────────────────────────────

    def _generate_explanation(
        self,
        overall: float,
        skill_overlap: float,
        semantic_sim: float,
        matched: Set[str],
        missing: Set[str],
        extra: Set[str],
        resume: Any,
        job: Any,
    ) -> str:
        pct = int(overall * 100)
        grade = self._score_to_grade(pct)

        lines = [
            f"Match Score: {pct}% ({grade})",
            "",
            f"This candidate matches {len(matched)} of {len(set(job.required_skills or []))} "
            f"required skills for the {job.title} role.",
            "",
        ]

        if pct >= 80:
            lines.append("✅ Strong match — candidate profile closely aligns with the role requirements.")
        elif pct >= 60:
            lines.append("🟡 Good match — candidate meets most requirements with some skill gaps.")
        elif pct >= 40:
            lines.append("🟠 Partial match — significant skill gaps exist but the foundation is promising.")
        else:
            lines.append("🔴 Weak match — substantial reskilling required before applying.")

        if matched:
            lines.append(f"\nMatched skills: {', '.join(sorted(matched)[:8])}")

        if missing:
            lines.append(f"\nSkill gaps to address: {', '.join(sorted(missing)[:5])}")

        if extra:
            lines.append(
                f"\nAdditional skills beyond job requirements: {', '.join(sorted(extra)[:5])}"
            )

        years = (resume.total_experience_months or 0) / 12
        min_req = getattr(job, "min_experience_years", None) or 0
        if years >= min_req:
            lines.append(f"\nExperience: {years:.1f} years meets the {min_req}+ year requirement.")
        else:
            lines.append(
                f"\nExperience gap: {years:.1f} years vs {min_req}+ years required."
            )

        return "\n".join(lines)

    # ── Utility Methods ───────────────────────────────────────────────────────

    @staticmethod
    def _extract_skill_names(skills: List) -> Set[str]:
        result = set()
        for s in skills:
            if isinstance(s, dict):
                name = s.get("name", "")
            elif hasattr(s, "name"):
                name = s.name
            else:
                name = str(s)
            if name:
                result.add(name.lower())
        return result

    @staticmethod
    def _jaccard_similarity(set_a: Set, set_b: Set) -> float:
        if not set_a or not set_b:
            return 0.0
        intersection = len(set_a & set_b)
        union = len(set_a | set_b)
        return intersection / union if union > 0 else 0.0

    @staticmethod
    def _identify_critical_skills(missing: Set[str]) -> List[str]:
        """High-demand skills that are missing."""
        high_demand = {
            "python", "kubernetes", "aws", "docker", "react", "typescript",
            "postgresql", "kafka", "fastapi", "pytorch", "tensorflow",
        }
        return sorted(missing & high_demand)

    @staticmethod
    def _resume_to_text(resume: Any) -> str:
        parts = []
        if getattr(resume, "raw_text", None):
            return resume.raw_text[:3000]
        if getattr(resume, "candidate_name", None):
            parts.append(resume.candidate_name)
        for skill in (resume.skills or []):
            if isinstance(skill, dict):
                parts.append(skill.get("name", ""))
        for exp in (resume.experience or []):
            if isinstance(exp, dict):
                parts.append(f"{exp.get('title', '')} {exp.get('company', '')}")
        return " ".join(parts)

    @staticmethod
    def _job_to_text(job: Any) -> str:
        parts = [job.title]
        if getattr(job, "description", None):
            parts.append(job.description[:1000])
        for skill in (job.required_skills or []):
            parts.append(str(skill))
        return " ".join(parts)

    @staticmethod
    def _score_to_grade(pct: int) -> str:
        if pct >= 90: return "Excellent"
        if pct >= 80: return "Strong"
        if pct >= 70: return "Good"
        if pct >= 60: return "Fair"
        if pct >= 50: return "Weak"
        return "Poor"
