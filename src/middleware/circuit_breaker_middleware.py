#!/usr/bin/env python3
"""
Middleware для Circuit Breaker pattern.
Блокирует запросы при сбоях в сервисах.
"""

from typing import Any, Dict, Callable, Awaitable, Optional
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
import logging

logger = logging.getLogger(__name__)


class CircuitBreakerMiddleware(BaseMiddleware):
    """
    Circuit Breaker middleware.
    Блокирует запросы когда состояние OPEN.
    """

    def __init__(self, enable: bool = True):
        super().__init__()
        self.enable = enable
        self.circuit_breaker = None
        self._initialized = False
        self.stats = {
            'circuit_breaker_trips': 0,
            'total_requests': 0
        }

    async def _initialize(self):
        """Lazy initialization circuit breaker"""
        if self._initialized:
            return

        try:
            from enhanced_circuit_breaker import EnhancedCircuitBreaker, CircuitBreakerConfig
            config = CircuitBreakerConfig()
            self.circuit_breaker = EnhancedCircuitBreaker("middleware", config)
            logger.info("✅ Circuit breaker middleware initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize circuit breaker: {e}")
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

        if not self.circuit_breaker:
            return await handler(event, data)

        self.stats['total_requests'] += 1

        # Проверяем состояние circuit breaker
        if self.circuit_breaker.stats.current_state.name == 'OPEN':
            self.stats['circuit_breaker_trips'] += 1
            user_id = self._extract_user_id(event)
            logger.warning(f"Circuit breaker OPEN, blocking request from user {user_id}")
            return await self._handle_circuit_open(event)

        return await handler(event, data)

    def _extract_user_id(self, event: TelegramObject) -> Optional[int]:
        """Извлекает user_id из события"""
        if isinstance(event, Message):
            return event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            return event.from_user.id if event.from_user else None
        return None

    async def _handle_circuit_open(self, event: TelegramObject) -> Any:
        """Обрабатывает запрос при открытом circuit breaker"""
        try:
            if isinstance(event, Message):
                await event.answer("🚫 Сервис временно недоступен. Попробуйте позже.")
            elif isinstance(event, CallbackQuery):
                await event.answer("🚫 Сервис временно недоступен.", show_alert=True)
        except Exception as e:
            logger.error(f"Error sending circuit breaker message: {e}")
        return True

    def get_stats(self) -> Dict[str, Any]:
        """Возвращает статистику"""
        return {
            **self.stats,
            'enabled': self.enable,
            'state': self.circuit_breaker.stats.current_state.name if self.circuit_breaker else 'N/A'
        }
