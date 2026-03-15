"""
Сервис автоматической инвалидации кэша при изменениях в БД
Использует PostgreSQL NOTIFY/LISTEN для мгновенного обновления кэша

ВАЖНО: LISTEN/NOTIFY не работает через PgBouncer в transaction pooling mode!
Этот сервис создает прямое соединение с PostgreSQL (порт 5432), минуя PgBouncer.
"""
import asyncio
import asyncpg
import json
import logging
from typing import Optional

from config import config
from unified_cache_system import UnifiedCacheSystem

logger = logging.getLogger(__name__)


class CacheInvalidationService:
    """Автоматическая инвалидация кэша при изменениях в БД

    При изменении данных в таблице subscriptions PostgreSQL триггер отправляет
    NOTIFY уведомление, этот сервис получает его и автоматически очищает кэш.

    Преимущества:
    - Мгновенное обновление (0 задержка)
    - Нет нагрузки на БД
    - Автоматически работает для всех изменений
    - Не нужно помнить очищать кэш вручную
    """

    def __init__(self):
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._connection = None
        self.cache = UnifiedCacheSystem()

    async def start(self):
        """Запустить listener"""
        if self._running:
            logger.warning("Cache invalidation service already running")
            return

        self._running = True
        self._task = asyncio.create_task(self._listen_loop())
        logger.info("🔔 Cache invalidation service started - listening for DB changes")

    async def stop(self):
        """Остановить listener"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        # Закрываем соединение с БД
        if self._connection:
            try:
                await self._connection.remove_listener('subscription_changes', self._handle_notification)
                await self._connection.close()
                logger.info("Direct PostgreSQL connection closed")
            except Exception as e:
                logger.error(f"Error closing connection: {e}")

        logger.info("Cache invalidation service stopped")

    async def _listen_loop(self):
        """Основной цикл прослушивания уведомлений

        ВАЖНО: Создаем прямое соединение с PostgreSQL (минуя PgBouncer),
        так как LISTEN/NOTIFY не работает через connection pooler.
        """
        while self._running:
            try:
                # Создаем ПРЯМОЕ соединение с PostgreSQL (порт 5432, НЕ через PgBouncer)
                logger.info("Connecting directly to PostgreSQL for LISTEN (bypassing PgBouncer)...")

                self._connection = await asyncpg.connect(
                    host=config.DB_HOST,
                    port=5432,  # ПРЯМОЕ подключение к PostgreSQL, НЕ через PgBouncer (6432)
                    user=config.DB_USER,
                    password=config.DB_PASSWORD,
                    database=config.DB_NAME
                )

                logger.info(f"✅ Direct PostgreSQL connection established ({config.DB_HOST}:5432)")

                # Подписываемся на канал уведомлений
                await self._connection.add_listener('subscription_changes', self._handle_notification)

                logger.info("✅ Listening for subscription changes on PostgreSQL channel 'subscription_changes'")

                # Держим соединение открытым пока сервис запущен
                while self._running:
                    await asyncio.sleep(1)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cache invalidation listener: {e}", exc_info=True)
                logger.info("Retrying in 10 seconds...")
                await asyncio.sleep(10)  # Retry after 10 seconds

    async def _handle_notification(self, connection, pid, channel, payload):
        """
        Обработчик уведомлений об изменениях

        Args:
            connection: PostgreSQL connection
            pid: Process ID отправителя
            channel: Канал уведомления ('subscription_changes')
            payload: JSON данные о изменении
        """
        try:
            # Парсим JSON payload
            data = json.loads(payload)
            subscription_id = data.get('subscription_id')
            subscription_name = data.get('subscription_name')
            operation = data.get('operation')  # INSERT, UPDATE, DELETE

            logger.info(f"🔔 Subscription {operation}: ID={subscription_id}, Name={subscription_name}")

            # Очищаем кэш для измененной подписки
            await self._invalidate_subscription_cache(subscription_id)

            # Также очищаем список всех подписок (так как он тоже изменился)
            await self._invalidate_subscriptions_list()

            logger.info(f"✅ Cache invalidated for subscription ID={subscription_id}")

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in notification payload: {e}")
        except Exception as e:
            logger.error(f"Error handling notification: {e}", exc_info=True)

    async def _invalidate_subscription_cache(self, subscription_id: int):
        """
        Очистить кэш для конкретной подписки

        Очищает все варианты ключей кэша:
        - subscription:N
        - subscription:list:* (списки подписок для разных языков)

        Args:
            subscription_id: ID подписки
        """
        try:
            # 1. Очищаем кэш конкретной подписки
            await self.cache.delete("subscription", subscription_id)

            # 2. Очищаем кэш с неактивными подписками (если есть)
            await self.cache.delete("subscription", subscription_id, inactive=False)
            await self.cache.delete("subscription", subscription_id, inactive=True)

            logger.debug(f"Invalidated cache for subscription ID={subscription_id}")

        except Exception as e:
            logger.error(f"Error invalidating cache for subscription {subscription_id}: {e}")

    async def _invalidate_subscriptions_list(self):
        """
        Очистить кэш списка подписок

        Очищает списки для всех языков:
        - subscriptions:list:ru
        - subscriptions:list:en
        - и т.д.
        """
        try:
            # Используем invalidate_pattern для очистки всех списков подписок
            deleted_count = await self.cache.invalidate_pattern("subscriptions:list:")

            logger.debug(f"Invalidated {deleted_count} subscription list cache entries")

        except Exception as e:
            logger.error(f"Error invalidating subscriptions list cache: {e}")


# Глобальный экземпляр
cache_invalidation_service = CacheInvalidationService()
