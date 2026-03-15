#!/usr/bin/env python3
"""
Prometheus метрики для мониторинга Telegram бота
"""

from prometheus_client import Counter, Histogram, Gauge, start_http_server, Info
from prometheus_client.core import CollectorRegistry
import time
import asyncio
from typing import Dict, Any, Optional
from functools import wraps
from logger import get_logger
from config import config

logger = get_logger("prometheus_metrics")

class BotMetrics:
    """Класс для сбора и экспорта метрик бота"""
    
    def __init__(self):
        # Создаем собственный registry
        self.registry = CollectorRegistry()
        
        # Общие метрики бота
        self.bot_info = Info(
            'telegram_bot_info',
            'Information about the Telegram bot',
            registry=self.registry
        )
        
        # Метрики сообщений
        self.messages_total = Counter(
            'telegram_bot_messages_total',
            'Total number of messages processed',
            ['type', 'status'],
            registry=self.registry
        )
        
        self.message_processing_time = Histogram(
            'telegram_bot_message_processing_seconds',
            'Time spent processing messages',
            ['handler_type'],
            buckets=(0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0),
            registry=self.registry
        )
        
        # Метрики базы данных
        self.db_connections_active = Gauge(
            'telegram_bot_db_connections_active',
            'Number of active database connections',
            registry=self.registry
        )
        
        self.db_connections_total = Gauge(
            'telegram_bot_db_connections_total',
            'Total number of database connections in pool',
            registry=self.registry
        )
        
        self.db_query_duration = Histogram(
            'telegram_bot_db_query_duration_seconds',
            'Database query duration',
            ['operation'],
            buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 2.0),
            registry=self.registry
        )
        
        self.db_errors_total = Counter(
            'telegram_bot_db_errors_total',
            'Total number of database errors',
            ['error_type'],
            registry=self.registry
        )
        
        # Метрики кэширования
        self.cache_hits_total = Counter(
            'telegram_bot_cache_hits_total',
            'Total number of cache hits',
            ['cache_type'],
            registry=self.registry
        )
        
        self.cache_misses_total = Counter(
            'telegram_bot_cache_misses_total',
            'Total number of cache misses',
            ['cache_type'],
            registry=self.registry
        )
        
        self.cache_size = Gauge(
            'telegram_bot_cache_size_bytes',
            'Cache size in bytes',
            ['cache_type'],
            registry=self.registry
        )
        
        # Метрики пользователей
        self.active_users = Gauge(
            'telegram_bot_active_users',
            'Number of active users',
            registry=self.registry
        )
        
        self.user_sessions_duration = Histogram(
            'telegram_bot_user_session_duration_seconds',
            'User session duration',
            buckets=(1, 5, 10, 30, 60, 300, 600, 1800),
            registry=self.registry
        )
        
        # Метрики производительности
        self.concurrent_requests = Gauge(
            'telegram_bot_concurrent_requests',
            'Number of concurrent requests being processed',
            registry=self.registry
        )
        
        self.request_rate = Counter(
            'telegram_bot_requests_per_second',
            'Number of requests per second',
            registry=self.registry
        )
        
        # Метрики ошибок
        self.errors_total = Counter(
            'telegram_bot_errors_total',
            'Total number of errors',
            ['error_type', 'handler'],
            registry=self.registry
        )
        
        # Метрики системы
        self.memory_usage = Gauge(
            'telegram_bot_memory_usage_bytes',
            'Memory usage in bytes',
            registry=self.registry
        )
        
        self.cpu_usage = Gauge(
            'telegram_bot_cpu_usage_percent',
            'CPU usage percentage',
            registry=self.registry
        )
        
        # HTTP сервер для метрик
        self.http_server = None
        
    def set_bot_info(self, version: str, start_time: str):
        """Установка информации о боте"""
        self.bot_info.info({
            'version': version,
            'start_time': start_time,
            'python_version': '3.13'
        })
    
    def record_message(self, message_type: str, status: str = 'success'):
        """Запись метрики сообщения"""
        self.messages_total.labels(type=message_type, status=status).inc()
    
    def record_db_query(self, operation: str, duration: float, error: Optional[str] = None):
        """Запись метрики запроса к БД"""
        self.db_query_duration.labels(operation=operation).observe(duration)
        if error:
            self.db_errors_total.labels(error_type=error).inc()
    
    def record_cache_hit(self, cache_type: str):
        """Запись попадания в кэш"""
        self.cache_hits_total.labels(cache_type=cache_type).inc()
    
    def record_cache_miss(self, cache_type: str):
        """Запись промаха кэша"""
        self.cache_misses_total.labels(cache_type=cache_type).inc()
    
    def update_cache_size(self, cache_type: str, size_bytes: int):
        """Обновление размера кэша"""
        self.cache_size.labels(cache_type=cache_type).set(size_bytes)
    
    def update_db_connections(self, active: int, total: int):
        """Обновление информации о подключениях к БД"""
        self.db_connections_active.set(active)
        self.db_connections_total.set(total)
    
    def update_active_users(self, count: int):
        """Обновление количества активных пользователей"""
        self.active_users.set(count)
    
    def record_error(self, error_type: str, handler: str):
        """Запись ошибки"""
        self.errors_total.labels(error_type=error_type, handler=handler).inc()
    
    def update_system_metrics(self, memory_bytes: int, cpu_percent: float):
        """Обновление системных метрик"""
        self.memory_usage.set(memory_bytes)
        self.cpu_usage.set(cpu_percent)
    
    def start_concurrent_request(self):
        """Начало обработки запроса"""
        self.concurrent_requests.inc()
        self.request_rate.inc()
    
    def end_concurrent_request(self):
        """Завершение обработки запроса"""
        self.concurrent_requests.dec()
    
    async def start_metrics_server(self, port: int = 8082):
        """Запуск HTTP сервера для метрик"""
        try:
            self.http_server = start_http_server(port, registry=self.registry)
            logger.info(f"📊 Prometheus metrics server started on port {port}")
            logger.info(f"📊 Metrics available at http://localhost:{port}/metrics")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to start metrics server: {e}")
            return False
    
    def stop_metrics_server(self):
        """Остановка HTTP сервера"""
        if self.http_server:
            self.http_server.shutdown()
            logger.info("📊 Prometheus metrics server stopped")

# Глобальный экземпляр метрик
bot_metrics = BotMetrics()

def measure_time(metric_name: str):
    """Декоратор для измерения времени выполнения"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()
            bot_metrics.start_concurrent_request()
            try:
                result = await func(*args, **kwargs)
                bot_metrics.message_processing_time.labels(handler_type=metric_name).observe(time.time() - start_time)
                return result
            except Exception as e:
                bot_metrics.record_error(type(e).__name__, func.__name__)
                raise
            finally:
                bot_metrics.end_concurrent_request()
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start_time = time.time()
            bot_metrics.start_concurrent_request()
            try:
                result = func(*args, **kwargs)
                bot_metrics.message_processing_time.labels(handler_type=metric_name).observe(time.time() - start_time)
                return result
            except Exception as e:
                bot_metrics.record_error(type(e).__name__, func.__name__)
                raise
            finally:
                bot_metrics.end_concurrent_request()
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    return decorator

def measure_db_query(operation: str):
    """Декоратор для измерения запросов к БД"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                bot_metrics.record_db_query(operation, time.time() - start_time)
                return result
            except Exception as e:
                bot_metrics.record_db_query(operation, time.time() - start_time, type(e).__name__)
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                bot_metrics.record_db_query(operation, time.time() - start_time)
                return result
            except Exception as e:
                bot_metrics.record_db_query(operation, time.time() - start_time, type(e).__name__)
                raise
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    return decorator

async def start_system_metrics_collection():
    """Запуск сбора системных метрик"""
    import psutil
    
    async def collect_metrics():
        while True:
            try:
                # Системные метрики
                memory = psutil.virtual_memory()
                cpu = psutil.cpu_percent(interval=1)
                
                bot_metrics.update_system_metrics(memory.used, cpu)
                
                # Можно добавить другие метрики здесь
                await asyncio.sleep(30)  # Собираем каждые 30 секунд
            except Exception as e:
                logger.error(f"Error collecting system metrics: {e}")
                await asyncio.sleep(60)
    
    asyncio.create_task(collect_metrics())
    logger.info("📊 System metrics collection started")

async def initialize_monitoring():
    """Инициализация системы мониторинга"""
    if config.METRICS_ENABLED:
        # Устанавливаем информацию о боте
        bot_metrics.set_bot_info("1.0.0", time.strftime("%Y-%m-%d %H:%M:%S"))
        
        # Запускаем сервер метрик
        success = await bot_metrics.start_metrics_server(config.METRICS_PORT)
        
        if success:
            # Запускаем сбор системных метрик
            await start_system_metrics_collection()
            logger.info("✅ Monitoring system initialized successfully")
        else:
            logger.error("❌ Failed to initialize monitoring system")
    else:
        logger.info("📊 Monitoring disabled in configuration")
