#!/usr/bin/env python3
"""
Batch операции для массовой обработки данных с оптимизацией производительности
"""

import asyncio
from typing import List, Dict, Any, Optional, Callable, TypeVar, Union, Tuple
from datetime import datetime
import asyncpg
from redis_pool_config import get_redis_client
import redis.asyncio as redis
import logging
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)

T = TypeVar('T')

class BatchOperationType(Enum):
    """Типы batch операций"""
    INSERT = "insert"
    UPDATE = "update"
    DELETE = "delete"
    UPSERT = "upsert"

@dataclass
class BatchResult:
    """Результат выполнения batch операции"""
    success_count: int = 0
    error_count: int = 0
    errors: List[Dict[str, Any]] = None
    execution_time_ms: float = 0
    processed_items: List[Any] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.processed_items is None:
            self.processed_items = []

class BatchProcessor:
    """Процессор для batch операций"""

    def __init__(self, db_pool: asyncpg.Pool, redis_client: Optional[redis.Redis] = None):
        self.db_pool = db_pool
        self.redis_client = redis_client
        self.default_batch_size = 1000
        self.max_concurrent_batches = 5

    async def batch_insert_users(self, users: List[Dict[str, Any]],
                                 batch_size: Optional[int] = None) -> BatchResult:
        """
        Массовая вставка пользователей

        Args:
            users: Список словарей с данными пользователей
            batch_size: Размер батча
        """
        batch_size = batch_size or self.default_batch_size
        result = BatchResult()
        start_time = asyncio.get_event_loop().time()

        try:
            async with self.db_pool.acquire() as conn:
                # Подготавливаем данные для вставки
                values = []
                for user in users:
                    values.append((
                        user['telegram_id'],
                        user.get('username'),
                        user.get('nickname'),
                        user.get('lang', 'ru'),
                        user.get('subscription_id'),
                        user.get('beats_left', 0),
                        user.get('loops_left', 0),
                        user.get('created_at', datetime.now())
                    ))

                # Выполняем batch insert
                query = """
                    INSERT INTO users (
                        telegram_id, username, nickname, lang,
                        subscription_id, beats_left, loops_left, created_at
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    ON CONFLICT (telegram_id) DO NOTHING
                    RETURNING telegram_id
                """

                # Разбиваем на батчи
                for i in range(0, len(values), batch_size):
                    batch = values[i:i + batch_size]

                    # Используем executemany для эффективной вставки
                    inserted = await conn.executemany(query, batch)

                    # Подсчитываем результаты
                    count = len([r for r in inserted.split('\n') if r])
                    result.success_count += count
                    result.processed_items.extend([v[0] for v in batch])

                # Очищаем кэш для новых пользователей
                if self.redis_client:
                    await self._invalidate_user_cache(result.processed_items)

        except Exception as e:
            logger.error(f"Batch insert users error: {e}")
            result.errors.append({'error': str(e), 'operation': 'batch_insert_users'})
            result.error_count = len(users) - result.success_count

        result.execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        return result

    async def batch_update_subscriptions(self, updates: List[Dict[str, Any]],
                                        batch_size: Optional[int] = None) -> BatchResult:
        """
        Массовое обновление подписок

        Args:
            updates: Список обновлений [{user_id, subscription_id, end_date}, ...]
        """
        batch_size = batch_size or self.default_batch_size
        result = BatchResult()
        start_time = asyncio.get_event_loop().time()

        try:
            async with self.db_pool.acquire() as conn:
                # Используем транзакцию для консистентности
                async with conn.transaction():
                    query = """
                        UPDATE users
                        SET subscription_id = $2,
                            subscription_end_date = $3,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE telegram_id = $1
                        RETURNING telegram_id
                    """

                    for i in range(0, len(updates), batch_size):
                        batch = updates[i:i + batch_size]

                        # Подготавливаем значения
                        values = [
                            (u['user_id'], u['subscription_id'], u.get('end_date'))
                            for u in batch
                        ]

                        # Выполняем batch update
                        for value in values:
                            try:
                                updated = await conn.fetchval(query, *value)
                                if updated:
                                    result.success_count += 1
                                    result.processed_items.append(updated)
                            except Exception as e:
                                result.error_count += 1
                                result.errors.append({
                                    'user_id': value[0],
                                    'error': str(e)
                                })

                # Инвалидируем кэш
                if self.redis_client and result.processed_items:
                    await self._invalidate_user_cache(result.processed_items)

        except Exception as e:
            logger.error(f"Batch update subscriptions error: {e}")
            result.errors.append({'error': str(e), 'operation': 'batch_update_subscriptions'})

        result.execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        return result

    async def batch_reset_limits(self, user_ids: Optional[List[int]] = None) -> BatchResult:
        """
        Массовый сброс лимитов пользователей

        Args:
            user_ids: Список ID пользователей (если None - сбросить всем)
        """
        result = BatchResult()
        start_time = asyncio.get_event_loop().time()

        try:
            async with self.db_pool.acquire() as conn:
                if user_ids:
                    # Сброс для конкретных пользователей
                    query = """
                        UPDATE users u
                        SET beats_left = COALESCE(s.beats_limit, 0),
                            loops_left = COALESCE(s.loops_limit, 0),
                            updated_at = CURRENT_TIMESTAMP
                        FROM subscriptions s
                        WHERE u.subscription_id = s.id
                        AND u.telegram_id = ANY($1::bigint[])
                        RETURNING u.telegram_id
                    """
                    updated = await conn.fetch(query, user_ids)
                else:
                    # Сброс для всех пользователей
                    query = """
                        UPDATE users u
                        SET beats_left = COALESCE(s.beats_limit, 0),
                            loops_left = COALESCE(s.loops_limit, 0),
                            updated_at = CURRENT_TIMESTAMP
                        FROM subscriptions s
                        WHERE u.subscription_id = s.id
                        RETURNING u.telegram_id
                    """
                    updated = await conn.fetch(query)

                result.success_count = len(updated)
                result.processed_items = [row['telegram_id'] for row in updated]

                # Инвалидируем кэш
                if self.redis_client and result.processed_items:
                    await self._invalidate_user_cache(result.processed_items)

        except Exception as e:
            logger.error(f"Batch reset limits error: {e}")
            result.errors.append({'error': str(e), 'operation': 'batch_reset_limits'})
            result.error_count = len(user_ids) if user_ids else 0

        result.execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        return result

    async def batch_send_notifications(self, notifications: List[Dict[str, Any]],
                                      batch_size: int = 30) -> BatchResult:
        """
        Массовая отправка уведомлений

        Args:
            notifications: Список уведомлений [{user_id, message, ...}, ...]
            batch_size: Размер батча (ограничение Telegram API - 30/сек)
        """
        result = BatchResult()
        start_time = asyncio.get_event_loop().time()

        # Разбиваем на батчи с учетом rate limit Telegram
        for i in range(0, len(notifications), batch_size):
            batch = notifications[i:i + batch_size]

            # Создаем задачи для параллельной отправки
            tasks = []
            for notification in batch:
                task = self._send_single_notification(notification)
                tasks.append(task)

            # Выполняем батч параллельно
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Обрабатываем результаты
            for idx, res in enumerate(results):
                if isinstance(res, Exception):
                    result.error_count += 1
                    result.errors.append({
                        'user_id': batch[idx]['user_id'],
                        'error': str(res)
                    })
                else:
                    result.success_count += 1
                    result.processed_items.append(batch[idx]['user_id'])

            # Пауза между батчами для соблюдения rate limit
            if i + batch_size < len(notifications):
                await asyncio.sleep(1)

        result.execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        return result

    async def batch_process_payments(self, payments: List[Dict[str, Any]]) -> BatchResult:
        """
        Массовая обработка платежей

        Args:
            payments: Список платежей для обработки
        """
        result = BatchResult()
        start_time = asyncio.get_event_loop().time()

        try:
            async with self.db_pool.acquire() as conn:
                async with conn.transaction():
                    for payment in payments:
                        try:
                            # Обновляем статус платежа
                            await conn.execute("""
                                UPDATE payments
                                SET status = $2,
                                    processed_at = CURRENT_TIMESTAMP
                                WHERE id = $1
                            """, payment['id'], payment['status'])

                            # Если платеж успешный, обновляем подписку
                            if payment['status'] == 'completed':
                                await conn.execute("""
                                    UPDATE users
                                    SET subscription_id = $2,
                                        subscription_end_date = $3
                                    WHERE telegram_id = $1
                                """, payment['user_id'], payment['subscription_id'],
                                   payment.get('end_date'))

                            result.success_count += 1
                            result.processed_items.append(payment['id'])

                        except Exception as e:
                            result.error_count += 1
                            result.errors.append({
                                'payment_id': payment['id'],
                                'error': str(e)
                            })

        except Exception as e:
            logger.error(f"Batch process payments error: {e}")
            result.errors.append({'error': str(e), 'operation': 'batch_process_payments'})

        result.execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        return result

    async def batch_cache_warmup(self, data_types: List[str]) -> BatchResult:
        """
        Прогрев кэша для указанных типов данных

        Args:
            data_types: Список типов данных для прогрева
        """
        result = BatchResult()
        start_time = asyncio.get_event_loop().time()

        if not self.redis_client:
            result.errors.append({'error': 'Redis client not available'})
            return result

        try:
            for data_type in data_types:
                if data_type == 'users':
                    # Загружаем активных пользователей
                    async with self.db_pool.acquire() as conn:
                        users = await conn.fetch("""
                            SELECT * FROM users
                            WHERE last_activity > CURRENT_DATE - INTERVAL '7 days'
                            LIMIT 1000
                        """)

                        # Сохраняем в кэш
                        pipe = self.redis_client.pipeline()
                        for user in users:
                            key = f"user:{user['telegram_id']}"
                            pipe.setex(key, 600, str(dict(user)))

                        await pipe.execute()
                        result.success_count += len(users)

                elif data_type == 'subscriptions':
                    # Загружаем все подписки
                    async with self.db_pool.acquire() as conn:
                        subs = await conn.fetch("SELECT * FROM subscriptions")

                        pipe = self.redis_client.pipeline()
                        for sub in subs:
                            key = f"subscription:{sub['id']}"
                            pipe.setex(key, 3600, str(dict(sub)))

                        await pipe.execute()
                        result.success_count += len(subs)

        except Exception as e:
            logger.error(f"Cache warmup error: {e}")
            result.errors.append({'error': str(e)})

        result.execution_time_ms = (asyncio.get_event_loop().time() - start_time) * 1000
        return result

    async def _invalidate_user_cache(self, user_ids: List[int]):
        """Инвалидация кэша пользователей"""
        if not self.redis_client or not user_ids:
            return

        try:
            pipe = self.redis_client.pipeline()
            for user_id in user_ids:
                pipe.delete(f"user:{user_id}")
            await pipe.execute()
        except Exception as e:
            logger.error(f"Cache invalidation error: {e}")

    async def _send_single_notification(self, notification: Dict[str, Any]):
        """Отправка одного уведомления (заглушка)"""
        # Здесь должна быть реальная отправка через bot.send_message
        await asyncio.sleep(0.01)  # Имитация отправки
        return True

# Вспомогательные функции для быстрого доступа
async def batch_insert_users(db_pool: asyncpg.Pool, users: List[Dict[str, Any]]) -> BatchResult:
    """Быстрая массовая вставка пользователей"""
    processor = BatchProcessor(db_pool)
    return await processor.batch_insert_users(users)

async def batch_reset_all_limits(db_pool: asyncpg.Pool) -> BatchResult:
    """Быстрый сброс всех лимитов"""
    processor = BatchProcessor(db_pool)
    return await processor.batch_reset_limits()

async def batch_update_subscriptions(db_pool: asyncpg.Pool,
                                    updates: List[Dict[str, Any]]) -> BatchResult:
    """Быстрое массовое обновление подписок"""
    processor = BatchProcessor(db_pool)
    return await processor.batch_update_subscriptions(updates)