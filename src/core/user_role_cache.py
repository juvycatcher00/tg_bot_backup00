"""
User Role Cache Module
Кеширует роли пользователей для уменьшения запросов к БД
"""
import asyncio
import logging
from typing import Optional, Dict
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class UserRoleCache:
    """Кеш для ролей пользователей"""

    def __init__(self, ttl_seconds: int = 300):  # 5 минут TTL
        """
        Args:
            ttl_seconds: Время жизни кеша в секундах
        """
        self._cache: Dict[int, dict] = {}
        self._ttl = ttl_seconds
        self._lock = asyncio.Lock()

    async def get(self, telegram_id: int) -> Optional[dict]:
        """
        Получить закешированные данные роли пользователя

        Args:
            telegram_id: Telegram ID пользователя

        Returns:
            dict с полями:
                - role: строка с ролью ('user', 'moderator', 'admin', 'super_admin')
                - is_admin: bool
                - is_super_admin: bool
                - is_moderator: bool
            или None если кеш пуст/устарел
        """
        async with self._lock:
            if telegram_id not in self._cache:
                return None

            entry = self._cache[telegram_id]

            # Проверяем TTL
            if datetime.now() > entry['expires_at']:
                # Удаляем устаревшую запись
                del self._cache[telegram_id]
                logger.debug(f"Cache expired for user {telegram_id}")
                return None

            logger.debug(f"Cache hit for user {telegram_id}, role: {entry['data']['role']}")
            return entry['data']

    async def set(self, telegram_id: int, role: str) -> None:
        """
        Сохранить роль пользователя в кеш

        Args:
            telegram_id: Telegram ID пользователя
            role: Роль пользователя
        """
        async with self._lock:
            data = {
                'role': role,
                'is_super_admin': role == 'super_admin',
                'is_admin': role in ['admin', 'super_admin'],
                'is_moderator': role in ['moderator', 'admin', 'super_admin']
            }

            self._cache[telegram_id] = {
                'data': data,
                'expires_at': datetime.now() + timedelta(seconds=self._ttl)
            }
            logger.debug(f"Cached role for user {telegram_id}: {role}")

    async def invalidate(self, telegram_id: int) -> None:
        """
        Инвалидировать кеш для пользователя

        Args:
            telegram_id: Telegram ID пользователя
        """
        async with self._lock:
            if telegram_id in self._cache:
                del self._cache[telegram_id]
                logger.debug(f"Invalidated cache for user {telegram_id}")

    async def clear(self) -> None:
        """Очистить весь кеш"""
        async with self._lock:
            self._cache.clear()
            logger.info("Role cache cleared")

    async def cleanup_expired(self) -> int:
        """
        Удалить все устаревшие записи

        Returns:
            Количество удаленных записей
        """
        async with self._lock:
            now = datetime.now()
            expired_ids = [
                telegram_id
                for telegram_id, entry in self._cache.items()
                if now > entry['expires_at']
            ]

            for telegram_id in expired_ids:
                del self._cache[telegram_id]

            if expired_ids:
                logger.debug(f"Cleaned up {len(expired_ids)} expired cache entries")

            return len(expired_ids)

    def get_stats(self) -> dict:
        """Получить статистику кеша"""
        return {
            'size': len(self._cache),
            'ttl_seconds': self._ttl
        }


# Глобальный экземпляр кеша
_role_cache_instance: Optional[UserRoleCache] = None


def get_role_cache() -> UserRoleCache:
    """Получить глобальный экземпляр кеша ролей"""
    global _role_cache_instance
    if _role_cache_instance is None:
        _role_cache_instance = UserRoleCache()
    return _role_cache_instance


async def invalidate_user_role_cache(telegram_id: int) -> None:
    """
    Инвалидировать кеш роли пользователя
    Использовать при изменении роли пользователя
    """
    cache = get_role_cache()
    await cache.invalidate(telegram_id)
