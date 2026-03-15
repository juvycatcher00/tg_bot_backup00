#!/usr/bin/env python3
"""
Redis очередь для асинхронной обработки задач (упрощенная версия)
"""

import asyncio
import logging
import json
from typing import Optional, Dict, Any
import redis.asyncio as aioredis
import os

logger = logging.getLogger(__name__)

class RedisQueue:
    """Простая очередь на базе Redis"""
    
    def __init__(self, redis_url: str = None):
        # Build redis_url with password from env if not provided
        if redis_url is None:
            redis_host = os.getenv('REDIS_HOST', 'localhost')
            redis_port = os.getenv('REDIS_PORT', '6379')
            redis_password = os.getenv('REDIS_PASSWORD')
            
            if redis_password:
                redis_url = f"redis://:{redis_password}@{redis_host}:{redis_port}"
            else:
                redis_url = f"redis://{redis_host}:{redis_port}"
        
        self.redis_url = redis_url
        self.redis: Optional[aioredis.Redis] = None
        
    async def connect(self):
        """Подключение к Redis"""
        try:
            self.redis = await aioredis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            await self.redis.ping()
            logger.info("✅ Подключение к Redis установлено")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось подключиться к Redis: {e}")
            self.redis = None
    
    async def push(self, queue_name: str, data: Dict[str, Any]):
        """Добавить задачу в очередь"""
        if not self.redis:
            logger.debug("Redis не подключен, задача пропущена")
            return False
        
        try:
            await self.redis.rpush(queue_name, json.dumps(data))
            return True
        except Exception as e:
            logger.error(f"Ошибка добавления в очередь: {e}")
            return False
    
    async def pop(self, queue_name: str, timeout: int = 1) -> Optional[Dict[str, Any]]:
        """Получить задачу из очереди"""
        if not self.redis:
            return None
        
        try:
            result = await self.redis.blpop(queue_name, timeout=timeout)
            if result:
                return json.loads(result[1])
            return None
        except Exception as e:
            logger.error(f"Ошибка получения из очереди: {e}")
            return None
    
    async def close(self):
        """Закрыть соединение"""
        if self.redis:
            await self.redis.close()
            self.redis = None
            logger.info("Redis соединение закрыто")

# Глобальный экземпляр очереди
_redis_queue: Optional[RedisQueue] = None

async def initialize_redis_queue():
    """Инициализация Redis очереди"""
    global _redis_queue
    
    try:
        _redis_queue = RedisQueue()
        await _redis_queue.connect()
        logger.info("✅ Redis очередь инициализирована")
    except Exception as e:
        logger.warning(f"⚠️ Redis очередь недоступна: {e}")
        _redis_queue = None

async def get_redis_queue() -> Optional[RedisQueue]:
    """Получить экземпляр очереди"""
    return _redis_queue

