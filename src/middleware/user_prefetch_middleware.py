#!/usr/bin/env python3
"""
Middleware для предварительной загрузки данных пользователя.
Оптимизация: один запрос вместо многих в хендлерах.
"""

from typing import Any, Dict, Callable, Awaitable, Optional
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
import logging

logger = logging.getLogger(__name__)


class UserPrefetchMiddleware(BaseMiddleware):
    """
    Предварительная загрузка данных пользователя.
    Добавляет в data: user, user_lang, user_full, subscription, is_subscription_active, days_left, user_role
    """

    def __init__(self, enable: bool = True):
        super().__init__()
        self.enable = enable
        self.stats = {
            'prefetch_success': 0,
            'prefetch_failed': 0
        }

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if not self.enable:
            return await handler(event, data)

        user_id = self._extract_user_id(event)
        if user_id:
            # Use db from data if available (injected by DatabaseMiddleware)
            db = data.get('db')
            prefetched = await self._prefetch_user_data(user_id, db=db)
            if prefetched:
                # Базовые данные пользователя
                data['user'] = prefetched.get('user')
                data['user_lang'] = prefetched.get('user', {}).get('lang', 'ru')

                # Полные данные (user + subscription + limits)
                if 'user_full' in prefetched:
                    data['user_full'] = prefetched['user_full']
                    data['subscription'] = prefetched.get('subscription')
                    data['is_subscription_active'] = prefetched.get('is_subscription_active', False)
                    data['days_left'] = prefetched.get('days_left')
                    data['user_role'] = prefetched.get('user_role', 'user')

                self.stats['prefetch_success'] += 1
            else:
                self.stats['prefetch_failed'] += 1

        return await handler(event, data)

    def _extract_user_id(self, event: TelegramObject) -> Optional[int]:
        """Извлекает user_id из события"""
        if isinstance(event, Message):
            return event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            return event.from_user.id if event.from_user else None
        return None

    async def _prefetch_user_data(self, user_id: int, db=None) -> Optional[Dict[str, Any]]:
        """
        Prefetch полных данных пользователя для оптимизации.
        Загружает user + subscription + limits одним запросом.

        Args:
            user_id: Telegram user ID
            db: Database instance (injected via middleware or fetched)

        Returns:
            dict с ключами:
            - user: базовые данные пользователя
            - user_full: полные данные (user + subscription + limits + is_active + days_left)
        """
        try:
            # ARCHITECTURE FIX: Use injected db or get from middleware
            if db is None:
                from src.middleware.database_middleware import get_db
                db = await get_db()

            # Один оптимизированный запрос вместо нескольких
            user_full = await db.get_user_subscription_info(user_id)

            if user_full and user_full.get('user'):
                logger.debug(f"✅ Prefetched full user data for {user_id}")
                return {
                    'user': user_full['user'],
                    'user_full': user_full,
                    'subscription': user_full.get('subscription'),
                    'is_subscription_active': user_full.get('is_active', False),
                    'days_left': user_full.get('days_left'),
                    'user_role': user_full.get('role', 'user')
                }

            # Fallback: попробуем получить хотя бы базовые данные
            user = await db.get_user(user_id)
            if user:
                logger.debug(f"✅ Prefetched basic user data for {user_id}")
                return {'user': user}

            return None

        except Exception as e:
            logger.debug(f"⚠️ Failed to prefetch user data: {e}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику"""
        return {
            **self.stats,
            'enabled': self.enable
        }
