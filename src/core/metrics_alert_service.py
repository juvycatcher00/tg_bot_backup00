#!/usr/bin/env python3
"""
Сервис алертов для метрик
Мониторинг критических показателей и уведомления админов
"""

import asyncio
import logging
from typing import Optional, Dict, List, Any, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
from aiogram import Bot

logger = logging.getLogger(__name__)


class AlertSeverity(Enum):
    """Уровни важности алертов"""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"
    EMERGENCY = "emergency"


class AlertType(Enum):
    """Типы алертов"""
    RATE_LIMIT = "rate_limit"
    DATABASE_POOL = "database_pool"
    MEMORY = "memory"
    ERROR_RATE = "error_rate"
    RESPONSE_TIME = "response_time"
    DISK_SPACE = "disk_space"
    KEY_ROTATION = "key_rotation"
    CACHE_HIT_RATE = "cache_hit_rate"


@dataclass
class AlertThreshold:
    """Пороги для алертов"""
    warning: float
    critical: float
    emergency: float
    cooldown_minutes: int = 30  # Минимальный интервал между повторными алертами


@dataclass
class Alert:
    """Алерт"""
    alert_type: AlertType
    severity: AlertSeverity
    message: str
    value: float
    threshold: float
    timestamp: datetime = field(default_factory=datetime.now)
    metadata: Dict[str, Any] = field(default_factory=dict)


class MetricsAlertService:
    """
    Сервис мониторинга метрик и отправки алертов

    Функции:
    - Мониторинг критических метрик
    - Автоматические уведомления админов
    - Cooldown для предотвращения спама
    - История алертов
    """

    def __init__(
        self,
        bot: Optional[Bot] = None,
        admin_chat_ids: Optional[List[int]] = None,
        thresholds: Optional[Dict[AlertType, AlertThreshold]] = None
    ):
        """
        Инициализация сервиса алертов

        Args:
            bot: Экземпляр бота для отправки уведомлений
            admin_chat_ids: Список ID чатов для уведомлений
            thresholds: Пороги для различных типов метрик
        """
        self.bot = bot
        self.admin_chat_ids = admin_chat_ids or []

        # Пороги по умолчанию
        self.thresholds = thresholds or self._get_default_thresholds()

        # История алертов для cooldown
        self.alert_history: Dict[str, datetime] = {}

        # Статистика
        self.stats = {
            'total_alerts': 0,
            'alerts_by_type': {},
            'alerts_by_severity': {},
            'last_alert_time': None
        }

        # Флаги
        self.running = False
        self.monitoring_task = None

        # Callbacks для кастомных действий
        self.alert_callbacks: Dict[AlertType, List[Callable]] = {}

        logger.info("📊 Metrics Alert Service initialized")

    def _get_default_thresholds(self) -> Dict[AlertType, AlertThreshold]:
        """Получить пороги по умолчанию"""
        return {
            AlertType.RATE_LIMIT: AlertThreshold(
                warning=50.0,    # 50% блокировок
                critical=75.0,   # 75% блокировок
                emergency=90.0,  # 90% блокировок
                cooldown_minutes=15
            ),
            AlertType.DATABASE_POOL: AlertThreshold(
                warning=70.0,    # 70% утилизация
                critical=85.0,   # 85% утилизация
                emergency=95.0,  # 95% утилизация
                cooldown_minutes=10
            ),
            AlertType.MEMORY: AlertThreshold(
                warning=75.0,    # 75% памяти
                critical=85.0,   # 85% памяти
                emergency=95.0,  # 95% памяти
                cooldown_minutes=15
            ),
            AlertType.ERROR_RATE: AlertThreshold(
                warning=5.0,     # 5% ошибок
                critical=10.0,   # 10% ошибок
                emergency=20.0,  # 20% ошибок
                cooldown_minutes=5
            ),
            AlertType.RESPONSE_TIME: AlertThreshold(
                warning=1000.0,   # 1 секунда
                critical=3000.0,  # 3 секунды
                emergency=5000.0, # 5 секунд
                cooldown_minutes=10
            ),
            AlertType.CACHE_HIT_RATE: AlertThreshold(
                warning=50.0,    # Ниже 50%
                critical=30.0,   # Ниже 30%
                emergency=10.0,  # Ниже 10%
                cooldown_minutes=20
            ),
            AlertType.DISK_SPACE: AlertThreshold(
                warning=80.0,    # 80% заполнено
                critical=90.0,   # 90% заполнено
                emergency=95.0,  # 95% заполнено
                cooldown_minutes=60
            )
        }

    async def start(self):
        """Запустить сервис мониторинга"""
        if self.running:
            logger.warning("Metrics alert service already running")
            return

        self.running = True
        logger.info("🚀 Starting metrics alert service...")

        # Запускаем фоновую задачу мониторинга
        self.monitoring_task = asyncio.create_task(self._monitoring_loop())
        logger.info("✅ Metrics alert service started")

    async def stop(self):
        """Остановить сервис"""
        self.running = False
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass
        logger.info("🛑 Metrics alert service stopped")

    async def _monitoring_loop(self):
        """Основной цикл мониторинга"""
        while self.running:
            try:
                # Проверяем метрики каждую минуту
                await asyncio.sleep(60)
                await self.check_all_metrics()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                await asyncio.sleep(60)

    async def check_all_metrics(self):
        """Проверить все метрики"""
        # Здесь вызываются проверки всех метрик
        # Каждая проверка должна вызывать check_metric() если нужен алерт
        pass  # Реализация в интеграции с конкретными метриками

    async def check_metric(
        self,
        alert_type: AlertType,
        current_value: float,
        metric_name: str,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Проверить метрику и отправить алерт если нужно

        Args:
            alert_type: Тип алерта
            current_value: Текущее значение метрики
            metric_name: Название метрики
            metadata: Дополнительные данные
        """
        threshold = self.thresholds.get(alert_type)
        if not threshold:
            return

        # Определяем severity
        severity = None
        threshold_value = 0

        if current_value >= threshold.emergency:
            severity = AlertSeverity.EMERGENCY
            threshold_value = threshold.emergency
        elif current_value >= threshold.critical:
            severity = AlertSeverity.CRITICAL
            threshold_value = threshold.critical
        elif current_value >= threshold.warning:
            severity = AlertSeverity.WARNING
            threshold_value = threshold.warning

        if severity:
            # Проверяем cooldown
            if self._is_in_cooldown(alert_type, threshold.cooldown_minutes):
                logger.debug(f"Alert {alert_type.value} in cooldown, skipping")
                return

            # Создаем алерт
            alert = Alert(
                alert_type=alert_type,
                severity=severity,
                message=self._format_alert_message(metric_name, current_value, threshold_value, severity),
                value=current_value,
                threshold=threshold_value,
                metadata=metadata or {}
            )

            # Отправляем алерт
            await self._send_alert(alert)

            # Обновляем историю
            self._update_alert_history(alert_type)

    def _is_in_cooldown(self, alert_type: AlertType, cooldown_minutes: int) -> bool:
        """
        Проверить находится ли алерт в cooldown

        Args:
            alert_type: Тип алерта
            cooldown_minutes: Минуты cooldown

        Returns:
            True если в cooldown
        """
        key = alert_type.value
        if key not in self.alert_history:
            return False

        last_alert = self.alert_history[key]
        time_passed = datetime.now() - last_alert

        return time_passed < timedelta(minutes=cooldown_minutes)

    def _update_alert_history(self, alert_type: AlertType):
        """Обновить историю алертов"""
        self.alert_history[alert_type.value] = datetime.now()
        self.stats['total_alerts'] += 1
        self.stats['last_alert_time'] = datetime.now().isoformat()

        # Статистика по типам
        type_key = alert_type.value
        self.stats['alerts_by_type'][type_key] = self.stats['alerts_by_type'].get(type_key, 0) + 1

    def _format_alert_message(
        self,
        metric_name: str,
        current_value: float,
        threshold: float,
        severity: AlertSeverity
    ) -> str:
        """Форматировать сообщение алерта"""
        emoji = {
            AlertSeverity.INFO: "ℹ️",
            AlertSeverity.WARNING: "⚠️",
            AlertSeverity.CRITICAL: "🔴",
            AlertSeverity.EMERGENCY: "🚨"
        }

        return (
            f"{emoji[severity]} <b>{severity.value.upper()} Alert</b>\n\n"
            f"<b>Metric:</b> {metric_name}\n"
            f"<b>Current value:</b> {current_value:.2f}\n"
            f"<b>Threshold:</b> {threshold:.2f}\n"
            f"<b>Time:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

    async def _send_alert(self, alert: Alert):
        """
        Отправить алерт админам

        Args:
            alert: Алерт для отправки
        """
        try:
            logger.warning(f"📢 Alert: {alert.alert_type.value} - {alert.severity.value}")

            # Отправляем в Telegram если настроен бот
            if self.bot and self.admin_chat_ids:
                for chat_id in self.admin_chat_ids:
                    try:
                        await self.bot.send_message(
                            chat_id=chat_id,
                            text=alert.message,
                            parse_mode="HTML"
                        )
                        logger.info(f"✅ Alert sent to admin {chat_id}")
                    except Exception as e:
                        logger.error(f"Failed to send alert to {chat_id}: {e}")

            # Выполняем кастомные callbacks
            callbacks = self.alert_callbacks.get(alert.alert_type, [])
            for callback in callbacks:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(alert)
                    else:
                        callback(alert)
                except Exception as e:
                    logger.error(f"Error in alert callback: {e}")

        except Exception as e:
            logger.error(f"Error sending alert: {e}")

    def register_callback(self, alert_type: AlertType, callback: Callable):
        """
        Зарегистрировать callback для типа алерта

        Args:
            alert_type: Тип алерта
            callback: Функция callback
        """
        if alert_type not in self.alert_callbacks:
            self.alert_callbacks[alert_type] = []

        self.alert_callbacks[alert_type].append(callback)
        logger.info(f"✅ Registered callback for {alert_type.value}")

    def get_statistics(self) -> Dict[str, Any]:
        """
        Получить статистику алертов

        Returns:
            Словарь со статистикой
        """
        return {
            **self.stats,
            'active_thresholds': len(self.thresholds),
            'admin_chat_ids': self.admin_chat_ids,
            'running': self.running
        }


# Глобальный экземпляр
metrics_alert_service: Optional[MetricsAlertService] = None


async def initialize_metrics_alerts(
    bot: Optional[Bot] = None,
    admin_chat_ids: Optional[List[int]] = None,
    custom_thresholds: Optional[Dict[AlertType, AlertThreshold]] = None
) -> MetricsAlertService:
    """
    Инициализировать сервис алертов

    Args:
        bot: Экземпляр бота
        admin_chat_ids: Список ID админов
        custom_thresholds: Кастомные пороги

    Returns:
        Экземпляр MetricsAlertService
    """
    global metrics_alert_service

    metrics_alert_service = MetricsAlertService(
        bot=bot,
        admin_chat_ids=admin_chat_ids,
        thresholds=custom_thresholds
    )

    await metrics_alert_service.start()

    logger.info("✅ Metrics alert service initialized and started")
    return metrics_alert_service


def get_metrics_alert_service() -> Optional[MetricsAlertService]:
    """Получить экземпляр сервиса алертов"""
    return metrics_alert_service


# Вспомогательные функции для быстрых проверок
async def check_rate_limit_metric(blocked_requests: int, total_requests: int):
    """Проверить метрику rate limiting"""
    service = get_metrics_alert_service()
    if not service or total_requests == 0:
        return

    block_rate = (blocked_requests / total_requests) * 100
    await service.check_metric(
        AlertType.RATE_LIMIT,
        block_rate,
        "Rate Limit Block Rate",
        {"blocked": blocked_requests, "total": total_requests}
    )


async def check_database_pool_metric(active_connections: int, max_connections: int):
    """Проверить метрику database pool"""
    service = get_metrics_alert_service()
    if not service or max_connections == 0:
        return

    utilization = (active_connections / max_connections) * 100
    await service.check_metric(
        AlertType.DATABASE_POOL,
        utilization,
        "Database Pool Utilization",
        {"active": active_connections, "max": max_connections}
    )


async def check_memory_metric(used_mb: float, total_mb: float):
    """Проверить метрику памяти"""
    service = get_metrics_alert_service()
    if not service or total_mb == 0:
        return

    usage = (used_mb / total_mb) * 100
    await service.check_metric(
        AlertType.MEMORY,
        usage,
        "Memory Usage",
        {"used_mb": used_mb, "total_mb": total_mb}
    )


async def check_cache_hit_rate_metric(hits: int, total: int):
    """Проверить метрику cache hit rate"""
    service = get_metrics_alert_service()
    if not service or total == 0:
        return

    hit_rate = (hits / total) * 100
    await service.check_metric(
        AlertType.CACHE_HIT_RATE,
        100 - hit_rate,  # Инвертируем для алерта (чем ниже hit rate, тем хуже)
        "Cache Hit Rate",
        {"hits": hits, "misses": total - hits, "total": total}
    )
