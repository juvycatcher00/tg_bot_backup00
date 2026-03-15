#!/usr/bin/env python3
"""
Инициализация базы данных для Telegram бота

ВАЖНО: Этот модуль использует DatabasePgBouncer, а НЕ Database!
- database_postgresql.py (Database) - УСТАРЕВШИЙ, не используется
- database_postgresql_pgbouncer.py (DatabasePgBouncer) - АКТИВНЫЙ модуль

Настройки пула читаются из переменных окружения:
- PGBOUNCER_POOL_MIN (по умолчанию: 10)
- PGBOUNCER_POOL_MAX (по умолчанию: 50)
"""

import logging
import os
from typing import Optional
from database_postgresql import Database
from config import config

logger = logging.getLogger(__name__)

# Глобальная переменная для хранения экземпляра БД
_database_instance: Optional[Database] = None


async def init_database() -> Database:
    global _database_instance

    if _database_instance is not None:
        logger.info("База данных уже инициализирована")
        return _database_instance

    try:
        logger.info(f"🗄️ Инициализация базы данных...")

        # ВАЖНО: Используем DatabasePgBouncer (читает PGBOUNCER_POOL_MIN/MAX)
        # database_postgresql.Database НЕ используется (читал бы DB_POOL_MIN/MAX)
        from database_postgresql_pgbouncer import DatabasePgBouncer
        _database_instance = DatabasePgBouncer()
        await _database_instance.initialize()
        logger.info("✅ База данных инициализирована")

        return _database_instance
    except Exception as e:
        logger.error(f"Ошибка инициализации базы данных: {e}")
        raise

async def get_database() -> Database:
    """
    Получить экземпляр базы данных
    
    Returns:
        Database: Экземпляр базы данных
    """
    global _database_instance
    
    if _database_instance is None:
        _database_instance = await init_database()
    
    return _database_instance

async def close_database():
    """Закрыть соединение с базой данных"""
    global _database_instance
    
    if _database_instance is not None:
        try:
            await _database_instance.close()
            _database_instance = None
            logger.info("🔒 Соединение с базой данных закрыто")
        except Exception as e:
            logger.error(f"❌ Ошибка закрытия базы данных: {e}")

async def check_database_health() -> bool:
    """
    Проверка состояния базы данных
    
    Returns:
        bool: True если БД работает нормально
    """
    try:
        db = await get_database()
        
        # Проверяем подключение выполнением простого запроса
        if db.pool:
            async with db.pool.acquire() as conn:
                result = await conn.fetchval("SELECT 1")
                if result == 1:
                    # Получаем статистику
                    user_count = await conn.fetchval("SELECT COUNT(*) FROM users")
                    logger.info(f"📊 Количество пользователей: {user_count}")
                    logger.info("✅ PostgreSQL пул подключений активен")
                    return True
        
        logger.error("❌ База данных не подключена")
        return False
        
    except Exception as e:
        logger.error(f"❌ Ошибка проверки состояния БД: {e}")
        return False
