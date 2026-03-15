"""
Prometheus Metrics for Telegram Bot Monitoring
"""

from prometheus_client import Counter, Histogram, Gauge, Info
from functools import wraps
import time
import asyncio
from typing import Callable, Any

# Bot Info
bot_info = Info('telegram_bot', 'Information about the Telegram bot')

# Counters - для подсчета событий
messages_processed_total = Counter(
    'telegram_bot_messages_processed_total',
    'Total number of messages processed',
    ['message_type', 'handler']
)

updates_received_total = Counter(
    'telegram_bot_updates_received_total',
    'Total number of updates received',
    ['update_type']
)

commands_executed_total = Counter(
    'telegram_bot_commands_executed_total',
    'Total number of commands executed',
    ['command']
)

errors_total = Counter(
    'telegram_bot_errors_total',
    'Total number of errors occurred',
    ['error_type', 'handler']
)

database_queries_total = Counter(
    'telegram_bot_database_queries_total',
    'Total number of database queries',
    ['query_type', 'table']
)

cache_operations_total = Counter(
    'telegram_bot_cache_operations_total',
    'Total number of cache operations',
    ['operation', 'result']  # operation: get/set/delete, result: hit/miss
)

payments_total = Counter(
    'telegram_bot_payments_total',
    'Total number of payments',
    ['status', 'payment_method']
)

admin_actions_total = Counter(
    'telegram_bot_admin_actions_total',
    'Total number of admin actions',
    ['action', 'admin_role']
)

# Histograms - для измерения времени и распределения
request_duration_seconds = Histogram(
    'telegram_bot_request_duration_seconds',
    'Request duration in seconds',
    ['handler', 'method'],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
)

database_query_duration_seconds = Histogram(
    'telegram_bot_database_query_duration_seconds',
    'Database query duration in seconds',
    ['query_type'],
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 2.5)
)

message_processing_duration_seconds = Histogram(
    'telegram_bot_message_processing_duration_seconds',
    'Message processing duration in seconds',
    ['message_type'],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
)

# Gauges - для текущих значений
active_users_gauge = Gauge(
    'telegram_bot_active_users',
    'Number of active users'
)

active_sessions_gauge = Gauge(
    'telegram_bot_active_sessions',
    'Number of active sessions'
)

database_connections_active = Gauge(
    'telegram_bot_database_connections_active',
    'Number of active database connections'
)

redis_connections_active = Gauge(
    'telegram_bot_redis_connections_active',
    'Number of active Redis connections'
)

cache_memory_usage_bytes = Gauge(
    'telegram_bot_cache_memory_usage_bytes',
    'Cache memory usage in bytes'
)

bot_uptime_seconds = Gauge(
    'telegram_bot_uptime_seconds',
    'Bot uptime in seconds'
)

# Декораторы для автоматического сбора метрик


def track_request_duration(handler_name: str):
    """Decorator to track request duration"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            with request_duration_seconds.labels(
                handler=handler_name,
                method=func.__name__
            ).time():
                return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            with request_duration_seconds.labels(
                handler=handler_name,
                method=func.__name__
            ).time():
                return func(*args, **kwargs)

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    return decorator


def track_database_query(query_type: str):
    """Decorator to track database query metrics"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                database_queries_total.labels(
                    query_type=query_type,
                    table=kwargs.get('table', 'unknown')
                ).inc()
                return result
            finally:
                duration = time.time() - start_time
                database_query_duration_seconds.labels(
                    query_type=query_type
                ).observe(duration)
        return wrapper
    return decorator


def track_errors(handler_name: str):
    """Decorator to track errors"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs) -> Any:
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                errors_total.labels(
                    error_type=type(e).__name__,
                    handler=handler_name
                ).inc()
                raise

        @wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                errors_total.labels(
                    error_type=type(e).__name__,
                    handler=handler_name
                ).inc()
                raise

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    return decorator


class MetricsCollector:
    """Helper class for collecting custom metrics"""

    def __init__(self):
        self.start_time = time.time()

    def update_uptime(self):
        """Update bot uptime metric"""
        uptime = time.time() - self.start_time
        bot_uptime_seconds.set(uptime)

    def track_message(self, message_type: str, handler: str):
        """Track message processing"""
        messages_processed_total.labels(
            message_type=message_type,
            handler=handler
        ).inc()

    def track_update(self, update_type: str):
        """Track update received"""
        updates_received_total.labels(update_type=update_type).inc()

    def track_command(self, command: str):
        """Track command execution"""
        commands_executed_total.labels(command=command).inc()

    def track_payment(self, status: str, payment_method: str):
        """Track payment"""
        payments_total.labels(
            status=status,
            payment_method=payment_method
        ).inc()

    def track_admin_action(self, action: str, admin_role: str):
        """Track admin action"""
        admin_actions_total.labels(
            action=action,
            admin_role=admin_role
        ).inc()

    def track_cache_operation(self, operation: str, hit: bool):
        """Track cache operation"""
        result = 'hit' if hit else 'miss'
        cache_operations_total.labels(
            operation=operation,
            result=result
        ).inc()

    def update_active_users(self, count: int):
        """Update active users gauge"""
        active_users_gauge.set(count)

    def update_active_sessions(self, count: int):
        """Update active sessions gauge"""
        active_sessions_gauge.set(count)

    def update_database_connections(self, count: int):
        """Update database connections gauge"""
        database_connections_active.set(count)

    def update_redis_connections(self, count: int):
        """Update Redis connections gauge"""
        redis_connections_active.set(count)

    def update_cache_memory_usage(self, bytes_used: int):
        """Update cache memory usage gauge"""
        cache_memory_usage_bytes.set(bytes_used)


# Глобальный экземпляр коллектора
metrics_collector = MetricsCollector()


# Функции быстрого доступа
def track_message(message_type: str, handler: str):
    """Quick access to track message"""
    metrics_collector.track_message(message_type, handler)


def track_update(update_type: str):
    """Quick access to track update"""
    metrics_collector.track_update(update_type)


def track_command(command: str):
    """Quick access to track command"""
    metrics_collector.track_command(command)


def track_error(error_type: str, handler: str):
    """Quick access to track error"""
    errors_total.labels(error_type=error_type, handler=handler).inc()


def track_payment(status: str, payment_method: str):
    """Quick access to track payment"""
    metrics_collector.track_payment(status, payment_method)


def track_admin_action(action: str, admin_role: str):
    """Quick access to track admin action"""
    metrics_collector.track_admin_action(action, admin_role)
