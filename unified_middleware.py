#!/usr/bin/env python3
"""
Унифицированный middleware для Telegram бота

Этот модуль предоставляет:
1. Отдельные focused middleware компоненты (SRP - Single Responsibility Principle)
2. Composed middleware для обратной совместимости
3. Удобную функцию setup для быстрой настройки

Компоненты:
- BlockCheckMiddleware - проверка блокировки пользователя
- CircuitBreakerMiddleware - circuit breaker pattern
- SessionMiddleware - управление сессиями
- UserPrefetchMiddleware - предзагрузка данных пользователя
- RequestCacheMiddleware - кэширование запросов
- SecurityCheckMiddleware - проверки безопасности (SQL injection, XSS, spam)
- RateLimitMiddleware - rate limiting
"""

import asyncio
import time
import re
from typing import Any, Dict, Optional, Callable, Awaitable
from datetime import datetime
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from aiogram.exceptions import TelegramBadRequest
from logger import get_logger

# Импортируем split middleware
from src.middleware.block_check_middleware import BlockCheckMiddleware
from src.middleware.circuit_breaker_middleware import CircuitBreakerMiddleware
from src.middleware.session_middleware import SessionMiddleware
from src.middleware.user_prefetch_middleware import UserPrefetchMiddleware
from src.middleware.request_cache_middleware import RequestCacheMiddleware
from src.middleware.database_middleware import DatabaseMiddleware, set_database_instance
from src.middleware.input_validation_middleware import InputValidationWithParserMiddleware

logger = get_logger("unified_middleware")


class SecurityCheckMiddleware(BaseMiddleware):
    """
    Middleware для проверки безопасности (SQL injection, XSS, spam).
    Вынесен в отдельный компонент для SRP.
    """

    def __init__(self, enable: bool = True):
        super().__init__()
        self.enable = enable
        self.security_audit = None
        self._initialized = False
        self.stats = {
            'security_events': 0,
            'blocked_requests': 0
        }

    async def _initialize(self):
        """Lazy initialization security audit"""
        if self._initialized:
            return

        try:
            from security_audit_system import get_security_audit
            self.security_audit = await get_security_audit()
            logger.info("✅ Security check middleware initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize security audit: {e}")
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

        if not self._initialized:
            await self._initialize()

        if not self.security_audit:
            return await handler(event, data)

        # Извлекаем информацию для проверки
        request_info = self._extract_request_info(event)
        security_result = await self._check_security(request_info)

        if not security_result['safe']:
            self.stats['security_events'] += 1
            self.stats['blocked_requests'] += 1
            user_id = request_info.get('user_id')
            logger.warning(f"Security block for user {user_id}: {security_result['reason']}")
            return await self._handle_security_block(event, security_result)

        return await handler(event, data)

    def _extract_request_info(self, event: TelegramObject) -> Dict[str, Any]:
        """Извлекает информацию о запросе"""
        request_info = {'user_id': None, 'text': None, 'callback_data': None}

        if isinstance(event, Message):
            request_info['user_id'] = event.from_user.id if event.from_user else None
            request_info['text'] = event.text
        elif isinstance(event, CallbackQuery):
            request_info['user_id'] = event.from_user.id if event.from_user else None
            request_info['callback_data'] = event.data

        return request_info

    async def _check_security(self, request_info: Dict[str, Any]) -> Dict[str, Any]:
        """Проверка безопасности"""
        from security_audit_system import SecurityEventType, ThreatLevel

        text_content = request_info.get('text', '') or request_info.get('callback_data', '')

        # SQL injection check
        if self._detect_sql_injection(text_content):
            await self.security_audit.log_security_event(
                SecurityEventType.SQL_INJECTION_ATTEMPT,
                user_id=request_info.get('user_id'),
                description=f"SQL injection detected: {text_content[:100]}",
                threat_level=ThreatLevel.HIGH
            )
            return {'safe': False, 'reason': 'SQL injection detected'}

        # XSS check
        if self._detect_xss(text_content):
            await self.security_audit.log_security_event(
                SecurityEventType.XSS_ATTEMPT,
                user_id=request_info.get('user_id'),
                description=f"XSS attack detected: {text_content[:100]}",
                threat_level=ThreatLevel.MEDIUM
            )
            return {'safe': False, 'reason': 'XSS attack detected'}

        # Spam check
        if self._detect_spam(text_content):
            await self.security_audit.log_security_event(
                SecurityEventType.SUSPICIOUS_ACTIVITY,
                user_id=request_info.get('user_id'),
                description=f"Spam detected: {text_content[:100]}",
                threat_level=ThreatLevel.LOW
            )
            return {'safe': False, 'reason': 'Spam detected'}

        return {'safe': True}

    def _detect_sql_injection(self, text: str) -> bool:
        """Обнаружение SQL инъекций"""
        if not text:
            return False

        sql_patterns = [
            r"('|(\\')|(;)|(--)|(/\*)|(\*/)|(\bor\b)|(\band\b)|(\bunion\b)|(\bselect\b))",
            r"(union\s+select)",
            r"(drop\s+table)",
            r"(delete\s+from)",
            r"(insert\s+into)",
            r"(update\s+set)"
        ]

        text_lower = text.lower()
        for pattern in sql_patterns:
            if re.search(pattern, text_lower, re.IGNORECASE):
                return True
        return False

    def _detect_xss(self, text: str) -> bool:
        """Обнаружение XSS атак"""
        if not text:
            return False

        xss_patterns = [
            r"<script[^>]*>.*?</script>",
            r"javascript:",
            r"on\w+\s*=",
            r"<iframe[^>]*>",
            r"<object[^>]*>",
            r"<embed[^>]*>"
        ]

        for pattern in xss_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _detect_spam(self, text: str) -> bool:
        """Обнаружение спама"""
        if not text:
            return False

        # Проверяем на повторяющиеся символы (исключая пробелы и переносы)
        if len(text) > 10:
            # Убираем пробелы и переносы из подсчёта
            text_no_whitespace = text.replace(' ', '').replace('\n', '').replace('\r', '')
            if len(text_no_whitespace) > 10:
                char_counts = {}
                for char in text_no_whitespace:
                    char_counts[char] = char_counts.get(char, 0) + 1

                max_char_count = max(char_counts.values())
                # Увеличен порог до 70%
                if max_char_count > len(text_no_whitespace) * 0.7:
                    return True

        # Увеличен лимит для рассылок
        if len(text) > 4000:
            return True

        return False

    async def _handle_security_block(self, event: TelegramObject, security_result: Dict[str, Any]) -> Any:
        """Обработка блокировки безопасности"""
        try:
            if isinstance(event, Message):
                await event.answer("🛡️ Запрос заблокирован системой безопасности.")
            elif isinstance(event, CallbackQuery):
                await event.answer("🛡️ Запрос заблокирован.", show_alert=True)
        except Exception as e:
            logger.error(f"Error sending security block message: {e}")
        return True

    def get_stats(self) -> Dict[str, Any]:
        return {**self.stats, 'enabled': self.enable}


class RateLimitMiddleware(BaseMiddleware):
    """
    Middleware для rate limiting.
    Вынесен в отдельный компонент для SRP.
    """

    def __init__(self, enable: bool = True):
        super().__init__()
        self.enable = enable
        self.rate_limiter = None
        self._initialized = False
        self.stats = {"rate_limit_hits": 0}; self._current_penalty = 20

    async def _initialize(self):
        """Lazy initialization rate limiter"""
        if self._initialized:
            return

        try:
            from enhanced_rate_limiter import EnhancedRateLimiter
            self.rate_limiter = EnhancedRateLimiter()
            logger.info("✅ Rate limit middleware initialized")
        except Exception as e:
            logger.warning(f"Failed to initialize rate limiter: {e}")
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

        if not self._initialized:
            await self._initialize()

        if not self.rate_limiter:
            return await handler(event, data)

        user_id = self._extract_user_id(event)
        if not user_id:
            return await handler(event, data)

        # Проверяем администратора
        is_admin = await self._check_if_admin(user_id)
        if is_admin:
            logger.debug(f"Admin {user_id}: rate limit bypass")
            return await handler(event, data)

        # Проверяем rate limit
        handler_name = 'callback' if isinstance(event, CallbackQuery) else 'message'
        allowed, message, penalty_seconds, details = self.rate_limiter.check_rate_limit(user_id, handler_name)

        if not allowed:
            self.stats['rate_limit_hits'] += 1
            logger.warning(f"Rate limit for user {user_id}: {message}")
            return await self._handle_soft_rate_limit(event, penalty_seconds)

        return await handler(event, data)

    def _extract_user_id(self, event: TelegramObject) -> Optional[int]:
        if isinstance(event, Message):
            return event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            return event.from_user.id if event.from_user else None
        return None

    async def _check_if_admin(self, user_id: int) -> bool:
        """Проверка администратора"""
        try:
            from database_postgresql import get_database
            db = await get_database()
            role = await db.get_user_role(user_id)
            if role in ['admin', 'super_admin', 'moderator']:
                return True

            from config import Config
            config = Config()
            return user_id == config.ADMIN_ID
        except Exception:
            try:
                from config import Config
                config = Config()
                return user_id == config.ADMIN_ID
            except Exception:
                return False

    async def _handle_soft_rate_limit(self, event: TelegramObject, penalty_seconds: int = 20):
        """Мягкий rate limit с динамическим временем ожидания"""
        try:
            wait_time = min(penalty_seconds, 120)  # Максимум 2 минуты показываем
            if wait_time >= 60:
                wait_text = f"{wait_time // 60} мин."
            else:
                wait_text = f"{wait_time} сек."
            
            if isinstance(event, Message):
                await event.answer(f"⚠️ Слишком много запросов. Подождите {wait_text}")
            elif isinstance(event, CallbackQuery):
                await event.answer(f"⚠️ Слишком много запросов. Подождите {wait_text}", show_alert=True)

            await asyncio.sleep(min(wait_time, 5))  # Не блокируем надолго
            return None
        except Exception as e:
            logger.error(f"Error handling soft rate limit: {e}")
            return None

    def get_stats(self) -> Dict[str, Any]:
        return {**self.stats, 'enabled': self.enable}


class UnifiedMiddleware(BaseMiddleware):
    """
    Composed middleware для обратной совместимости.
    Объединяет все компоненты в один middleware.

    Для новых проектов рекомендуется использовать setup_middleware_stack()
    для более гибкой конфигурации.
    """

    def __init__(
        self,
        enable_security: bool = True,
        enable_rate_limiting: bool = True,
        enable_monitoring: bool = True,
        enable_circuit_breaker: bool = True,
        enable_session_management: bool = True
    ):
        super().__init__()

        # Конфигурация
        self.enable_security = enable_security
        self.enable_rate_limiting = enable_rate_limiting
        self.enable_monitoring = enable_monitoring
        self.enable_circuit_breaker = enable_circuit_breaker
        self.enable_session_management = enable_session_management

        # Компоненты (lazy init)
        self._block_check = BlockCheckMiddleware()
        self._circuit_breaker = CircuitBreakerMiddleware(enable=enable_circuit_breaker)
        self._rate_limit = RateLimitMiddleware(enable=enable_rate_limiting)
        self._security_check = SecurityCheckMiddleware(enable=enable_security)
        self._session = SessionMiddleware(enable=enable_session_management)
        self._user_prefetch = UserPrefetchMiddleware(enable=True)
        self._request_cache = RequestCacheMiddleware(enable=enable_monitoring)

        # Статистика
        self.stats = {
            'total_requests': 0,
            'blocked_requests': 0
        }

        self._components_initialized = False

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        """Основной метод - делегирует работу компонентам"""
        self.stats['total_requests'] += 1
        start_time = time.time()

        try:
            # Порядок выполнения middleware (цепочка):
            # 1. Block check -> 2. Circuit breaker -> 3. Rate limit ->
            # 4. Security -> 5. Session -> 6. User prefetch -> 7. Cache -> Handler

            # Создаем цепочку вызовов
            async def chain_handler(event, data):
                return await handler(event, data)

            # Оборачиваем в цепочку middleware (в обратном порядке)
            wrapped = chain_handler

            # 7. Request cache
            if self.enable_monitoring:
                cache_handler = wrapped
                async def with_cache(event, data):
                    return await self._request_cache(cache_handler, event, data)
                wrapped = with_cache

            # 6. User prefetch
            prefetch_handler = wrapped
            async def with_prefetch(event, data):
                return await self._user_prefetch(prefetch_handler, event, data)
            wrapped = with_prefetch

            # 5. Session management
            if self.enable_session_management:
                session_handler = wrapped
                async def with_session(event, data):
                    return await self._session(session_handler, event, data)
                wrapped = with_session

            # 4. Security check
            if self.enable_security:
                security_handler = wrapped
                async def with_security(event, data):
                    return await self._security_check(security_handler, event, data)
                wrapped = with_security

            # 3. Rate limiting
            if self.enable_rate_limiting:
                rate_handler = wrapped
                async def with_rate_limit(event, data):
                    return await self._rate_limit(rate_handler, event, data)
                wrapped = with_rate_limit

            # 2. Circuit breaker
            if self.enable_circuit_breaker:
                cb_handler = wrapped
                async def with_circuit_breaker(event, data):
                    return await self._circuit_breaker(cb_handler, event, data)
                wrapped = with_circuit_breaker

            # 1. Block check (всегда первый)
            block_handler = wrapped
            async def with_block_check(event, data):
                return await self._block_check(block_handler, event, data)
            wrapped = with_block_check

            # Выполняем цепочку
            result = await wrapped(event, data)

            processing_time = time.time() - start_time
            logger.debug(f"Request processed in {processing_time:.3f}s")

            return result

        except TelegramBadRequest as e:
            # Обрабатываем безобидные ошибки Telegram
            error_msg = str(e).lower()
            benign_errors = [
                "message is not modified",
                "message to edit not found",
                "message to delete not found",
                "message can't be edited"
            ]
            if any(err in error_msg for err in benign_errors):
                logger.debug(f"Benign Telegram error: {e}")
            else:
                logger.error(f"Telegram error: {e}")
            raise

        except Exception as e:
            self.stats['blocked_requests'] += 1
            logger.error(f"Middleware error: {e}")
            raise

    def get_stats(self) -> Dict[str, Any]:
        """Получение статистики всех компонентов"""
        return {
            'unified': self.stats.copy(),
            'block_check': self._block_check.get_stats(),
            'circuit_breaker': self._circuit_breaker.get_stats(),
            'rate_limit': self._rate_limit.get_stats(),
            'security': self._security_check.get_stats(),
            'session': self._session.get_stats(),
            'user_prefetch': self._user_prefetch.get_stats(),
            'request_cache': self._request_cache.get_stats()
        }

    def clear_cache(self):
        """Очистка кэша"""
        self._request_cache.clear_cache()
        logger.info("Unified middleware cache cleared")

    def reset_stats(self):
        """Сброс статистики"""
        self.stats = {'total_requests': 0, 'blocked_requests': 0}
        logger.info("Unified middleware stats reset")


# Глобальный экземпляр
_unified_middleware_instance: Optional[UnifiedMiddleware] = None


def get_unified_middleware(**kwargs) -> UnifiedMiddleware:
    """Получение глобального экземпляра unified middleware"""
    global _unified_middleware_instance

    if _unified_middleware_instance is None:
        _unified_middleware_instance = UnifiedMiddleware(**kwargs)

    return _unified_middleware_instance


def setup_unified_middleware(dp, **kwargs):
    """
    Настройка unified middleware для диспетчера.
    Обратная совместимость - использует composed middleware.
    """
    middleware = get_unified_middleware(**kwargs)
    dp.message.middleware(middleware)
    dp.callback_query.middleware(middleware)
    logger.info("🚀 Unified middleware configured for all handlers")
    return middleware


def setup_middleware_stack(
    dp,
    db=None,
    enable_database: bool = True,
    enable_block_check: bool = True,
    enable_circuit_breaker: bool = True,
    enable_rate_limiting: bool = True,
    enable_security: bool = True,
    enable_input_validation: bool = True,
    enable_session: bool = True,
    enable_user_prefetch: bool = True,
    enable_cache: bool = True,
    strict_validation: bool = False
):
    """
    Настройка стека middleware из отдельных компонентов.
    Рекомендуемый способ для новых проектов.

    Порядок middleware:
    0. Database - инъекция базы данных (ARCHITECTURE FIX)
    1. BlockCheck - первым проверяем блокировку
    2. CircuitBreaker - затем состояние сервиса
    3. RateLimit - ограничиваем частоту
    4. Security - проверяем безопасность
    5. InputValidation - валидация всех входных данных (SECURITY FIX)
    6. Session - управляем сессией
    7. UserPrefetch - загружаем данные пользователя
    8. RequestCache - кэшируем результаты

    Args:
        dp: Dispatcher instance
        db: Database instance for dependency injection
        enable_*: Flags to enable/disable specific middleware
        strict_validation: If True, block invalid input. If False, just log warnings.
    """
    middlewares = []

    # ARCHITECTURE FIX: Database middleware first for dependency injection
    if enable_database:
        if db is not None:
            set_database_instance(db)
        middlewares.append(('database', DatabaseMiddleware(db)))

    if enable_block_check:
        middlewares.append(('block_check', BlockCheckMiddleware()))

    if enable_circuit_breaker:
        middlewares.append(('circuit_breaker', CircuitBreakerMiddleware()))

    if enable_rate_limiting:
        middlewares.append(('rate_limit', RateLimitMiddleware()))

    if enable_security:
        middlewares.append(('security', SecurityCheckMiddleware()))

    # SECURITY FIX: Input validation applied consistently across ALL handlers
    if enable_input_validation:
        middlewares.append(('input_validation', InputValidationWithParserMiddleware(strict_mode=strict_validation)))

    if enable_session:
        middlewares.append(('session', SessionMiddleware()))

    if enable_user_prefetch:
        middlewares.append(('user_prefetch', UserPrefetchMiddleware()))

    if enable_cache:
        middlewares.append(('cache', RequestCacheMiddleware()))

    # Регистрируем middleware
    for name, mw in middlewares:
        dp.message.middleware(mw)
        dp.callback_query.middleware(mw)
        logger.info(f"✅ {name} middleware registered")

    logger.info(f"🚀 Middleware stack configured: {len(middlewares)} components")
    return middlewares
