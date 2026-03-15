#!/usr/bin/env python3
"""
Middleware для управления сессиями пользователей.
Создает/обновляет сессии при каждом запросе.
"""

from typing import Any, Dict, Callable, Awaitable, Optional
from datetime import datetime
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
import logging

logger = logging.getLogger(__name__)


class SessionMiddleware(BaseMiddleware):
    """
    Управление сессиями пользователей.
    Создает/обновляет сессии с информацией о запросе.
    """

    def __init__(self, enable: bool = True):
        super().__init__()
        self.enable = enable
        self.session_manager = None
        self._initialized = False
        self.stats = {
            'session_creations': 0,
            'session_updates': 0
        }

    async def _initialize(self):
        """Lazy initialization session manager"""
        if self._initialized:
            return

        try:
            from simplified_session_manager import SimplifiedSessionManager
            self.session_manager = SimplifiedSessionManager()
            logger.info("✅ Session middleware initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize session manager: {e}")
            self.enable = False

        self._initialized = True

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if not self.enable:
            return await handler(event, data)

        # Lazy initialization
        if not self._initialized:
            await self._initialize()

        if not self.session_manager:
            return await handler(event, data)

        # Извлекаем информацию о запросе
        user_id = self._extract_user_id(event)
        if user_id:
            request_info = self._extract_request_info(event)
            await self.session_manager.create_or_update_session(user_id, request_info)
            self.stats['session_creations'] += 1

        return await handler(event, data)

    def _extract_user_id(self, event: TelegramObject) -> Optional[int]:
        """Извлекает user_id из события"""
        if isinstance(event, Message):
            return event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            return event.from_user.id if event.from_user else None
        return None

    def _extract_request_info(self, event: TelegramObject) -> Dict[str, Any]:
        """Извлекает информацию о запросе для сессии"""
        request_info = {
            'timestamp': datetime.now().isoformat(),
            'event_type': type(event).__name__
        }

        if isinstance(event, Message):
            request_info.update({
                'chat_id': event.chat.id if event.chat else None,
                'message_id': event.message_id,
                'text': event.text[:100] if event.text else None,
                'handler_name': 'message'
            })
        elif isinstance(event, CallbackQuery):
            request_info.update({
                'chat_id': event.message.chat.id if event.message else None,
                'callback_data': event.data,
                'handler_name': 'callback'
            })

        return request_info

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику"""
        return {
            **self.stats,
            'enabled': self.enable
        }
