#!/usr/bin/env python3
"""
База данных PostgreSQL для Telegram бота с поддержкой шифрования

⚠️ УСТАРЕВШИЙ МОДУЛЬ - НЕ ИСПОЛЬЗУЕТСЯ В PRODUCTION ⚠️

Этот модуль НЕ используется ботом. Вместо него используется:
- database_postgresql_pgbouncer.py (DatabasePgBouncer)

Настройки пула DB_POOL_MIN/DB_POOL_MAX из этого модуля ИГНОРИРУЮТСЯ.
Реальные настройки: PGBOUNCER_POOL_MIN/PGBOUNCER_POOL_MAX

Модуль сохранен для совместимости импортов, но database_init.py
создает экземпляр DatabasePgBouncer, а не Database.
"""

import asyncio
import asyncpg
import os
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Any, Union
from dotenv import load_dotenv
# Удаленный импорт - заменен на unified_cache_system
import logging

logger = logging.getLogger(__name__)

# Безопасный импорт упрощенной системы мониторинга
try:
    from integrated_monitoring_simple import (
        log_database_operation,
        handle_error as monitoring_handle_error
    )
except ImportError:
    logger.warning("integrated_monitoring_simple not available, using dummy monitoring")
    # Заглушки для функций мониторинга
    def log_database_operation(operation, table=None, user_id=None, **kwargs):
        pass
    def monitoring_handle_error(error, context=None):
        pass

# Импорт сервиса шифрования
try:
    from src.core.encryption import encryption_service
except ImportError:
    logger.warning("Encryption service not available, sensitive data will be stored unencrypted")
    encryption_service = None
# postgresql_connection_manager удален - используем встроенную логику подключения

# Безопасный импорт cache_service с заглушкой
try:
    from unified_cache_system import cache_service
except ImportError:
    logger.warning("unified_cache_system not available, using dummy cache")
    # Создаем заглушку для cache_service
    class DummyCacheService:
        async def invalidate_user_data(self, telegram_id):
            pass
        async def get_subscription_data(self, subscription_id):
            return None
        async def set_subscription_data(self, subscription_id, data):
            pass
        async def get(self, key):
            return None
        async def set(self, key, value):
            pass
    cache_service = DummyCacheService()

# Загружаем переменные окружения
load_dotenv()

class Database:
    def __init__(self, db_url: Optional[str] = None):
        """
        Инициализация подключения к PostgreSQL

        Args:
            db_url: URL подключения к PostgreSQL (если не указан, берется из переменных окружения)
        """
        self.db_url = db_url or os.getenv('DATABASE_URL')
        if not self.db_url:
            # Формируем URL из отдельных параметров
            host = os.getenv('DB_HOST', 'localhost')
            port = os.getenv('DB_PORT', '5432')
            user = os.getenv('DB_USER', 'postgres')
            password = os.getenv('DB_PASSWORD', 'postgres123')
            database = os.getenv('DB_NAME', 'telegram_bot')

            if password:
                self.db_url = f"postgresql://{user}:{password}@{host}:{port}/{database}"
            else:
                self.db_url = f"postgresql://{user}@{host}:{port}/{database}"

        self.pool = None
        self._connection = None
        # Используем унифицированную систему кеширования

        # Определяем какие поля должны быть зашифрованы
        self.encrypted_fields = {
            'users': ['payment_data', 'api_tokens', 'personal_info'],
            'payments': ['card_number', 'card_holder', 'billing_address'],
            'promocodes': ['internal_notes'],
            'ar_invite_links': ['recipient_data']
        }

    def _encrypt_field(self, value: Any, field_name: str) -> str:
        """Зашифровать поле если доступен сервис шифрования"""
        if encryption_service and value is not None:
            try:
                return encryption_service.encrypt_field(str(value), field_name)
            except Exception as e:
                logger.error(f"Failed to encrypt field {field_name}: {e}")
                return str(value)
        return str(value) if value is not None else None

    def _decrypt_field(self, encrypted_value: str, field_name: str) -> str:
        """Расшифровать поле если доступен сервис шифрования"""
        if encryption_service and encrypted_value is not None:
            try:
                # Проверяем, является ли значение зашифрованным (base64)
                import base64
                try:
                    base64.b64decode(encrypted_value)
                    return encryption_service.decrypt_field(encrypted_value, field_name)
                except (ValueError, Exception) as e:
                    # Не зашифровано или ошибка декодирования, возвращаем как есть
                    logger.debug(f"Field {field_name} is not encrypted or decryption failed: {e}")
                    return encrypted_value
            except Exception as e:
                logger.error(f"Failed to decrypt field {field_name}: {e}")
                return encrypted_value
        return encrypted_value

    def _encrypt_row_fields(self, row: Dict[str, Any], table_name: str) -> Dict[str, Any]:
        """Зашифровать чувствительные поля в строке"""
        if not encryption_service or table_name not in self.encrypted_fields:
            return row

        encrypted_row = row.copy()
        for field in self.encrypted_fields.get(table_name, []):
            if field in encrypted_row and encrypted_row[field] is not None:
                encrypted_row[field] = self._encrypt_field(encrypted_row[field], f"{table_name}.{field}")
        return encrypted_row

    def _decrypt_row_fields(self, row: Dict[str, Any], table_name: str) -> Dict[str, Any]:
        """Расшифровать чувствительные поля в строке"""
        if not encryption_service or not row or table_name not in self.encrypted_fields:
            return row

        decrypted_row = row.copy()
        for field in self.encrypted_fields.get(table_name, []):
            if field in decrypted_row and decrypted_row[field] is not None:
                decrypted_row[field] = self._decrypt_field(decrypted_row[field], f"{table_name}.{field}")
        return decrypted_row

    async def connect(self):
        """Создание пула подключений"""
        try:
            # SECURITY FIX #8: Reasonable connection pool configuration
            # Previous values (min=50, max=500) were excessive and could:
            # - Overwhelm the database with too many idle connections
            # - Cause resource exhaustion on the server
            # - Lead to connection timeout issues
            import os
            min_pool = int(os.getenv('DB_POOL_MIN', 10))  # Reasonable minimum for idle state
            max_pool = int(os.getenv('DB_POOL_MAX', 50))  # Reasonable max for high load

            self.pool = await asyncpg.create_pool(
                self.db_url,
                min_size=min_pool,  # Reasonable minimum connections
                max_size=max_pool,  # Reasonable maximum (PostgreSQL default max_connections=100)
                max_inactive_connection_lifetime=300,  # Закрывать неактивные соединения через 5 минут
                command_timeout=60,  # Увеличен таймаут команд (было 30, стало 60)
                max_queries=50000,  # Максимум запросов на соединение перед переподключением
                max_cached_statement_lifetime=3600,  # Кэшировать prepared statements на час
                # Убираем серверные параметры, которые нельзя изменить через клиента
                server_settings={
                    'jit': 'off'  # Отключаем JIT для стабильности
                }
            )
            logger.info(f"✅ Подключение к PostgreSQL установлено через встроенный пул")
            logger.info(f"📊 Параметры пула: min={min_pool}, max={max_pool}, timeout={60}s")
            logger.info(f"💾 Пул готов к обработке до {max_pool * 10} одновременных запросов")
            
            # Инициализируем агрессивное кэширование
            # Унифицированная система кеширования инициализируется в main.py
            logger.info("✅ Агрессивное кэширование инициализировано")
            
        except Exception as e:
            logger.error(f"❌ Ошибка подключения к PostgreSQL: {e}")
            raise
    
    async def get_connection(self):
        """Получение подключения из пула"""
        if not self.pool:
            await self.connect()
        return await self.pool.acquire()
    
    async def release_connection(self, conn):
        """Освобождение подключения обратно в пул"""
        if self.pool:
            await self.pool.release(conn)
    
    async def close(self):
        """Закрытие пула подключений"""
        if self.pool:
            await self.pool.close()
        self.pool = None
    
    async def init_tables(self):
        """Инициализация таблиц"""
        conn = await self.get_connection()
        try:
            # Создаем таблицы если их нет
            
            # Таблица пользователей
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    telegram_id BIGINT UNIQUE NOT NULL,
                    username TEXT,
                    nickname TEXT NOT NULL,
                    lang TEXT DEFAULT 'ru',
                    subscription_id INTEGER DEFAULT 1,
                    beats_left INTEGER DEFAULT 0,
                    loops_left INTEGER DEFAULT 0,
                    subscription_expiry TIMESTAMP,
                    notify_limits BOOLEAN DEFAULT true,
                    role TEXT DEFAULT 'user',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Таблица подписок
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS subscriptions (
                    id SERIAL PRIMARY KEY,
                    name_ru TEXT NOT NULL,
                    name_en TEXT NOT NULL,
                    description_ru TEXT,
                    description_en TEXT,
                    price DECIMAL(10,2) NOT NULL,
                    price_ru DECIMAL(10,2),
                    price_en DECIMAL(10,2),
                    price_xtr INTEGER DEFAULT 0,
                    duration_days INTEGER NOT NULL,
                    beats_limit INTEGER DEFAULT 0,
                    loops_limit INTEGER DEFAULT 0,
                    features_ru TEXT[],
                    features_en TEXT[],
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Таблица платежей
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS payments (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    subscription_id INTEGER REFERENCES subscriptions(id) ON DELETE CASCADE,
                    method TEXT NOT NULL,
                    screenshot_file_id TEXT,
                    status TEXT DEFAULT 'pending',
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    promocode TEXT,
                    is_extension BOOLEAN DEFAULT FALSE
                )
            """)
            
            # Добавляем поле is_extension если его нет (миграция)
            await conn.execute("""
                ALTER TABLE payments 
                ADD COLUMN IF NOT EXISTS is_extension BOOLEAN DEFAULT FALSE
            """)
            
            # Таблица реквизитов (RU)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS requisites_ru (
                    id SERIAL PRIMARY KEY,
                    bank_name TEXT NOT NULL,
                    card_number TEXT NOT NULL,
                    account_name TEXT NOT NULL,
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Таблица реквизитов (EN)
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS requisites_eng (
                    id SERIAL PRIMARY KEY,
                    paypal_email TEXT NOT NULL,
                    stripe_link TEXT NOT NULL,
                    cashapp_username TEXT,
                    apple_pay_info TEXT,
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Миграции для requisites_eng: обеспечить наличие optional полей
            await conn.execute("""
                ALTER TABLE requisites_eng
                ADD COLUMN IF NOT EXISTS cashapp_id TEXT
            """)
            await conn.execute("""
                ALTER TABLE requisites_eng
                ALTER COLUMN cashapp_id DROP NOT NULL
            """)
            await conn.execute("""
                ALTER TABLE requisites_eng
                ADD COLUMN IF NOT EXISTS cashapp_username TEXT
            """)
            await conn.execute("""
                ALTER TABLE requisites_eng
                ADD COLUMN IF NOT EXISTS apple_pay_info TEXT
            """)
            
            # Таблица артистов
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS artists (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Таблица продюсеров
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS producers (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL,
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Таблица файлов пользователей
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS user_files (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    file_id TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    file_size INTEGER,
                    file_type TEXT,
                    upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_processed BOOLEAN DEFAULT false
                )
            """)
            
            # Таблица промокодов
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS promocodes (
                    id SERIAL PRIMARY KEY,
                    code TEXT UNIQUE NOT NULL,
                    discount_percent INTEGER NOT NULL,
                    max_uses INTEGER DEFAULT 1,
                    current_uses INTEGER DEFAULT 0,
                    is_active BOOLEAN DEFAULT true,
                    expires_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Таблица использованных промокодов
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS used_promocodes (
                    id SERIAL PRIMARY KEY,
                    promocode_id INTEGER REFERENCES promocodes(id) ON DELETE CASCADE,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(promocode_id, user_id)
                )
            """)
            
            # Таблица принятия пользовательского соглашения
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS user_agreements (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    accepted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    language TEXT NOT NULL,
                    UNIQUE(user_id)
                )
            """)
            
            # Таблица A&R приглашений
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS ar_invite_links (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    invite_code TEXT UNIQUE NOT NULL,
                    is_active BOOLEAN DEFAULT true,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP
                )
            """)
            
            # Таблица админских ролей
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS admin_roles (
                    id SERIAL PRIMARY KEY,
                    telegram_id BIGINT UNIQUE NOT NULL,
                    username TEXT,
                    nickname TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'moderator', 'super_admin')),
                    added_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT true
                )
            """)
            
            # Создаем базовые индексы для улучшения производительности
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_user_id ON payments(user_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_user_files_user_id ON user_files(user_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_roles_telegram_id ON admin_roles(telegram_id)")
            
            # Дополнительные индексы для оптимизации
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_subscription_id ON users(subscription_id)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_subscription_expiry ON users(subscription_expiry) WHERE subscription_expiry IS NOT NULL")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_users_created_at ON users(created_at)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status)")
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_payments_timestamp ON payments(timestamp)")
            
            # Добавляем поле price_xtr если его нет
            await conn.execute("""
                ALTER TABLE subscriptions 
                ADD COLUMN IF NOT EXISTS price_xtr INTEGER DEFAULT 0
            """)
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_subscriptions_is_active ON subscriptions(is_active) WHERE is_active = true")
            
            logger.info("✅ Таблицы PostgreSQL инициализированы")
        finally:
            await self.release_connection(conn)
    
    async def insert_default_data(self):
        """Вставка данных по умолчанию"""
        conn = await self.get_connection()
        try:
            # Проверяем, есть ли уже подписки
            count = await conn.fetchval("SELECT COUNT(*) FROM subscriptions")
            if count == 0:
                # Вставляем базовые подписки
                await conn.execute("""
                    INSERT INTO subscriptions (id, name_ru, name_en, description_ru, description_en, price, price_ru, price_en, price_xtr, duration_days, features_ru, features_en, beats_limit, loops_limit, is_active) VALUES
                    (1, 'Free', 'Free', 'Обновление лимитов каждую неделю (понедельник, 00:00 МСК). Минимальный набор возможностей для первых шагов. Подходит, чтобы попробовать сервис перед переходом на платный тариф.', 'Limits reset weekly (Monday, 00:00 MSK). Basic set of features for first steps. Perfect to test the service before upgrading.', 0.00, 0.00, 0.00, 0, 7, ARRAY['Биты: 2', 'Лупы: 1', 'Обновление лимитов каждую неделю'], ARRAY['Beats: 2', 'Loops: 1', 'Limits reset weekly'], 2, 1, true),
                    (2, 'Pro', 'Pro', 'Обновление лимитов каждый день (00:00 МСК). Оптимальный баланс цены и функционала. Для активных пользователей, создающих регулярно.', 'Limits reset daily (00:00 MSK). Optimal balance of price and functionality. For active users creating on a regular basis.', 19.99, 19.99, 19.99, 1000, 1, ARRAY['Биты: 5', 'Лупы: 3', 'Обновление лимитов каждый день'], ARRAY['Beats: 5', 'Loops: 3', 'Limits reset daily'], 5, 3, true),
                    (3, 'Premium', 'Premium', 'Обновление лимитов каждый день (00:00 МСК). Максимальные лимиты: 10 битов и 10 лупов. Эксклюзивный доступ к A&R Chanel для работы с материалами.', 'Limits reset daily (00:00 MSK). Maximum limits: 10 beats and 10 loops. Exclusive access to A&R Chanel for professional materials.', 46.99, 46.99, 46.99, 2500, 1, ARRAY['Биты: 10', 'Лупы: 10', 'Обновление лимитов каждый день', 'Эксклюзивный доступ к A&R Chanel'], ARRAY['Beats: 10', 'Loops: 10', 'Limits reset daily', 'Exclusive access to A&R Chanel'], 10, 10, true)
                """)
                logger.info("✅ Базовые подписки добавлены")
            
            # Проверяем, есть ли уже реквизиты
            count = await conn.fetchval("SELECT COUNT(*) FROM requisites_ru")
            if count == 0:
                await conn.execute("""
                    INSERT INTO requisites_ru (bank_name, card_number, account_name) VALUES
                    ('Сбербанк', '1234 5678 9012 3456', 'ИП Иванов И.И.')
                """)
                logger.info("✅ Базовые реквизиты RU добавлены")
            
            count = await conn.fetchval("SELECT COUNT(*) FROM requisites_eng")
            if count == 0:
                await conn.execute("""
                    INSERT INTO requisites_eng (paypal_email, stripe_link) VALUES
                    ('payments@juvy.com', 'https://stripe.com/pay/juvy')
                """)
                logger.info("✅ Базовые реквизиты EN добавлены")
        finally:
            await self.release_connection(conn)
    
    # Методы для работы с пользователями
    async def add_user(self, telegram_id: int, username: str, nickname: str) -> int:
        """Добавление нового пользователя"""
        conn = await self.get_connection()
        try:
            user_id = await conn.fetchval("""
                INSERT INTO users (telegram_id, username, nickname) 
                VALUES ($1, $2, $3) 
                RETURNING id
            """, telegram_id, username, nickname)
            return user_id
        finally:
            await self.release_connection(conn)
    
    # Кеширование пользовательских данных (600 сек)
    async def get_user(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Получение пользователя по Telegram ID с агрессивным кэшированием"""
        start_time = time.time()
        
        try:
            # Временно отключаем агрессивный кэш из-за проблем с инвалидацией
            # cache_key = f"user:telegram:{telegram_id}"
            # cached_user = await self.cache_service.get(cache_key)
            # if cached_user is not None:
            #     return cached_user
            
            # Если нет в кэше, получаем из БД
            conn = await self.get_connection()
            try:
                row = await conn.fetchrow("""
                SELECT u.*, s.name_ru as subscription_name, s.name_en as subscription_name_en, 
                       s.beats_limit, s.loops_limit, s.duration_days
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id = $1
                """, telegram_id)
                
                user_data = dict(row) if row else None
                
                # Временно отключаем агрессивный кэш из-за проблем с инвалидацией
                # if user_data:
                #     await self.cache_service.set(
                #         cache_key, 
                #         user_data, 
                #         ttl=7200,  # 2 часа
                #         tags=["user", "telegram"],
                #         compress=True
                #     )
                
                return user_data
            finally:
                await self.release_connection(conn)
                
            # Логируем операцию с БД
            duration = time.time() - start_time
            await log_database_operation("get_user", duration, True)
            
        except Exception as e:
            duration = time.time() - start_time
            await log_database_operation("get_user", duration, False, error_details={'error': str(e)})
            await monitoring_handle_error(e, {'operation': 'get_user', 'telegram_id': telegram_id})
            raise
    
    async def _get_user_direct(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Получение пользователя по Telegram ID без кэширования (для внутреннего использования)"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT u.*, s.name_ru as subscription_name, s.name_en as subscription_name_en, 
                       s.beats_limit, s.loops_limit, s.duration_days
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id = $1
            """, telegram_id)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def is_nickname_available(self, nickname: str) -> bool:
        """Проверка доступности никнейма (регистронезависимая)"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT id FROM users WHERE LOWER(nickname) = LOWER($1)
            """, nickname)
            return row is None
        finally:
            await self.release_connection(conn)
    
    async def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Get user by internal ID"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT u.*, s.name_ru as subscription_name, s.name_en as subscription_name_en, 
                       s.beats_limit, s.loops_limit, s.duration_days
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.id = $1
            """, user_id)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def update_user_subscription(self, telegram_id: int, subscription_id: int, expires_at=None) -> bool:
        """Обновление подписки пользователя с полным сбросом лимитов"""
        conn = await self.get_connection()
        try:
            # Получаем детали подписки для получения лимитов
            subscription = await self.get_subscription(subscription_id)
            if not subscription:
                logger.error(f"Subscription {subscription_id} not found")
                return False

            # Обновляем подписку И сбрасываем лимиты на значения подписки
            if expires_at:
                # С установкой даты окончания
                result = await conn.execute("""
                    UPDATE users
                    SET subscription_id = $1,
                        subscription_expiry = $2,
                        beats_left = $3,
                        loops_left = $4,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE telegram_id = $5
                """, subscription_id, expires_at, subscription['beats_limit'],
                     subscription['loops_limit'], telegram_id)
            else:
                # Без изменения даты окончания
                result = await conn.execute("""
                    UPDATE users
                    SET subscription_id = $1,
                        beats_left = $2,
                        loops_left = $3,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE telegram_id = $4
                """, subscription_id, subscription['beats_limit'],
                     subscription['loops_limit'], telegram_id)

            # Инвалидируем кэш пользователя после изменения подписки
            await cache_service.invalidate_user_data(telegram_id)

            logger.info(f"✅ Updated subscription for user {telegram_id}: subscription_id={subscription_id}, beats_left={subscription['beats_limit']}, loops_left={subscription['loops_limit']}")

            return result != "UPDATE 0"
        finally:
            await self.release_connection(conn)

    async def create_user_if_not_exists(self, telegram_id: int, username: str = None, nickname: str = None, lang: str = 'ru') -> int:
        """Create new user only if not exists (race-condition safe with UPSERT)"""
        logger.debug(f"create_user_if_not_exists called for {telegram_id}, nickname='{nickname}', lang='{lang}'")
        conn = await self.get_connection()
        try:
            # Get default subscription (ID 0 - free subscription)
            default_subscription = await self.get_subscription(0, include_inactive=True)
            if not default_subscription:
                # Fallback if subscription 0 doesn't exist
                beats_limit = 8
                loops_limit = 4
            else:
                beats_limit = default_subscription['beats_limit']
                loops_limit = default_subscription['loops_limit']

            # UPSERT: вставляем или возвращаем существующего (атомарная операция, race-condition safe)
            user_id = await conn.fetchval("""
                INSERT INTO users (telegram_id, username, nickname, lang, subscription_id, beats_left, loops_left, notify_limits)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                ON CONFLICT (telegram_id) DO UPDATE
                SET username = EXCLUDED.username,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
            """, telegram_id, username, nickname, lang, 0, beats_limit, loops_limit, True)

            # Invalidate cache for this user to ensure fresh data is loaded
            try:
                # Используем унифицированную систему кеширования
                await cache_service.invalidate_user_data(telegram_id)
            except Exception as e:
                logger.warning(f"Could not invalidate cache for user {telegram_id}: {e}")

            logger.debug(f"Successfully created or retrieved user {telegram_id} with ID {user_id}")
            return user_id
        except Exception as e:
            logger.error(f"Failed to create user {telegram_id}: {e}")
            return None
        finally:
            await self.release_connection(conn)

    # Методы для работы с админскими ролями
    async def add_admin_role(self, telegram_id: int, username: str, nickname: str, role: str, added_by: int) -> int:
        """Добавление админской роли"""
        conn = await self.get_connection()
        try:
            admin_id = await conn.fetchval("""
                INSERT INTO admin_roles (telegram_id, username, nickname, role, added_by) 
                VALUES ($1, $2, $3, $4, $5) 
                RETURNING id
            """, telegram_id, username, nickname, role, added_by)
            return admin_id
        finally:
            await self.release_connection(conn)
    
    async def get_admin_role_by_telegram_id(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Получение админской роли по Telegram ID"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT ar.*, u.nickname as user_nickname
                FROM admin_roles ar
                LEFT JOIN users u ON ar.telegram_id = u.telegram_id
                WHERE ar.telegram_id = $1 AND ar.is_active = true
            """, telegram_id)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def get_all_admin_roles(self) -> List[Dict[str, Any]]:
        """Получение всех активных админских ролей"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT ar.*, u.nickname as user_nickname
                FROM admin_roles ar
                LEFT JOIN users u ON ar.telegram_id = u.telegram_id
                WHERE ar.is_active = true
                ORDER BY ar.added_at DESC
            """)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)
    
    async def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """Получение пользователя по username"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT * FROM users WHERE username = $1
            """, username)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def get_user_by_nickname(self, nickname: str) -> Optional[Dict[str, Any]]:
        """Получение пользователя по nickname"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT * FROM users WHERE nickname = $1
            """, nickname)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def is_admin(self, telegram_id: int) -> bool:
        """Проверка, является ли пользователь админом"""
        conn = await self.get_connection()
        try:
            count = await conn.fetchval("""
                SELECT COUNT(*) FROM admin_roles 
                WHERE telegram_id = $1 AND role IN ('admin', 'super_admin') AND is_active = true
            """, telegram_id)
            return count > 0
        finally:
            await self.release_connection(conn)
    
    async def is_super_admin(self, telegram_id: int) -> bool:
        """Проверка, является ли пользователь супер-админом"""
        conn = await self.get_connection()
        try:
            count = await conn.fetchval("""
                SELECT COUNT(*) FROM admin_roles 
                WHERE telegram_id = $1 AND role = 'super_admin' AND is_active = true
            """, telegram_id)
            return count > 0
        finally:
            await self.release_connection(conn)
    
    # is_moderator function moved to line 1965 to avoid duplication
    
    # Методы для работы с подписками
    # Кеширование данных подписок (1800 сек)
    async def get_subscription(self, subscription_id: int, include_inactive: bool = False) -> Optional[Dict[str, Any]]:
        """Получение подписки по ID с агрессивным кэшированием"""
        # Проверяем агрессивный кэш
        cache_key = f"subscription:{subscription_id}:{include_inactive}"
        cached_subscription = await cache_service.get_subscription_data(subscription_id)
        if cached_subscription is not None:
            return cached_subscription
        
        # Если нет в кэше, получаем из БД
        conn = await self.get_connection()
        try:
            if include_inactive:
                # Для существующих пользователей получаем подписку даже если она неактивна
                row = await conn.fetchrow("""
                    SELECT * FROM subscriptions WHERE id = $1
                """, subscription_id)
            else:
                # Для новых покупок показываем только активные подписки
                row = await conn.fetchrow("""
                    SELECT * FROM subscriptions WHERE id = $1 AND is_active = true
                """, subscription_id)
            
            subscription_data = dict(row) if row else None
            
            # Сохраняем в унифицированный кэш
            if subscription_data:
                await cache_service.set_subscription_data(
                    subscription_id, 
                    subscription_data, 
                    ttl=86400  # 24 часа (подписки редко меняются)
                )
            
            return subscription_data
        finally:
            await self.release_connection(conn)
    
    async def get_all_subscriptions(self) -> List[Dict[str, Any]]:
        """Получение всех активных подписок (без кэширования для отладки)"""
        # Временно отключаем кэширование для отладки
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT * FROM subscriptions WHERE is_active = true AND id != 0 ORDER BY COALESCE(price_en, price, 0)
            """)
            
            subscriptions_data = [dict(row) for row in rows]
            return subscriptions_data
        finally:
            await self.release_connection(conn)
    
    # Методы для работы с платежами
    async def add_payment(self, user_id: int, subscription_id: int, method: str, screenshot_file_id: Optional[str] = None, promocode: Optional[str] = None, is_extension: bool = False) -> int:
        """Добавление нового платежа"""
        conn = await self.get_connection()
        try:
            payment_id = await conn.fetchval("""
                INSERT INTO payments (user_id, subscription_id, method, screenshot_file_id, promocode, is_extension) 
                VALUES ($1, $2, $3, $4, $5, $6) 
                RETURNING id
            """, user_id, subscription_id, method, screenshot_file_id, promocode, is_extension)
            return payment_id
        finally:
            await self.release_connection(conn)

    async def create_payment(self, user_id: int, subscription_id: int, method: str, screenshot_file_id: Optional[str] = None, promocode: Optional[str] = None, is_extension: bool = False) -> int:
        """Create new payment (alias for add_payment)"""
        return await self.add_payment(user_id, subscription_id, method, screenshot_file_id, promocode, is_extension)
    
    async def get_user_payments(self, user_id: int) -> List[Dict[str, Any]]:
        """Получение платежей пользователя"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT p.*, s.name_ru as subscription_name, s.name_en as subscription_name_en
                FROM payments p
                LEFT JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.user_id = $1
                ORDER BY p.timestamp DESC
            """, user_id)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)
    
    async def update_payment_status(self, payment_id: int, status: str) -> bool:
        """Обновление статуса платежа"""
        conn = await self.get_connection()
        try:
            result = await conn.execute("""
                UPDATE payments SET status = $1 WHERE id = $2
            """, status, payment_id)
            return result != "UPDATE 0"
        finally:
            await self.release_connection(conn)
    
    # Методы для работы с файлами
    async def add_user_file(self, user_id: int, file_id: str, file_name: str = None,
                           file_size: Optional[int] = None, file_type: Optional[str] = None,
                           artist_producer_name: Optional[str] = None) -> int:
        """Добавление файла пользователя"""
        conn = await self.get_connection()
        try:
            # Если file_name не передан, используем file_id
            if file_name is None:
                file_name = file_id

            file_record_id = await conn.fetchval("""
                INSERT INTO user_files (user_id, file_id, file_name, file_size, file_type, artist_producer_name)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
            """, user_id, file_id, file_name, file_size, file_type, artist_producer_name)
            return file_record_id
        except Exception as e:
            logger.error(f"Error adding user file: {e}")
            # Fallback without artist_producer_name if column doesn't exist
            try:
                file_record_id = await conn.fetchval("""
                    INSERT INTO user_files (user_id, file_id, file_name, file_size, file_type)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING id
                """, user_id, file_id, file_name, file_size, file_type)
                return file_record_id
            except Exception as fallback_error:
                logger.error(f"Fallback add_user_file also failed: {fallback_error}")
                raise
        finally:
            await self.release_connection(conn)
    
    async def add_multiple_user_files(self, user_id: int, file_type: str,
                                     file_ids: List[str],
                                     artist_producer_name: Optional[str] = None) -> List[int]:
        """Добавление множественных файлов пользователя"""
        file_record_ids = []
        for file_id in file_ids:
            try:
                record_id = await self.add_user_file(
                    user_id=user_id,
                    file_id=file_id,
                    file_name=file_id,
                    file_type=file_type,
                    artist_producer_name=artist_producer_name
                )
                file_record_ids.append(record_id)
            except Exception as e:
                logger.error(f"Error adding file {file_id}: {e}")
                continue
        return file_record_ids

    async def get_user_files(self, user_id: int) -> List[Dict[str, Any]]:
        """Получение файлов пользователя"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT * FROM user_files
                WHERE user_id = $1
                ORDER BY upload_date DESC
            """, user_id)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)
    
    # Методы для работы с промокодами
    async def add_promocode(self, code: str, discount_percent: int, max_uses: int = 1, expires_at: Optional[datetime] = None) -> int:
        """Добавление нового промокода (race-condition safe)"""
        conn = await self.get_connection()
        try:
            # Используем уникальный индекс на code для предотвращения дубликатов
            # PostgreSQL выбросит IntegrityError если промокод уже существует
            try:
                promocode_id = await conn.fetchval("""
                    INSERT INTO promocodes (code, discount_percent, max_uses, expires_at)
                    VALUES ($1, $2, $3, $4)
                    RETURNING id
                """, code, discount_percent, max_uses, expires_at)
                return promocode_id
            except Exception as e:
                # Проверяем, не ошибка ли это дубликата
                if 'unique constraint' in str(e).lower() or 'duplicate key' in str(e).lower():
                    raise ValueError(f"Промокод с кодом '{code}' уже существует")
                raise
        finally:
            await self.release_connection(conn)
    
    async def get_promocode(self, code: str) -> Optional[Dict[str, Any]]:
        """Получение промокода по коду"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT * FROM promocodes 
                WHERE code = $1
            """, code)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def use_promocode(self, code: str) -> bool:
        """Использование промокода"""
        conn = await self.get_connection()
        try:
            result = await conn.execute("""
                UPDATE promocodes 
                SET current_uses = current_uses + 1, used_at = CURRENT_TIMESTAMP
                WHERE code = $1 AND current_uses < max_uses
            """, code)
            return result != "UPDATE 0"
        finally:
            await self.release_connection(conn)
    
    # Методы для работы с A&R приглашениями
    async def add_ar_invite(self, user_id: int, invite_code: str, expires_at: Optional[datetime] = None) -> int:
        """Добавление A&R приглашения"""
        conn = await self.get_connection()
        try:
            invite_id = await conn.fetchval("""
                INSERT INTO ar_invite_links (user_id, invite_code, expires_at) 
                VALUES ($1, $2, $3) 
                RETURNING id
            """, user_id, invite_code, expires_at)
            return invite_id
        finally:
            await self.release_connection(conn)

    async def create_ar_invite_link(self, telegram_id: int, expires_in_hours: int = 1) -> bool:
        """Создание A&R приглашения для пользователя"""
        conn = await self.get_connection()
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return False
            
            # Calculate expiration time
            from datetime import datetime, timedelta
            expires_at = datetime.now() + timedelta(hours=expires_in_hours)
            
            # Generate unique invite code (using timestamp + user_id + random)
            import time
            import random
            invite_code = f"ar_{int(time.time())}_{user['id']}_{random.randint(1000, 9999)}"
            
            # Add to database
            await self.add_ar_invite(user['id'], invite_code, expires_at)
            return True
        except Exception as e:
            logger.error(f"Error creating A&R invite link: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def can_create_ar_invite(self, telegram_id: int) -> bool:
        """Проверка, может ли пользователь создать новую A&R ссылку"""
        conn = await self.get_connection()
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return False
            
            # Check if user has recent invite (within last hour)
            from datetime import datetime, timedelta
            one_hour_ago = datetime.now() - timedelta(hours=1)
            
            recent_invite = await conn.fetchval("""
                SELECT COUNT(*) FROM ar_invite_links 
                WHERE user_id = $1 AND created_at > $2
            """, user['id'], one_hour_ago)
            
            return recent_invite == 0
        except Exception as e:
            logger.error(f"Error checking A&R invite creation: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def get_last_ar_invite_time(self, telegram_id: int) -> Optional[datetime]:
        """Получение времени последней A&R ссылки пользователя"""
        conn = await self.get_connection()
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return None
            
            # Get last invite time
            last_invite = await conn.fetchval("""
                SELECT created_at FROM ar_invite_links 
                WHERE user_id = $1 
                ORDER BY created_at DESC 
                LIMIT 1
            """, user['id'])
            
            return last_invite
        except Exception as e:
            logger.error(f"Error getting last A&R invite time: {e}")
            return None
        finally:
            await self.release_connection(conn)

    async def get_first_ar_invite_time(self, telegram_id: int) -> Optional[datetime]:
        """Получение времени ПЕРВОЙ A&R ссылки пользователя (для отсчета ограничения)"""
        conn = await self.get_connection()
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return None
            
            # Get FIRST invite time (oldest record)
            first_invite = await conn.fetchval("""
                SELECT created_at FROM ar_invite_links 
                WHERE user_id = $1 
                ORDER BY created_at ASC 
                LIMIT 1
            """, user['id'])
            
            return first_invite
        except Exception as e:
            logger.error(f"Error getting first A&R invite time: {e}")
            return None
        finally:
            await self.release_connection(conn)
    
    async def get_ar_invite(self, invite_code: str) -> Optional[Dict[str, Any]]:
        """Получение A&R приглашения по коду"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT * FROM ar_invite_links 
                WHERE invite_code = $1 AND is_active = true
                AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
            """, invite_code)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    # Методы для статистики
    async def get_users_count(self) -> int:
        """Получение общего количества пользователей"""
        conn = await self.get_connection()
        try:
            count = await conn.fetchval("SELECT COUNT(*) FROM users")
            return count
        finally:
            await self.release_connection(conn)
    
    async def get_payments_count(self) -> int:
        """Получение общего количества платежей"""
        conn = await self.get_connection()
        try:
            count = await conn.fetchval("SELECT COUNT(*) FROM payments")
            return count
        finally:
            await self.release_connection(conn)
    
    async def get_payment(self, payment_id: int) -> Optional[Dict[str, Any]]:
        """Get payment by ID"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("SELECT * FROM payments WHERE id = $1", payment_id)
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)
    
    async def get_payment_details(self, payment_id: int) -> Optional[Dict[str, Any]]:
        """Get detailed payment information including promocode and downgrade info"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow("""
                SELECT p.*, u.telegram_id, u.nickname, u.username, u.lang, u.subscription_id as current_subscription_id,
                       s.name_ru, s.name_en, s.beats_limit, s.loops_limit
                FROM payments p
                JOIN users u ON p.user_id = u.id
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.id = $1
            """, payment_id)
            
            if not row:
                return None
            
            payment_data = dict(row)
            
            # Check if this is a downgrade (new subscription has lower limits than current)
            current_subscription_id = payment_data.get('current_subscription_id')
            if current_subscription_id and current_subscription_id != payment_data['subscription_id']:
                # Get current subscription limits
                current_sub = await conn.fetchrow("""
                    SELECT beats_limit, loops_limit FROM subscriptions WHERE id = $1
                """, current_subscription_id)
                
                if current_sub:
                    current_beats = current_sub['beats_limit']
                    current_loops = current_sub['loops_limit']
                    new_beats = payment_data['beats_limit']
                    new_loops = payment_data['loops_limit']
                    
                    # Check if new subscription has lower limits (downgrade)
                    if new_beats < current_beats or new_loops < current_loops:
                        payment_data['is_downgrade'] = True
                        payment_data['current_beats_limit'] = current_beats
                        payment_data['current_loops_limit'] = current_loops
            
            return payment_data
        finally:
            await self.release_connection(conn)
    
    # Методы для очистки
    async def cleanup_expired_promocodes(self):
        """Очистка истекших промокодов"""
        conn = await self.get_connection()
        try:
            await conn.execute("""
                DELETE FROM promocodes 
                WHERE expires_at IS NOT NULL AND expires_at < CURRENT_TIMESTAMP
            """)
        finally:
            await self.release_connection(conn)
    
    async def cleanup_expired_ar_links(self):
        """Очистка истекших A&R ссылок"""
        conn = await self.get_connection()
        try:
            await conn.execute("""
                DELETE FROM ar_invite_links 
                WHERE expires_at IS NOT NULL AND expires_at < CURRENT_TIMESTAMP
            """)
        finally:
            await self.release_connection(conn)
    
    # Методы для сброса лимитов
    
    async def get_users_to_notify_limits(self) -> List[Dict[str, Any]]:
        """Получение пользователей для уведомления о лимитах"""
        conn = await self.get_connection()
        try:
            # Здесь можно добавить логику получения пользователей для уведомления
            # Пока возвращаем пустой список
            return []
        finally:
            await self.release_connection(conn)
    
    async def get_user_subscription_info(self, telegram_id: int, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
        """Get detailed user subscription information (OPTIMIZED - single query with JOIN)"""
        conn = await self.get_connection()
        try:
            # ОПТИМИЗАЦИЯ: Один запрос с JOIN вместо 4 отдельных запросов
            row = await conn.fetchrow("""
                SELECT
                    u.*,
                    s.id as sub_id,
                    s.name_ru as sub_name_ru,
                    s.name_en as sub_name_en,
                    s.beats_limit,
                    s.loops_limit,
                    s.duration_days,
                    s.price,
                    s.price_en,
                    s.price_ru,
                    s.price_xtr,
                    s.is_active as sub_is_active
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id = $1
            """, telegram_id)

            if not row:
                return None

            # Преобразуем row в словари
            user = {
                'id': row['id'],
                'telegram_id': row['telegram_id'],
                'username': row['username'],
                'nickname': row['nickname'],
                'lang': row['lang'],
                'subscription_id': row['subscription_id'],
                'beats_left': row['beats_left'],
                'loops_left': row['loops_left'],
                'created_at': row['created_at'],
                'subscription_expiry': row['subscription_expiry'],
                'role': row.get('role', 'user'),  # Роль уже есть в user таблице
                'notify_limits': row.get('notify_limits', True)
            }

            subscription = {
                'id': row['sub_id'],
                'name_ru': row['sub_name_ru'],
                'name_en': row['sub_name_en'],
                'beats_limit': row['beats_limit'],
                'loops_limit': row['loops_limit'],
                'duration_days': row['duration_days'],
                'price': row['price'],
                'price_en': row['price_en'],
                'price_ru': row['price_ru'],
                'price_xtr': row['price_xtr'],
                'is_active': row['sub_is_active']
            } if row['sub_id'] else None

            expiry_date = row['subscription_expiry']

            # Check if subscription is active based on expiry date
            is_active = True
            if expiry_date:
                if expiry_date < datetime.now():
                    is_active = False
            else:
                # If no expiry date, check if it's a permanent subscription (like Basic/Test)
                if subscription and self.is_subscription_permanent(subscription):
                    is_active = True  # Permanent subscriptions are always active
                else:
                    is_active = False  # Paid subscriptions without expiry are inactive

            # Calculate days left
            days_left = None
            if expiry_date and expiry_date > datetime.now():
                days_left = (expiry_date - datetime.now()).days

            # Роль уже получена в основном запросе (user['role'])
            user_role = user.get('role', 'user')

            return {
                'user': user,
                'subscription': subscription,
                'is_active': is_active,
                'days_left': days_left,
                'expiry_date': expiry_date.isoformat() if expiry_date else None,
                'role': user_role
            }
        finally:
            await self.release_connection(conn)
    
    async def get_user_ar_access(self, telegram_id: int) -> bool:
        """Check if user has A&R access"""
        try:
            # A&R доступ только по максимальной подписке
            user = await self.get_user(telegram_id)
            if not user:
                logger.debug(f"User {telegram_id} not found for A&R access check")
                return False

            subscription_id = user.get('subscription_id')
            logger.debug(f"User {telegram_id} has subscription_id: {subscription_id}")

            # Доступ ТОЛЬКО если подписка уровня 3 (PREMIUM)
            if subscription_id == 3:
                logger.info(f"✅ User {telegram_id} has A&R access (subscription_id={subscription_id})")
                return True

            # Дополнительно проверяем по названию подписки
            subscription = await self.get_subscription(subscription_id)
            if subscription:
                sub_name = subscription.get('name_en', '').upper()
                logger.debug(f"Subscription name: {sub_name}")
                if sub_name == 'PREMIUM':
                    logger.info(f"✅ User {telegram_id} has A&R access (subscription={sub_name})")
                    return True

            logger.info(f"❌ User {telegram_id} does NOT have A&R access (subscription_id={subscription_id})")
            return False
        except Exception as e:
            logger.error(f"Error checking A&R access for {telegram_id}: {e}")
            return False

    async def toggle_promocode_status(self, code: str) -> bool:
        """Toggle promocode active status"""
        conn = await self.get_connection()
        try:
            # First get current status
            current_status = await conn.fetchval(
                "SELECT is_active FROM promocodes WHERE code = $1", code
            )
            if current_status is None:
                return False
            
            # Toggle the status
            new_status = not current_status
            await conn.execute(
                "UPDATE promocodes SET is_active = $1 WHERE code = $2", new_status, code
            )
            return True
        except Exception as e:
            logger.error(f"Error toggling promocode status: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def is_promocode_valid(self, code: str, user_id: int, subscription_id: int = None) -> tuple[bool, str]:
        """Check if promocode is valid for user"""
        try:
            conn = await self.get_connection()
            
            # Get promocode info
            promocode = await conn.fetchrow(
                "SELECT * FROM promocodes WHERE code = $1", code
            )
            
            if not promocode:
                return False, "Промокод не найден" if subscription_id else "Promocode not found"
            
            promocode = dict(promocode)
            
            # Check if promocode is active
            if not promocode.get('is_active', True):
                return False, "Промокод неактивен" if subscription_id else "Promocode is inactive"
            
            # Check if promocode has expired
            if promocode.get('expires_at') and promocode['expires_at'] < datetime.now():
                return False, "Промокод истек" if subscription_id else "Promocode has expired"
            
            # Check usage limit
            if promocode.get('max_uses') and promocode.get('current_uses', 0) >= promocode['max_uses']:
                return False, "Лимит использований промокода исчерпан" if subscription_id else "Promocode usage limit exceeded"
            
            # Check if user has already used this promocode
            # Note: This would require a user_promocodes table to track usage per user
            # For now, we'll skip this check
            
            return True, ""
            
        except Exception as e:
            logger.error(f"Error checking promocode validity: {e}")
            return False, "Ошибка проверки промокода" if subscription_id else "Error checking promocode"
        finally:
            await self.release_connection(conn)

    async def user_has_pending_payment(self, user_id: int) -> bool:
        """Check if user has pending payment"""
        conn = await self.get_connection()
        try:
            # Check if user has any pending payments
            pending_payment = await conn.fetchval(
                "SELECT id FROM payments WHERE user_id = $1 AND status = 'pending' LIMIT 1",
                user_id
            )
            return pending_payment is not None
        except Exception as e:
            logger.error(f"Error checking pending payment: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def list_promocodes(self) -> List[Dict[str, Any]]:
        """List all promocodes"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("SELECT * FROM promocodes ORDER BY created_at DESC")
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def delete_promocode(self, code: str) -> bool:
        """Delete promocode"""
        conn = await self.get_connection()
        try:
            result = await conn.execute("DELETE FROM promocodes WHERE code = $1", code)
            return result != "DELETE 0"
        finally:
            await self.release_connection(conn)

    async def get_all_users(self) -> List[Dict[str, Any]]:
        """Get all users"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT u.*, s.name_ru as subscription_name, s.name_en as subscription_name_en,
                       s.beats_limit, s.loops_limit, s.duration_days
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                ORDER BY u.created_at DESC
            """)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def get_active_users(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recently active users for cache warming"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT u.*, s.name_ru as subscription_name, s.name_en as subscription_name_en
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.last_activity_at > CURRENT_TIMESTAMP - INTERVAL '7 days'
                ORDER BY u.last_activity_at DESC
                LIMIT $1
            """, limit)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def get_morning_active_users(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get users active in morning hours for predictive caching"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT DISTINCT u.*
                FROM users u
                WHERE EXTRACT(HOUR FROM u.last_activity_at AT TIME ZONE 'Europe/Moscow') BETWEEN 7 AND 10
                  AND u.last_activity_at > CURRENT_TIMESTAMP - INTERVAL '30 days'
                ORDER BY u.last_activity_at DESC
                LIMIT $1
            """, limit)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def get_evening_statistics(self) -> Dict[str, Any]:
        """Get evening statistics for scheduled caching"""
        conn = await self.get_connection()
        try:
            stats = await conn.fetchrow("""
                SELECT
                    COUNT(DISTINCT telegram_id) as active_users,
                    COUNT(*) as total_messages,
                    AVG(CASE WHEN subscription_id > 0 THEN 1 ELSE 0 END) as paid_user_ratio
                FROM users
                WHERE EXTRACT(HOUR FROM last_activity_at AT TIME ZONE 'Europe/Moscow') BETWEEN 18 AND 22
                  AND last_activity_at > CURRENT_TIMESTAMP - INTERVAL '1 day'
            """)
            return dict(stats) if stats else {}
        finally:
            await self.release_connection(conn)

    async def get_active_promocodes(self) -> List[Dict[str, Any]]:
        """Get active promocodes for cache warming"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch("""
                SELECT * FROM promocodes
                WHERE is_active = true
                  AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
                  AND (used_count < max_uses OR max_uses IS NULL)
                ORDER BY created_at DESC
            """)
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def create_user(self, user_data: Dict[str, Any]) -> int:
        """Create new user (race-condition safe with UPSERT)"""
        conn = await self.get_connection()
        try:
            # Get default subscription (ID 0 - free subscription)
            default_subscription = await self.get_subscription(0, include_inactive=True)
            if not default_subscription:
                # Fallback if subscription 0 doesn't exist
                beats_limit = 8
                loops_limit = 4
            else:
                beats_limit = default_subscription['beats_limit']
                loops_limit = default_subscription['loops_limit']

            # UPSERT: вставляем или возвращаем существующего (атомарная операция, race-condition safe)
            user_id = await conn.fetchval("""
                INSERT INTO users (telegram_id, username, nickname, lang, subscription_id, beats_left, loops_left, notify_limits)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                ON CONFLICT (telegram_id) DO UPDATE
                SET username = EXCLUDED.username,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING id
            """, user_data['telegram_id'], user_data['username'], user_data['nickname'],
                 user_data['lang'], 0, beats_limit, loops_limit, user_data.get('notify_limits', True))
            return user_id
        finally:
            await self.release_connection(conn)

    async def update_user(self, telegram_id: int, **kwargs) -> bool:
        """Update user data with SQL injection protection"""
        if not kwargs:
            return False

        # Whitelist разрешенных полей для защиты от SQL-инъекций
        ALLOWED_FIELDS = {
            'username', 'nickname', 'lang', 'subscription_id',
            'notify_limits', 'beats_left', 'loops_left',
            'role', 'bits_used', 'loops_used'
        }

        # Валидируем все поля перед использованием
        for field in kwargs.keys():
            if field not in ALLOWED_FIELDS:
                logger.error(f"❌ SQL Injection attempt blocked: invalid field '{field}'")
                raise ValueError(f"Invalid field: {field}")

        logger.info(f"Fields to update: {list(kwargs.keys())}")
        logger.info(f"Values to update: {list(kwargs.values())}")

        cache_service = CacheService()
        conn = await self.get_connection()
        try:
            # Строим безопасный параметризованный запрос
            set_parts = []
            param_counter = 1
            query_values = []

            for field, value in kwargs.items():
                set_parts.append(f"{field} = ${param_counter}")
                query_values.append(value)
                param_counter += 1

            # Добавляем updated_at как CURRENT_TIMESTAMP
            set_parts.append("updated_at = CURRENT_TIMESTAMP")

            # Добавляем WHERE условие
            set_parts_str = ", ".join(set_parts)
            query = f"UPDATE users SET {set_parts_str} WHERE telegram_id = ${param_counter}"
            query_values.append(telegram_id)

            logger.info(f"Generated SQL query: {query}")
            logger.info(f"Query values: {query_values}")

            # Выполняем запрос с параметрами
            await conn.execute(query, *query_values)

            # Инвалидируем кэш пользователя после обновления
            await cache_service.invalidate_user_data(telegram_id)

            logger.info(f"Successfully updated user {telegram_id} with fields: {list(kwargs.keys())}")
            return True
        finally:
            await self.release_connection(conn)

    async def update_user_role(self, telegram_id: int, role: str) -> bool:
        """Update user role (admin, moderator, user, superadmin)"""
        valid_roles = ['user', 'moderator', 'admin', 'superadmin']
        if role not in valid_roles:
            logger.error(f"Invalid role: {role}")
            return False

        conn = await self.get_connection()
        try:
            await conn.execute(
                "UPDATE users SET role = $1, updated_at = CURRENT_TIMESTAMP WHERE telegram_id = $2",
                role, telegram_id
            )

            # Инвалидируем кэш пользователя после обновления роли
            await cache_service.invalidate_user_data(telegram_id)

            # Инвалидируем кеш роли
            from src.core.user_role_cache import invalidate_user_role_cache
            await invalidate_user_role_cache(telegram_id)

            logger.info(f"Successfully updated user {telegram_id} role to: {role}")
            return True
        except Exception as e:
            logger.error(f"Error updating user role: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def use_limit(self, telegram_id: int, limit_type: str) -> bool:
        """Use one limit (beats or loops)"""
        conn = await self.get_connection()
        try:
            field = f"{limit_type}_left"
            # Безопасное обновление с валидацией имени поля
            if field in ['beats_left', 'loops_left']:
                # Используем параметризованный запрос для безопасности
                if field == 'beats_left':
                    await conn.execute('''
                        UPDATE users 
                        SET beats_left = beats_left - 1
                        WHERE telegram_id = $1 AND beats_left > 0
                    ''', telegram_id)
                else:  # loops_left
                    await conn.execute('''
                        UPDATE users 
                        SET loops_left = loops_left - 1
                        WHERE telegram_id = $1 AND loops_left > 0
                    ''', telegram_id)
                
                # В PostgreSQL нет ROW_COUNT(), используем другой способ проверки
                # Проверяем, что лимит был обновлен, запросив текущее значение
                if field == 'beats_left':
                    current_limit = await conn.fetchval(
                        'SELECT beats_left FROM users WHERE telegram_id = $1', 
                        telegram_id
                    )
                else:  # loops_left
                    current_limit = await conn.fetchval(
                        'SELECT loops_left FROM users WHERE telegram_id = $1', 
                        telegram_id
                    )
                
                if current_limit is not None:
                    # Инвалидируем кэш пользователя после обновления
                    await cache_service.invalidate_user_data(telegram_id)
                    return True
                else:
                    return False
            else:
                return False
        finally:
            await self.release_connection(conn)

    async def use_multiple_limits(self, telegram_id: int, limit_type: str, count: int) -> bool:
        """Use multiple limits at once (beats or loops)"""
        conn = await self.get_connection()
        try:
            field = f"{limit_type}_left"
            # Безопасное обновление с валидацией имени поля
            if field in ['beats_left', 'loops_left']:
                # Используем параметризованный запрос для безопасности
                if field == 'beats_left':
                    await conn.execute('''
                        UPDATE users 
                        SET beats_left = beats_left - $1
                        WHERE telegram_id = $2 AND beats_left >= $1
                    ''', count, telegram_id)
                else:  # loops_left
                    await conn.execute('''
                        UPDATE users 
                        SET loops_left = loops_left - $1
                        WHERE telegram_id = $2 AND loops_left >= $1
                    ''', count, telegram_id)
                
                # В PostgreSQL нет ROW_COUNT(), используем другой способ проверки
                # Проверяем, что лимит был обновлен, запросив текущее значение
                if field == 'beats_left':
                    current_limit = await conn.fetchval(
                        'SELECT beats_left FROM users WHERE telegram_id = $1', 
                        telegram_id
                    )
                else:  # loops_left
                    current_limit = await conn.fetchval(
                        'SELECT loops_left FROM users WHERE telegram_id = $1', 
                        telegram_id
                    )
                
                if current_limit is not None:
                    # Инвалидируем кэш пользователя после обновления
                    await cache_service.invalidate_user_data(telegram_id)
                    return True
                else:
                    return False
            else:
                return False
        finally:
            await self.release_connection(conn)

    async def get_user_role(self, telegram_id: int) -> Optional[str]:
        """Get user role from users table (with caching)"""
        # Проверяем кеш
        from src.core.user_role_cache import get_role_cache
        cache = get_role_cache()
        cached = await cache.get(telegram_id)

        if cached is not None:
            return cached['role']

        # Кеша нет, делаем запрос к БД
        conn = await self.get_connection()
        try:
            # Сначала проверяем таблицу users
            result = await conn.fetchval(
                "SELECT role FROM users WHERE telegram_id = $1", telegram_id
            )
            if result:
                # Кешируем результат
                await cache.set(telegram_id, result)
                return result

            # Если нет в users, проверяем admin_roles для обратной совместимости
            result = await conn.fetchval(
                "SELECT role FROM admin_roles WHERE telegram_id = $1 AND is_active = true", telegram_id
            )

            # Кешируем результат (или 'user' если ничего не найдено)
            role = result or 'user'
            await cache.set(telegram_id, role)
            return result
        finally:
            await self.release_connection(conn)

    async def get_user_limits(self, telegram_id: int) -> Dict[str, int]:
        """Get user's current limits including subscription limits and custom limits"""
        conn = await self.get_connection()
        try:
            result = await conn.fetchrow("""
                SELECT u.id, u.telegram_id, s.beats_limit, s.loops_limit,
                       COALESCE(us.bits_used, 0) as bits_used,
                       COALESCE(us.loops_used, 0) as loops_used,
                       us.custom_beats_limit,
                       us.custom_loops_limit
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                LEFT JOIN user_subscriptions us ON us.user_id = u.id
                    AND us.subscription_id = u.subscription_id
                    AND (us.expires_at > NOW() OR us.expires_at IS NULL OR us.is_permanent = true)
                WHERE u.telegram_id = $1
                LIMIT 1
            """, telegram_id)

            if result:
                # Use custom limits if set, otherwise use subscription limits
                custom_beats = result.get('custom_beats_limit')
                custom_loops = result.get('custom_loops_limit')
                sub_beats = result.get('beats_limit', 0)
                sub_loops = result.get('loops_limit', 0)

                beats_limit = custom_beats if custom_beats is not None else sub_beats
                loops_limit = custom_loops if custom_loops is not None else sub_loops
                bits_used = result.get('bits_used', 0)
                loops_used = result.get('loops_used', 0)

                logger.debug(f"📊 get_user_limits for {telegram_id}: custom_beats={custom_beats}, sub_beats={sub_beats}, final_beats={beats_limit}")
                logger.debug(f"📊 get_user_limits for {telegram_id}: custom_loops={custom_loops}, sub_loops={sub_loops}, final_loops={loops_limit}")

                return {
                    'beats_limit': beats_limit,
                    'beats_left': max(0, beats_limit - bits_used),
                    'loops_limit': loops_limit,
                    'loops_left': max(0, loops_limit - loops_used),
                    'bits_used': bits_used,
                    'loops_used': loops_used,
                }

            return {'beats_left': 0, 'loops_left': 0, 'beats_limit': 0, 'loops_limit': 0, 'bits_used': 0, 'loops_used': 0}
        finally:
            await self.release_connection(conn)

    # Кеширование данных подписок (1800 сек)
    async def get_subscriptions(self) -> List[Dict[str, Any]]:
        """Get all subscriptions (alias for get_all_subscriptions)"""
        return await self.get_all_subscriptions()

    def is_subscription_permanent(self, subscription: Dict[str, Any]) -> bool:
        """Check if subscription is permanent (no expiration)"""
        # Only starter subscription (ID 1) is permanent
        if subscription['id'] == 1:
            return True
        
        # All other subscriptions (ID 2, 3, 4) are NOT permanent
        return False

    def get_subscription_expiry_display(self, subscription: Dict[str, Any], lang: str = 'ru') -> str:
        """Get subscription expiry display text"""
        if self.is_subscription_permanent(subscription):
            # Only starter subscription (ID 1) shows ♾️
            return "♾️" if lang == 'ru' else "♾️"
        
        # For all other subscriptions (ID 2, 3, 4), show expiry info
        if subscription.get('expires_at'):
            from datetime import datetime
            try:
                expiry_date = datetime.fromisoformat(subscription['expires_at'])
                # Make sure both dates are timezone-naive for comparison
                if expiry_date.tzinfo is not None:
                    expiry_date = expiry_date.replace(tzinfo=None)
                
                now = datetime.now()
                
                if expiry_date < now:
                    # Expired
                    return "❌ Истекла" if lang == 'ru' else "❌ Expired"
                else:
                    # Still active - show actual expiry date
                    if lang == 'ru':
                        return f"⏰ {expiry_date.strftime('%d.%m.%Y %H:%M')}"
                    else:
                        return f"⏰ {expiry_date.strftime('%d.%m.%Y %H:%M')}"
                    
            except Exception as e:
                logger.error(f"Error parsing subscription expiry: {e}")
                return "❓ Неизвестно" if lang == 'ru' else "❓ Unknown"
        else:
            # Subscription exists but no expiry date - show as active without expiry
            if lang == 'ru':
                return "⏰ Активна"
            else:
                return "⏰ Active"

    def get_subscription_level(self, subscription: Dict[str, Any]) -> int:
        """Get subscription level based on subscription ID (not limits)"""
        # Определяем уровень подписки по ID, а не по лимитам
        subscription_id = subscription['id']

        # ПРАВИЛЬНАЯ логика: ID = уровень (1:1 mapping)
        # ID 1 = Free (уровень 1)
        # ID 2 = PRO (уровень 2)
        # ID 3 = PREMIUM (уровень 3)
        # ID 4 = UNLIMITED (уровень 4)
        if subscription_id == 1:
            return 1  # Free (уровень 1)
        elif subscription_id == 2:
            return 2  # PRO (уровень 2)
        elif subscription_id == 3:
            return 3  # PREMIUM (уровень 3)
        elif subscription_id == 4:
            return 4  # UNLIMITED (уровень 4)
        else:
            # Fallback для новых подписок - определяем по лимитам
            beats = subscription.get('beats_limit', 0)
            loops = subscription.get('loops_limit', 0)
            
            if beats >= 50 and loops >= 50:
                return 5  # VIP/Ultra
            elif beats >= 25 and loops >= 25:
                return 4  # Премиум
            elif beats >= 10 and loops >= 10:
                return 3  # Стандарт
            elif beats >= 5 and loops >= 5:
                return 2  # Базовый
            else:
                return 1  # Минимальный

    async def get_available_subscription_actions(self, current_level: int, lang: str = 'ru') -> List[Dict[str, Any]]:
        """Get available subscription actions based on current level"""
        actions = []
        
        # Level 1 (Basic/Test) - can only upgrade, no renewal for free subscription
        if current_level == 1:
            available_subscription_ids = [1, 2, 3]  # ID подписок, а не уровни
            for subscription_id in available_subscription_ids:
                subscription = await self.get_subscription(subscription_id)
                if subscription:
                    actions.append({
                        'action': 'upgrade',
                        'subscription': subscription,
                        'discount': 0.0,
                        'level': self.get_subscription_level(subscription)
                    })
            # Note: No renew action for free subscription
        
        # Level 2 (PRO) - can upgrade to 3 or 4, can renew current
        elif current_level == 2:
            # Upgrade options - level 3 = subscription_id 3 (PREMIUM), level 4 = subscription_id 4 (UNLIMITED)
            available_subscription_ids = [3, 4]
            for subscription_id in available_subscription_ids:
                subscription = await self.get_subscription(subscription_id)
                if subscription:
                    target_level = self.get_subscription_level(subscription)
                    discount = self.get_subscription_discount(current_level, target_level)
                    actions.append({
                        'action': 'upgrade',
                        'subscription': subscription,
                        'discount': discount,
                        'level': target_level
                    })

            # Renew current subscription - level 2 = subscription_id 2 (PRO)
            current_subscription = await self.get_subscription(2)
            if current_subscription:
                actions.append({
                    'action': 'renew',
                    'subscription': current_subscription,
                    'discount': 0.10,  # 10% discount for renewal
                    'level': current_level
                })
        
        # Level 3 (Premium) - can upgrade to 4, can renew current
        elif current_level == 3:
            # Upgrade option - level 4 = subscription_id 4 (UNLIMITED)
            subscription = await self.get_subscription(4)
            if subscription:
                target_level = self.get_subscription_level(subscription)
                discount = self.get_subscription_discount(current_level, target_level)
                actions.append({
                    'action': 'upgrade',
                    'subscription': subscription,
                    'discount': discount,
                    'level': target_level
                })

            # Renew current subscription - level 3 = subscription_id 3 (PREMIUM)
            current_subscription = await self.get_subscription(3)
            if current_subscription:
                actions.append({
                    'action': 'renew',
                    'subscription': current_subscription,
                    'discount': 0.10,  # 10% discount for renewal
                    'level': current_level
                })
        
        # Level 4 (UNLIMITED) - no upgrades available, only renewal
        elif current_level == 4:
            # Renew current subscription - level 4 = subscription_id 4 (UNLIMITED)
            current_subscription = await self.get_subscription(4)
            if current_subscription:
                actions.append({
                    'action': 'renew',
                    'subscription': current_subscription,
                    'discount': 0.10,  # 10% discount for renewal
                    'level': current_level
                })
        
        return actions

    async def can_change_subscription(self, telegram_id: int, new_subscription_id: int, lang: str = 'ru') -> tuple[bool, str, Dict[str, Any]]:
        """
        Check if user can change to new subscription with protection against downgrade
        
        Returns:
            tuple: (can_change, message, discount_info)
        """
        user = await self.get_user(telegram_id)
        if not user:
            return False, "❌ Пользователь не найден!" if lang == 'ru' else "❌ User not found!", {}
        
        user_info = await self.get_user_subscription_info(telegram_id)
        if not user_info:
            return False, "❌ Информация о подписке не найдена!" if lang == 'ru' else "❌ Subscription info not found!", {}
        
        current_subscription = user_info['subscription']
        current_level = self.get_subscription_level(current_subscription)
        
        new_subscription = await self.get_subscription(new_subscription_id)
        if not new_subscription:
            return False, "❌ Новая подписка не найдена!" if lang == 'ru' else "❌ New subscription not found!", {}
        
        new_level = self.get_subscription_level(new_subscription)
        
        # Protection against downgrade
        if new_level < current_level:
            name_key = 'name_ru' if lang == 'ru' else 'name_en'
            current_name = current_subscription[name_key]
            new_name = new_subscription[name_key]
            
            if lang == 'ru':
                message = f"❌ Нельзя перейти на подписку более низкого уровня!\n\nТекущая: {current_name} (уровень {current_level})\nПопытка: {new_name} (уровень {new_level})"
            else:
                message = f"❌ Cannot switch to lower subscription level!\n\nCurrent: {current_name} (level {current_level})\nAttempt: {new_name} (level {new_level})"
            
            return False, message, {}
        
        # Check if this is the same subscription
        if new_level == current_level:
            name_key = 'name_ru' if lang == 'ru' else 'name_en'
            subscription_name = new_subscription[name_key]
            
            if lang == 'ru':
                message = f"ℹ️ У вас уже активна подписка {subscription_name}"
            else:
                message = f"ℹ️ You already have active {subscription_name} subscription"
            
            return False, message, {}
        
        # Check for special discounts
        discount_percent = self.get_subscription_discount(current_level, new_level)
        discount_info = {}
        
        if discount_percent > 0:
            discount_info = {
                'has_discount': True,
                'discount_percent': int(discount_percent * 100),
                'original_price': new_subscription,
                'discounted_price': self._calculate_discounted_price(new_subscription, discount_percent, lang)
            }
        
        return True, "", discount_info

    def get_subscription_discount(self, current_level: int, target_level: int) -> float:
        """Get discount percentage for subscription upgrade"""
        if current_level >= target_level:
            return 0.0

        # Updated discount logic (для апгрейдов):
        # Free (level 1) to PRO (level 2): no discount
        # PRO (level 2) to PREMIUM (level 3): 10% discount
        # PRO (level 2) to UNLIMITED (level 4): 5% discount
        # PREMIUM (level 3) to UNLIMITED (level 4): 15% discount
        if current_level == 2 and target_level == 3:
            return 0.10  # 10% discount from PRO to PREMIUM
        elif current_level == 2 and target_level == 4:
            return 0.05  # 5% discount from PRO to UNLIMITED
        elif current_level == 3 and target_level == 4:
            return 0.15  # 15% discount from PREMIUM to UNLIMITED

        return 0.0

    def _calculate_discounted_price(self, subscription: Dict[str, Any], discount_percent: float, lang: str) -> Dict[str, Any]:
        """Calculate discounted price for subscription"""
        price_key = 'price_ru' if lang == 'ru' else 'price_en'
        original_price = subscription[price_key]
        
        # Parse price (assuming format like "5000" or "$30")
        try:
            if lang == 'ru':
                # Russian prices are in rubles, format like "5000"
                if original_price.isdigit():
                    original_amount = int(original_price)
                    discounted_amount = int(original_amount * (1 - discount_percent))
                    discounted_price = f"{discounted_amount} ₽"
                else:
                    discounted_price = original_price
            else:
                # English prices are in dollars, format like "$30"
                if original_price.startswith('$'):
                    original_amount = float(original_price[1:])
                    discounted_amount = round(original_amount * (1 - discount_percent), 2)
                    discounted_price = f"${discounted_amount}"
                else:
                    discounted_price = original_price
        except Exception as e:
            logger.warning(f"Exception occurred: {e}")
            discounted_price = original_price
        
        return {
            'original': original_price,
            'discounted': discounted_price,
            'discount_percent': int(discount_percent * 100)
        }

    # REQUISITES CRUD OPERATIONS
    async def get_random_ru_requisite(self) -> Optional[Dict[str, Any]]:
        """Get random Russian requisite"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow(
                "SELECT * FROM requisites_ru WHERE is_active = true ORDER BY RANDOM() LIMIT 1"
            )
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)

    async def get_eng_requisites(self) -> Optional[Dict[str, Any]]:
        """Get English requisites"""
        conn = await self.get_connection()
        try:
            row = await conn.fetchrow(
                "SELECT * FROM requisites_eng WHERE is_active = true LIMIT 1"
            )
            return dict(row) if row else None
        finally:
            await self.release_connection(conn)

    async def update_ru_requisites(self, requisites: List[Dict[str, str]]) -> bool:
        """Update Russian requisites"""
        conn = await self.get_connection()
        try:
            # Clear existing requisites
            await conn.execute('DELETE FROM requisites_ru')
            
            # Insert new requisites
            for req in requisites:
                await conn.execute('''
                    INSERT INTO requisites_ru (bank_name, card_number, account_name)
                    VALUES ($1, $2, $3)
                ''', req.get('bank_name'), req.get('card_number'), req.get('cardholder_name'))
            
            return True
        finally:
            await self.release_connection(conn)

    async def update_eng_requisites(self, paypal_email: str, stripe_link: str, cashapp_username: str = None, apple_pay_info: str = None) -> bool:
        """Update English requisites"""
        conn = await self.get_connection()
        try:
            # Clear existing requisites
            await conn.execute('DELETE FROM requisites_eng')
            
            # Insert new requisites
            await conn.execute('''
                INSERT INTO requisites_eng (paypal_email, stripe_link, cashapp_username, apple_pay_info)
                VALUES ($1, $2, $3, $4)
            ''', paypal_email, stripe_link, cashapp_username, apple_pay_info)
            
            return True
        except Exception as e:
            logger.error(f"Error updating ENG requisites: {e}")
            return False
        finally:
            await self.release_connection(conn)

    # ARTISTS AND PRODUCERS CRUD OPERATIONS
    async def get_all_artists(self) -> List[Dict[str, Any]]:
        """Get all artists"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch(
                "SELECT * FROM artists WHERE is_active = true ORDER BY required_subscription_level ASC, name"
            )
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def get_all_producers(self) -> List[Dict[str, Any]]:
        """Get all producers"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch(
                "SELECT * FROM producers WHERE is_active = true ORDER BY required_subscription_level ASC, name"
            )
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def add_artist(self, name: str) -> int:
        """Add new artist"""
        conn = await self.get_connection()
        try:
            result = await conn.fetchval(
                "INSERT INTO artists (name) VALUES ($1) RETURNING id", name
            )
            return result
        finally:
            await self.release_connection(conn)

    async def add_producer(self, name: str) -> int:
        """Add new producer"""
        conn = await self.get_connection()
        try:
            result = await conn.fetchval(
                "INSERT INTO producers (name) VALUES ($1) RETURNING id", name
            )
            return result
        finally:
            await self.release_connection(conn)

    async def remove_artist(self, artist_id: int) -> bool:
        """Remove artist (set inactive)"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                "UPDATE artists SET is_active = false WHERE id = $1", artist_id
            )
            return True
        finally:
            await self.release_connection(conn)

    async def remove_producer(self, producer_id: int) -> bool:
        """Remove producer (set inactive)"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                "UPDATE producers SET is_active = false WHERE id = $1", producer_id
            )
            return True
        finally:
            await self.release_connection(conn)

    # LIMITS MANAGEMENT
    async def reset_all_limits(self) -> bool:
        """Reset all users' daily limits to their subscription defaults"""
        conn = await self.get_connection()
        try:
            # PERFORMANCE: Use single UPDATE with JOIN instead of N+1 queries
            # This is dramatically faster for large user bases
            await conn.execute("""
                UPDATE users u
                SET
                    beats_left = s.beats_limit,
                    loops_left = s.loops_limit
                FROM subscriptions s
                WHERE u.subscription_id = s.id
            """)

            return True
        finally:
            await self.release_connection(conn)

    async def reset_user_limits(self, user_id: int) -> bool:
        """Reset specific user limits to subscription limits"""
        conn = await self.get_connection()
        try:
            # Получаем telegram_id пользователя для инвалидации кэша
            telegram_id = await conn.fetchval("SELECT telegram_id FROM users WHERE id = $1", user_id)

            # Reset limits to subscription limits instead of 0
            await conn.execute("""
                UPDATE users
                SET beats_left = COALESCE((SELECT beats_limit FROM subscriptions WHERE id = users.subscription_id), 0),
                    loops_left = COALESCE((SELECT loops_limit FROM subscriptions WHERE id = users.subscription_id), 0)
                WHERE id = $1
            """, user_id)

            # Инвалидируем кэш пользователя после сброса лимитов
            if telegram_id:
                await cache_service.invalidate_user_data(telegram_id)

            return True
        finally:
            await self.release_connection(conn)

    async def add_limits_to_user(self, telegram_id: int, beats: int, loops: int) -> bool:
        """Add limits to specific user by telegram_id"""
        conn = await self.get_connection()
        try:
            await conn.execute("UPDATE users SET beats_left = beats_left + $1, loops_left = loops_left + $2 WHERE telegram_id = $3",
                beats, loops, telegram_id
            )
            
            # Инвалидируем кэш пользователя после изменения лимитов
            await cache_service.invalidate_user_data(telegram_id)
            
            return True
        finally:
            await self.release_connection(conn)
    
    async def extend_subscription(self, telegram_id: int, subscription_id: int = None, days: int = 30) -> bool:
        """Extend user subscription by specified number of days"""
        logger.debug(f"Extending subscription for user {telegram_id}, days: {days}")
        conn = await self.get_connection()
        try:
            # Use transaction for consistency
            async with conn.transaction():
                # Get current user info
                user_row = await conn.fetchrow(
                    "SELECT subscription_id, subscription_expiry FROM users WHERE telegram_id = $1", telegram_id
                )
                
                if not user_row:
                    logger.debug(f"User {telegram_id} not found")
                    return False
                
                # If subscription_id is not provided, use current subscription
                if subscription_id is None:
                    subscription_id = user_row['subscription_id']
                
                current_expiry = user_row['subscription_expiry']
                logger.debug(f"Current expiry: {current_expiry}")

                # Используем московское время
                import pytz
                msk_tz = pytz.timezone('Europe/Moscow')
                now_msk = datetime.now(msk_tz)

                if current_expiry:
                    # Конвертируем current_expiry в московское время если нужно
                    if current_expiry.tzinfo is not None:
                        current_expiry_msk = current_expiry.astimezone(msk_tz)
                    else:
                        # Если без timezone - считаем UTC и конвертируем в МСК
                        utc_tz = pytz.UTC
                        current_expiry_utc = utc_tz.localize(current_expiry)
                        current_expiry_msk = current_expiry_utc.astimezone(msk_tz)

                    # Add days to current expiry (if current expiry is in the future)
                    if current_expiry_msk > now_msk:
                        new_expiry = current_expiry_msk + timedelta(days=days)
                        logger.debug(f"Adding {days} days to current expiry: {new_expiry}")
                    else:
                        # If expired, start from now (московское время)
                        new_expiry = now_msk + timedelta(days=days)
                        logger.debug(f"Subscription expired, starting from now: {new_expiry}")
                else:
                    # Set new expiry from current date (московское время)
                    new_expiry = now_msk + timedelta(days=days)
                    logger.debug(f"No current expiry, setting from now: {new_expiry}")
                
                # Update user subscription expiry (keep same subscription_id unless upgrading)
                result = await conn.execute("""
                    UPDATE users 
                    SET subscription_id = $1, subscription_expiry = $2, updated_at = CURRENT_TIMESTAMP
                    WHERE telegram_id = $3
                """, subscription_id, new_expiry, telegram_id)
                
                logger.debug(f"Update result: {result}")
                
                # Invalidate user cache after subscription change
                await cache_service.invalidate_user_data(telegram_id)
                
                # Принудительно обновляем кэш пользователя
                await self.get_user(telegram_id)
                
                return True
        finally:
            await self.release_connection(conn)
    
    async def extend_subscription_by_months(self, telegram_id: int, months: int = 1) -> bool:
        """Extend subscription by months (for SQLite compatibility)"""
        return await self.extend_subscription(telegram_id, None, months * 30)
    
    async def update_subscription_expiry(self, telegram_id: int, new_expiry: datetime) -> bool:
        """Update subscription expiry date for user"""
        conn = await self.get_connection()
        try:
            await conn.execute("""
                UPDATE users 
                SET subscription_expiry = $1, updated_at = CURRENT_TIMESTAMP
                WHERE telegram_id = $2
            """, new_expiry, telegram_id)
            
            # Инвалидируем кэш пользователя после изменения даты истечения подписки
            await cache_service.invalidate_user_data(telegram_id)
            
            return True
        finally:
            await self.release_connection(conn)
    
    async def set_planned_subscription(self, telegram_id: int, subscription_id: int) -> bool:
        """Set planned subscription for user (for downgrades)"""
        conn = await self.get_connection()
        try:
            # This method is used for planning subscription changes
            # For now, just return True as the actual change happens later
            return True
        finally:
            await self.release_connection(conn)

    # ADMIN ROLE MANAGEMENT
    async def update_admin_role(self, telegram_id: int, new_role: str) -> bool:
        """Update admin role"""
        try:
            conn = await self.get_connection()
            await conn.execute(
                "UPDATE admin_roles SET role = $1 WHERE telegram_id = $2 AND is_active = true",
                new_role, telegram_id
            )
            return True
        except Exception as e:
            logger.error(f"Error updating admin role: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def is_super_admin(self, telegram_id: int) -> bool:
        """Check if user is super admin"""
        role = await self.get_user_role(telegram_id)
        return role == 'super_admin'

    async def is_admin(self, telegram_id: int) -> bool:
        """Check if user is admin or super admin"""
        role = await self.get_user_role(telegram_id)
        return role in ['admin', 'super_admin']

    async def is_moderator(self, telegram_id: int) -> bool:
        """Check if user is moderator, admin or super admin"""
        role = await self.get_user_role(telegram_id)
        return role in ['moderator', 'admin', 'super_admin']

    async def can_manage_artists_producers(self, telegram_id: int) -> bool:
        """Check if user can manage artists and producers"""
        role = await self.get_user_role(telegram_id)
        return role in ['moderator', 'admin', 'super_admin']

    async def can_manage_subscriptions(self, telegram_id: int) -> bool:
        """Check if user can manage subscriptions"""
        role = await self.get_user_role(telegram_id)
        return role in ['admin', 'super_admin']

    async def can_manage_requisites(self, telegram_id: int) -> bool:
        """Check if user can manage requisites"""
        role = await self.get_user_role(telegram_id)
        return role == 'super_admin'

    async def can_manage_admins(self, telegram_id: int) -> bool:
        """Check if user can manage other admins"""
        role = await self.get_user_role(telegram_id)
        return role == 'super_admin'

    async def can_manage_users(self, telegram_id: int) -> bool:
        """Check if user can manage users"""
        role = await self.get_user_role(telegram_id)
        return role in ['moderator', 'admin', 'super_admin']

    async def can_manage_limits(self, telegram_id: int) -> bool:
        """Check if user can manage limits"""
        role = await self.get_user_role(telegram_id)
        return role in ['admin', 'super_admin']

    async def can_manage_promocodes(self, telegram_id: int) -> bool:
        """Check if user can manage promocodes"""
        role = await self.get_user_role(telegram_id)
        return role in ['admin', 'super_admin']
    
    # SUBSCRIPTION MANAGEMENT METHODS
    async def update_subscription_name(self, subscription_id: int, name_ru: str = None, name_en: str = None) -> bool:
        """Update subscription name"""
        conn = await self.get_connection()
        try:
            if name_ru:
                await conn.execute(
                    "UPDATE subscriptions SET name_ru = $1 WHERE id = $2", name_ru, subscription_id
                )
            if name_en:
                await conn.execute(
                    "UPDATE subscriptions SET name_en = $1 WHERE id = $2", name_en, subscription_id
                )

            # Очищаем кэш подписки
            try:
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id} after name update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        finally:
            await self.release_connection(conn)
    
    async def update_subscription_description(self, subscription_id: int, description_ru: str = None, description_en: str = None) -> bool:
        """Update subscription description"""
        conn = await self.get_connection()
        try:
            if description_ru:
                await conn.execute(
                    "UPDATE subscriptions SET description_ru = $1 WHERE id = $2", description_ru, subscription_id
                )
            if description_en:
                await conn.execute(
                    "UPDATE subscriptions SET description_en = $1 WHERE id = $2", description_en, subscription_id
                )

            # Очищаем кэш подписки
            try:
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id} after description update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        finally:
            await self.release_connection(conn)
    
    async def update_subscription_price(self, subscription_id: int, price_ru: str = None, price_en: str = None) -> bool:
        """Update subscription price"""
        conn = await self.get_connection()
        try:
            logger.info(f"Updating subscription {subscription_id}: price_ru={price_ru}, price_en={price_en}")
            
            # Check if subscription exists first
            check_row = await conn.fetchrow("SELECT id, name_en, price_en FROM subscriptions WHERE id = $1", subscription_id)
            if not check_row:
                logger.error(f"Subscription {subscription_id} not found")
                return False
            
            logger.debug(f"Found subscription: {check_row}")
            
            if price_ru:
                result = await conn.execute(
                    "UPDATE subscriptions SET price_ru = $1 WHERE id = $2", price_ru, subscription_id
                )
                logger.debug(f"Updated price_ru: {result}")
                
            if price_en:
                # Convert to float to ensure proper decimal handling
                price_en_float = float(price_en)
                result = await conn.execute(
                    "UPDATE subscriptions SET price_en = $1 WHERE id = $2", price_en_float, subscription_id
                )
                logger.debug(f"Updated price_en: {result} (value: {price_en_float})")
            
            # Verify the update
            row = await conn.fetchrow("SELECT price_en FROM subscriptions WHERE id = $1", subscription_id)
            logger.debug(f"Current price_en after update: {row['price_en'] if row else 'Not found'}")
            
            # Clear subscription cache after price update
            # cache_service уже импортирован в начале файла
            # Очищаем кэш подписки
            if hasattr(cache_service, 'invalidate_subscription_data'):
                await cache_service.invalidate_subscription_data(subscription_id)
            
            # Очищаем все варианты ключей кэша
            try:
                await cache_service.delete(f"subscription:{subscription_id}:False")
                await cache_service.delete(f"subscription:{subscription_id}:True")
                await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id}")
            except Exception as cache_error:
                logger.warning(f"Could not clear cache: {cache_error}")
            
            return True
        except Exception as e:
            logger.error(f"Error updating subscription price: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            await self.release_connection(conn)

    async def update_subscription_limits(self, subscription_id: int, beats_limit: int = None, loops_limit: int = None) -> bool:
        """Update subscription limits (beats and loops)"""
        conn = await self.get_connection()
        try:
            if beats_limit is not None:
                await conn.execute(
                    "UPDATE subscriptions SET beats_limit = $1 WHERE id = $2", beats_limit, subscription_id
                )
            if loops_limit is not None:
                await conn.execute(
                    "UPDATE subscriptions SET loops_limit = $1 WHERE id = $2", loops_limit, subscription_id
                )

            # Очищаем кэш подписки
            try:
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id} after limits update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error updating subscription limits: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def update_subscription_price_xtr(self, subscription_id: int, price_xtr: int) -> bool:
        """Update subscription price in XTR stars"""
        conn = await self.get_connection()
        try:
            logger.info(f"Updating subscription {subscription_id} with price_xtr: {price_xtr}")
            
            # Check if subscription exists first
            check_row = await conn.fetchrow("SELECT id, name_en, price_xtr FROM subscriptions WHERE id = $1", subscription_id)
            if not check_row:
                logger.error(f"Subscription {subscription_id} not found")
                return False
            
            logger.debug(f"Found subscription: {check_row}")
            
            result = await conn.execute(
                "UPDATE subscriptions SET price_xtr = $1 WHERE id = $2",
                price_xtr, subscription_id
            )
            logger.debug(f"Update result: {result}")
            
            # Verify the update
            row = await conn.fetchrow("SELECT price_xtr FROM subscriptions WHERE id = $1", subscription_id)
            logger.debug(f"Current price_xtr after update: {row['price_xtr'] if row else 'Not found'}")
            
            # Clear subscription cache after price update
            # cache_service уже импортирован в начале файла
            # Очищаем кэш подписки
            if hasattr(cache_service, 'invalidate_subscription_data'):
                await cache_service.invalidate_subscription_data(subscription_id)
            
            # Очищаем все варианты ключей кэша
            try:
                await cache_service.delete(f"subscription:{subscription_id}:False")
                await cache_service.delete(f"subscription:{subscription_id}:True")
                await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id}")
            except Exception as cache_error:
                logger.warning(f"Could not clear cache: {cache_error}")
            
            return True
        except Exception as e:
            logger.error(f"Error updating subscription price_xtr: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            await self.release_connection(conn)

    async def get_subscription_price_xtr(self, subscription_id: int) -> Optional[int]:
        """Get subscription price in XTR stars"""
        conn = await self.get_connection()
        try:
            price_xtr = await conn.fetchval(
                "SELECT price_xtr FROM subscriptions WHERE id = $1 AND is_active = true",
                subscription_id
            )
            return price_xtr
        except Exception as e:
            logger.error(f"Error getting subscription price_xtr: {e}")
            return None
        finally:
            await self.release_connection(conn)

    async def update_subscription(self, subscription_id: int, **kwargs) -> bool:
        """General method to update subscription fields"""
        conn = await self.get_connection()
        try:
            if not kwargs:
                return False
            
            # Handle specific fields
            if 'beats_limit' in kwargs or 'loops_limit' in kwargs:
                return await self.update_subscription_limits(
                    subscription_id, 
                    beats_limit=kwargs.get('beats_limit'),
                    loops_limit=kwargs.get('loops_limit')
                )
            elif 'name_ru' in kwargs or 'name_en' in kwargs:
                return await self.update_subscription_name(
                    subscription_id,
                    name_ru=kwargs.get('name_ru'),
                    name_en=kwargs.get('name_en')
                )
            elif 'description_ru' in kwargs or 'description_en' in kwargs:
                return await self.update_subscription_description(
                    subscription_id,
                    description_ru=kwargs.get('description_ru'),
                    description_en=kwargs.get('description_en')
                )
            elif 'price_ru' in kwargs or 'price_en' in kwargs:
                return await self.update_subscription_price(
                    subscription_id,
                    price_ru=kwargs.get('price_ru'),
                    price_en=kwargs.get('price_en')
                )
            else:
                # Generic update for other fields with SQL injection protection
                # Whitelist разрешённых полей для защиты от SQL-инъекций
                ALLOWED_SUBSCRIPTION_FIELDS = {
                    'name_ru', 'name_en', 'price_ru', 'price_en',
                    'beats_limit', 'loops_limit', 'description_ru',
                    'description_en', 'is_active', 'stars_price'
                }

                for field, value in kwargs.items():
                    if value is not None:
                        # Валидация имени поля через whitelist
                        if field not in ALLOWED_SUBSCRIPTION_FIELDS:
                            logger.error(f"❌ SQL Injection attempt blocked: invalid subscription field '{field}'")
                            continue

                        # Безопасный SQL запрос с валидированным полем
                        query = f"UPDATE subscriptions SET {field} = $1 WHERE id = $2"
                        await conn.execute(query, value, subscription_id)
                return True
        except Exception as e:
            logger.error(f"Error in update_subscription: {e}")
            return False
        finally:
            await self.release_connection(conn)
    
    async def assign_subscription(self, telegram_id: int, subscription_id: int) -> bool:
        """Assign subscription to user with transaction"""
        logger.debug(f"Assigning subscription {subscription_id} to user {telegram_id}")
        conn = await self.get_connection()
        try:
            # Начинаем транзакцию
            async with conn.transaction():
                # Get user by telegram_id
                user = await self.get_user(telegram_id)
                if not user:
                    logger.debug(f"User {telegram_id} not found")
                    return False

                # Get subscription details
                subscription = await self.get_subscription(subscription_id)
                if not subscription:
                    logger.debug(f"Subscription {subscription_id} not found")
                    return False

                logger.debug(f"Found subscription: {subscription}")

                # Check if user has planned subscription (downgrade case)
                if user.get('planned_subscription_id') == subscription_id:
                    logger.debug(f"Planned downgrade detected, clearing planned subscription")
                    # This is a planned downgrade - don't activate immediately
                    # Just clear the planned subscription data
                    await conn.execute(
                        "UPDATE users SET planned_subscription_id = NULL, planned_subscription_start = NULL WHERE telegram_id = $1",
                        telegram_id
                    )
                    return True

                # Calculate expiry date (30 days from now) в московском времени
                from datetime import datetime, timedelta
                import pytz
                msk_tz = pytz.timezone('Europe/Moscow')
                expiry_date = datetime.now(msk_tz) + timedelta(days=30)
                logger.debug(f"Setting expiry date to: {expiry_date}")

                # Update user subscription with expiry date and limits
                result = await conn.execute("""
                    UPDATE users
                    SET subscription_id = $1,
                        subscription_expiry = $2,
                        beats_left = $3,
                        loops_left = $4,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE telegram_id = $5
                """, subscription_id, expiry_date, subscription['beats_limit'], subscription['loops_limit'], telegram_id)

                logger.debug(f"Update result: {result}")

            # Инвалидируем кэш ПОСЛЕ завершения транзакции для предотвращения race conditions
            try:
                # Импортируем глобальную функцию для invalidации всех связанных кешей
                from unified_cache_system import invalidate_user_data, clear_user_cache

                # Инвалидируем все кеши пользователя (user:, session:, payment:)
                await invalidate_user_data(telegram_id)
                await clear_user_cache(telegram_id)

                # Также используем cache_service для двойной гарантии
                await cache_service.invalidate_user_data(telegram_id)
                await cache_service.invalidate_user_related_data(telegram_id)

                logger.info(f"✅ Cache invalidated for user {telegram_id} after subscription assignment")
            except Exception as e:
                logger.warning(f"⚠️ Cache invalidation error (non-critical): {e}")

            # Инвалидируем кэш подписок
            try:
                await cache_service.invalidate_subscription_data(subscription_id)
            except AttributeError:
                logger.debug("cache_service.invalidate_subscription_data not available")

            return True
        finally:
            await self.release_connection(conn)

    async def mark_promocode_used(self, user_id: int, promocode_id: int) -> bool:
        """
        Mark promocode as used by user.

        SECURITY FIX: Atomic check-and-increment to prevent race conditions
        where multiple concurrent requests could exceed max_uses.
        """
        conn = await self.get_connection()
        try:
            # Check if already used by this user
            existing = await conn.fetchval(
                "SELECT 1 FROM used_promocodes WHERE promocode_id = $1 AND user_id = $2",
                promocode_id, user_id
            )

            if existing:
                logger.warning(f"Promocode {promocode_id} already used by user {user_id}")
                return False

            # SECURITY FIX: Atomic check-and-increment in single query
            # Only increments if max_uses is NULL (unlimited) OR current_uses < max_uses
            updated = await conn.fetchval(
                """
                UPDATE promocodes
                SET current_uses = current_uses + 1
                WHERE id = $1
                  AND (max_uses IS NULL OR current_uses < max_uses)
                RETURNING id
                """,
                promocode_id
            )

            if not updated:
                # Either promocode doesn't exist or max_uses exceeded
                promocode_exists = await conn.fetchval(
                    "SELECT 1 FROM promocodes WHERE id = $1", promocode_id
                )
                if not promocode_exists:
                    logger.warning(f"❌ Promocode {promocode_id} does not exist")
                else:
                    logger.warning(f"❌ Promocode {promocode_id} max_uses exceeded")
                return False

            # Add to used_promocodes table (after successful increment)
            await conn.execute(
                "INSERT INTO used_promocodes (promocode_id, user_id) VALUES ($1, $2)",
                promocode_id, user_id
            )

            return True
        except Exception as e:
            if "duplicate key value violates unique constraint" in str(e):
                logger.warning(f"Promocode {promocode_id} already used by user {user_id} (constraint violation)")
                return False
            logger.error(f"Error marking promocode as used: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def has_accepted_agreement(self, user_id: int) -> bool:
        """Check if user has accepted the agreement"""
        conn = await self.get_connection()
        try:
            result = await conn.fetchval(
                "SELECT COUNT(*) FROM user_agreements WHERE user_id = $1", user_id
            )
            return result > 0
        finally:
            await self.release_connection(conn)

    async def accept_agreement(self, user_id: int, language: str) -> bool:
        """Mark user agreement as accepted"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                """
                INSERT INTO user_agreements (user_id, language)
                VALUES ($1, $2)
                ON CONFLICT (user_id)
                DO UPDATE SET language = EXCLUDED.language, accepted_at = CURRENT_TIMESTAMP
                """,
                user_id, language
            )
            
            # Invalidate cache for this user to ensure fresh data is loaded
            try:
                # Используем унифицированную систему кеширования
                # Get telegram_id from user_id
                telegram_id = await conn.fetchval("SELECT telegram_id FROM users WHERE id = $1", user_id)
                if telegram_id:
                    await cache_service.invalidate_user_data(telegram_id)
            except Exception as e:
                logger.warning(f"Could not invalidate cache after agreement acceptance: {e}")
            
            return True
        except Exception as e:
            logger.error(f"Error accepting agreement: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def reset_daily_limits(self):
        """Reset daily limits for all users"""
        conn = await self.get_connection()
        try:
            # Get all active subscriptions with their limits
            subscriptions = await conn.fetch("""
                SELECT id, beats_limit, loops_limit FROM subscriptions WHERE is_active = true
            """)
            
            # Create a mapping of subscription_id to limits
            limits_map = {sub['id']: {'beats': sub['beats_limit'], 'loops': sub['loops_limit']} for sub in subscriptions}
            
            # Reset limits for all users based on their subscription
            await conn.execute("""
                UPDATE users 
                SET beats_left = COALESCE((SELECT beats_limit FROM subscriptions WHERE id = users.subscription_id), 0),
                    loops_left = COALESCE((SELECT loops_limit FROM subscriptions WHERE id = users.subscription_id), 0)
                WHERE subscription_expiry IS NULL OR subscription_expiry > CURRENT_TIMESTAMP
            """)
            
            return True
        except Exception as e:
            logger.error(f"Error resetting daily limits: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def reset_monthly_limits(self):
        """Reset monthly limits for free users (subscription_id = 0)"""
        conn = await self.get_connection()
        try:
            # Reset limits for free users only
            await conn.execute("""
                UPDATE users 
                SET beats_left = (SELECT beats_limit FROM subscriptions WHERE id = 0),
                    loops_left = (SELECT loops_limit FROM subscriptions WHERE id = 0)
                WHERE subscription_id = 0
            """)
            
            return True
        except Exception as e:
            logger.error(f"Error resetting monthly limits: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def get_users_by_subscription_ids(self, subscription_ids: list):
        """Get users by subscription IDs"""
        conn = await self.get_connection()
        try:
            placeholders = ','.join(['$' + str(i+1) for i in range(len(subscription_ids))])
            query = f"""
                SELECT u.*, s.name_ru as subscription_name, s.beats_limit, s.loops_limit
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.subscription_id IN ({placeholders})
            """
            users = await conn.fetch(query, *subscription_ids)
            return [dict(user) for user in users]
        except Exception as e:
            logger.error(f"Error getting users by subscription IDs: {e}")
            return []
        finally:
            await self.release_connection(conn)

    async def get_users_for_limit_notification(self):
        """Get users who should receive limit reset notifications"""
        conn = await self.get_connection()
        try:
            users = await conn.fetch("""
                SELECT telegram_id, lang, notify_limits 
                FROM users 
                WHERE notify_limits = true
            """)
            return users
        finally:
            await self.release_connection(conn)

    async def get_expired_subscriptions(self):
        """Get users with expired subscriptions.

        Excludes UNLIMITED subscriptions that have an active record in
        temporary_unlimited_upgrades (they are handled by revert_expired_unlimited_upgrades).

        Includes UNLIMITED subscriptions WITHOUT such record (should be reset to FREE).
        """
        conn = await self.get_connection()
        try:
            expired_users = await conn.fetch("""
                SELECT u.telegram_id, u.lang, u.subscription_expiry, s.name_ru, s.name_en
                FROM users u
                JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.subscription_expiry IS NOT NULL
                AND u.subscription_expiry < CURRENT_TIMESTAMP
                AND u.subscription_id != 0
                AND NOT EXISTS (
                    -- Exclude UNLIMITED subscriptions with active temporary upgrade record
                    -- These are handled by revert_expired_unlimited_upgrades
                    SELECT 1 FROM temporary_unlimited_upgrades tuu
                    WHERE tuu.user_id = u.id
                    AND tuu.reverted = FALSE
                    AND u.subscription_id = 4  -- UNLIMITED subscription ID
                )
            """)
            return expired_users
        finally:
            await self.release_connection(conn)

    async def mark_subscription_notified(self, telegram_id: int):
        """Mark user as notified about subscription expiry and reset to FREE"""
        conn = await self.get_connection()
        try:
            # Get FREE subscription limits
            free_sub = await conn.fetchrow(
                "SELECT beats_limit, loops_limit FROM subscriptions WHERE id = 1"
            )
            beats_limit = free_sub['beats_limit'] if free_sub else 5
            loops_limit = free_sub['loops_limit'] if free_sub else 3

            # Reset user to FREE subscription
            await conn.execute("""
                UPDATE users
                SET subscription_id = 1,
                    subscription_expiry = NULL,
                    beats_left = $2,
                    loops_left = $3
                WHERE telegram_id = $1
            """, telegram_id, beats_limit, loops_limit)
            logger.info(f"User {telegram_id} reset to FREE subscription after expiry")
            return True
        except Exception as e:
            logger.error(f"Error resetting subscription to FREE: {e}")
            return False
        finally:
            await self.release_connection(conn)

    # ADMIN MAINTENANCE OPERATIONS
    async def delete_user(self, telegram_id: int) -> bool:
        """Delete specific user and related data"""
        conn = await self.get_connection()
        try:
            async with conn.transaction():
                # Get user ID first
                user_id = await conn.fetchval("SELECT id FROM users WHERE telegram_id = $1", telegram_id)
                if not user_id:
                    return False
                
                # Delete related data first
                await conn.execute("DELETE FROM payments WHERE user_id = $1", user_id)
                await conn.execute("DELETE FROM user_files WHERE user_id = $1", user_id)
                await conn.execute("DELETE FROM used_promocodes WHERE user_id = $1", user_id)
                await conn.execute("DELETE FROM user_agreements WHERE user_id = $1", user_id)
                await conn.execute("DELETE FROM ar_invite_links WHERE user_id = $1", user_id)
                
                # Deactivate admin role if exists
                await conn.execute("UPDATE admin_roles SET is_active = false, added_by = NULL WHERE telegram_id = $1", telegram_id)
                
                # Delete user
                await conn.execute("DELETE FROM users WHERE telegram_id = $1", telegram_id)
                
                # Invalidate cache
                await cache_service.invalidate_user_data(telegram_id)
                
            return True
        except Exception as e:
            logger.error(f"Error deleting user {telegram_id}: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def delete_all_users(self) -> bool:
        """Delete all users and related data"""
        conn = await self.get_connection()
        try:
            async with conn.transaction():
                # Order matters if some tables don't have CASCADE
                await conn.execute("DELETE FROM payments")
                await conn.execute("DELETE FROM user_files")
                await conn.execute("DELETE FROM used_promocodes")
                await conn.execute("DELETE FROM user_agreements")
                await conn.execute("DELETE FROM ar_invite_links")
                # Deactivate admin roles (don't drop them)
                await conn.execute("UPDATE admin_roles SET is_active = false, added_by = NULL")
                # Finally remove users
                await conn.execute("DELETE FROM users")
            return True
        finally:
            await self.release_connection(conn)

    async def upsert_admin_role(self, telegram_id: int, username: Optional[str] = None, nickname: Optional[str] = None, role: str = 'super_admin') -> bool:
        """Create or update admin role by telegram_id"""
        conn = await self.get_connection()
        try:
            if nickname is None:
                nickname = str(telegram_id)
            await conn.execute(
                """
                INSERT INTO admin_roles (telegram_id, username, nickname, role, is_active)
                VALUES ($1, $2, $3, $4, true)
                ON CONFLICT (telegram_id)
                DO UPDATE SET username = EXCLUDED.username,
                              nickname = EXCLUDED.nickname,
                              role = EXCLUDED.role,
                              is_active = true,
                              added_at = CURRENT_TIMESTAMP
                """,
                telegram_id, username, nickname, role
            )
            return True
        finally:
            await self.release_connection(conn)
    
    async def get_users_page(self, page: int, limit: int = 25) -> List[Dict[str, Any]]:
        """Get users with pagination - OPTIMIZED to avoid N+1"""
        offset = (page - 1) * limit
        conn = await self.get_connection()
        try:
            # Оптимизированный запрос с JOIN для получения данных подписок одним запросом
            users = await conn.fetch("""
                SELECT 
                    u.id, u.telegram_id, u.username, u.nickname, u.lang,
                    u.subscription_id, u.subscription_expiry, u.beats_left, u.loops_left,
                    u.created_at, u.updated_at, u.role,
                    s.name_ru, s.name_en, s.beats_limit, s.loops_limit, s.duration_days,
                    s.price_ru, s.price_en, s.price_xtr
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                ORDER BY u.created_at DESC
                LIMIT $1 OFFSET $2
            """, limit, offset)
            return [dict(user) for user in users]
        finally:
            await self.release_connection(conn)
    
    async def get_users_with_subscriptions_bulk(self, user_ids: List[int]) -> Dict[int, Dict[str, Any]]:
        """
        Получить пользователей с подписками одним запросом (устраняет N+1)
        
        Args:
            user_ids: Список ID пользователей
            
        Returns:
            Словарь {user_id: user_data}
        """
        if not user_ids:
            return {}
        
        conn = await self.get_connection()
        try:
            # Создаем плейсхолдеры для IN запроса
            placeholders = ','.join([f'${i+1}' for i in range(len(user_ids))])
            
            query = f"""
                SELECT 
                    u.id, u.telegram_id, u.username, u.nickname, u.lang,
                    u.subscription_id, u.subscription_expiry, u.beats_left, u.loops_left,
                    u.created_at, u.updated_at, u.role,
                    s.name_ru, s.name_en, s.beats_limit, s.loops_limit, s.duration_days,
                    s.price_ru, s.price_en, s.price_xtr
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id IN ({placeholders})
            """
            
            rows = await conn.fetch(query, *user_ids)
            
            # Преобразуем в словарь для быстрого доступа
            result = {}
            for row in rows:
                user_data = dict(row)
                result[user_data['telegram_id']] = user_data
            
            return result
            
        finally:
            await self.release_connection(conn)
    
    async def update_users_limits_bulk(self, updates: List[Dict[str, Any]]) -> bool:
        """
        Массовое обновление лимитов пользователей
        
        Args:
            updates: Список обновлений [{'telegram_id': int, 'beats_left': int, 'loops_left': int}, ...]
            
        Returns:
            True если успешно
        """
        if not updates:
            return True
        
        conn = await self.get_connection()
        try:
            # Используем транзакцию для атомарности
            async with conn.transaction():
                for update in updates:
                    telegram_id = update['telegram_id']
                    beats_left = update.get('beats_left')
                    loops_left = update.get('loops_left')
                    
                    # Обновляем лимиты
                    await conn.execute("""
                        UPDATE users 
                        SET beats_left = COALESCE($1, beats_left),
                            loops_left = COALESCE($2, loops_left),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE telegram_id = $3
                    """, beats_left, loops_left, telegram_id)
                    
                    # Инвалидируем кеш
                    await cache_service.invalidate_user_data(telegram_id)
            
            return True
            
        except Exception as e:
            logger.error(f"Error in bulk update users limits: {e}")
            return False
        finally:
            await self.release_connection(conn)
    
    async def get_users_with_expired_subscriptions(self) -> List[Dict[str, Any]]:
        """
        Получить пользователей с истекшими подписками одним запросом
        
        Returns:
            Список пользователей с истекшими подписками
        """
        conn = await self.get_connection()
        try:
            query = """
                SELECT 
                    u.id, u.telegram_id, u.username, u.nickname, u.lang,
                    u.subscription_id, u.subscription_expiry, u.beats_left, u.loops_left,
                    u.created_at, u.updated_at, u.role,
                    s.name_ru, s.name_en, s.beats_limit, s.loops_limit, s.duration_days
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.subscription_expiry < CURRENT_TIMESTAMP 
                AND u.subscription_id > 0
                ORDER BY u.subscription_expiry ASC
            """
            
            rows = await conn.fetch(query)
            return [dict(row) for row in rows]
            
        finally:
            await self.release_connection(conn)
    
    async def get_users_with_low_limits(self, threshold: int = 2) -> List[Dict[str, Any]]:
        """
        Получить пользователей с низкими лимитами одним запросом
        
        Args:
            threshold: Пороговое значение лимитов
            
        Returns:
            Список пользователей с низкими лимитами
        """
        conn = await self.get_connection()
        try:
            query = """
                SELECT 
                    u.id, u.telegram_id, u.username, u.nickname, u.lang,
                    u.subscription_id, u.subscription_expiry, u.beats_left, u.loops_left,
                    u.created_at, u.updated_at, u.role,
                    s.name_ru, s.name_en, s.beats_limit, s.loops_limit, s.duration_days
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE (u.beats_left <= $1 OR u.loops_left <= $1)
                AND u.subscription_id > 0
                ORDER BY u.beats_left + u.loops_left ASC
            """
            
            rows = await conn.fetch(query, threshold)
            return [dict(row) for row in rows]
            
        finally:
            await self.release_connection(conn)

    # ============================================
    # FAVORITES MANAGEMENT
    # ============================================

    async def add_favorite_artist(self, user_id: int, artist_id: int) -> bool:
        """Add artist to user's favorites"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                """
                INSERT INTO favorite_artists (user_id, artist_id)
                VALUES ($1, $2)
                ON CONFLICT (user_id, artist_id) DO NOTHING
                """,
                user_id, artist_id
            )
            return True
        except Exception as e:
            logger.error(f"Error adding favorite artist: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def add_favorite_producer(self, user_id: int, producer_id: int) -> bool:
        """Add producer to user's favorites"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                """
                INSERT INTO favorite_producers (user_id, producer_id)
                VALUES ($1, $2)
                ON CONFLICT (user_id, producer_id) DO NOTHING
                """,
                user_id, producer_id
            )
            return True
        except Exception as e:
            logger.error(f"Error adding favorite producer: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def remove_favorite_artist(self, user_id: int, artist_id: int) -> bool:
        """Remove artist from user's favorites"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                "DELETE FROM favorite_artists WHERE user_id = $1 AND artist_id = $2",
                user_id, artist_id
            )
            return True
        except Exception as e:
            logger.error(f"Error removing favorite artist: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def remove_favorite_producer(self, user_id: int, producer_id: int) -> bool:
        """Remove producer from user's favorites"""
        conn = await self.get_connection()
        try:
            await conn.execute(
                "DELETE FROM favorite_producers WHERE user_id = $1 AND producer_id = $2",
                user_id, producer_id
            )
            return True
        except Exception as e:
            logger.error(f"Error removing favorite producer: {e}")
            return False
        finally:
            await self.release_connection(conn)

    async def get_favorite_artists(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's favorite artists"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch(
                """
                SELECT a.id, a.name, a.reference, a.max_people, a.category
                FROM favorite_artists fa
                JOIN artists a ON fa.artist_id = a.id
                WHERE fa.user_id = $1
                ORDER BY fa.created_at DESC
                """,
                user_id
            )
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def get_favorite_producers(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's favorite producers"""
        conn = await self.get_connection()
        try:
            rows = await conn.fetch(
                """
                SELECT p.id, p.name, p.reference, p.max_people
                FROM favorite_producers fp
                JOIN producers p ON fp.producer_id = p.id
                WHERE fp.user_id = $1
                ORDER BY fp.created_at DESC
                """,
                user_id
            )
            return [dict(row) for row in rows]
        finally:
            await self.release_connection(conn)

    async def is_favorite_artist(self, user_id: int, artist_id: int) -> bool:
        """Check if artist is in user's favorites"""
        conn = await self.get_connection()
        try:
            result = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM favorite_artists WHERE user_id = $1 AND artist_id = $2)",
                user_id, artist_id
            )
            return result or False
        finally:
            await self.release_connection(conn)

    async def is_favorite_producer(self, user_id: int, producer_id: int) -> bool:
        """Check if producer is in user's favorites"""
        conn = await self.get_connection()
        try:
            result = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM favorite_producers WHERE user_id = $1 AND producer_id = $2)",
                user_id, producer_id
            )
            return result or False
        finally:
            await self.release_connection(conn)

# Функция для создания и инициализации базы данных
async def create_database():
    """Создание и инициализация базы данных"""
    db = Database()
    await db.connect()
    await db.init_tables()
    await db.insert_default_data()
    return db

# Глобальный экземпляр базы данных
_db_instance = None

def set_database_instance(instance: 'Database'):
    """Установить глобальный экземпляр базы данных"""
    global _db_instance
    _db_instance = instance
    logger.info("✅ Глобальный экземпляр базы данных установлен в database_postgresql")

async def init_database():
    """Инициализация базы данных"""
    global _db_instance
    if _db_instance is None:
        _db_instance = await create_database()
    return _db_instance

async def close_database():
    """Закрытие базы данных"""
    global _db_instance
    if _db_instance:
        await _db_instance.close()
        _db_instance = None

async def check_database_health():
    """Проверка здоровья базы данных"""
    global _db_instance
    if _db_instance is None:
        return False
    
    try:
        conn = await _db_instance.get_connection()
        try:
            await conn.execute("SELECT 1")
            return True
        finally:
            await _db_instance.release_connection(conn)
    except Exception:
        return False

# Глобальная функция для получения экземпляра базы данных
async def get_database() -> Database:
    """Получить экземпляр базы данных"""
    global _db_instance
    
    # Если база не инициализирована, пробуем получить из database_init
    if _db_instance is None:
        try:
            from database_init import get_database as get_db_from_init
            return await get_db_from_init()
        except ImportError:
            pass
    
    if _db_instance is None:
        raise RuntimeError("База данных не инициализирована. Вызовите init_database() сначала.")
    return _db_instance
