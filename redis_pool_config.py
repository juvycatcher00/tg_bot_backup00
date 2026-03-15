#!/usr/bin/env python3
"""
Конфигурация Redis с connection pooling для оптимизации производительности
"""

import os
import redis.asyncio as redis
from redis.asyncio import ConnectionPool, BlockingConnectionPool
from typing import Optional, Dict, Any
from dotenv import load_dotenv
import logging

logger = logging.getLogger(__name__)
load_dotenv()

class RedisPoolConfig:
    """Конфигурация и управление пулом соединений Redis"""

    # Singleton instance
    _instance: Optional['RedisPoolConfig'] = None
    _pool: Optional[ConnectionPool] = None
    _redis_client: Optional[redis.Redis] = None

    def __new__(cls) -> 'RedisPoolConfig':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, '_initialized'):
            self._initialized = True
            self.config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """Загрузка конфигурации из переменных окружения"""
        return {
            'host': os.getenv('REDIS_HOST', 'localhost'),
            'port': int(os.getenv('REDIS_PORT', 6379)),
            'password': os.getenv('REDIS_PASSWORD'),
            'db': int(os.getenv('REDIS_DB', 0)),
            'decode_responses': True,
            # Настройки пула соединений
            'max_connections': int(os.getenv('REDIS_MAX_CONNECTIONS', 50)),
            'min_idle_connections': int(os.getenv('REDIS_MIN_IDLE', 10)),
            'connection_timeout': int(os.getenv('REDIS_CONNECTION_TIMEOUT', 20)),
            'socket_timeout': int(os.getenv('REDIS_SOCKET_TIMEOUT', 5)),
            'socket_connect_timeout': int(os.getenv('REDIS_CONNECT_TIMEOUT', 5)),
            'socket_keepalive': True,
            'socket_keepalive_options': {
                1: 1,  # TCP_KEEPINTVL
                2: 2,  # TCP_KEEPCNT
                3: 3,  # TCP_KEEPIDLE
            },
            'retry_on_timeout': True,
            'retry_on_error': [ConnectionError, TimeoutError],
            'health_check_interval': 30,
        }

    async def create_pool(self) -> ConnectionPool:
        """Создание пула соединений с оптимальными настройками"""
        if self._pool is None:
            try:
                # Используем BlockingConnectionPool для лучшего управления соединениями
                self._pool = BlockingConnectionPool(
                    host=self.config['host'],
                    port=self.config['port'],
                    password=self.config['password'],
                    db=self.config['db'],
                    decode_responses=self.config['decode_responses'],
                    max_connections=self.config['max_connections'],
                    timeout=self.config['connection_timeout'],
                    socket_timeout=self.config['socket_timeout'],
                    socket_connect_timeout=self.config['socket_connect_timeout'],
                    socket_keepalive=self.config['socket_keepalive'],
                    socket_keepalive_options=self.config['socket_keepalive_options'],
                    retry_on_timeout=self.config['retry_on_timeout'],
                    health_check_interval=self.config['health_check_interval'],
                )

                logger.info(f"✅ Redis connection pool created with {self.config['max_connections']} max connections")

            except Exception as e:
                logger.error(f"❌ Failed to create Redis pool: {e}")
                raise

        return self._pool

    async def get_redis_client(self) -> redis.Redis:
        """Получение клиента Redis с пулом соединений"""
        if self._redis_client is None:
            pool = await self.create_pool()
            self._redis_client = redis.Redis(connection_pool=pool)

            # Проверка соединения
            try:
                await self._redis_client.ping()
                logger.info("✅ Redis connection established")
            except Exception as e:
                logger.error(f"❌ Redis connection failed: {e}")
                self._redis_client = None
                raise

        return self._redis_client

    async def close_pool(self):
        """Закрытие пула соединений"""
        if self._pool:
            await self._pool.disconnect()
            logger.info("Redis connection pool closed")
            self._pool = None
            self._redis_client = None

    def get_pool_stats(self) -> Dict[str, Any]:
        """Получение статистики пула соединений"""
        if not self._pool:
            return {"status": "not_initialized"}

        return {
            "status": "active",
            "max_connections": self.config['max_connections'],
            "created_connections": getattr(self._pool, 'created_connections', 0),
            "available_connections": getattr(self._pool, 'available_connections', []),
            "in_use_connections": getattr(self._pool, 'in_use_connections', set()),
        }

# Глобальный экземпляр
redis_pool_config = RedisPoolConfig()

async def get_redis_client() -> redis.Redis:
    """Быстрый доступ к Redis клиенту с пулом"""
    return await redis_pool_config.get_redis_client()

async def get_pool_stats() -> Dict[str, Any]:
    """Быстрый доступ к статистике пула"""
    return redis_pool_config.get_pool_stats()