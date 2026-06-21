"""
Embedding Service.
Generates sentence embeddings using Sentence Transformers and
persists them to ChromaDB for semantic similarity search.
"""
from typing import Any, Dict, List, Optional, Tuple
import hashlib

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class EmbeddingService:
    """
    Manages text embeddings lifecycle:
    - Encode text → dense vector
    - Upsert to ChromaDB collection
    - Query for nearest neighbours
    - Compute cosine similarity
    """

    def __init__(self):
        self._model = None
        self._chroma_client = None
        self._resume_collection = None
        self._job_collection = None

    # ── Lazy Loading ──────────────────────────────────────────────────────────

    def _get_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(settings.SENTENCE_TRANSFORMER_MODEL)
                logger.info("Loaded SentenceTransformer", model=settings.SENTENCE_TRANSFORMER_MODEL)
            except Exception as e:
                logger.error("Failed to load SentenceTransformer", error=str(e))
                raise
        return self._model

    def _get_chroma(self):
        if self._chroma_client is None:
            try:
                import chromadb
                self._chroma_client = chromadb.HttpClient(
                    host=settings.CHROMA_HOST,
                    port=settings.CHROMA_PORT,
                )
                logger.info("Connected to ChromaDB", host=settings.CHROMA_HOST)
            except Exception as e:
                logger.warning("ChromaDB unavailable, using in-memory fallback", error=str(e))
                import chromadb
                self._chroma_client = chromadb.EphemeralClient()
        return self._chroma_client

    def _get_collection(self, name: str):
        client = self._get_chroma()
        try:
            return client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as e:
            logger.error("Failed to get/create ChromaDB collection", name=name, error=str(e))
            raise

    @property
    def resume_collection(self):
        if self._resume_collection is None:
            self._resume_collection = self._get_collection(settings.CHROMA_COLLECTION_RESUMES)
        return self._resume_collection

    @property
    def job_collection(self):
        if self._job_collection is None:
            self._job_collection = self._get_collection(settings.CHROMA_COLLECTION_JOBS)
        return self._job_collection

    # ── Encoding ──────────────────────────────────────────────────────────────

    def encode(self, text: str) -> List[float]:
        """Return a normalised embedding vector for text."""
        model = self._get_model()
        embedding = model.encode(text, normalize_embeddings=True)
        return embedding.tolist()

    def encode_batch(self, texts: List[str]) -> List[List[float]]:
        model = self._get_model()
        embeddings = model.encode(texts, normalize_embeddings=True, batch_size=32)
        return [e.tolist() for e in embeddings]

    # ── ChromaDB Operations ───────────────────────────────────────────────────

    def upsert_resume(self, resume_id: str, text: str, metadata: Dict[str, Any]) -> str:
        """Encode and upsert a resume to the resume collection."""
        embedding = self.encode(text)
        doc_id = self._make_doc_id("resume", resume_id)
        self.resume_collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[text[:2000]],  # truncate stored doc for size
            metadatas=[{**metadata, "resume_id": resume_id}],
        )
        return doc_id

    def upsert_job(self, job_id: str, text: str, metadata: Dict[str, Any]) -> str:
        """Encode and upsert a job description to the job collection."""
        embedding = self.encode(text)
        doc_id = self._make_doc_id("job", job_id)
        self.job_collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[text[:2000]],
            metadatas=[{**metadata, "job_id": job_id}],
        )
        return doc_id

    def search_resumes(
        self,
        query_text: str,
        top_k: int = 10,
        where: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        """Find the most similar resumes for a query (semantic search)."""
        embedding = self.encode(query_text)
        kwargs: Dict[str, Any] = {
            "query_embeddings": [embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = self.resume_collection.query(**kwargs)
        return self._format_results(results)

    def search_jobs(
        self,
        query_text: str,
        top_k: int = 10,
        where: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        """Find the most similar jobs for a query."""
        embedding = self.encode(query_text)
        kwargs: Dict[str, Any] = {
            "query_embeddings": [embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = self.job_collection.query(**kwargs)
        return self._format_results(results)

    def compute_similarity(self, text_a: str, text_b: str) -> float:
        """
        Cosine similarity between two texts.
        Since embeddings are L2-normalised, dot product == cosine similarity.
        """
        model = self._get_model()
        import numpy as np
        emb_a = model.encode(text_a, normalize_embeddings=True)
        emb_b = model.encode(text_b, normalize_embeddings=True)
        return float(np.dot(emb_a, emb_b))

    def compute_similarity_from_vectors(
        self, vec_a: List[float], vec_b: List[float]
    ) -> float:
        import numpy as np
        a = np.array(vec_a)
        b = np.array(vec_b)
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))

    def delete_resume(self, resume_id: str) -> None:
        doc_id = self._make_doc_id("resume", resume_id)
        try:
            self.resume_collection.delete(ids=[doc_id])
        except Exception as e:
            logger.warning("Failed to delete resume embedding", resume_id=resume_id, error=str(e))

    def delete_job(self, job_id: str) -> None:
        doc_id = self._make_doc_id("job", job_id)
        try:
            self.job_collection.delete(ids=[doc_id])
        except Exception as e:
            logger.warning("Failed to delete job embedding", job_id=job_id, error=str(e))

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _make_doc_id(prefix: str, entity_id: str) -> str:
        return f"{prefix}_{entity_id}"

    @staticmethod
    def _format_results(results: Dict) -> List[Dict[str, Any]]:
        formatted = []
        if not results["ids"] or not results["ids"][0]:
            return formatted

        for i, doc_id in enumerate(results["ids"][0]):
            distance = results["distances"][0][i] if results.get("distances") else 0
            # ChromaDB cosine distance = 1 - cosine_similarity for normalised vectors
            similarity = 1.0 - distance
            formatted.append({
                "doc_id": doc_id,
                "similarity": round(similarity, 4),
                "document": results["documents"][0][i] if results.get("documents") else "",
                "metadata": results["metadatas"][0][i] if results.get("metadatas") else {},
            })

        return sorted(formatted, key=lambda x: x["similarity"], reverse=True)

    @staticmethod
    def resume_text_for_embedding(parsed_resume) -> str:
        """
        Compose a rich embedding text from parsed resume fields.
        Emphasises skills and experience titles (higher semantic weight).
        """
        parts = []
        if parsed_resume.candidate_name:
            parts.append(parsed_resume.candidate_name)
        skill_names = " ".join(s.name for s in parsed_resume.skills)
        if skill_names:
            parts.append(f"Skills: {skill_names} {skill_names}")  # repeat for weight
        for exp in parsed_resume.experience:
            parts.append(f"{exp.title} at {exp.company or 'company'}")
            if exp.description:
                parts.append(exp.description[:300])
        for edu in parsed_resume.education:
            if edu.degree:
                parts.append(f"{edu.degree} {edu.field_of_study or ''} {edu.institution or ''}")
        return " ".join(parts)[:3000]

    @staticmethod
    def job_text_for_embedding(job) -> str:
        """Compose a rich embedding text from job model."""
        parts = [job.title]
        if job.company:
            parts.append(job.company)
        if job.description:
            parts.append(job.description[:1000])
        if job.required_skills:
            skills = " ".join(job.required_skills if isinstance(job.required_skills, list) else [])
            parts.append(f"Required skills: {skills} {skills}")
        return " ".join(parts)[:3000]
