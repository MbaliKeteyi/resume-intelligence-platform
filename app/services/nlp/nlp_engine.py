"""
NLP Engine: Named Entity Recognition, Skill Extraction,
Experience & Education Parsing using spaCy + transformers.
"""
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.core.logging import get_logger

logger = get_logger(__name__)

# ── Data Classes ──────────────────────────────────────────────────────────────

@dataclass
class ExtractedSkill:
    name: str
    level: Optional[str] = None
    years: Optional[float] = None
    category: Optional[str] = None
    confidence: float = 1.0


@dataclass
class ExtractedExperience:
    title: str
    company: Optional[str] = None
    location: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_months: Optional[int] = None
    is_current: bool = False
    description: Optional[str] = None
    technologies: List[str] = field(default_factory=list)
    achievements: List[str] = field(default_factory=list)


@dataclass
class ExtractedEducation:
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    institution: Optional[str] = None
    graduation_year: Optional[int] = None
    gpa: Optional[float] = None
    honors: Optional[str] = None


@dataclass
class ParsedResume:
    raw_text: str
    candidate_name: Optional[str] = None
    candidate_email: Optional[str] = None
    candidate_phone: Optional[str] = None
    candidate_location: Optional[str] = None
    candidate_linkedin: Optional[str] = None
    candidate_github: Optional[str] = None
    skills: List[ExtractedSkill] = field(default_factory=list)
    experience: List[ExtractedExperience] = field(default_factory=list)
    education: List[ExtractedEducation] = field(default_factory=list)
    certifications: List[Dict[str, str]] = field(default_factory=list)
    languages: List[str] = field(default_factory=list)
    total_experience_months: int = 0
    seniority_level: Optional[str] = None


# ── Skill Taxonomy ────────────────────────────────────────────────────────────

SKILL_TAXONOMY: Dict[str, Dict] = {
    # Programming Languages
    "python": {"category": "programming", "aliases": ["py"]},
    "javascript": {"category": "programming", "aliases": ["js", "javascript"]},
    "typescript": {"category": "programming", "aliases": ["ts"]},
    "java": {"category": "programming", "aliases": []},
    "go": {"category": "programming", "aliases": ["golang"]},
    "rust": {"category": "programming", "aliases": []},
    "c++": {"category": "programming", "aliases": ["cpp", "c plus plus"]},
    "c#": {"category": "programming", "aliases": ["csharp", "c sharp", "dotnet"]},
    "scala": {"category": "programming", "aliases": []},
    "kotlin": {"category": "programming", "aliases": []},
    "swift": {"category": "programming", "aliases": []},
    "r": {"category": "programming", "aliases": []},
    "sql": {"category": "programming", "aliases": []},
    "php": {"category": "programming", "aliases": []},
    # Frameworks & Libraries
    "fastapi": {"category": "framework", "aliases": []},
    "django": {"category": "framework", "aliases": []},
    "flask": {"category": "framework", "aliases": []},
    "react": {"category": "framework", "aliases": ["reactjs", "react.js"]},
    "vue": {"category": "framework", "aliases": ["vuejs", "vue.js"]},
    "angular": {"category": "framework", "aliases": []},
    "next.js": {"category": "framework", "aliases": ["nextjs", "next js"]},
    "node.js": {"category": "framework", "aliases": ["nodejs", "node"]},
    "spring": {"category": "framework", "aliases": ["spring boot", "spring framework"]},
    "express": {"category": "framework", "aliases": ["expressjs"]},
    "pytorch": {"category": "ml", "aliases": ["torch"]},
    "tensorflow": {"category": "ml", "aliases": ["tf"]},
    "scikit-learn": {"category": "ml", "aliases": ["sklearn", "scikit learn"]},
    "keras": {"category": "ml", "aliases": []},
    "langchain": {"category": "ml", "aliases": []},
    "hugging face": {"category": "ml", "aliases": ["huggingface"]},
    "xgboost": {"category": "ml", "aliases": []},
    "lightgbm": {"category": "ml", "aliases": []},
    # Databases
    "postgresql": {"category": "database", "aliases": ["postgres", "psql"]},
    "mysql": {"category": "database", "aliases": []},
    "mongodb": {"category": "database", "aliases": ["mongo"]},
    "redis": {"category": "database", "aliases": []},
    "elasticsearch": {"category": "database", "aliases": ["elastic"]},
    "cassandra": {"category": "database", "aliases": []},
    "dynamodb": {"category": "database", "aliases": []},
    "sqlite": {"category": "database", "aliases": []},
    "neo4j": {"category": "database", "aliases": []},
    "chromadb": {"category": "database", "aliases": []},
    # Cloud & DevOps
    "aws": {"category": "cloud", "aliases": ["amazon web services"]},
    "gcp": {"category": "cloud", "aliases": ["google cloud", "google cloud platform"]},
    "azure": {"category": "cloud", "aliases": ["microsoft azure"]},
    "docker": {"category": "devops", "aliases": []},
    "kubernetes": {"category": "devops", "aliases": ["k8s"]},
    "terraform": {"category": "devops", "aliases": []},
    "ansible": {"category": "devops", "aliases": []},
    "jenkins": {"category": "devops", "aliases": []},
    "github actions": {"category": "devops", "aliases": ["github-actions"]},
    "gitlab ci": {"category": "devops", "aliases": ["gitlab-ci"]},
    "helm": {"category": "devops", "aliases": []},
    "prometheus": {"category": "devops", "aliases": []},
    "grafana": {"category": "devops", "aliases": []},
    # Data & AI
    "apache kafka": {"category": "data", "aliases": ["kafka"]},
    "apache spark": {"category": "data", "aliases": ["spark", "pyspark"]},
    "airflow": {"category": "data", "aliases": ["apache airflow"]},
    "dbt": {"category": "data", "aliases": []},
    "mlflow": {"category": "ml", "aliases": []},
    "celery": {"category": "backend", "aliases": []},
    "rabbitmq": {"category": "backend", "aliases": []},
    # APIs & Protocols
    "rest api": {"category": "api", "aliases": ["rest", "restful", "restful api"]},
    "graphql": {"category": "api", "aliases": []},
    "grpc": {"category": "api", "aliases": []},
    "websockets": {"category": "api", "aliases": ["websocket"]},
    # Soft Skills (selected)
    "agile": {"category": "soft", "aliases": ["scrum", "kanban"]},
    "leadership": {"category": "soft", "aliases": []},
    "communication": {"category": "soft", "aliases": []},
    "problem solving": {"category": "soft", "aliases": []},
}

# Build alias → canonical name map
_ALIAS_MAP: Dict[str, str] = {}
for _canonical, _info in SKILL_TAXONOMY.items():
    _ALIAS_MAP[_canonical.lower()] = _canonical
    for _alias in _info.get("aliases", []):
        _ALIAS_MAP[_alias.lower()] = _canonical


# ── NLP Engine ────────────────────────────────────────────────────────────────

class NLPEngine:
    """
    Core NLP processing engine.
    Designed for lazy loading of heavy models (spaCy, transformers)
    so imports don't block startup.
    """

    def __init__(self):
        self._nlp = None           # spaCy model
        self._skill_model = None   # HuggingFace JobBERT

    def _get_nlp(self):
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load("en_core_web_lg")
                logger.info("Loaded spaCy en_core_web_lg")
            except OSError:
                try:
                    import spacy
                    self._nlp = spacy.load("en_core_web_sm")
                    logger.warning("Fell back to en_core_web_sm")
                except OSError:
                    logger.error("No spaCy model found; NER will be degraded")
                    self._nlp = None
        return self._nlp

    # ── Public Interface ──────────────────────────────────────────────────────

    def parse_resume(self, raw_text: str) -> ParsedResume:
        """
        Full pipeline: contact info → skills → experience → education → metadata.
        """
        result = ParsedResume(raw_text=raw_text)

        result.candidate_email = self._extract_email(raw_text)
        result.candidate_phone = self._extract_phone(raw_text)
        result.candidate_linkedin = self._extract_linkedin(raw_text)
        result.candidate_github = self._extract_github(raw_text)
        result.candidate_name = self._extract_name(raw_text)
        result.candidate_location = self._extract_location(raw_text)
        result.skills = self._extract_skills(raw_text)
        result.experience = self._extract_experience(raw_text)
        result.education = self._extract_education(raw_text)
        result.certifications = self._extract_certifications(raw_text)
        result.languages = self._extract_languages(raw_text)
        result.total_experience_months = self._calculate_total_experience(result.experience)
        result.seniority_level = self._infer_seniority(result.total_experience_months, result.experience)

        return result

    # ── Contact Info Extractors ───────────────────────────────────────────────

    def _extract_email(self, text: str) -> Optional[str]:
        pattern = r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
        matches = re.findall(pattern, text)
        return matches[0] if matches else None

    def _extract_phone(self, text: str) -> Optional[str]:
        patterns = [
            r"\+?1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}",
            r"\+\d{1,3}[-.\s]?\d{2,4}[-.\s]?\d{4}[-.\s]?\d{4}",
            r"\d{10,11}",
        ]
        for p in patterns:
            m = re.search(p, text)
            if m:
                phone = re.sub(r"[^\d+]", "", m.group())
                if len(phone) >= 10:
                    return m.group().strip()
        return None

    def _extract_linkedin(self, text: str) -> Optional[str]:
        m = re.search(r"linkedin\.com/in/[\w\-]+", text, re.IGNORECASE)
        return f"https://www.{m.group()}" if m else None

    def _extract_github(self, text: str) -> Optional[str]:
        m = re.search(r"github\.com/[\w\-]+", text, re.IGNORECASE)
        return f"https://www.{m.group()}" if m else None

    def _extract_name(self, text: str) -> Optional[str]:
        """Use spaCy PERSON entities from the first 500 chars of the resume."""
        nlp = self._get_nlp()
        if nlp is None:
            return self._extract_name_heuristic(text)
        doc = nlp(text[:500])
        persons = [ent.text for ent in doc.ents if ent.label_ == "PERSON"]
        return persons[0] if persons else self._extract_name_heuristic(text)

    def _extract_name_heuristic(self, text: str) -> Optional[str]:
        """Fallback: assume first non-empty line is the name."""
        for line in text.split("\n")[:5]:
            line = line.strip()
            if (
                line
                and len(line.split()) in (2, 3)
                and not any(c in line for c in ["@", ".", ":", "/"])
                and not re.search(r"\d", line)
            ):
                return line
        return None

    def _extract_location(self, text: str) -> Optional[str]:
        nlp = self._get_nlp()
        if nlp is None:
            return None
        doc = nlp(text[:800])
        gpes = [ent.text for ent in doc.ents if ent.label_ in ("GPE", "LOC")]
        return gpes[0] if gpes else None

    # ── Skill Extraction ──────────────────────────────────────────────────────

    def _extract_skills(self, text: str) -> List[ExtractedSkill]:
        text_lower = text.lower()
        found: Dict[str, ExtractedSkill] = {}

        for alias, canonical in _ALIAS_MAP.items():
            # Use word-boundary matching to avoid partial matches
            pattern = r"(?<![a-z0-9])" + re.escape(alias) + r"(?![a-z0-9])"
            if re.search(pattern, text_lower):
                if canonical not in found:
                    taxonomy = SKILL_TAXONOMY.get(canonical, {})
                    found[canonical] = ExtractedSkill(
                        name=canonical,
                        category=taxonomy.get("category"),
                        level=self._infer_skill_level(canonical, text_lower),
                        confidence=0.9,
                    )

        return list(found.values())

    def _infer_skill_level(self, skill: str, text_lower: str) -> Optional[str]:
        """
        Look for proximity of level indicators near skill mention.
        """
        skill_pos = text_lower.find(skill.lower())
        if skill_pos == -1:
            return None
        context = text_lower[max(0, skill_pos - 60): skill_pos + 60]
        if any(w in context for w in ["expert", "advanced", "proficient", "8+ years", "10+ years"]):
            return "expert"
        if any(w in context for w in ["senior", "strong", "5+ years", "6+ years"]):
            return "advanced"
        if any(w in context for w in ["intermediate", "3+ years", "4+ years"]):
            return "intermediate"
        if any(w in context for w in ["beginner", "basic", "familiar", "learning", "1 year"]):
            return "beginner"
        return None

    # ── Experience Extraction ─────────────────────────────────────────────────

    _DATE_PATTERN = re.compile(
        r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?|Present|Current|Now)[\s,]+(\d{4})|(\d{4})",
        re.IGNORECASE,
    )

    _JOB_TITLE_KEYWORDS = [
        "engineer", "developer", "architect", "scientist", "analyst", "manager",
        "director", "lead", "head", "vp", "cto", "ceo", "intern", "consultant",
        "specialist", "associate", "coordinator", "designer", "researcher",
    ]

    _SECTION_HEADERS = re.compile(
        r"^(EXPERIENCE|WORK EXPERIENCE|EMPLOYMENT|PROFESSIONAL EXPERIENCE|"
        r"CAREER HISTORY|WORK HISTORY)\s*$",
        re.IGNORECASE | re.MULTILINE,
    )

    def _extract_experience(self, text: str) -> List[ExtractedExperience]:
        """
        Heuristic section parser.
        Identifies experience blocks by job title keywords + date patterns.
        """
        experiences = []
        blocks = self._split_into_sections(text).get("experience", "")
        if not blocks:
            blocks = text  # fall back to full text

        entries = self._segment_experience_entries(blocks)
        for entry in entries:
            exp = self._parse_experience_entry(entry)
            if exp:
                experiences.append(exp)

        return experiences

    def _split_into_sections(self, text: str) -> Dict[str, str]:
        """
        Split resume text into labelled sections using common header patterns.
        Returns a dict mapping section_name → section_content.
        """
        section_pattern = re.compile(
            r"^([A-Z][A-Z\s&/]{2,40})\s*$",
            re.MULTILINE,
        )
        sections: Dict[str, str] = {}
        matches = list(section_pattern.finditer(text))

        for i, match in enumerate(matches):
            header = match.group(1).strip().lower()
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()

            if any(kw in header for kw in ["experience", "employment", "career"]):
                sections["experience"] = content
            elif any(kw in header for kw in ["education", "academic", "qualification"]):
                sections["education"] = content
            elif any(kw in header for kw in ["skill", "technical", "technology"]):
                sections["skills"] = content
            elif any(kw in header for kw in ["certification", "license", "award"]):
                sections["certifications"] = content

        return sections

    def _segment_experience_entries(self, text: str) -> List[str]:
        """
        Split experience section into individual job entries.
        Looks for date ranges as entry boundaries.
        """
        date_boundary = re.compile(
            r"(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+)?"
            r"\d{4}\s*[-–—]\s*(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+)?"
            r"(?:\d{4}|Present|Current)",
            re.IGNORECASE,
        )
        positions = [m.start() for m in date_boundary.finditer(text)]
        if not positions:
            return [text]

        entries = []
        for i, pos in enumerate(positions):
            # Find the line start of this entry
            line_start = text.rfind("\n", 0, pos)
            line_start = line_start + 1 if line_start != -1 else 0
            end = positions[i + 1] if i + 1 < len(positions) else len(text)
            entry = text[line_start:end].strip()
            if entry:
                entries.append(entry)

        return entries

    def _parse_experience_entry(self, entry: str) -> Optional[ExtractedExperience]:
        lines = [l.strip() for l in entry.split("\n") if l.strip()]
        if not lines:
            return None

        exp = ExtractedExperience(title="Unknown")

        # Detect dates
        start_date, end_date, is_current = None, None, False
        date_range_re = re.compile(
            r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4})"
            r"\s*[-–—]\s*"
            r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4}|Present|Current)",
            re.IGNORECASE,
        )
        for line in lines:
            m = date_range_re.search(line)
            if m:
                start_date = m.group(1)
                end_str = m.group(2)
                if end_str.lower() in ("present", "current"):
                    is_current = True
                    end_date = None
                else:
                    end_date = end_str
                exp.start_date = start_date
                exp.end_date = end_date
                exp.is_current = is_current
                exp.duration_months = self._date_to_months(start_date, end_str)
                break

        # Detect title (line with job title keywords)
        for line in lines[:4]:
            line_lower = line.lower()
            if any(kw in line_lower for kw in self._JOB_TITLE_KEYWORDS):
                exp.title = line
                break
        else:
            exp.title = lines[0] if lines else "Unknown"

        # Detect company (usually follows title)
        if len(lines) > 1:
            # Company line often has "at", "–", "|" separators or is second line
            for line in lines[1:3]:
                if not self._DATE_PATTERN.search(line) and len(line) < 100:
                    exp.company = line
                    break

        # Collect description
        desc_lines = [l for l in lines if l not in [exp.title, exp.company] and len(l) > 20]
        exp.description = "\n".join(desc_lines[:8])

        # Extract achievements (lines starting with bullet-like chars or numbers)
        exp.achievements = [
            l.lstrip("•·-–—*▪▸►→>") .strip()
            for l in desc_lines
            if l.startswith(("•", "·", "-", "–", "—", "*", "▪", "▸", "►", "→", ">"))
        ]

        # Extract technologies from description
        exp.technologies = [s.name for s in self._extract_skills(exp.description or "")]

        return exp

    def _date_to_months(self, start: str, end: str) -> Optional[int]:
        """Rough duration in months from date strings."""
        year_re = re.compile(r"\d{4}")
        try:
            start_year = int(year_re.search(start).group())
            if end.lower() in ("present", "current"):
                from datetime import datetime
                end_year = datetime.now().year
                end_month = datetime.now().month
            else:
                end_year = int(year_re.search(end).group())
                end_month = 6
            start_month = 6
            return max(0, (end_year - start_year) * 12 + (end_month - start_month))
        except Exception:
            return None

    # ── Education Extraction ──────────────────────────────────────────────────

    _DEGREE_PATTERNS = [
        (r"\b(Ph\.?D\.?|Doctor(?:ate)?|D\.Phil)\b", "PhD"),
        (r"\b(M\.?Sc\.?|Master(?:s)?(?:\s+of\s+\w+)?|M\.?A\.?|M\.?Eng\.?)\b", "Master's"),
        (r"\b(B\.?Sc\.?|B\.?Eng\.?|Bachelor(?:s)?(?:\s+of\s+\w+)?|B\.?A\.?|B\.?Tech)\b", "Bachelor's"),
        (r"\b(Associate(?:s)?(?:\s+of\s+\w+)?|A\.?A\.?|A\.?S\.?)\b", "Associate's"),
        (r"\b(Diploma|Certificate(?:\s+in\s+\w+)?|HND|HNC)\b", "Diploma/Certificate"),
    ]

    def _extract_education(self, text: str) -> List[ExtractedEducation]:
        edu_section = self._split_into_sections(text).get("education", text)
        educations = []
        seen = set()

        for line in edu_section.split("\n"):
            line = line.strip()
            for pattern, degree_name in self._DEGREE_PATTERNS:
                if re.search(pattern, line, re.IGNORECASE):
                    # Check we haven't already captured this
                    key = degree_name.lower()
                    if key not in seen:
                        seen.add(key)
                        edu = ExtractedEducation(degree=degree_name)
                        # Year
                        year_m = re.search(r"\b(19|20)\d{2}\b", line)
                        if year_m:
                            edu.graduation_year = int(year_m.group())
                        # GPA
                        gpa_m = re.search(r"GPA[:\s]+(\d\.\d+)", line, re.IGNORECASE)
                        if gpa_m:
                            edu.gpa = float(gpa_m.group(1))
                        # Honors
                        for honor in ["Summa Cum Laude", "Magna Cum Laude", "Cum Laude", "With Distinction", "First Class"]:
                            if honor.lower() in line.lower():
                                edu.honors = honor
                        educations.append(edu)
                    break

        # Try to get institution names from NER
        nlp = self._get_nlp()
        if nlp:
            doc = nlp(edu_section[:1000])
            orgs = [ent.text for ent in doc.ents if ent.label_ == "ORG"]
            for i, edu in enumerate(educations):
                if i < len(orgs):
                    edu.institution = orgs[i]

        return educations

    # ── Certifications ────────────────────────────────────────────────────────

    _CERT_KEYWORDS = [
        "AWS Certified", "Google Cloud", "Azure", "CKA", "CKAD", "CPA", "PMP",
        "Scrum Master", "CISSP", "CEH", "CompTIA", "Oracle Certified",
        "Kubernetes Certified", "Certified", "Certificate",
    ]

    def _extract_certifications(self, text: str) -> List[Dict[str, str]]:
        certs = []
        cert_section = self._split_into_sections(text).get("certifications", "")
        search_text = cert_section or text

        for line in search_text.split("\n"):
            line = line.strip()
            if any(kw.lower() in line.lower() for kw in self._CERT_KEYWORDS):
                if len(line) > 5 and len(line) < 200:
                    year_m = re.search(r"\b(20\d{2})\b", line)
                    certs.append({
                        "name": line,
                        "date": year_m.group() if year_m else None,
                    })

        return certs[:10]  # cap at 10

    # ── Languages ─────────────────────────────────────────────────────────────

    _NATURAL_LANGUAGES = [
        "english", "french", "spanish", "german", "mandarin", "chinese",
        "arabic", "portuguese", "japanese", "korean", "hindi", "russian",
        "italian", "dutch", "swedish", "turkish", "polish", "zulu", "xhosa",
        "afrikaans", "swahili",
    ]

    def _extract_languages(self, text: str) -> List[str]:
        text_lower = text.lower()
        return [lang.title() for lang in self._NATURAL_LANGUAGES if lang in text_lower]

    # ── Experience Totals & Seniority ─────────────────────────────────────────

    def _calculate_total_experience(self, experiences: List[ExtractedExperience]) -> int:
        total = sum(e.duration_months or 0 for e in experiences)
        # Cap at 480 months (40 years) to guard against bad parses
        return min(total, 480)

    def _infer_seniority(self, total_months: int, experiences: List[ExtractedExperience]) -> str:
        years = total_months / 12.0

        # Also check for explicit seniority words in titles
        senior_titles = {
            "executive": ["cto", "ceo", "vp ", "vice president", "chief"],
            "lead": ["lead", "principal", "staff", "head of"],
            "senior": ["senior", "sr.", "sr "],
            "mid": [""],
            "junior": ["junior", "jr.", "jr ", "associate", "intern", "entry"],
        }

        all_titles = " ".join(e.title.lower() for e in experiences)

        for level, keywords in senior_titles.items():
            if any(kw in all_titles for kw in keywords if kw):
                return level

        if years >= 10:
            return "lead"
        elif years >= 5:
            return "senior"
        elif years >= 2:
            return "mid"
        elif years >= 0:
            return "junior"
        return "junior"

    # ── Job Description Parser ────────────────────────────────────────────────

    def parse_job_description(self, jd_text: str) -> Dict[str, Any]:
        """Extract structured data from a job description."""
        return {
            "required_skills": [s.name for s in self._extract_skills(jd_text)],
            "preferred_skills": self._extract_preferred_skills(jd_text),
            "min_experience_years": self._extract_min_experience(jd_text),
            "seniority_level": self._infer_jd_seniority(jd_text),
            "education_requirement": self._extract_education_req(jd_text),
        }

    def _extract_preferred_skills(self, text: str) -> List[str]:
        preferred_section = ""
        lines = text.split("\n")
        in_preferred = False
        for line in lines:
            if re.search(r"(nice.to.have|preferred|bonus|advantage|desirable)", line, re.IGNORECASE):
                in_preferred = True
            if in_preferred:
                preferred_section += line + "\n"
            if in_preferred and line.strip() == "":
                break
        return [s.name for s in self._extract_skills(preferred_section)] if preferred_section else []

    def _extract_min_experience(self, text: str) -> Optional[float]:
        patterns = [
            r"(\d+)\+?\s*years?\s+of\s+(?:professional\s+)?experience",
            r"minimum\s+(?:of\s+)?(\d+)\s+years?",
            r"at\s+least\s+(\d+)\s+years?",
        ]
        for p in patterns:
            m = re.search(p, text, re.IGNORECASE)
            if m:
                return float(m.group(1))
        return None

    def _infer_jd_seniority(self, text: str) -> str:
        text_lower = text.lower()
        if any(kw in text_lower for kw in ["principal", "staff engineer", "distinguished"]):
            return "lead"
        if any(kw in text_lower for kw in ["senior", "sr.", "lead"]):
            return "senior"
        if any(kw in text_lower for kw in ["junior", "entry level", "graduate", "intern"]):
            return "junior"
        return "mid"

    def _extract_education_req(self, text: str) -> Optional[str]:
        for pattern, degree_name in self._DEGREE_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return degree_name
        return None
