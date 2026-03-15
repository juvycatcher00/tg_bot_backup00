"""
Автоматический сборщик метрик из базы данных

Периодически обновляет метрики, которые зависят от состояния БД:
- Users by subscription
- Payment statistics
- Content delivery statistics
"""
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

from database_init import get_database
from src.services.bot_metrics import metrics

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Автоматический сборщик метрик из БД"""

    def __init__(self, update_interval: int = 60):
        """
        Args:
            update_interval: Интервал обновления в секундах (по умолчанию 60)
        """
        self.update_interval = update_interval
        self._task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self):
        """Запустить автоматический сбор метрик"""
        if self._running:
            logger.warning("Metrics collector already running")
            return

        self._running = True
        self._task = asyncio.create_task(self._collect_loop())
        logger.info(f"✅ Metrics collector started (interval: {self.update_interval}s)")

    async def stop(self):
        """Остановить сбор метрик"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Metrics collector stopped")

    async def _collect_loop(self):
        """Основной цикл сбора метрик"""
        while self._running:
            try:
                await self._collect_all_metrics()
                await asyncio.sleep(self.update_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error collecting metrics: {e}", exc_info=True)
                await asyncio.sleep(self.update_interval)

    async def _collect_all_metrics(self):
        """Собрать все метрики"""
        try:
            db = await get_database()

            # 0. User statistics (total and active)
            await self._collect_user_stats(db)

            # 1. Users by subscription
            await self._collect_users_by_subscription(db)

            # 2. Payment statistics
            await self._collect_payment_stats(db)

            # 3. Content delivery stats (last hour)
            await self._collect_content_delivery_stats(db)

        except Exception as e:
            logger.error(f"Failed to collect metrics: {e}")

    async def _collect_user_stats(self, db):
        """Собрать общую статистику пользователей"""
        try:
            async with db.pool.acquire() as conn:
                # Общее количество пользователей
                total_users = await conn.fetchval("SELECT COUNT(*) FROM users")

                # Активные пользователи за последние 24 часа
                active_users = await conn.fetchval("""
                    SELECT COUNT(*)
                    FROM users
                    WHERE last_activity_at > NOW() - INTERVAL '24 hours'
                """)

                # Обновляем метрики
                metrics.update_user_stats(total_users or 0, active_users or 0)

                logger.debug(f"📊 Updated user stats: total={total_users}, active_24h={active_users}")

        except Exception as e:
            logger.error(f"Failed to collect user stats: {e}", exc_info=True)

    async def _collect_users_by_subscription(self, db):
        """Собрать статистику пользователей по подпискам"""
        try:
            async with db.pool.acquire() as conn:
                # 1. Получаем список всех активных подписок
                all_subscriptions = await conn.fetch(
                    "SELECT name FROM subscriptions WHERE is_active = TRUE"
                )

                # 2. Получаем актуальное количество пользователей по подпискам
                query = """
                    SELECT
                        COALESCE(s.name, 'no_subscription') as subscription_name,
                        COUNT(u.id) as user_count
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    GROUP BY s.name
                """
                current_counts = await conn.fetch(query)

                # 3. Создаем словарь с текущими значениями
                counts_dict = {row['subscription_name']: row['user_count'] for row in current_counts}

                # 4. Обновляем метрики для ВСЕХ подписок (устанавливаем 0 если пользователей нет)
                # Это гарантирует, что старые подписки будут обнулены
                for sub in all_subscriptions:
                    subscription_name = sub['name']
                    user_count = counts_dict.get(subscription_name, 0)

                    metrics.users_by_subscription.labels(
                        subscription_type=subscription_name
                    ).set(user_count)

                # 5. Также обрабатываем пользователей без подписки
                no_sub_count = counts_dict.get('no_subscription', 0)
                metrics.users_by_subscription.labels(
                    subscription_type='no_subscription'
                ).set(no_sub_count)

                logger.debug(f"📊 Updated users_by_subscription: {len(all_subscriptions) + 1} subscription types")

        except Exception as e:
            logger.error(f"Failed to collect users_by_subscription: {e}", exc_info=True)

    async def _collect_payment_stats(self, db):
        """Инициализировать метрики платежей, чтобы они отображались в Prometheus"""
        try:
            # Инициализируем метрики нулевыми значениями для всех подписок
            # Это нужно, чтобы метрики появились в Prometheus даже если нет платежей
            subscriptions_query = "SELECT id, name FROM subscriptions WHERE is_active = TRUE"

            async with db.pool.acquire() as conn:
                subscriptions = await conn.fetch(subscriptions_query)

                # Инициализируем метрики для каждой подписки
                # Это создаст метрики со значением 0 в Prometheus
                for sub in subscriptions:
                    subscription_name = sub['name']

                    # Инициализируем счетчики (создаем labels, значение = 0)
                    # Counter нельзя устанавливать, только увеличивать
                    # Но вызов .labels() создаст метрику со значением 0
                    metrics.payments_total.labels(
                        subscription_type=subscription_name,
                        status='completed'
                    )

                    metrics.payments_total.labels(
                        subscription_type=subscription_name,
                        status='pending'
                    )

                    metrics.payments_total.labels(
                        subscription_type=subscription_name,
                        status='failed'
                    )

                    metrics.payments_amount.labels(
                        currency='XTR',
                        subscription_type=subscription_name
                    )

                logger.debug(f"📊 Initialized payment metrics for {len(subscriptions)} subscription types")

        except Exception as e:
            logger.error(f"Failed to initialize payment metrics: {e}", exc_info=True)

    async def _collect_content_delivery_stats(self, db):
        """Собрать статистику доставки контента за последний час"""
        try:
            # Запрос для подсчета отправленных битов и лупов за последний час
            one_hour_ago = datetime.now() - timedelta(hours=1)

            # Это упрощенный пример. В реальности нужна таблица для логирования отправок
            # Если такой таблицы нет, метрики будут обновляться только при реальных отправках

            # Для демонстрации просто логируем
            logger.debug("📊 Content delivery stats collected")

        except Exception as e:
            logger.error(f"Failed to collect content delivery stats: {e}")


# Глобальный экземпляр
_metrics_collector: Optional[MetricsCollector] = None


async def start_metrics_collector(update_interval: int = 60):
    """
    Запустить автоматический сборщик метрик

    Args:
        update_interval: Интервал обновления в секундах
    """
    global _metrics_collector

    if _metrics_collector is None:
        _metrics_collector = MetricsCollector(update_interval)

    await _metrics_collector.start()


async def stop_metrics_collector():
    """Остановить сборщик метрик"""
    global _metrics_collector

    if _metrics_collector:
        await _metrics_collector.stop()


def get_metrics_collector() -> Optional[MetricsCollector]:
    """Получить экземпляр сборщика метрик"""
    return _metrics_collector
