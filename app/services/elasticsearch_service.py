"""
Elasticsearch service for full-text resume and job search.
Complements ChromaDB semantic search with keyword/filter-based queries.
"""
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

RESUME_INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "resume_id": {"type": "keyword"},
            "owner_id": {"type": "keyword"},
            "candidate_name": {"type": "text", "analyzer": "standard"},
            "candidate_email": {"type": "keyword"},
            "candidate_location": {"type": "text"},
            "raw_text": {"type": "text", "analyzer": "english"},
            "skills": {"type": "keyword"},
            "seniority_level": {"type": "keyword"},
            "total_experience_months": {"type": "integer"},
            "overall_score": {"type": "float"},
            "created_at": {"type": "date"},
        }
    },
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 1,
        "analysis": {"analyzer": {"english": {"tokenizer": "standard", "filter": ["lowercase", "english_stop", "english_stemmer"]}}},
    },
}

JOB_INDEX_MAPPING = {
    "mappings": {
        "properties": {
            "job_id": {"type": "keyword"},
            "owner_id": {"type": "keyword"},
            "title": {"type": "text", "analyzer": "standard", "fields": {"keyword": {"type": "keyword"}}},
            "company": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
            "location": {"type": "text"},
            "description": {"type": "text", "analyzer": "english"},
            "required_skills": {"type": "keyword"},
            "preferred_skills": {"type": "keyword"},
            "seniority_level": {"type": "keyword"},
            "remote": {"type": "boolean"},
            "min_experience_years": {"type": "float"},
            "is_active": {"type": "boolean"},
            "created_at": {"type": "date"},
        }
    },
    "settings": {"number_of_shards": 1, "number_of_replicas": 1},
}


class ElasticsearchService:
    """Thin async wrapper around the official elasticsearch-py client."""

    def __init__(self):
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                from elasticsearch import AsyncElasticsearch
                self._client = AsyncElasticsearch(
                    hosts=[settings.ELASTICSEARCH_URL],
                    retry_on_timeout=True,
                    max_retries=3,
                    http_compress=True,
                )
                logger.info("Elasticsearch client initialised", url=settings.ELASTICSEARCH_URL)
            except Exception as e:
                logger.error("Failed to init Elasticsearch client", error=str(e))
                raise
        return self._client

    # ── Index Setup ───────────────────────────────────────────────────────────

    async def ensure_indices(self) -> None:
        client = self._get_client()
        for index, mapping in [
            (settings.ELASTICSEARCH_INDEX_RESUMES, RESUME_INDEX_MAPPING),
            (settings.ELASTICSEARCH_INDEX_JOBS, JOB_INDEX_MAPPING),
        ]:
            exists = await client.indices.exists(index=index)
            if not exists:
                await client.indices.create(index=index, body=mapping)
                logger.info("Created Elasticsearch index", index=index)

    # ── Resume Operations ─────────────────────────────────────────────────────

    async def index_resume(self, resume_id: str, doc: Dict[str, Any]) -> None:
        client = self._get_client()
        await client.index(
            index=settings.ELASTICSEARCH_INDEX_RESUMES,
            id=resume_id,
            document=doc,
            refresh="wait_for",
        )

    async def update_resume(self, resume_id: str, partial: Dict[str, Any]) -> None:
        client = self._get_client()
        await client.update(
            index=settings.ELASTICSEARCH_INDEX_RESUMES,
            id=resume_id,
            doc=partial,
            refresh="wait_for",
        )

    async def delete_resume(self, resume_id: str) -> None:
        client = self._get_client()
        await client.delete(
            index=settings.ELASTICSEARCH_INDEX_RESUMES,
            id=resume_id,
            ignore=[404],
        )

    async def search_resumes(
        self,
        query: str,
        filters: Optional[Dict] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        client = self._get_client()
        must = [
            {
                "multi_match": {
                    "query": query,
                    "fields": ["candidate_name^2", "raw_text", "skills^3"],
                    "type": "best_fields",
                    "fuzziness": "AUTO",
                }
            }
        ]
        filter_clauses = []
        if filters:
            if filters.get("seniority_level"):
                filter_clauses.append({"term": {"seniority_level": filters["seniority_level"]}})
            if filters.get("min_score"):
                filter_clauses.append({"range": {"overall_score": {"gte": filters["min_score"]}}})
            if filters.get("skills"):
                filter_clauses.append({"terms": {"skills": filters["skills"]}})

        body = {
            "query": {"bool": {"must": must, "filter": filter_clauses}},
            "from": (page - 1) * page_size,
            "size": page_size,
            "highlight": {
                "fields": {"raw_text": {"fragment_size": 150}},
                "pre_tags": ["<em>"],
                "post_tags": ["</em>"],
            },
        }

        response = await client.search(index=settings.ELASTICSEARCH_INDEX_RESUMES, body=body)
        return self._format_response(response)

    # ── Job Operations ────────────────────────────────────────────────────────

    async def index_job(self, job_id: str, doc: Dict[str, Any]) -> None:
        client = self._get_client()
        await client.index(
            index=settings.ELASTICSEARCH_INDEX_JOBS,
            id=job_id,
            document=doc,
            refresh="wait_for",
        )

    async def search_jobs(
        self,
        query: str,
        filters: Optional[Dict] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        client = self._get_client()
        filter_clauses = [{"term": {"is_active": True}}]
        if filters:
            if filters.get("remote") is not None:
                filter_clauses.append({"term": {"remote": filters["remote"]}})
            if filters.get("seniority_level"):
                filter_clauses.append({"term": {"seniority_level": filters["seniority_level"]}})

        body = {
            "query": {
                "bool": {
                    "must": [
                        {
                            "multi_match": {
                                "query": query,
                                "fields": ["title^3", "company^2", "description", "required_skills^2"],
                                "type": "best_fields",
                            }
                        }
                    ],
                    "filter": filter_clauses,
                }
            },
            "from": (page - 1) * page_size,
            "size": page_size,
        }

        response = await client.search(index=settings.ELASTICSEARCH_INDEX_JOBS, body=body)
        return self._format_response(response)

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _format_response(response: Dict) -> Dict[str, Any]:
        hits = response.get("hits", {})
        return {
            "total": hits.get("total", {}).get("value", 0),
            "results": [
                {
                    "id": hit["_id"],
                    "score": hit["_score"],
                    "source": hit["_source"],
                    "highlights": hit.get("highlight", {}),
                }
                for hit in hits.get("hits", [])
            ],
        }

    async def close(self) -> None:
        if self._client:
            await self._client.close()
