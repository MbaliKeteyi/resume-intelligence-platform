"""
AI Recommendation Engine.
Generates resume improvement suggestions, learning paths,
and interview preparation content using LangChain + Claude/OpenAI.
"""
from typing import Any, Dict, List, Optional

from app.core.logging import get_logger
from app.services.matching.matching_engine import MatchResult

logger = get_logger(__name__)


# ── Learning Resource Database ────────────────────────────────────────────────

LEARNING_RESOURCES: Dict[str, List[Dict]] = {
    "python": [
        {"name": "Python for Everybody", "url": "https://coursera.org/learn/python", "type": "course", "duration_weeks": 8, "provider": "Coursera"},
        {"name": "Real Python", "url": "https://realpython.com", "type": "tutorial", "duration_weeks": 4, "provider": "Real Python"},
    ],
    "kubernetes": [
        {"name": "Kubernetes for Developers", "url": "https://udemy.com/course/docker-and-kubernetes", "type": "course", "duration_weeks": 6, "provider": "Udemy"},
        {"name": "CKA Certification", "url": "https://training.linuxfoundation.org/certification/certified-kubernetes-administrator-cka", "type": "certification", "duration_weeks": 12, "provider": "CNCF"},
    ],
    "aws": [
        {"name": "AWS Cloud Practitioner", "url": "https://aws.amazon.com/training/learn-about/cloud-practitioner", "type": "certification", "duration_weeks": 4, "provider": "AWS"},
        {"name": "AWS Solutions Architect", "url": "https://aws.amazon.com/certification/certified-solutions-architect-associate", "type": "certification", "duration_weeks": 8, "provider": "AWS"},
    ],
    "react": [
        {"name": "React - The Complete Guide", "url": "https://udemy.com/course/react-the-complete-guide", "type": "course", "duration_weeks": 6, "provider": "Udemy"},
        {"name": "React Official Docs", "url": "https://react.dev", "type": "documentation", "duration_weeks": 2, "provider": "Meta"},
    ],
    "pytorch": [
        {"name": "Deep Learning with PyTorch", "url": "https://pytorch.org/tutorials", "type": "tutorial", "duration_weeks": 8, "provider": "PyTorch"},
        {"name": "Fast.ai", "url": "https://fast.ai", "type": "course", "duration_weeks": 10, "provider": "fast.ai"},
    ],
    "docker": [
        {"name": "Docker Mastery", "url": "https://udemy.com/course/docker-mastery", "type": "course", "duration_weeks": 4, "provider": "Udemy"},
    ],
    "fastapi": [
        {"name": "FastAPI Documentation", "url": "https://fastapi.tiangolo.com", "type": "documentation", "duration_weeks": 2, "provider": "FastAPI"},
        {"name": "Build APIs with FastAPI", "url": "https://testdriven.io/blog/fastapi-crud", "type": "tutorial", "duration_weeks": 3, "provider": "TestDriven.io"},
    ],
    "tensorflow": [
        {"name": "TensorFlow Developer Certificate", "url": "https://www.tensorflow.org/certificate", "type": "certification", "duration_weeks": 12, "provider": "Google"},
    ],
    "kafka": [
        {"name": "Apache Kafka for Developers", "url": "https://udemy.com/course/apache-kafka", "type": "course", "duration_weeks": 5, "provider": "Udemy"},
    ],
    "postgresql": [
        {"name": "PostgreSQL Tutorial", "url": "https://postgresqltutorial.com", "type": "tutorial", "duration_weeks": 3, "provider": "PostgreSQL Tutorial"},
    ],
}

DEFAULT_RESOURCES = [
    {"name": "LinkedIn Learning", "url": "https://linkedin.com/learning", "type": "platform", "duration_weeks": None, "provider": "LinkedIn"},
    {"name": "Coursera", "url": "https://coursera.org", "type": "platform", "duration_weeks": None, "provider": "Coursera"},
]

# ── Market Demand ─────────────────────────────────────────────────────────────

SKILL_DEMAND: Dict[str, str] = {
    "python": "high", "typescript": "high", "kubernetes": "high",
    "aws": "high", "react": "high", "fastapi": "high",
    "pytorch": "high", "kafka": "high", "docker": "high",
    "java": "high", "go": "high", "terraform": "high",
    "redis": "medium", "postgresql": "high", "mongodb": "medium",
    "elasticsearch": "medium", "airflow": "medium",
}


class RecommendationEngine:

    def generate_improvement_suggestions(
        self,
        resume: Any,
        match_result: Optional[MatchResult] = None,
        job: Any = None,
    ) -> List[Dict[str, Any]]:
        """
        Generate prioritised resume improvement suggestions.
        """
        suggestions = []

        # ── Contact info improvements ──────────────────────────────────────
        if not getattr(resume, "candidate_linkedin", None):
            suggestions.append({
                "category": "format",
                "priority": "high",
                "issue": "No LinkedIn URL",
                "suggestion": "Add your LinkedIn profile URL to your resume header",
                "example": "linkedin.com/in/yourname",
                "impact_score": 12.0,
            })

        if not getattr(resume, "candidate_github", None):
            suggestions.append({
                "category": "format",
                "priority": "high",
                "issue": "No GitHub URL",
                "suggestion": "Add your GitHub profile URL to showcase your projects",
                "example": "github.com/yourusername",
                "impact_score": 10.0,
            })

        # ── Quantified achievements ────────────────────────────────────────
        quant_count = 0
        for exp in (resume.experience or []):
            achievements = exp.get("achievements", []) if isinstance(exp, dict) else []
            quant_count += sum(1 for a in achievements if any(c.isdigit() for c in str(a)))

        if quant_count == 0:
            suggestions.append({
                "category": "achievements",
                "priority": "high",
                "issue": "No quantified achievements",
                "suggestion": "Transform your bullet points to include metrics and outcomes",
                "example": "Instead of 'Improved API performance' → 'Improved API response time by 40%, reducing p99 latency from 2s to 1.2s'",
                "impact_score": 18.0,
            })
        elif quant_count < 3:
            suggestions.append({
                "category": "achievements",
                "priority": "medium",
                "issue": f"Only {quant_count} quantified achievement(s)",
                "suggestion": "Add more metrics to at least 3-5 of your top achievements",
                "example": "Include $, %, time saved, team size, scale numbers",
                "impact_score": 10.0,
            })

        # ── Skills gap (from match result) ─────────────────────────────────
        if match_result and match_result.missing_skills:
            top_missing = match_result.missing_skills[:5]
            suggestions.append({
                "category": "skills",
                "priority": "high",
                "issue": f"Missing {len(match_result.missing_skills)} required skills",
                "suggestion": f"The job requires: {', '.join(top_missing)}. If you have any experience with these, add them explicitly.",
                "example": "Add a Technical Skills section listing all relevant technologies",
                "impact_score": 20.0,
            })

        # ── Summary section ────────────────────────────────────────────────
        raw_text = getattr(resume, "raw_text", "") or ""
        has_summary = any(w in raw_text.lower() for w in ["summary", "objective", "profile", "about"])
        if not has_summary:
            suggestions.append({
                "category": "format",
                "priority": "medium",
                "issue": "No professional summary",
                "suggestion": "Add a 2-3 sentence professional summary at the top",
                "example": f"'Results-driven software engineer with {(resume.total_experience_months or 0) // 12}+ years building scalable backend systems. Experienced in Python, FastAPI, and cloud-native architectures.'",
                "impact_score": 8.0,
            })

        # ── Word count ────────────────────────────────────────────────────
        word_count = len(raw_text.split())
        if word_count < 400:
            suggestions.append({
                "category": "format",
                "priority": "medium",
                "issue": f"Resume is too brief ({word_count} words)",
                "suggestion": "Expand your resume to 450-700 words for optimal ATS parsing",
                "example": "Add more detail to job descriptions and a skills section",
                "impact_score": 7.0,
            })
        elif word_count > 1200:
            suggestions.append({
                "category": "format",
                "priority": "low",
                "issue": f"Resume may be too long ({word_count} words)",
                "suggestion": "Condense to 1-2 pages (450-800 words) for most roles",
                "impact_score": 5.0,
            })

        # ── Job-specific keyword alignment ────────────────────────────────
        if job and match_result and match_result.keyword_match_score < 0.3:
            suggestions.append({
                "category": "keywords",
                "priority": "high",
                "issue": "Low keyword alignment with job description",
                "suggestion": "Mirror language from the job description in your resume",
                "example": f"If the JD says '{job.title}', use that exact phrase in your summary",
                "impact_score": 15.0,
            })

        # Sort by impact_score descending
        suggestions.sort(key=lambda x: x["impact_score"], reverse=True)
        return suggestions[:8]

    def generate_learning_recommendations(
        self,
        missing_skills: List[str],
        extra_context: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        """
        Generate structured learning paths for missing skills.
        """
        recommendations = []

        for skill in missing_skills[:8]:
            skill_lower = skill.lower()
            demand = SKILL_DEMAND.get(skill_lower, "medium")
            resources = LEARNING_RESOURCES.get(skill_lower, DEFAULT_RESOURCES)

            recommendations.append({
                "skill": skill,
                "reason": f"Required by the target role and not found on your resume",
                "priority": "high" if demand == "high" else "medium",
                "market_demand": demand,
                "resources": resources[:3],
                "estimated_time_weeks": min(
                    r.get("duration_weeks") for r in resources if r.get("duration_weeks")
                ) if any(r.get("duration_weeks") for r in resources) else 4,
            })

        # Sort: high demand first
        recommendations.sort(
            key=lambda x: (0 if x["market_demand"] == "high" else 1, x["skill"])
        )
        return recommendations

    def generate_interview_questions(
        self,
        resume: Any,
        job: Any = None,
        matched_skills: Optional[List[str]] = None,
    ) -> Dict[str, List]:
        """
        Generate targeted interview preparation questions.
        """
        matched = matched_skills or []
        job_title = getattr(job, "title", "Software Engineer") if job else "Software Engineer"

        behavioral = [
            "Tell me about a time you had to meet a tight deadline while maintaining code quality.",
            "Describe a situation where you disagreed with a technical decision. How did you handle it?",
            "Give an example of a complex bug you debugged. Walk me through your process.",
            "Tell me about a project you're most proud of and your specific contribution.",
            "Describe a time you had to learn a new technology quickly under pressure.",
        ]

        technical_general = [
            "Explain the difference between horizontal and vertical scaling. When would you use each?",
            "How would you design a URL shortener that handles 1 million requests per day?",
            "Describe your approach to writing testable code.",
            "What's your experience with CI/CD pipelines? Describe one you've built.",
            "How do you handle database migrations in production without downtime?",
        ]

        # Skill-specific technical questions
        skill_questions = {
            "python": [
                "Explain the GIL and its implications for multi-threading in Python.",
                "What's the difference between asyncio and threading? When would you use each?",
                "How do you profile and optimise Python application performance?",
            ],
            "kubernetes": [
                "Explain the difference between a Deployment and a StatefulSet.",
                "How would you implement zero-downtime deployments in Kubernetes?",
                "Walk me through how you'd debug a pod that keeps crashing.",
            ],
            "aws": [
                "Describe how you'd architect a highly available microservice on AWS.",
                "What's the difference between SQS and SNS? When would you use each?",
                "How would you secure secrets in an EKS cluster?",
            ],
            "fastapi": [
                "How does FastAPI handle dependency injection? Give a practical example.",
                "What's the difference between async def and def endpoints in FastAPI?",
                "How would you implement authentication middleware in FastAPI?",
            ],
            "postgresql": [
                "Explain the difference between INNER JOIN, LEFT JOIN, and FULL OUTER JOIN.",
                "How do you identify and fix slow queries in PostgreSQL?",
                "What are database transactions and when would you use SELECT FOR UPDATE?",
            ],
        }

        technical = list(technical_general)
        for skill in matched[:3]:
            sq = skill_questions.get(skill.lower(), [])
            technical.extend(sq[:2])

        role_specific = [
            f"Why are you interested in the {job_title} role specifically?",
            f"How does your background align with the requirements for {job_title}?",
            "What are the biggest challenges you anticipate in this role?",
            "Where do you see yourself in 2-3 years after joining?",
            "What questions do you have about our technical stack and engineering culture?",
        ]

        star_examples = [
            {
                "type": "STAR Framework",
                "situation": "Describe the background and context",
                "task": "Explain your specific responsibility",
                "action": "Detail the steps you took",
                "result": "Quantify the outcome achieved",
            }
        ]

        return {
            "behavioral_questions": behavioral,
            "technical_questions": technical[:8],
            "role_specific_questions": role_specific,
            "star_examples": star_examples,
            "preparation_tips": [
                "Research the company's tech stack before the interview",
                "Prepare 3-5 concrete examples using the STAR framework",
                "Review your own projects and be ready to discuss technical decisions",
                "Practice system design questions (LeetCode, Grokking the System Design)",
                "Prepare questions to ask the interviewer about the team and codebase",
            ],
        }
