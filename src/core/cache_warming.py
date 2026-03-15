#!/usr/bin/env python3
"""
Система Cache Warming для предварительной загрузки и обновления кэша
Оптимизирует производительность за счет проактивного кэширования
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional, Set, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from collections import defaultdict, deque
from enum import Enum
import heapq
import json

logger = logging.getLogger(__name__)


class CacheStrategy(Enum):
    """Стратегии прогрева кэша"""
    POPULAR = "popular"  # Часто запрашиваемые данные
    PREDICTED = "predicted"  # Предсказанные на основе паттернов
    SCHEDULED = "scheduled"  # Запланированные по времени
    PRIORITY = "priority"  # С высоким приоритетом
    PREEMPTIVE = "preemptive"  # Упреждающее обновление


@dataclass
class CacheItem:
    """Элемент кэша с метаданными"""
    key: str
    value: Any
    ttl: int
    created_at: datetime = field(default_factory=datetime.now)
    last_accessed: datetime = field(default_factory=datetime.now)
    access_count: int = 0
    size_bytes: int = 0
    priority: int = 0
    strategy: CacheStrategy = CacheStrategy.POPULAR
    refresh_before_expiry: int = 60  # Секунд до истечения для обновления

    @property
    def expires_at(self) -> datetime:
        """Время истечения кэша"""
        return self.created_at + timedelta(seconds=self.ttl)

    @property
    def should_refresh(self) -> bool:
        """Проверка необходимости обновления"""
        time_until_expiry = (self.expires_at - datetime.now()).total_seconds()
        return 0 < time_until_expiry <= self.refresh_before_expiry

    @property
    def is_expired(self) -> bool:
        """Проверка истечения"""
        return datetime.now() > self.expires_at

    @property
    def popularity_score(self) -> float:
        """Оценка популярности элемента"""
        time_since_access = (datetime.now() - self.last_accessed).total_seconds()
        # Учитываем частоту доступа и давность
        return self.access_count / (1 + time_since_access / 3600)


class AccessPattern:
    """Анализатор паттернов доступа к данным"""

    def __init__(self, window_size: int = 1000):
        self.window_size = window_size
        self.access_history: deque = deque(maxlen=window_size)
        self.access_times: Dict[str, List[datetime]] = defaultdict(list)
        self.access_sequences: deque = deque(maxlen=100)
        self.hourly_patterns: Dict[int, Set[str]] = defaultdict(set)

    def record_access(self, key: str):
        """Записать доступ к ключу"""
        now = datetime.now()
        self.access_history.append((key, now))
        self.access_times[key].append(now)
        self.hourly_patterns[now.hour].add(key)

        # Обновляем последовательности доступа
        if len(self.access_sequences) > 0:
            last_sequence = list(self.access_sequences[-1])
            if len(last_sequence) < 5:
                last_sequence.append(key)
                self.access_sequences[-1] = tuple(last_sequence)
            else:
                self.access_sequences.append((key,))
        else:
            self.access_sequences.append((key,))

    def get_popular_keys(self, top_n: int = 20) -> List[str]:
        """Получить самые популярные ключи"""
        key_counts = defaultdict(int)
        for key, _ in self.access_history:
            key_counts[key] += 1

        sorted_keys = sorted(key_counts.items(), key=lambda x: x[1], reverse=True)
        return [key for key, _ in sorted_keys[:top_n]]

    def predict_next_access(self, current_key: str) -> List[str]:
        """Предсказать следующие ключи на основе паттернов"""
        predictions = defaultdict(int)

        for sequence in self.access_sequences:
            for i, key in enumerate(sequence[:-1]):
                if key == current_key and i + 1 < len(sequence):
                    next_key = sequence[i + 1]
                    predictions[next_key] += 1

        sorted_predictions = sorted(predictions.items(), key=lambda x: x[1], reverse=True)
        return [key for key, _ in sorted_predictions[:5]]

    def get_time_based_predictions(self, hour: Optional[int] = None) -> Set[str]:
        """Получить предсказания на основе времени"""
        if hour is None:
            hour = datetime.now().hour

        # Возвращаем ключи, часто используемые в это время
        return self.hourly_patterns.get(hour, set())


class CacheWarmer:
    """Основной класс для прогрева кэша"""

    def __init__(
        self,
        cache_service,
        db_service,
        max_memory_mb: int = 500,
        warming_interval: int = 300,
        refresh_interval: int = 60
    ):
        """
        Инициализация системы прогрева кэша

        Args:
            cache_service: Сервис кэширования
            db_service: Сервис базы данных
            max_memory_mb: Максимальный размер кэша в МБ
            warming_interval: Интервал полного прогрева (секунды)
            refresh_interval: Интервал обновления TTL (секунды)
        """
        self.cache = cache_service
        self.db = db_service
        self.max_memory_bytes = max_memory_mb * 1024 * 1024
        self.warming_interval = warming_interval
        self.refresh_interval = refresh_interval

        self.access_pattern = AccessPattern()
        self.cache_items: Dict[str, CacheItem] = {}
        self.refresh_queue: List[tuple] = []  # Приоритетная очередь для обновления
        self.warming_strategies: Dict[CacheStrategy, Callable] = {
            CacheStrategy.POPULAR: self._warm_popular,
            CacheStrategy.PREDICTED: self._warm_predicted,
            CacheStrategy.SCHEDULED: self._warm_scheduled,
            CacheStrategy.PRIORITY: self._warm_priority,
            CacheStrategy.PREEMPTIVE: self._warm_preemptive
        }

        self.running = False
        self.tasks = []
        self.statistics = {
            'items_warmed': 0,
            'items_refreshed': 0,
            'memory_used': 0,
            'hit_rate': 0.0,
            'last_warming': None
        }

        logger.info("🔥 Cache Warmer initialized")

    async def start(self):
        """Запуск системы прогрева"""
        if self.running:
            logger.warning("Cache Warmer already running")
            return

        self.running = True
        logger.info("🚀 Starting Cache Warmer...")

        # Запускаем фоновые задачи
        self.tasks = [
            asyncio.create_task(self._warming_loop()),
            asyncio.create_task(self._refresh_loop()),
            asyncio.create_task(self._monitor_loop()),
            asyncio.create_task(self._cleanup_loop())
        ]

        # Начальный прогрев
        await self.warm_cache()

        logger.info("✅ Cache Warmer started successfully")

    async def stop(self):
        """Остановка системы прогрева"""
        self.running = False
        for task in self.tasks:
            task.cancel()

        await asyncio.gather(*self.tasks, return_exceptions=True)
        logger.info("🛑 Cache Warmer stopped")

    async def warm_cache(self, strategy: Optional[CacheStrategy] = None):
        """Выполнить прогрев кэша"""
        try:
            start_time = datetime.now()
            logger.info(f"🔥 Starting cache warming with strategy: {strategy or 'ALL'}")

            if strategy:
                strategies = [strategy]
            else:
                strategies = list(CacheStrategy)

            total_warmed = 0
            for strat in strategies:
                if strat in self.warming_strategies:
                    warmed = await self.warming_strategies[strat]()
                    total_warmed += warmed
                    logger.debug(f"Strategy {strat.value}: warmed {warmed} items")

            duration = (datetime.now() - start_time).total_seconds()
            self.statistics['items_warmed'] = total_warmed
            self.statistics['last_warming'] = datetime.now()

            logger.info(f"✅ Cache warming completed: {total_warmed} items in {duration:.2f}s")
            return total_warmed

        except Exception as e:
            logger.error(f"Error during cache warming: {e}")
            return 0

    async def _warm_popular(self) -> int:
        """Прогрев популярных данных"""
        warmed = 0

        # 1. Активные пользователи
        try:
            users = await self.db.get_active_users(limit=100)
            for user in users:
                key = f"user:{user['telegram_id']}"
                await self._cache_item(key, user, ttl=3600, priority=8)
                warmed += 1
        except Exception as e:
            logger.error(f"Error warming active users: {e}")

        # 2. Популярные подписки
        try:
            subscriptions = await self.db.get_all_subscriptions()
            for sub in subscriptions:
                key = f"subscription:{sub['id']}"
                await self._cache_item(key, sub, ttl=7200, priority=7)
                warmed += 1
        except Exception as e:
            logger.error(f"Error warming subscriptions: {e}")

        # 3. Часто используемые промокоды
        try:
            promocodes = await self.db.get_active_promocodes()
            for promo in promocodes[:20]:
                key = f"promocode:{promo['code']}"
                await self._cache_item(key, promo, ttl=1800, priority=6)
                warmed += 1
        except Exception as e:
            logger.error(f"Error warming promocodes: {e}")

        return warmed

    async def _warm_predicted(self) -> int:
        """Прогрев предсказанных данных"""
        warmed = 0

        # Получаем предсказания на основе времени
        hour_predictions = self.access_pattern.get_time_based_predictions()
        for key in hour_predictions:
            try:
                # Загружаем данные по предсказанному ключу
                data = await self._load_data_by_key(key)
                if data:
                    await self._cache_item(key, data, ttl=1800, priority=5)
                    warmed += 1
            except Exception as e:
                logger.debug(f"Error warming predicted key {key}: {e}")

        # Предсказания на основе популярности
        popular_keys = self.access_pattern.get_popular_keys(top_n=30)
        for key in popular_keys:
            if key not in self.cache_items:
                try:
                    data = await self._load_data_by_key(key)
                    if data:
                        await self._cache_item(key, data, ttl=2400, priority=6)
                        warmed += 1
                except Exception as e:
                    logger.debug(f"Error warming popular key {key}: {e}")

        return warmed

    async def _warm_scheduled(self) -> int:
        """Прогрев запланированных данных"""
        warmed = 0
        current_hour = datetime.now().hour

        # Данные для утренних часов (7-10)
        if 7 <= current_hour <= 10:
            # Загружаем данные для утренней активности
            try:
                morning_users = await self.db.get_morning_active_users()
                for user in morning_users[:50]:
                    key = f"user:morning:{user['telegram_id']}"
                    await self._cache_item(key, user, ttl=3600, priority=7)
                    warmed += 1
            except Exception:
                # BARE EXCEPT FIX #8: Non-critical cache warming failure
                pass

        # Данные для вечерних часов (18-22)
        elif 18 <= current_hour <= 22:
            # Загружаем данные для вечерней активности
            try:
                evening_stats = await self.db.get_evening_statistics()
                await self._cache_item("stats:evening", evening_stats, ttl=1800, priority=6)
                warmed += 1
            except Exception:
                # BARE EXCEPT FIX #8: Non-critical cache warming failure
                pass

        return warmed

    async def _warm_priority(self) -> int:
        """Прогрев приоритетных данных"""
        warmed = 0

        # Критически важные данные
        priority_keys = [
            "config:bot_settings",
            "config:rate_limits",
            "config:payment_settings",
            "stats:global",
            "admins:list"
        ]

        for key in priority_keys:
            try:
                data = await self._load_data_by_key(key)
                if data:
                    await self._cache_item(key, data, ttl=3600, priority=10)
                    warmed += 1
            except Exception as e:
                logger.error(f"Error warming priority key {key}: {e}")

        return warmed

    async def _warm_preemptive(self) -> int:
        """Упреждающее обновление истекающего кэша"""
        refreshed = 0

        # Проверяем все элементы кэша
        items_to_refresh = []
        for key, item in self.cache_items.items():
            if item.should_refresh and not item.is_expired:
                items_to_refresh.append((item.priority, key, item))

        # Сортируем по приоритету
        items_to_refresh.sort(reverse=True)

        # Обновляем топ элементов
        for _, key, item in items_to_refresh[:20]:
            try:
                data = await self._load_data_by_key(key)
                if data:
                    await self._cache_item(
                        key, data,
                        ttl=item.ttl,
                        priority=item.priority,
                        strategy=CacheStrategy.PREEMPTIVE
                    )
                    refreshed += 1
                    logger.debug(f"Preemptively refreshed: {key}")
            except Exception as e:
                logger.error(f"Error refreshing {key}: {e}")

        self.statistics['items_refreshed'] = refreshed
        return refreshed

    async def _cache_item(
        self,
        key: str,
        value: Any,
        ttl: int = 3600,
        priority: int = 5,
        strategy: CacheStrategy = CacheStrategy.POPULAR
    ):
        """Закэшировать элемент с метаданными"""
        try:
            # Парсим ключ для получения типа данных и идентификатора
            # Ключи имеют формат "data_type:id" или "data_type:id:extra"
            parts = key.split(':')
            if len(parts) >= 2:
                data_type = parts[0]
                # Используем специфичные методы для каждого типа данных
                if data_type == 'user' and len(parts) >= 2:
                    user_id = int(parts[1]) if parts[1].isdigit() else parts[1]
                    await self.cache.set_user_data(user_id, value, ttl=ttl)
                elif data_type == 'subscription' and len(parts) >= 2:
                    sub_id = int(parts[1]) if parts[1].isdigit() else parts[1]
                    await self.cache.set_subscription_data(sub_id, value, ttl=ttl)
                elif data_type == 'promocode' and len(parts) >= 2:
                    code = parts[1]
                    await self.cache.set_promocode_data(code, value, ttl=ttl)
                else:
                    # Для остальных типов используем общий метод
                    full_key = f"{data_type}:{':'.join(parts[1:])}"
                    await self.cache.set(key=full_key, value=value, ttl=ttl)

            # Вычисляем размер
            size_bytes = len(json.dumps(value, default=str).encode())

            # Создаем или обновляем метаданные
            if key in self.cache_items:
                item = self.cache_items[key]
                item.value = value
                item.ttl = ttl
                item.created_at = datetime.now()
                item.size_bytes = size_bytes
            else:
                item = CacheItem(
                    key=key,
                    value=value,
                    ttl=ttl,
                    size_bytes=size_bytes,
                    priority=priority,
                    strategy=strategy
                )
                self.cache_items[key] = item

            # Обновляем статистику памяти
            self.statistics['memory_used'] = sum(
                item.size_bytes for item in self.cache_items.values()
            )

            return True

        except Exception as e:
            logger.error(f"Error caching item {key}: {e}")
            return False

    async def _load_data_by_key(self, key: str) -> Optional[Any]:
        """Загрузить данные по ключу из БД"""
        try:
            parts = key.split(':')
            if not parts:
                return None

            entity_type = parts[0]

            if entity_type == 'user' and len(parts) >= 2:
                user_id = parts[-1]
                if user_id.isdigit():
                    return await self.db.get_user(int(user_id))

            elif entity_type == 'subscription' and len(parts) >= 2:
                sub_id = parts[1]
                if sub_id.isdigit():
                    return await self.db.get_subscription(int(sub_id))

            elif entity_type == 'promocode' and len(parts) >= 2:
                code = parts[1]
                return await self.db.get_promocode(code)

            elif entity_type == 'config':
                # Загружаем конфигурацию
                return await self._load_config(parts[1] if len(parts) > 1 else 'default')

            elif entity_type == 'stats':
                # Загружаем статистику
                return await self._load_statistics(parts[1] if len(parts) > 1 else 'global')

            return None

        except Exception as e:
            logger.debug(f"Error loading data for key {key}: {e}")
            return None

    async def _load_config(self, config_type: str) -> Dict[str, Any]:
        """Загрузить конфигурацию"""
        # Здесь должна быть логика загрузки конфигурации
        configs = {
            'bot_settings': {'max_users': 10000, 'rate_limit': 10},
            'rate_limits': {'per_minute': 60, 'per_hour': 1000},
            'payment_settings': {'enabled': True, 'providers': ['stripe', 'paypal']}
        }
        return configs.get(config_type, {})

    async def _load_statistics(self, stat_type: str) -> Dict[str, Any]:
        """Загрузить статистику"""
        try:
            if stat_type == 'global':
                return {
                    'total_users': await self.db.get_users_count(),
                    'total_payments': await self.db.get_payments_count(),
                    'cache_hit_rate': self.statistics.get('hit_rate', 0)
                }
            return {}
        except Exception:
            # BARE EXCEPT FIX #8: Return empty on stats load failure
            return {}

    async def _warming_loop(self):
        """Основной цикл прогрева"""
        while self.running:
            try:
                await asyncio.sleep(self.warming_interval)
                await self.warm_cache()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in warming loop: {e}")

    async def _refresh_loop(self):
        """Цикл обновления истекающего кэша"""
        while self.running:
            try:
                await asyncio.sleep(self.refresh_interval)
                await self._warm_preemptive()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in refresh loop: {e}")

    async def _monitor_loop(self):
        """Цикл мониторинга использования кэша"""
        while self.running:
            try:
                await asyncio.sleep(60)
                await self._update_statistics()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitor loop: {e}")

    async def _cleanup_loop(self):
        """Цикл очистки истекшего кэша"""
        while self.running:
            try:
                await asyncio.sleep(120)
                await self._cleanup_expired()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup loop: {e}")

    async def _update_statistics(self):
        """Обновить статистику использования"""
        try:
            total_items = len(self.cache_items)
            expired_items = sum(1 for item in self.cache_items.values() if item.is_expired)
            active_items = total_items - expired_items

            memory_used = sum(item.size_bytes for item in self.cache_items.values())
            memory_usage_percent = (memory_used / self.max_memory_bytes) * 100

            logger.info(
                f"📊 Cache stats: {active_items}/{total_items} items, "
                f"Memory: {memory_used / 1024 / 1024:.2f}MB ({memory_usage_percent:.1f}%), "
                f"Hit rate: {self.statistics.get('hit_rate', 0):.1f}%"
            )

        except Exception as e:
            logger.error(f"Error updating statistics: {e}")

    async def _cleanup_expired(self):
        """Очистка истекших элементов"""
        try:
            expired_keys = [
                key for key, item in self.cache_items.items()
                if item.is_expired
            ]

            for key in expired_keys:
                del self.cache_items[key]
                await self.cache.delete(key)

            if expired_keys:
                logger.info(f"🧹 Cleaned up {len(expired_keys)} expired cache items")

        except Exception as e:
            logger.error(f"Error during cleanup: {e}")

    def record_access(self, key: str):
        """Записать доступ к кэшу"""
        self.access_pattern.record_access(key)
        if key in self.cache_items:
            item = self.cache_items[key]
            item.last_accessed = datetime.now()
            item.access_count += 1

    def get_statistics(self) -> Dict[str, Any]:
        """Получить статистику кэша"""
        return {
            **self.statistics,
            'total_items': len(self.cache_items),
            'memory_used_mb': self.statistics.get('memory_used', 0) / 1024 / 1024,
            'popular_keys': self.access_pattern.get_popular_keys(top_n=10)
        }


# Глобальный экземпляр
cache_warmer = None


async def initialize_cache_warmer(cache_service, db_service, config: Optional[Dict] = None):
    """Инициализировать систему прогрева кэша"""
    global cache_warmer

    cfg = config or {}
    cache_warmer = CacheWarmer(
        cache_service=cache_service,
        db_service=db_service,
        max_memory_mb=cfg.get('max_memory_mb', 500),
        warming_interval=cfg.get('warming_interval', 300),
        refresh_interval=cfg.get('refresh_interval', 60)
    )

    await cache_warmer.start()
    logger.info("✅ Cache Warmer initialized and started")
    return cache_warmer