#!/usr/bin/env python3
"""
High-performance caching layer for bot operations
Reduces database load and improves response times
"""

import asyncio
import json
import time
from typing import Any, Dict, Optional, List
from functools import wraps
import redis.asyncio as redis
from logger import get_logger

logger = get_logger("performance_cache")


class PerformanceCache:
    """High-performance cache with TTL and automatic invalidation"""

    def __init__(self):
        self.redis_client: Optional[redis.Redis] = None
        self.local_cache = {}  # In-memory L1 cache
        # MEMORY FIX #15: Add max size to prevent unbounded L1 cache growth
        self.local_cache_max_size = 500
        self.cache_stats = {
            'hits': 0,
            'misses': 0,
            'invalidations': 0,
            'errors': 0,
            'evictions': 0  # Track evictions
        }

    def _evict_local_cache(self):
        """MEMORY FIX #15: Evict expired and oldest entries from L1 cache."""
        current_time = time.time()
        expired_keys = []

        # Find expired entries
        for key, entry in self.local_cache.items():
            if entry['expires'] <= current_time:
                expired_keys.append(key)

        # Remove expired entries
        for key in expired_keys:
            del self.local_cache[key]
            self.cache_stats['evictions'] += 1

        # If still over max size, remove oldest entries (by expiry time)
        if len(self.local_cache) > self.local_cache_max_size:
            sorted_entries = sorted(
                self.local_cache.items(),
                key=lambda x: x[1]['expires']
            )
            entries_to_remove = len(self.local_cache) - self.local_cache_max_size
            for key, _ in sorted_entries[:entries_to_remove]:
                del self.local_cache[key]
                self.cache_stats['evictions'] += 1

    async def initialize(self):
        """Initialize Redis connection"""
        try:
            import os
            redis_password = os.getenv('REDIS_PASSWORD', '')
            redis_url = f"redis://:{redis_password}@localhost:6379" if redis_password else "redis://localhost:6379"

            self.redis_client = await redis.from_url(
                redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            await self.redis_client.ping()
            logger.info("✅ Performance cache initialized")
        except Exception as e:
            logger.error(f"Failed to initialize cache: {e}")

    async def get_user_with_cache(self, telegram_id: int, fetch_func) -> Optional[Dict]:
        """Get user with multi-level caching"""
        cache_key = f"user:{telegram_id}"

        # MEMORY FIX #15: Periodically evict old L1 cache entries
        if len(self.local_cache) > self.local_cache_max_size // 2:
            self._evict_local_cache()

        # L1: Check local cache (fastest)
        if cache_key in self.local_cache:
            entry = self.local_cache[cache_key]
            if entry['expires'] > time.time():
                # Validate cached data has required fields
                if isinstance(entry['data'], dict) and 'id' in entry['data']:
                    self.cache_stats['hits'] += 1
                    return entry['data']
                else:
                    # Invalid cache, remove it
                    logger.warning(f"Invalid L1 cache data for {cache_key}, missing 'id' field")
                    del self.local_cache[cache_key]

        # L2: Check Redis cache
        if self.redis_client:
            try:
                cached = await self.redis_client.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    # Validate cached data has required fields
                    if isinstance(data, dict) and 'id' in data:
                        # Update L1 cache
                        self.local_cache[cache_key] = {
                            'data': data,
                            'expires': time.time() + 60  # 1 minute L1 TTL
                        }
                        self.cache_stats['hits'] += 1
                        return data
                    else:
                        # Invalid cache data, invalidate and fetch fresh
                        logger.warning(f"Invalid cached data for {cache_key}, missing 'id' field")
                        await self.redis_client.delete(cache_key)
            except Exception as e:
                logger.error(f"Redis get error: {e}")
                self.cache_stats['errors'] += 1

        # Cache miss - fetch from database
        self.cache_stats['misses'] += 1
        data = await fetch_func(telegram_id)

        if data:
            # Store in both caches
            await self.set_user_cache(telegram_id, data)

        return data

    async def set_user_cache(self, telegram_id: int, data: Dict):
        """Set user data in cache"""
        cache_key = f"user:{telegram_id}"

        # L1 cache
        self.local_cache[cache_key] = {
            'data': data,
            'expires': time.time() + 60  # 1 minute
        }

        # L2 Redis cache
        if self.redis_client:
            try:
                await self.redis_client.setex(
                    cache_key,
                    300,  # 5 minutes TTL
                    json.dumps(data, default=str)
                )
            except Exception as e:
                logger.error(f"Redis set error: {e}")
                self.cache_stats['errors'] += 1

    async def invalidate_user(self, telegram_id: int):
        """Invalidate user cache"""
        cache_key = f"user:{telegram_id}"

        # Remove from L1
        if cache_key in self.local_cache:
            del self.local_cache[cache_key]

        # Remove from L2
        if self.redis_client:
            try:
                await self.redis_client.delete(cache_key)
            except Exception as e:
                logger.error(f"Redis delete error: {e}")

        self.cache_stats['invalidations'] += 1

    async def batch_get_users(self, telegram_ids: List[int], fetch_func) -> Dict[int, Dict]:
        """Batch get users with caching"""
        results = {}
        missing_ids = []

        # Check caches first
        for tid in telegram_ids:
            cached = await self.get_user_with_cache(tid, None)
            if cached:
                results[tid] = cached
            else:
                missing_ids.append(tid)

        # Batch fetch missing users
        if missing_ids and fetch_func:
            fetched = await fetch_func(missing_ids)
            for tid, data in fetched.items():
                results[tid] = data
                await self.set_user_cache(tid, data)

        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics"""
        total = self.cache_stats['hits'] + self.cache_stats['misses']
        hit_rate = (self.cache_stats['hits'] / total * 100) if total > 0 else 0

        return {
            **self.cache_stats,
            'hit_rate': f"{hit_rate:.2f}%",
            'l1_size': len(self.local_cache)
        }

    async def cleanup_expired(self):
        """Clean up expired L1 cache entries"""
        now = time.time()
        expired_keys = [
            key for key, entry in self.local_cache.items()
            if entry['expires'] <= now
        ]
        for key in expired_keys:
            del self.local_cache[key]

        if expired_keys:
            logger.debug(f"Cleaned {len(expired_keys)} expired L1 entries")


def cached_result(ttl: int = 300):
    """Decorator for caching function results"""
    def decorator(func):
        cache = {}

        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Create cache key from function name and arguments
            cache_key = f"{func.__name__}:{str(args)}:{str(kwargs)}"

            # Check cache
            if cache_key in cache:
                entry = cache[cache_key]
                if entry['expires'] > time.time():
                    return entry['result']

            # Cache miss - call function
            result = await func(*args, **kwargs)

            # Store in cache
            cache[cache_key] = {
                'result': result,
                'expires': time.time() + ttl
            }

            return result

        wrapper.clear_cache = lambda: cache.clear()
        return wrapper

    return decorator


# Global cache instance
_cache_instance: Optional[PerformanceCache] = None


async def get_performance_cache() -> PerformanceCache:
    """Get or create cache instance"""
    global _cache_instance

    if _cache_instance is None:
        _cache_instance = PerformanceCache()
        await _cache_instance.initialize()

        # Start cleanup task
        asyncio.create_task(cleanup_loop(_cache_instance))

    return _cache_instance


async def cleanup_loop(cache: PerformanceCache):
    """Periodic cleanup of expired cache entries"""
    while True:
        await asyncio.sleep(60)  # Run every minute
        await cache.cleanup_expired()


# Example optimized queries with caching
@cached_result(ttl=600)  # 10 minutes cache
async def get_subscription_limits(subscription_id: int) -> Dict:
    """Get subscription limits with caching"""
    from database_init import get_database
    db = await get_database()

    result = await db.fetchrow("""
        SELECT id, name, beats_limit, loops_limit, price
        FROM subscriptions
        WHERE id = $1
    """, subscription_id)

    return dict(result) if result else None


@cached_result(ttl=300)  # 5 minutes cache
async def get_user_statistics(telegram_id: int) -> Dict:
    """Get user statistics with caching"""
    from database_init import get_database
    db = await get_database()

    stats = await db.fetchrow("""
        SELECT
            COUNT(DISTINCT uf.id) as total_files,
            COUNT(DISTINCT CASE WHEN uf.file_type = 'beats' THEN uf.id END) as beats_count,
            COUNT(DISTINCT CASE WHEN uf.file_type = 'loops' THEN uf.id END) as loops_count,
            MAX(uf.upload_date) as last_upload
        FROM users u
        LEFT JOIN user_files uf ON u.id = uf.user_id
        WHERE u.telegram_id = $1
        GROUP BY u.id
    """, telegram_id)

    return dict(stats) if stats else {
        'total_files': 0,
        'beats_count': 0,
        'loops_count': 0,
        'last_upload': None
    }