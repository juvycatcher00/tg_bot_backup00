"""
Сервис для экспорта метрик бота в Prometheus

Этот модуль предоставляет метрики для мониторинга работы Telegram бота.
"""

from prometheus_client import Counter, Gauge, Histogram, Info, start_http_server
import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class BotMetrics:
    """Класс для управления метриками бота"""

    def __init__(self, port: int = 8000):
        """
        Инициализация метрик

        Args:
            port: Порт для HTTP сервера метрик (по умолчанию 8000)
        """
        self.port = port
        self._server_started = False

        # ============================================
        # МЕТРИКИ СООБЩЕНИЙ
        # ============================================

        # Счетчик обработанных сообщений
        self.messages_total = Counter(
            'bot_messages_total',
            'Total number of messages processed',
            ['message_type', 'status']  # type: text, photo, document, etc. | status: success, error
        )

        # Счетчик команд
        self.commands_total = Counter(
            'bot_commands_total',
            'Total number of commands processed',
            ['command', 'status']  # command: /start, /help, etc.
        )

        # ============================================
        # МЕТРИКИ ПОЛЬЗОВАТЕЛЕЙ
        # ============================================

        # Общее количество пользователей
        self.users_total = Gauge(
            'bot_users_total',
            'Total number of users in database'
        )

        # Активные пользователи (за последние 24 часа)
        self.active_users = Gauge(
            'bot_active_users',
            'Number of active users in last 24 hours'
        )

        # Новые пользователи
        self.new_users_total = Counter(
            'bot_new_users_total',
            'Total number of new registered users'
        )

        # Пользователи по подпискам
        self.users_by_subscription = Gauge(
            'bot_users_by_subscription',
            'Number of users by subscription type',
            ['subscription_type']  # FREE, PRO, PREMIUM, UNLIMITED
        )

        # ============================================
        # МЕТРИКИ КОНТЕНТА
        # ============================================

        # Отправленные биты
        self.beats_sent = Counter(
            'bot_beats_sent_total',
            'Total number of beats sent to users',
            ['artist', 'status']  # artist name, status: success, error
        )

        # Отправленные лупы
        self.loops_sent = Counter(
            'bot_loops_sent_total',
            'Total number of loops sent to users',
            ['producer', 'status']
        )

        # ============================================
        # МЕТРИКИ ПЛАТЕЖЕЙ
        # ============================================

        # Количество платежей
        self.payments_total = Counter(
            'bot_payments_total',
            'Total number of payments',
            ['subscription_type', 'status']  # status: pending, completed, failed
        )

        # Сумма платежей
        self.payments_amount = Counter(
            'bot_payments_amount_total',
            'Total payment amount',
            ['currency', 'subscription_type']  # USD, RUB, XTR
        )

        # ============================================
        # МЕТРИКИ ПРОИЗВОДИТЕЛЬНОСТИ
        # ============================================

        # Время обработки запросов
        self.request_duration = Histogram(
            'bot_request_duration_seconds',
            'Time spent processing requests',
            ['handler'],  # название обработчика
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0]
        )

        # Время обработки команд
        self.command_duration = Histogram(
            'bot_command_duration_seconds',
            'Time spent processing commands',
            ['command'],
            buckets=[0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0]
        )

        # ============================================
        # МЕТРИКИ ОШИБОК
        # ============================================

        # Счетчик ошибок
        self.errors_total = Counter(
            'bot_errors_total',
            'Total number of errors',
            ['error_type', 'handler']  # error_type: database, telegram_api, file_not_found, etc.
        )

        # ============================================
        # МЕТРИКИ БАЗЫ ДАННЫХ
        # ============================================

        # Количество запросов к БД
        self.db_queries_total = Counter(
            'bot_db_queries_total',
            'Total number of database queries',
            ['operation', 'table']  # operation: SELECT, INSERT, UPDATE, DELETE
        )

        # Время выполнения запросов к БД
        self.db_query_duration = Histogram(
            'bot_db_query_duration_seconds',
            'Database query execution time',
            ['operation', 'table'],
            buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0]
        )

        # ============================================
        # МЕТРИКИ КЭША
        # ============================================

        # Попадания в кэш
        self.cache_hits = Counter(
            'bot_cache_hits_total',
            'Total number of cache hits',
            ['cache_key_prefix']
        )

        # Промахи кэша
        self.cache_misses = Counter(
            'bot_cache_misses_total',
            'Total number of cache misses',
            ['cache_key_prefix']
        )

        # ============================================
        # ИНФОРМАЦИЯ О БОТЕ
        # ============================================

        # Информация о версии бота
        self.bot_info = Info(
            'bot',
            'Information about the bot'
        )

    def start_metrics_server(self):
        """Запуск HTTP сервера для экспорта метрик"""
        if not self._server_started:
            try:
                start_http_server(self.port)
                self._server_started = True
                logger.info(f"✅ Metrics server started on port {self.port}")
                logger.info(f"📊 Metrics available at http://localhost:{self.port}/metrics")
            except Exception as e:
                logger.error(f"❌ Failed to start metrics server: {e}")

    def set_bot_info(self, version: str, python_version: str, start_time: float):
        """
        Установить информацию о боте

        Args:
            version: Версия бота
            python_version: Версия Python
            start_time: Время запуска (timestamp)
        """
        self.bot_info.info({
            'version': version,
            'python_version': python_version,
            'start_time': str(start_time)
        })

    # ============================================
    # УДОБНЫЕ МЕТОДЫ ДЛЯ ИСПОЛЬЗОВАНИЯ
    # ============================================

    def track_message(self, message_type: str, status: str = 'success'):
        """Отследить обработку сообщения"""
        self.messages_total.labels(message_type=message_type, status=status).inc()

    def track_command(self, command: str, status: str = 'success', duration: Optional[float] = None):
        """Отследить выполнение команды"""
        self.commands_total.labels(command=command, status=status).inc()
        if duration:
            self.command_duration.labels(command=command).observe(duration)

    def track_new_user(self):
        """Отследить регистрацию нового пользователя"""
        self.new_users_total.inc()

    def update_user_stats(self, total_users: int, active_users: int):
        """Обновить статистику пользователей"""
        self.users_total.set(total_users)
        self.active_users.set(active_users)

    def update_subscription_stats(self, subscription_counts: dict):
        """
        Обновить статистику подписок

        Args:
            subscription_counts: Словарь {subscription_type: count}
        """
        for sub_type, count in subscription_counts.items():
            self.users_by_subscription.labels(subscription_type=sub_type).set(count)

    def track_beat_sent(self, artist: str, status: str = 'success'):
        """Отследить отправку бита"""
        self.beats_sent.labels(artist=artist, status=status).inc()

    def track_loop_sent(self, producer: str, status: str = 'success'):
        """Отследить отправку лупа"""
        self.loops_sent.labels(producer=producer, status=status).inc()

    def track_payment(self, subscription_type: str, amount: float, currency: str, status: str = 'completed'):
        """Отследить платеж"""
        self.payments_total.labels(subscription_type=subscription_type, status=status).inc()
        self.payments_amount.labels(currency=currency, subscription_type=subscription_type).inc(amount)

    def track_error(self, error_type: str, handler: str = 'unknown'):
        """Отследить ошибку"""
        self.errors_total.labels(error_type=error_type, handler=handler).inc()

    def track_db_query(self, operation: str, table: str, duration: float):
        """Отследить запрос к БД"""
        self.db_queries_total.labels(operation=operation, table=table).inc()
        self.db_query_duration.labels(operation=operation, table=table).observe(duration)

    def track_cache_access(self, key_prefix: str, hit: bool):
        """Отследить обращение к кэшу"""
        if hit:
            self.cache_hits.labels(cache_key_prefix=key_prefix).inc()
        else:
            self.cache_misses.labels(cache_key_prefix=key_prefix).inc()


# Глобальный экземпляр метрик
metrics = BotMetrics()


# Декоратор для автоматического отслеживания времени выполнения
def track_time(metric_name: str, label_values: dict = None):
    """
    Декоратор для отслеживания времени выполнения функции

    Args:
        metric_name: Название метрики ('request' или 'command')
        label_values: Значения лейблов
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = await func(*args, **kwargs)
                duration = time.time() - start_time

                if metric_name == 'request':
                    handler = label_values.get('handler', func.__name__) if label_values else func.__name__
                    metrics.request_duration.labels(handler=handler).observe(duration)
                elif metric_name == 'command':
                    command = label_values.get('command', func.__name__) if label_values else func.__name__
                    metrics.command_duration.labels(command=command).observe(duration)

                return result
            except Exception as e:
                duration = time.time() - start_time
                logger.error(f"Error in {func.__name__}: {e}")
                raise
        return wrapper
    return decorator
