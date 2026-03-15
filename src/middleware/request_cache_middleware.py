#!/usr/bin/env python3
"""
Middleware для кэширования результатов запросов.
Предотвращает повторную обработку идентичных запросов.
"""

import time
from typing import Any, Dict, Callable, Awaitable, Optional
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
import logging

logger = logging.getLogger(__name__)


class RequestCacheMiddleware(BaseMiddleware):
    """
    Кэширование результатов запросов.
    Включает автоматическую очистку устаревших записей.
    """

    def __init__(self, enable: bool = True, cache_ttl: int = 300, max_cache_size: int = 5000):
        super().__init__()
        self.enable = enable
        self.cache_ttl = cache_ttl
        self.max_cache_size = max_cache_size

        self.request_cache: Dict[str, Dict] = {}
        self._cleanup_counter = 0
        self._cleanup_threshold = 100

        self.stats = {
            'cache_hits': 0,
            'cache_misses': 0,
            'cleanups': 0
        }

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if not self.enable:
            return await handler(event, data)

        # Автоматическая очистка
        self._auto_cleanup_if_needed()

        # Формируем ключ кэша
        cache_key = self._make_cache_key(event)
        if not cache_key:
            return await handler(event, data)

        # Проверяем кэш
        cached_result = self._check_cache(cache_key)
        if cached_result is not None:
            self.stats['cache_hits'] += 1
            logger.debug(f"Cache hit for {cache_key}")
            return cached_result

        self.stats['cache_misses'] += 1

        # Выполняем обработчик
        result = await handler(event, data)

        # Кэшируем результат
        self._cache_result(cache_key, result)

        return result

    def _make_cache_key(self, event: TelegramObject) -> Optional[str]:
        """Формирует ключ кэша из события"""
        user_id = None
        handler_name = 'unknown'

        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
            handler_name = 'message'
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None
            handler_name = f'callback_{event.data}' if event.data else 'callback'

        if not user_id:
            return None

        return f"{user_id}_{handler_name}"

    def _check_cache(self, cache_key: str) -> Optional[Any]:
        """Проверяет кэш"""
        if cache_key in self.request_cache:
            cached_data = self.request_cache[cache_key]
            if time.time() - cached_data['timestamp'] < self.cache_ttl:
                return cached_data['result']
            else:
                del self.request_cache[cache_key]
        return None

    def _cache_result(self, cache_key: str, result: Any):
        """Кэширует результат"""
        self.request_cache[cache_key] = {
            'result': result,
            'timestamp': time.time()
        }

    def _auto_cleanup_if_needed(self):
        """Автоматическая очистка кэша для предотвращения утечек памяти"""
        self._cleanup_counter += 1
        if self._cleanup_counter >= self._cleanup_threshold:
            self._cleanup_expired_cache()
            self._cleanup_counter = 0

    def _cleanup_expired_cache(self):
        """Очистка устаревших записей кэша"""
        current_time = time.time()
        self.stats['cleanups'] += 1

        # Удаляем устаревшие записи
        expired_keys = [
            key for key, data in self.request_cache.items()
            if current_time - data['timestamp'] >= self.cache_ttl
        ]
        for key in expired_keys:
            del self.request_cache[key]

        # Emergency cleanup если превышен размер кэша
        if len(self.request_cache) > self.max_cache_size:
            # Удаляем 20% самых старых записей
            sorted_cache = sorted(
                self.request_cache.items(),
                key=lambda x: x[1]['timestamp']
            )
            to_remove = int(len(sorted_cache) * 0.2)
            for key, _ in sorted_cache[:to_remove]:
                del self.request_cache[key]
            logger.warning(f"Emergency cache cleanup: removed {to_remove} entries")

    def clear_cache(self):
        """Полная очистка кэша"""
        self.request_cache.clear()
        logger.info("Request cache cleared")

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику"""
        return {
            **self.stats,
            'cache_size': len(self.request_cache),
            'enabled': self.enable
        }
