"""
Redis client wrapper with connection pooling and typed helpers.
Used for caching, rate limiting, and job queue coordination.
"""
import json
from typing import Any, Optional
from functools import wraps
import hashlib

import redis.asyncio as aioredis
from redis.asyncio import ConnectionPool

from app.core.config import settings

_pool: Optional[ConnectionPool] = None


def get_redis_pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=50,
            decode_responses=True,
        )
    return _pool


async def get_redis() -> aioredis.Redis:
    """FastAPI dependency: yields a Redis client from the shared pool."""
    client = aioredis.Redis(connection_pool=get_redis_pool())
    try:
        yield client
    finally:
        await client.aclose()


class CacheService:
    """High-level caching operations on top of Redis."""

    def __init__(self, redis: aioredis.Redis):
        self.redis = redis

    async def get(self, key: str) -> Optional[Any]:
        raw = await self.redis.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw

    async def set(self, key: str, value: Any, ttl: int = 300) -> None:
        serialized = json.dumps(value) if not isinstance(value, str) else value
        await self.redis.setex(key, ttl, serialized)

    async def delete(self, key: str) -> None:
        await self.redis.delete(key)

    async def exists(self, key: str) -> bool:
        return bool(await self.redis.exists(key))

    async def invalidate_pattern(self, pattern: str) -> int:
        keys = await self.redis.keys(pattern)
        if keys:
            return await self.redis.delete(*keys)
        return 0

    # ── Rate Limiting ──────────────────────────────────────────────────────────

    async def is_rate_limited(self, identifier: str, limit: int, window: int) -> bool:
        """
        Sliding-window rate limiter.
        Returns True if the request should be blocked.
        """
        key = f"rl:{identifier}"
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, window)
        results = await pipe.execute()
        count = results[0]
        return count > limit

    # ── Cache Key Helpers ──────────────────────────────────────────────────────

    @staticmethod
    def resume_key(resume_id: str) -> str:
        return f"resume:{resume_id}"

    @staticmethod
    def job_key(job_id: str) -> str:
        return f"job:{job_id}"

    @staticmethod
    def match_key(resume_id: str, job_id: str) -> str:
        return f"match:{resume_id}:{job_id}"

    @staticmethod
    def user_resumes_key(user_id: str) -> str:
        return f"user:{user_id}:resumes"

    @staticmethod
    def embedding_key(content_hash: str) -> str:
        return f"embedding:{content_hash}"

    @staticmethod
    def content_hash(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:16]


def cached(ttl: int = 300, key_prefix: str = ""):
    """Decorator for caching async function results in Redis."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Build cache key from function name + args
            key_parts = [key_prefix or func.__name__]
            key_parts.extend(str(a) for a in args if not hasattr(a, "__dict__"))
            key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
            cache_key = ":".join(key_parts)

            client = aioredis.Redis(connection_pool=get_redis_pool())
            cached_val = await client.get(cache_key)
            if cached_val:
                await client.aclose()
                return json.loads(cached_val)

            result = await func(*args, **kwargs)
            await client.setex(cache_key, ttl, json.dumps(result, default=str))
            await client.aclose()
            return result
        return wrapper
    return decorator
