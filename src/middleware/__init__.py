"""Middleware для Telegram бота

Single Responsibility Principle (SRP) middleware components:
- BlockCheckMiddleware - проверка блокировки пользователя
- CircuitBreakerMiddleware - circuit breaker pattern
- SessionMiddleware - управление сессиями
- UserPrefetchMiddleware - предзагрузка данных пользователя
- RequestCacheMiddleware - кэширование запросов
"""

from .metrics_middleware import MetricsMiddleware, setup_metrics_middleware
from .block_check_middleware import BlockCheckMiddleware
from .circuit_breaker_middleware import CircuitBreakerMiddleware
from .session_middleware import SessionMiddleware
from .user_prefetch_middleware import UserPrefetchMiddleware
from .request_cache_middleware import RequestCacheMiddleware
from .security_middleware import (
    AntiFloodMiddleware,
    InputValidationMiddleware,
    AuthenticationMiddleware,
    LoggingMiddleware
)

__all__ = [
    # Metrics
    'MetricsMiddleware',
    'setup_metrics_middleware',

    # Split middleware (SRP)
    'BlockCheckMiddleware',
    'CircuitBreakerMiddleware',
    'SessionMiddleware',
    'UserPrefetchMiddleware',
    'RequestCacheMiddleware',

    # Security middleware
    'AntiFloodMiddleware',
    'InputValidationMiddleware',
    'AuthenticationMiddleware',
    'LoggingMiddleware',
]
