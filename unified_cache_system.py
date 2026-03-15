#!/usr/bin/env python3
"""
Унифицированная система кеширования для Telegram бота
Объединяет все системы кеширования в одну эффективную реализацию
"""

import json
import asyncio
import hashlib
import time
import os
from typing import Any, Optional, Dict, List, Union, Callable, Set
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps
from enum import Enum
import redis.asyncio as redis
from redis.asyncio import RedisCluster
try:
    import asyncpg
except ImportError:
    asyncpg = None

class CustomJSONEncoder(json.JSONEncoder):
    """Кастомный JSON encoder для обработки Decimal, datetime и asyncpg Record"""
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        elif isinstance(obj, datetime):
            return obj.isoformat()
        elif asyncpg and isinstance(obj, asyncpg.Record):
            # Для asyncpg Record объектов - конвертируем в dict
            return dict(obj)
        elif hasattr(obj, '_asdict'):
            # Для namedtuple и подобных объектов
            return dict(obj)
        elif hasattr(obj, '__dict__'):
            # Для обычных объектов
            return obj.__dict__
        return super().default(obj)
from logger import get_logger

logger = get_logger("unified_cache")

class CacheLevel(Enum):
    """Уровни кеширования"""
    MEMORY_ONLY = "memory"      # Только в памяти
    REDIS_ONLY = "redis"        # Только в Redis
    MULTI_LEVEL = "multi"       # Многоуровневое (память + Redis)

class CacheStrategy(Enum):
    """Стратегии кеширования"""
    LRU = "lru"                 # Least Recently Used
    TTL = "ttl"                 # Time To Live
    WRITE_THROUGH = "write_through"  # Запись через кеш
    WRITE_BACK = "write_back"   # Отложенная запись

class UnifiedCacheSystem:
    """Унифицированная система кеширования"""

    def __init__(self, redis_client: Optional[redis.Redis] = None):
        self.redis = redis_client
        self.is_initialized = False

        # CONCURRENCY FIX #15: Lock for thread-safe memory cache access
        self._cache_lock = asyncio.Lock()

        # Circuit breaker для Redis
        self.redis_circuit_breaker = {
            'is_open': False,
            'failures': 0,
            'last_failure_time': None,
            'last_success_time': None,
            'threshold': 5,  # Порог открытия circuit breaker
            'recovery_timeout': 30  # Таймаут восстановления в секундах
        }

        # Многоуровневые кеши
        self.memory_cache: Dict[str, Dict[str, Any]] = {}
        self.access_times: Dict[str, float] = {}  # Время последнего доступа для LRU
        self.access_counts: Dict[str, int] = {}   # Счётчик обращений для LFU
        self.entry_sizes: Dict[str, int] = {}     # Размер каждой записи в байтах

        # Конфигурация (оптимизировано для 1000+ пользователей)
        # MEMORY FIX: Added memory size limit to prevent unbounded growth (was up to 250MB)
        self.max_memory_entries = 10000  # Reduced from 50,000 to reasonable limit
        self.max_memory_bytes = 50 * 1024 * 1024  # 50MB limit (was unbounded)
        self._current_memory_bytes = 0  # Track current memory usage
        self.default_ttl = 600  # 10 минут (увеличено с 5 для снижения нагрузки на БД)
        self.cleanup_interval = 60  # 1 минута
        self.lru_check_threshold = 0.8  # Запуск LRU при 80% заполненности
        self.memory_check_threshold = 0.9  # Запуск eviction при 90% памяти
        
        # Статистика
        self.stats = {
            'memory_hits': 0,
            'memory_misses': 0,
            'redis_hits': 0,
            'redis_misses': 0,
            'sets': 0,
            'deletes': 0,
            'evictions': 0,
            'cleanup_runs': 0
        }
        
        # Настройки по типам данных (оптимизированные для 70-80% cache hit rate)
        # UPDATED 2026-01-04: Улучшено кэширование сессий, ролей, рейтингов
        self.cache_configs = {
            'user': {'ttl': 7200, 'level': CacheLevel.MULTI_LEVEL},          # 2 часа - пользовательские данные
            'subscription': {'ttl': 28800, 'level': CacheLevel.MULTI_LEVEL}, # 8 часов - подписки меняются редко
            'promocode': {'ttl': 3600, 'level': CacheLevel.MULTI_LEVEL},     # 1 час - промокоды стабильны
            'payment': {'ttl': 1800, 'level': CacheLevel.MULTI_LEVEL},       # 30 минут (было 5мин MEMORY_ONLY) - платежи не меняются после создания
            'session': {'ttl': 14400, 'level': CacheLevel.MULTI_LEVEL},      # 4 часа MULTI_LEVEL (было REDIS_ONLY) - горячие данные, L1 ускоряет на 40-50%
            'admin': {'ttl': 7200, 'level': CacheLevel.MULTI_LEVEL},         # 2 часа - админ данные стабильны
            'static': {'ttl': 43200, 'level': CacheLevel.MULTI_LEVEL},       # 12 часов - артисты/продюсеры почти не меняются
            'requisites': {'ttl': 86400, 'level': CacheLevel.MULTI_LEVEL},   # 24 часа - реквизиты меняются очень редко
            'statistics': {'ttl': 300, 'level': CacheLevel.MEMORY_ONLY},     # 5 минут - статистика динамична
            'artists': {'ttl': 43200, 'level': CacheLevel.MULTI_LEVEL},      # 12 часов - артисты
            'producers': {'ttl': 43200, 'level': CacheLevel.MULTI_LEVEL},    # 12 часов - продюсеры
            'active_users': {'ttl': 3600, 'level': CacheLevel.MULTI_LEVEL},  # 1 час - активные пользователи
            # NEW: Добавлены новые типы кэша
            'role': {'ttl': 300, 'level': CacheLevel.MULTI_LEVEL},           # 5 минут - роли пользователей (критично для доступа)
            'rating': {'ttl': 300, 'level': CacheLevel.MULTI_LEVEL},         # 5 минут - рейтинги артистов/продюсеров
            'moderator': {'ttl': 600, 'level': CacheLevel.MULTI_LEVEL},      # 10 минут - списки модераторов
        }
        
        # Задача очистки
        self._cleanup_task: Optional[asyncio.Task] = None

    def _is_circuit_open(self) -> bool:
        """Проверить, открыт ли circuit breaker"""
        if not self.redis_circuit_breaker['is_open']:
            return False

        # Проверяем, не пора ли попробовать снова
        if self.redis_circuit_breaker['last_failure_time']:
            elapsed = time.time() - self.redis_circuit_breaker['last_failure_time']
            if elapsed >= self.redis_circuit_breaker['recovery_timeout']:
                logger.info("Пытаемся восстановить Redis соединение")
                self.redis_circuit_breaker['is_open'] = False
                self.redis_circuit_breaker['failures'] = 0
                return False
        return True

    def _record_redis_failure(self):
        """Зарегистрировать ошибку Redis"""
        self.redis_circuit_breaker['failures'] += 1
        self.redis_circuit_breaker['last_failure_time'] = time.time()

        if self.redis_circuit_breaker['failures'] >= self.redis_circuit_breaker['threshold']:
            self.redis_circuit_breaker['is_open'] = True
            logger.warning(
                f"Circuit breaker открыт после {self.redis_circuit_breaker['failures']} ошибок"
            )

    def _record_redis_success(self):
        """Зарегистрировать успешное обращение к Redis"""
        previous_failures = self.redis_circuit_breaker['failures']
        self.redis_circuit_breaker['failures'] = 0
        self.redis_circuit_breaker['is_open'] = False
        self.redis_circuit_breaker['last_success_time'] = time.time()

        if previous_failures > 0:
            logger.info("Redis соединение восстановлено")
    
    async def initialize(self):
        """Инициализация системы кеширования"""
        try:
            # Пытаемся подключиться к Redis
            await self._get_redis()
            
            # Запускаем задачу очистки
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            
            self.is_initialized = True
            logger.info("✅ Унифицированная система кеширования инициализирована")
            return True
            
        except Exception as e:
            logger.warning(f"⚠️ Кеширование инициализировано без Redis: {e}")
            self.is_initialized = True
            return True
    
    async def _get_redis(self) -> Optional[redis.Redis]:
        """Получить Redis подключение с улучшенной обработкой ошибок"""
        # Проверяем circuit breaker
        if self._is_circuit_open():
            return None

        # Проверяем существующее подключение
        if self.redis:
            try:
                await self.redis.ping()
                self._record_redis_success()
                return self.redis
            except Exception:
                # Подключение недоступно, сбрасываем
                self.redis = None

        if self.redis is None:
            max_retries = 3
            base_delay = 1.0
            max_delay = 10.0

            for attempt in range(max_retries):
                try:
                    # Конфигурация подключения из .env для масштабирования
                    redis_cluster_enabled = os.getenv('REDIS_CLUSTER_ENABLED', 'false').lower() == 'true'
                    redis_host = os.getenv('REDIS_HOST', '127.0.0.1')
                    redis_port = int(os.getenv('REDIS_PORT', 6379))
                    redis_db = int(os.getenv('REDIS_DB', 0))
                    redis_max_conn = int(os.getenv('REDIS_MAX_CONNECTIONS', 200))  # Увеличено для 500-700 пользователей
                    redis_socket_timeout = int(os.getenv('REDIS_SOCKET_TIMEOUT', 5))
                    redis_connect_timeout = int(os.getenv('REDIS_SOCKET_CONNECT_TIMEOUT', 5))
                    redis_retry = os.getenv('REDIS_RETRY_ON_TIMEOUT', 'true').lower() == 'true'
                    redis_password = os.getenv('REDIS_PASSWORD')  # Получаем пароль

                    # SECURITY: Require password in production
                    environment = os.getenv('ENVIRONMENT', 'production')
                    if environment == 'production' and not redis_password:
                        raise ValueError(
                            "REDIS_PASSWORD is required in production environment. "
                            "Set REDIS_PASSWORD in your .env file to protect cached user data."
                        )

                    # Проверяем, нужен ли Redis Cluster
                    if redis_cluster_enabled:
                        # Redis Cluster mode - для масштабирования 5000+ пользователей
                        cluster_nodes_str = os.getenv('REDIS_CLUSTER_NODES', '')
                        if not cluster_nodes_str:
                            raise ValueError("REDIS_CLUSTER_NODES required when REDIS_CLUSTER_ENABLED=true")

                        # Парсим ноды: "127.0.0.1:7000,127.0.0.1:7001,..."
                        startup_nodes = []
                        from redis.cluster import ClusterNode
                        for node in cluster_nodes_str.split(','):
                            if ':' in node:
                                host, port = node.strip().split(':')
                                startup_nodes.append(ClusterNode(host, int(port)))

                        self.redis = RedisCluster(
                            startup_nodes=startup_nodes,
                            password=redis_password,
                            decode_responses=True,
                            socket_connect_timeout=redis_connect_timeout,
                            socket_timeout=redis_socket_timeout,
                            max_connections=redis_max_conn,
                            cluster_error_retry_attempts=3,
                            read_from_replicas=True  # Распределяем чтение на реплики
                        )
                        logger.info(f"🔗 Подключение к Redis Cluster ({len(startup_nodes)} нод)")
                    else:
                        # Single Redis instance - стандартный режим
                        self.redis = redis.Redis(
                            host=redis_host,
                            port=redis_port,
                            db=redis_db,
                            password=redis_password,  # Используем пароль (required in production)
                            decode_responses=True,
                            socket_connect_timeout=redis_connect_timeout,
                            socket_timeout=redis_socket_timeout,
                            retry_on_timeout=redis_retry,
                            retry_on_error=[ConnectionError, TimeoutError, OSError],
                            max_connections=redis_max_conn,
                            health_check_interval=30
                        )

                    # Проверяем подключение
                    pong = await self.redis.ping()
                    if pong:
                        # Получаем информацию о сервере
                        try:
                            info = await self.redis.info('server')
                            redis_version = info.get('redis_version', 'неизвестно')
                            if redis_cluster_enabled:
                                logger.info(f"✅ Redis Cluster {redis_version} подключен ({len(startup_nodes)} нод, pool={redis_max_conn})")
                            else:
                                logger.info(f"✅ Redis {redis_version} подключен ({redis_host}:{redis_port}, pool={redis_max_conn})")
                        except Exception:
                            if redis_cluster_enabled:
                                logger.info(f"✅ Redis Cluster подключен ({len(startup_nodes)} нод)")
                            else:
                                logger.info(f"✅ Redis подключение установлено ({redis_host}:{redis_port})")

                        self._record_redis_success()
                        break

                except (ConnectionError, ConnectionRefusedError, TimeoutError, OSError) as e:
                    # Обрабатываем ожидаемые ошибки подключения
                    self._record_redis_failure()
                    self.redis = None

                    if attempt < max_retries - 1:
                        delay = min(base_delay * (2 ** attempt), max_delay)
                        logger.debug(f"Повтор через {delay:.1f}с (попытка {attempt + 2})")
                        await asyncio.sleep(delay)
                    else:
                        if isinstance(e, OSError) and e.errno == 61:
                            logger.info("💾 Redis недоступен (порт закрыт), используем кэш в памяти")
                        else:
                            logger.info(f"💾 Redis недоступен: {type(e).__name__}, используем кэш в памяти")

                except Exception as e:
                    # Неожиданные ошибки
                    logger.warning(f"Критическая ошибка Redis: {type(e).__name__}: {e}")
                    self._record_redis_failure()
                    self.redis = None
                    break

        return self.redis
    
    def _generate_cache_key(self, data_type: str, *args, **kwargs) -> str:
        """Генерация ключа кеша"""
        key_parts = [data_type]
        
        # Добавляем позиционные аргументы
        for arg in args:
            if isinstance(arg, (dict, list)):
                # Хешируем сложные объекты
                key_parts.append(hashlib.md5(
                    json.dumps(arg, sort_keys=True).encode()
                ).hexdigest()[:8])
            else:
                key_parts.append(str(arg))
        
        # Добавляем именованные аргументы
        if kwargs:
            sorted_kwargs = sorted(kwargs.items())
            kwargs_str = "_".join(f"{k}={v}" for k, v in sorted_kwargs)
            key_parts.append(hashlib.md5(kwargs_str.encode()).hexdigest()[:8])
        
        return ":".join(key_parts)
    
    def _get_cache_config(self, data_type: str) -> Dict[str, Any]:
        """Получить конфигурацию кеша для типа данных"""
        return self.cache_configs.get(data_type, {
            'ttl': self.default_ttl,
            'level': CacheLevel.MULTI_LEVEL
        })
    
    async def get(self, data_type: str, *args, **kwargs) -> Optional[Any]:
        """Получить данные из кеша"""
        cache_key = self._generate_cache_key(data_type, *args, **kwargs)
        config = self._get_cache_config(data_type)

        try:
            # Многоуровневое кеширование
            if config['level'] in [CacheLevel.MULTI_LEVEL, CacheLevel.MEMORY_ONLY]:
                # CONCURRENCY FIX #15: Thread-safe memory cache access
                async with self._cache_lock:
                    # Проверяем память первой (быстрее)
                    if cache_key in self.memory_cache:
                        entry = self.memory_cache[cache_key]
                        if entry['expires_at'] > datetime.now():
                            # Обновляем время доступа для LRU и счётчик для LFU
                            self.access_times[cache_key] = time.time()
                            self.access_counts[cache_key] = self.access_counts.get(cache_key, 0) + 1
                            self.stats['memory_hits'] += 1
                            return entry['data']
                        else:
                            # Удаляем просроченную запись
                            del self.memory_cache[cache_key]
                            self.access_times.pop(cache_key, None)
                            self.access_counts.pop(cache_key, None)

                    self.stats['memory_misses'] += 1
            
            # Проверяем Redis
            if config['level'] in [CacheLevel.MULTI_LEVEL, CacheLevel.REDIS_ONLY]:
                redis_client = await self._get_redis()
                if redis_client:
                    try:
                        value = await redis_client.get(cache_key)
                        if value is not None:
                            data = json.loads(value)
                            
                            # Сохраняем в память для будущих обращений
                            if config['level'] == CacheLevel.MULTI_LEVEL:
                                await self._set_memory_cache(cache_key, data, config['ttl'])
                            
                            self.stats['redis_hits'] += 1
                            return data
                    except Exception as e:
                        logger.warning(f"Ошибка чтения из Redis: {e}")
                
                self.stats['redis_misses'] += 1
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка получения из кеша: {e}")
            return None
    
    async def set(self, data_type: str, data: Any, ttl: Optional[int] = None, *args, **kwargs) -> bool:
        """Сохранить данные в кеш"""
        cache_key = self._generate_cache_key(data_type, *args, **kwargs)
        config = self._get_cache_config(data_type)
        ttl = ttl or config['ttl']
        
        try:
            success = False
            
            # Сохраняем в память
            if config['level'] in [CacheLevel.MULTI_LEVEL, CacheLevel.MEMORY_ONLY]:
                success = await self._set_memory_cache(cache_key, data, ttl)
            
            # Сохраняем в Redis
            if config['level'] in [CacheLevel.MULTI_LEVEL, CacheLevel.REDIS_ONLY]:
                redis_success = await self._set_redis_cache(cache_key, data, ttl)
                success = success or redis_success
            
            if success:
                self.stats['sets'] += 1
            
            return success
            
        except Exception as e:
            logger.error(f"Ошибка сохранения в кеш: {e}")
            return False
    
    async def _set_memory_cache(self, key: str, data: Any, ttl: int) -> bool:
        """Сохранить в кеш памяти"""
        try:
            # MEMORY FIX: Calculate entry size before caching
            try:
                serialized = json.dumps(data, ensure_ascii=False, cls=CustomJSONEncoder)
                entry_size = len(serialized.encode('utf-8'))
            except Exception:
                entry_size = 1024  # Default estimate if serialization fails

            # MEMORY FIX: Reject entries larger than 1MB to prevent cache pollution
            max_entry_size = 1 * 1024 * 1024  # 1MB
            if entry_size > max_entry_size:
                logger.warning(f"Cache entry too large ({entry_size / 1024:.1f}KB), skipping: {key[:50]}")
                return False

            # CONCURRENCY FIX #15: Thread-safe memory cache access
            async with self._cache_lock:
                # MEMORY FIX: Check both entry count AND memory size limits
                needs_eviction = (
                    len(self.memory_cache) >= self.max_memory_entries or
                    self._current_memory_bytes + entry_size > self.max_memory_bytes
                )

                if needs_eviction:
                    # Evict until we have room for the new entry
                    await self._evict_until_fits_unlocked(entry_size)

                # If key already exists, subtract old size first
                if key in self.memory_cache:
                    old_size = self.entry_sizes.get(key, 0)
                    self._current_memory_bytes -= old_size

                expires_at = datetime.now() + timedelta(seconds=ttl)
                self.memory_cache[key] = {
                    'data': data,
                    'expires_at': expires_at,
                    'created_at': datetime.now()
                }
                self.access_times[key] = time.time()
                self.access_counts[key] = 1  # Начальное значение счётчика
                self.entry_sizes[key] = entry_size
                self._current_memory_bytes += entry_size

            return True

        except Exception as e:
            logger.error(f"Ошибка сохранения в память: {e}")
            return False

    async def _evict_until_fits_unlocked(self, needed_bytes: int):
        """Evict entries until we have enough room (call with _cache_lock held)"""
        target_bytes = int(self.max_memory_bytes * 0.7)  # Free up to 70% capacity
        target_entries = int(self.max_memory_entries * 0.7)

        while (self._current_memory_bytes + needed_bytes > self.max_memory_bytes or
               len(self.memory_cache) >= self.max_memory_entries):

            if not self.memory_cache:
                break

            # Evict 10% of entries at a time
            evict_count = max(1, len(self.memory_cache) // 10)
            await self._evict_lru_entries_unlocked(evict_count)

            # Safety check to prevent infinite loop
            if (self._current_memory_bytes <= target_bytes and
                len(self.memory_cache) <= target_entries):
                break
    
    async def _set_redis_cache(self, key: str, data: Any, ttl: int) -> bool:
        """Сохранить в Redis кеш с обработкой ошибок"""
        # Проверяем circuit breaker
        if self._is_circuit_open():
            logger.debug("Circuit breaker открыт, пропускаем Redis")
            return False

        try:
            redis_client = await self._get_redis()
            if redis_client:
                serialized_data = json.dumps(data, ensure_ascii=False, cls=CustomJSONEncoder)
                await redis_client.setex(key, ttl, serialized_data)
                self._record_redis_success()
                return True
            return False

        except (ConnectionError, TimeoutError, OSError) as e:
            logger.debug(f"Redis недоступен: {e}")
            self._record_redis_failure()
            return False
        except Exception as e:
            logger.warning(f"Ошибка сохранения в Redis: {e}")
            return False
    
    async def delete(self, data_type: str, *args, **kwargs) -> bool:
        """Удалить данные из кеша"""
        cache_key = self._generate_cache_key(data_type, *args, **kwargs)

        try:
            success = False

            # CONCURRENCY FIX #15: Thread-safe memory cache access
            async with self._cache_lock:
                # Удаляем из памяти
                if cache_key in self.memory_cache:
                    # MEMORY FIX: Track freed memory
                    entry_size = self.entry_sizes.pop(cache_key, 0)
                    self._current_memory_bytes -= entry_size

                    del self.memory_cache[cache_key]
                    self.access_times.pop(cache_key, None)
                    self.access_counts.pop(cache_key, None)
                    success = True

            # Удаляем из Redis
            redis_client = await self._get_redis()
            if redis_client:
                try:
                    deleted = await redis_client.delete(cache_key)
                    success = success or (deleted > 0)
                except Exception as e:
                    logger.warning(f"Ошибка удаления из Redis: {e}")
            
            if success:
                self.stats['deletes'] += 1
            
            return success
            
        except Exception as e:
            logger.error(f"Ошибка удаления из кеша: {e}")
            return False
    
    async def invalidate_pattern(self, pattern: str) -> int:
        """Инвалидация кеша по паттерну"""
        try:
            deleted_count = 0
            freed_bytes = 0

            # CONCURRENCY FIX #15: Thread-safe memory cache access
            async with self._cache_lock:
                # Удаляем из памяти
                keys_to_delete = [key for key in self.memory_cache.keys() if pattern in key]
                for key in keys_to_delete:
                    # MEMORY FIX: Track freed memory
                    entry_size = self.entry_sizes.pop(key, 0)
                    freed_bytes += entry_size
                    self._current_memory_bytes -= entry_size

                    del self.memory_cache[key]
                    self.access_times.pop(key, None)
                    self.access_counts.pop(key, None)
                    deleted_count += 1

            if freed_bytes > 0:
                logger.debug(f"Invalidated pattern '{pattern}': {deleted_count} entries, freed {freed_bytes / 1024:.1f}KB")

            # Удаляем из Redis
            redis_client = await self._get_redis()
            if redis_client:
                try:
                    redis_keys = await redis_client.keys(f"*{pattern}*")
                    if redis_keys:
                        deleted = await redis_client.delete(*redis_keys)
                        deleted_count += deleted
                except Exception as e:
                    logger.warning(f"Ошибка инвалидации Redis: {e}")
            
            if deleted_count > 0:
                logger.info(f"Инвалидировано {deleted_count} записей по паттерну '{pattern}'")
            
            return deleted_count

        except Exception as e:
            logger.error(f"Ошибка инвалидации по паттерну: {e}")
            return 0

    async def clear_all(self) -> bool:
        """Очистить весь кэш (для тестов и maintenance)"""
        try:
            # CONCURRENCY FIX #15: Thread-safe memory cache access
            async with self._cache_lock:
                # MEMORY FIX: Reset memory tracking
                old_memory = self._current_memory_bytes
                self._current_memory_bytes = 0

                # Очистить память
                self.memory_cache.clear()
                self.access_times.clear()
                self.access_counts.clear()
                self.entry_sizes.clear()

                logger.info(f"Cleared all cache, freed {old_memory / 1024 / 1024:.1f}MB")

            # Очистить Redis
            redis_client = await self._get_redis()
            if redis_client:
                try:
                    await redis_client.flushdb()
                except Exception as e:
                    logger.warning(f"Ошибка очистки Redis: {e}")

            # Сбросить статистику
            self.stats = {
                'memory_hits': 0,
                'memory_misses': 0,
                'redis_hits': 0,
                'redis_misses': 0,
                'sets': 0,
                'deletes': 0,
                'evictions': 0,
                'cleanup_runs': 0
            }

            logger.info("✅ Весь кэш очищен")
            return True

        except Exception as e:
            logger.error(f"Ошибка очистки кэша: {e}")
            return False
    
    async def _evict_lru_entries_unlocked(self, count: int = None):
        """Удаление записей по LRU+LFU гибридному алгоритму (вызывать с удерживаемым _cache_lock)

        Использует комбинацию:
        - Частоты обращений (LFU) - записи с малым количеством обращений удаляются первыми
        - Времени последнего доступа (LRU) - при равной частоте удаляются более старые

        ВАЖНО: Этот метод должен вызываться только с удерживаемой блокировкой _cache_lock
        """
        if not count:
            count = max(1, len(self.memory_cache) // 10)  # Удаляем 10%

        # Вычисляем score для каждой записи: низкий score = кандидат на удаление
        # Score = access_count * recency_weight
        now = time.time()
        scores = {}
        for key in self.memory_cache:
            access_count = self.access_counts.get(key, 1)
            last_access = self.access_times.get(key, now)
            # Время с последнего доступа (в часах), минимум 0.1 чтобы избежать деления на 0
            recency_hours = max(0.1, (now - last_access) / 3600)
            # Score: частота / время простоя (чем выше, тем ценнее запись)
            scores[key] = access_count / recency_hours

        # Сортируем по score (низкий score = удаляем первыми)
        sorted_keys = sorted(scores.items(), key=lambda x: x[1])

        # Удаляем записи с наименьшим score
        evicted = 0
        freed_bytes = 0
        for key, score in sorted_keys[:count]:
            # MEMORY FIX: Track freed memory
            entry_size = self.entry_sizes.pop(key, 0)
            freed_bytes += entry_size
            self._current_memory_bytes -= entry_size

            self.memory_cache.pop(key, None)
            self.access_times.pop(key, None)
            self.access_counts.pop(key, None)
            self.stats['evictions'] += 1
            evicted += 1

        if evicted > 0:
            logger.debug(f"Evicted {evicted} entries, freed {freed_bytes / 1024:.1f}KB (LRU+LFU hybrid)")

    async def _evict_lru_entries(self, count: int = None):
        """Удаление записей по LRU+LFU гибридному алгоритму (с блокировкой)"""
        # CONCURRENCY FIX #15: Thread-safe memory cache access
        async with self._cache_lock:
            await self._evict_lru_entries_unlocked(count)
    
    async def _cleanup_loop(self):
        """Цикл очистки просроченных записей"""
        while True:
            try:
                await asyncio.sleep(self.cleanup_interval)
                await self._cleanup_expired()
                self.stats['cleanup_runs'] += 1
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Ошибка в цикле очистки кеша: {e}")
                await asyncio.sleep(5)  # Короткая пауза при ошибке
    
    async def _cleanup_expired(self):
        """Очистка просроченных записей и проактивное LRU при высокой заполненности"""
        now = datetime.now()
        expired_keys = []
        evict_count = 0
        fill_ratio = 0
        memory_ratio = 0
        freed_bytes = 0

        # CONCURRENCY FIX #15: Thread-safe memory cache access
        async with self._cache_lock:
            # 1. Удаляем просроченные записи
            for key, entry in list(self.memory_cache.items()):
                if entry['expires_at'] <= now:
                    expired_keys.append(key)

            for key in expired_keys:
                # MEMORY FIX: Track freed memory from expired entries
                entry_size = self.entry_sizes.pop(key, 0)
                freed_bytes += entry_size
                self._current_memory_bytes -= entry_size

                self.memory_cache.pop(key, None)
                self.access_times.pop(key, None)
                self.access_counts.pop(key, None)

            if expired_keys:
                logger.debug(f"Cleaned {len(expired_keys)} expired entries, freed {freed_bytes / 1024:.1f}KB")

            # 2. Проактивное LRU при высокой заполненности (>80% entries OR >90% memory)
            cache_size = len(self.memory_cache)
            fill_ratio = cache_size / self.max_memory_entries if self.max_memory_entries > 0 else 0
            memory_ratio = self._current_memory_bytes / self.max_memory_bytes if self.max_memory_bytes > 0 else 0

            needs_eviction = (
                fill_ratio > self.lru_check_threshold or
                memory_ratio > self.memory_check_threshold
            )

            if needs_eviction:
                # Удаляем 10% холодных записей
                evict_count = max(1, cache_size // 10)
                await self._evict_lru_entries_unlocked(evict_count)

            # 3. Сброс счётчиков для старых записей (decay)
            # Уменьшаем счётчики вдвое каждый час для предотвращения "застревания"
            decay_threshold = time.time() - 3600  # 1 час
            for key in list(self.access_counts.keys()):
                last_access = self.access_times.get(key, 0)
                if last_access < decay_threshold and self.access_counts.get(key, 0) > 1:
                    self.access_counts[key] = max(1, self.access_counts[key] // 2)

        if needs_eviction and evict_count > 0:
            logger.debug(
                f"Proactive LRU cleanup: {fill_ratio:.1%} entries, "
                f"{memory_ratio:.1%} memory ({self._current_memory_bytes / 1024 / 1024:.1f}MB), "
                f"evicted {evict_count}"
            )
    
    def get_stats(self) -> Dict[str, Any]:
        """Получить статистику кеширования"""
        total_requests = (
            self.stats['memory_hits'] + self.stats['memory_misses'] +
            self.stats['redis_hits'] + self.stats['redis_misses']
        )
        
        if total_requests > 0:
            hit_rate = (self.stats['memory_hits'] + self.stats['redis_hits']) / total_requests
        else:
            hit_rate = 0.0
        
        return {
            **self.stats,
            'memory_entries': len(self.memory_cache),
            'max_memory_entries': self.max_memory_entries,
            'hit_rate': hit_rate,
            'memory_usage_mb': self._current_memory_bytes / (1024 * 1024),
            'max_memory_mb': self.max_memory_bytes / (1024 * 1024),
            'memory_usage_pct': (self._current_memory_bytes / self.max_memory_bytes * 100) if self.max_memory_bytes > 0 else 0,
            'uptime': time.time() - getattr(self, '_start_time', time.time())
        }

    def _estimate_memory_usage(self) -> float:
        """Оценка использования памяти в MB (now uses tracked value)"""
        # MEMORY FIX: Use tracked memory instead of expensive recalculation
        return self._current_memory_bytes / (1024 * 1024)
    
    async def shutdown(self):
        """Завершение работы системы кеширования"""
        try:
            # Останавливаем задачу очистки
            if self._cleanup_task:
                self._cleanup_task.cancel()
                try:
                    await self._cleanup_task
                except asyncio.CancelledError:
                    pass

            # Закрываем Redis соединение
            if self.redis:
                try:
                    await self.redis.aclose()  # Используем aclose() вместо deprecated close()
                    logger.info("🔌 Redis соединение закрыто")
                except Exception as e:
                    logger.debug(f"Ошибка при закрытии Redis: {e}")
                finally:
                    self.redis = None

            # CONCURRENCY FIX #15: Thread-safe memory cache access
            async with self._cache_lock:
                # MEMORY FIX: Reset memory tracking
                old_memory = self._current_memory_bytes
                self._current_memory_bytes = 0

                # Очищаем кэш в памяти
                self.memory_cache.clear()
                self.access_times.clear()
                self.access_counts.clear()
                self.entry_sizes.clear()

            logger.info(f"✅ Система кеширования завершила работу (freed {old_memory / 1024 / 1024:.1f}MB)")

        except Exception as e:
            logger.error(f"Ошибка при завершении системы кеширования: {e}")

class CacheDecorators:
    """Декораторы для кеширования"""
    
    def __init__(self, cache_system: UnifiedCacheSystem):
        self.cache = cache_system
    
    def cached(self, data_type: str, ttl: Optional[int] = None, key_args: List[str] = None):
        """Универсальный декоратор кеширования"""
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            async def wrapper(*args, **kwargs):
                # Определяем аргументы для ключа
                cache_args = []
                if key_args:
                    for arg_name in key_args:
                        if arg_name in kwargs:
                            cache_args.append(kwargs[arg_name])
                else:
                    cache_args = args
                
                # Пробуем получить из кеша
                cached_result = await self.cache.get(data_type, func.__name__, *cache_args)
                if cached_result is not None:
                    return cached_result
                
                # Выполняем функцию
                result = await func(*args, **kwargs)
                
                # Сохраняем в кеш
                if result is not None:
                    await self.cache.set(data_type, result, ttl, func.__name__, *cache_args)
                
                return result
            
            return wrapper
        return decorator
    
    def cache_user_data(self, ttl: int = 600):
        """Кеширование пользовательских данных"""
        return self.cached('user', ttl, ['user_id', 'telegram_id'])
    
    def cache_subscription_data(self, ttl: int = 3600):
        """Кеширование данных подписок"""
        return self.cached('subscription', ttl, ['subscription_id'])
    
    def cache_promocode_data(self, ttl: int = 300):
        """Кеширование данных промокодов"""
        return self.cached('promocode', ttl, ['code'])
    
    def cache_static_data(self, ttl: int = 7200):
        """Кеширование статических данных"""
        return self.cached('static', ttl)

class CacheService:
    """Сервис для работы с кешем (фасад)"""

    def __init__(self, cache_system: UnifiedCacheSystem):
        self.cache = cache_system
        self.decorators = CacheDecorators(cache_system)

    # Общие методы для совместимости
    async def set(self, key: str, value: Any, ttl: int = 300) -> bool:
        """Универсальный метод для сохранения в кеш"""
        return await self.cache.set('general', value, ttl, key)

    async def get(self, key: str) -> Optional[Any]:
        """Универсальный метод для получения из кеша"""
        return await self.cache.get('general', key)

    async def delete(self, key: str) -> bool:
        """Универсальный метод для удаления из кеша"""
        return await self.cache.delete('general', key)

    # Пользовательские данные
    async def get_user_data(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Получить данные пользователя из кеша"""
        return await self.cache.get('user', user_id)
    
    async def set_user_data(self, user_id: int, data: Dict[str, Any], ttl: int = 600) -> bool:
        """Сохранить данные пользователя в кеш"""
        return await self.cache.set('user', data, ttl, user_id)
    
    async def invalidate_user_data(self, user_id: int) -> bool:
        """Инвалидировать данные пользователя"""
        return await self.cache.delete('user', user_id)
    
    # Данные подписок
    async def get_subscription_data(self, subscription_id: int) -> Optional[Dict[str, Any]]:
        """Получить данные подписки из кеша"""
        return await self.cache.get('subscription', subscription_id)
    
    async def set_subscription_data(self, subscription_id: int, data: Dict[str, Any], ttl: int = 3600) -> bool:
        """Сохранить данные подписки в кеш"""
        return await self.cache.set('subscription', data, ttl, subscription_id)
    
    async def invalidate_subscription_data(self, subscription_id: int) -> bool:
        """Инвалидировать данные подписки"""
        return await self.cache.delete('subscription', subscription_id)

    async def invalidate_all_subscriptions(self) -> int:
        """Инвалидировать все подписки"""
        return await self.cache.invalidate_pattern('subscription:')

    # Промокоды
    async def get_promocode_data(self, code: str) -> Optional[Dict[str, Any]]:
        """Получить данные промокода из кеша"""
        return await self.cache.get('promocode', code)
    
    async def set_promocode_data(self, code: str, data: Dict[str, Any], ttl: int = 300) -> bool:
        """Сохранить данные промокода в кеш"""
        return await self.cache.set('promocode', data, ttl, code)
    
    async def invalidate_promocode_data(self, code: str) -> bool:
        """Инвалидировать данные промокода"""
        return await self.cache.delete('promocode', code)
    
    # Сессии
    async def get_session_data(self, user_id: int, session_type: str = "default") -> Optional[Dict[str, Any]]:
        """Получить данные сессии из кеша"""
        return await self.cache.get('session', user_id, session_type)
    
    async def set_session_data(self, user_id: int, data: Dict[str, Any], session_type: str = "default", ttl: int = 1800) -> bool:
        """Сохранить данные сессии в кеш"""
        return await self.cache.set('session', data, ttl, user_id, session_type)
    
    async def invalidate_session_data(self, user_id: int, session_type: str = "default") -> bool:
        """Инвалидировать данные сессии"""
        return await self.cache.delete('session', user_id, session_type)
    
    # Административные данные
    async def get_admin_data(self, admin_id: int, data_type: str) -> Optional[Dict[str, Any]]:
        """Получить административные данные из кеша"""
        return await self.cache.get('admin', admin_id, data_type)
    
    async def set_admin_data(self, admin_id: int, data_type: str, data: Dict[str, Any], ttl: int = 900) -> bool:
        """Сохранить административные данные в кеш"""
        return await self.cache.set('admin', data, ttl, admin_id, data_type)
    
    # Массовые операции
    async def invalidate_user_related_data(self, user_id: int) -> int:
        """Инвалидировать все данные, связанные с пользователем"""
        patterns = [f"user:{user_id}", f"session:{user_id}", f"payment:{user_id}"]
        total_deleted = 0
        
        for pattern in patterns:
            deleted = await self.cache.invalidate_pattern(pattern)
            total_deleted += deleted
        
        logger.info(f"Инвалидировано {total_deleted} записей для пользователя {user_id}")
        return total_deleted
    
    async def warm_up_cache(self):
        """Прогрев кеша часто используемыми данными с расширенным prefetching"""
        try:
            logger.info("🔥 Прогрев кеша с расширенным prefetching...")

            # Прогреваем данные подписок
            from database_init import get_database
            db = await get_database()

            # Проверяем доступность методов для совместимости с PgBouncer
            if hasattr(db, 'get_all_subscriptions'):
                subscriptions = await db.get_all_subscriptions()
                for sub in subscriptions:
                    # Используем увеличенный TTL для подписок (8 часов)
                    await self.set_subscription_data(sub['id'], sub, ttl=28800)
                logger.info(f"✅ Прогрето {len(subscriptions)} подписок (TTL: 8ч)")
            else:
                # Fallback для PgBouncer
                subscriptions = await db.fetch("SELECT * FROM subscriptions WHERE is_active = true")
                for sub in subscriptions:
                    sub_dict = dict(sub)
                    await self.set_subscription_data(sub_dict['id'], sub_dict, ttl=28800)
                logger.info(f"✅ Прогрето {len(subscriptions)} подписок (TTL: 8ч, SQL fallback)")

            # Прогреваем активные промокоды
            if hasattr(db, 'list_promocodes'):
                promocodes = await db.list_promocodes()
            elif hasattr(db, 'get_all_promocodes'):
                promocodes = await db.get_all_promocodes()
            else:
                # Fallback для PgBouncer
                promocodes = await db.fetch("""
                    SELECT * FROM promocodes
                    WHERE is_active = true
                    AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
                """)

            active_promocodes = [dict(p) if hasattr(p, '_asdict') else p for p in promocodes if p.get('is_active')]
            for promo in active_promocodes:
                await self.set_promocode_data(promo['code'], promo, ttl=3600)

            logger.info(f"✅ Прогрето {len(active_promocodes)} промокодов (TTL: 1ч)")

            # Прогреваем артистов (static data - редко меняется)
            if hasattr(db, 'get_all_artists'):
                artists = await db.get_all_artists()
                if artists:
                    # Увеличенный TTL для статичных данных (12 часов)
                    await self.set('artists:all', artists, ttl=43200)
                    # Кешируем каждого артиста отдельно для быстрого доступа
                    for artist in artists:
                        artist_dict = dict(artist) if hasattr(artist, '_asdict') else artist
                        await self.cache.set('artists', artist_dict, 43200, artist_dict['id'])
                    logger.info(f"✅ Прогрето {len(artists)} артистов (TTL: 12ч, с индивидуальным кешем)")
            else:
                artists = await db.fetch("SELECT * FROM artists ORDER BY required_subscription_level ASC, name")
                if artists:
                    artists_list = [dict(a) for a in artists]
                    await self.set('artists:all', artists_list, ttl=43200)
                    for artist in artists_list:
                        await self.cache.set('artists', artist, 43200, artist['id'])
                    logger.info(f"✅ Прогрето {len(artists)} артистов (TTL: 12ч, SQL fallback)")

            # Прогреваем продюсеров (static data - редко меняется)
            if hasattr(db, 'get_all_producers'):
                producers = await db.get_all_producers()
                if producers:
                    await self.set('producers:all', producers, ttl=43200)
                    for producer in producers:
                        producer_dict = dict(producer) if hasattr(producer, '_asdict') else producer
                        await self.cache.set('producers', producer_dict, 43200, producer_dict['id'])
                    logger.info(f"✅ Прогрето {len(producers)} продюсеров (TTL: 12ч, с индивидуальным кешем)")
            else:
                producers = await db.fetch("SELECT * FROM producers ORDER BY required_subscription_level ASC, name")
                if producers:
                    producers_list = [dict(p) for p in producers]
                    await self.set('producers:all', producers_list, ttl=43200)
                    for producer in producers_list:
                        await self.cache.set('producers', producer, 43200, producer['id'])
                    logger.info(f"✅ Прогрето {len(producers)} продюсеров (TTL: 12ч, SQL fallback)")

            # Prefetching: Прогреваем активных пользователей (те, кто использовал бота недавно)
            try:
                active_users = await db.fetch("""
                    SELECT * FROM users
                    WHERE last_activity_at > CURRENT_TIMESTAMP - INTERVAL '24 hours'
                    ORDER BY last_activity_at DESC
                    LIMIT 100
                """)
                for user in active_users:
                    user_dict = dict(user)
                    await self.set_user_data(user_dict['telegram_id'], user_dict, ttl=7200)
                logger.info(f"✅ Prefetching: Прогрето {len(active_users)} активных пользователей (TTL: 2ч)")
            except Exception as e:
                logger.debug(f"Prefetching активных пользователей пропущен: {e}")

            # Prefetching: Прогреваем данные топ-подписок по популярности
            try:
                popular_subs = await db.fetch("""
                    SELECT s.*, COUNT(us.user_id) as user_count
                    FROM subscriptions s
                    LEFT JOIN user_subscriptions us ON s.id = us.subscription_id
                    WHERE s.is_active = true
                    GROUP BY s.id
                    ORDER BY user_count DESC
                    LIMIT 10
                """)
                for sub in popular_subs:
                    sub_dict = dict(sub)
                    await self.set_subscription_data(sub_dict['id'], sub_dict, ttl=28800)
                logger.info(f"✅ Prefetching: Прогрето {len(popular_subs)} популярных подписок (TTL: 8ч)")
            except Exception as e:
                logger.debug(f"Prefetching популярных подписок пропущен: {e}")

            # Инициализируем продвинутый Cache Warmer если доступен
            try:
                from src.core.cache_warming import initialize_cache_warmer
                warmer = await initialize_cache_warmer(
                    cache_service=self,
                    db_service=db,
                    config={
                        'max_memory_mb': 500,
                        'warming_interval': 300,  # 5 минут
                        'refresh_interval': 60    # 1 минута
                    }
                )
                logger.info("✅ Advanced Cache Warmer initialized")
            except ImportError:
                logger.debug("Advanced Cache Warmer not available")

            logger.info("🎯 Прогрев кеша завершен с расширенным prefetching!")

        except Exception as e:
            logger.error(f"Ошибка прогрева кеша: {e}")

# Глобальная унифицированная система кеширования
unified_cache = UnifiedCacheSystem()
cache_service = CacheService(unified_cache)
cache_decorators = CacheDecorators(unified_cache)

# Функции быстрого доступа для обратной совместимости
async def get_cached_user_data(user_id: int) -> Optional[Dict[str, Any]]:
    """Получить кешированные данные пользователя"""
    return await cache_service.get_user_data(user_id)

async def cache_user_data(user_id: int, data: Dict[str, Any], ttl: int = 600) -> bool:
    """Кешировать данные пользователя"""
    return await cache_service.set_user_data(user_id, data, ttl)

async def invalidate_user_data(user_id: int) -> bool:
    """Инвалидировать данные пользователя"""
    return await cache_service.invalidate_user_related_data(user_id)

async def clear_user_cache(user_id: int):
    """Очистить кеш пользователя (для обратной совместимости)"""
    await invalidate_user_data(user_id)

# Функции для работы с подписками
async def get_cached_subscription_data(subscription_id: int) -> Optional[Dict[str, Any]]:
    """Получить кешированные данные подписки"""
    return await cache_service.get_subscription_data(subscription_id)

async def cache_subscription_data(subscription_id: int, data: Dict[str, Any], ttl: int = 3600) -> bool:
    """Кешировать данные подписки"""
    return await cache_service.set_subscription_data(subscription_id, data, ttl)

# Функции для работы с промокодами
async def get_cached_promocode_data(code: str) -> Optional[Dict[str, Any]]:
    """Получить кешированные данные промокода"""
    return await cache_service.get_promocode_data(code)

async def cache_promocode_data(code: str, data: Dict[str, Any], ttl: int = 300) -> bool:
    """Кешировать данные промокода"""
    return await cache_service.set_promocode_data(code, data, ttl)

async def invalidate_all_subscriptions_cache() -> int:
    """Инвалидировать все кешированные подписки"""
    return await cache_service.invalidate_all_subscriptions()

# Инициализация и управление
async def initialize_unified_cache():
    """Инициализация унифицированной системы кеширования"""
    success = await unified_cache.initialize()
    if success:
        # Прогреваем кеш
        await cache_service.warm_up_cache()
    return success

async def get_cache_stats() -> Dict[str, Any]:
    """Получить статистику кеширования"""
    return unified_cache.get_stats()

async def shutdown_cache_system():
    """Завершение работы системы кеширования"""
    await unified_cache.shutdown()

# Задача очистки кеша (для запуска в main.py)
async def start_cache_cleanup_task():
    """Запуск задачи очистки кеша"""
    try:
        # Задача очистки уже запускается в initialize()
        logger.info("Задача очистки кеша уже запущена в unified_cache")
    except Exception as e:
        logger.error(f"Ошибка запуска задачи очистки кеша: {e}")
