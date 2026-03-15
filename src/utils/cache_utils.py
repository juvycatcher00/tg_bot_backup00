"""
Cache utilities module.

CIRCULAR DEPENDENCY FIX: These functions were moved from registration_handlers.py
to break circular dependencies. Other handlers can now import these directly
without causing import cycles.

Usage:
    from src.utils.cache_utils import clear_user_cache, invalidate_user_data
"""

import asyncio
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class _CacheAccessor:
    """
    Lazy accessor for cache functions to avoid import-time circular dependencies.
    Initializes cache service on first use.
    """
    _initialized = False
    _cache_service = None
    _get_cached_user_data = None
    _invalidate_user_data = None

    @classmethod
    def _init_cache(cls):
        if cls._initialized:
            return
        try:
            from unified_cache_system import cache_service, get_cached_user_data, invalidate_user_data
            cls._cache_service = cache_service
            cls._get_cached_user_data = get_cached_user_data
            cls._invalidate_user_data = invalidate_user_data
        except ImportError:
            logger.warning("unified_cache_system not available, using dummy cache functions")

            class DummyCacheService:
                async def invalidate_user_data(self, telegram_id):
                    pass

                async def get_user_data(self, telegram_id):
                    return None

                async def set_user_data(self, telegram_id, data, ttl=600):
                    pass

            cls._cache_service = DummyCacheService()
            cls._get_cached_user_data = lambda telegram_id: None
            cls._invalidate_user_data = lambda telegram_id: None
        cls._initialized = True

    @classmethod
    async def get_cached_user_data(cls, telegram_id: int):
        cls._init_cache()
        if cls._get_cached_user_data:
            result = cls._get_cached_user_data(telegram_id)
            if asyncio.iscoroutine(result):
                return await result
            return result
        return None

    @classmethod
    async def invalidate_user_data(cls, telegram_id: int):
        cls._init_cache()
        if cls._invalidate_user_data:
            result = cls._invalidate_user_data(telegram_id)
            if asyncio.iscoroutine(result):
                await result


async def clear_user_cache(telegram_id: int):
    """
    Clear user cache (compatibility wrapper).

    Args:
        telegram_id: Telegram user ID
    """
    await _CacheAccessor.invalidate_user_data(telegram_id)


async def invalidate_user_data(telegram_id: int):
    """
    Invalidate user data in cache.

    Args:
        telegram_id: Telegram user ID
    """
    await _CacheAccessor.invalidate_user_data(telegram_id)


async def get_cached_user_data(telegram_id: int) -> Optional[dict]:
    """
    Get cached user data.

    Args:
        telegram_id: Telegram user ID

    Returns:
        Cached user data or None
    """
    return await _CacheAccessor.get_cached_user_data(telegram_id)
