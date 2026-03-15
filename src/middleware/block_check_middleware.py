#!/usr/bin/env python3
"""
Middleware для проверки блокировки пользователя.
Первичная проверка - заблокированные пользователи не могут использовать бота.
"""

from typing import Any, Dict, Callable, Awaitable, Optional
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
import logging

logger = logging.getLogger(__name__)


class BlockCheckMiddleware(BaseMiddleware):
    """
    Проверяет, заблокирован ли пользователь.
    Должен быть ПЕРВЫМ в цепочке middleware.
    """

    def __init__(self):
        super().__init__()
        self.stats = {
            'blocked_users': 0,
            'total_checks': 0
        }

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        user_id = self._extract_user_id(event)

        if not user_id:
            return await handler(event, data)

        self.stats['total_checks'] += 1

        # Проверяем блокировку
        is_blocked = await self._check_if_blocked(user_id)
        if is_blocked:
            self.stats['blocked_users'] += 1
            logger.warning(f"Blocked user {user_id} attempted to use bot")
            return await self._handle_blocked_user(event)

        return await handler(event, data)

    def _extract_user_id(self, event: TelegramObject) -> Optional[int]:
        """Извлекает user_id из события"""
        if isinstance(event, Message):
            return event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            return event.from_user.id if event.from_user else None
        return None

    async def _check_if_blocked(self, user_id: int) -> bool:
        """Проверяет, заблокирован ли пользователь в БД"""
        try:
            from database_postgresql import get_database
            db = await get_database()
            result = await db.fetchval(
                "SELECT is_blocked FROM users WHERE telegram_id = $1",
                user_id
            )
            return bool(result)
        except Exception as e:
            logger.debug(f"Error checking block status: {e}")
            return False  # При ошибке не блокируем

    async def _handle_blocked_user(self, event: TelegramObject) -> Any:
        """Обрабатывает запрос от заблокированного пользователя"""
        try:
            if isinstance(event, Message):
                await event.answer(
                    "🚫 Ваш аккаунт заблокирован.\n"
                    "Your account has been blocked.\n\n"
                    "Обратитесь в поддержку: @juvycatcher"
                )
            elif isinstance(event, CallbackQuery):
                await event.answer(
                    "🚫 Ваш аккаунт заблокирован / Your account is blocked",
                    show_alert=True
                )
        except Exception as e:
            logger.error(f"Error sending block message: {e}")
        return True  # Запрос обработан

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику"""
        return self.stats.copy()
