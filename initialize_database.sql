-- Скрипт инициализации и исправления базы данных Telegram бота
-- Запускать от имени пользователя БД с правами на создание таблиц

-- ========================================
-- 1. СОЗДАНИЕ ОСНОВНЫХ ТАБЛИЦ (если их нет)
-- ========================================

-- Таблица пользователей
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username VARCHAR(255),
    first_name VARCHAR(255),
    last_name VARCHAR(255),
    subscription_id INTEGER,
    bits_limit INTEGER DEFAULT 0,
    loops_limit INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    last_activity TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- Таблица подписок
CREATE TABLE IF NOT EXISTS subscriptions (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description_ru TEXT,
    description_en TEXT,
    price_usd DECIMAL(10, 2),
    price_stars INTEGER,
    bits_limit INTEGER DEFAULT 0,
    loops_limit INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- Таблица платежей
CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    amount_usd DECIMAL(10, 2),
    amount_stars INTEGER,
    payment_method VARCHAR(50),
    payment_status VARCHAR(50),
    transaction_id VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица администраторов
CREATE TABLE IF NOT EXISTS admins (
    id SERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username VARCHAR(255),
    role VARCHAR(50) DEFAULT 'moderator',
    is_active BOOLEAN DEFAULT TRUE,
    email VARCHAR(255) UNIQUE,
    password_hash VARCHAR(255),
    totp_secret VARCHAR(255),
    two_factor_enabled BOOLEAN DEFAULT FALSE,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- Таблица разрешений администраторов
CREATE TABLE IF NOT EXISTS admin_permissions (
    id SERIAL PRIMARY KEY,
    admin_id INTEGER REFERENCES admins(id),
    can_manage_subscriptions BOOLEAN DEFAULT FALSE,
    can_manage_users BOOLEAN DEFAULT FALSE,
    can_manage_promocodes BOOLEAN DEFAULT FALSE,
    can_manage_content BOOLEAN DEFAULT FALSE,
    can_view_users BOOLEAN DEFAULT FALSE,
    can_manage_requisites BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица подписок пользователей
CREATE TABLE IF NOT EXISTS user_subscriptions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    subscription_id INTEGER REFERENCES subscriptions(id),
    bits_used INTEGER DEFAULT 0,
    loops_used INTEGER DEFAULT 0,
    expires_at TIMESTAMP,
    auto_renew BOOLEAN DEFAULT FALSE,
    created_by INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица промокодов
CREATE TABLE IF NOT EXISTS promocodes (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    discount_percent INTEGER,
    discount_amount DECIMAL(10, 2),
    subscription_id INTEGER REFERENCES subscriptions(id),
    max_uses INTEGER,
    uses_count INTEGER DEFAULT 0,
    valid_from TIMESTAMP,
    valid_until TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица реквизитов RU
CREATE TABLE IF NOT EXISTS requisites_ru (
    id SERIAL PRIMARY KEY,
    sberbank VARCHAR(255),
    yoomoney VARCHAR(255),
    tinkoff VARCHAR(255),
    ozon VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- Таблица реквизитов EN
CREATE TABLE IF NOT EXISTS requisites_eng (
    id SERIAL PRIMARY KEY,
    paypal_email VARCHAR(255) NOT NULL DEFAULT '',
    stripe_link VARCHAR(255) NOT NULL DEFAULT '',
    cashapp_username VARCHAR(255),
    apple_pay_info VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- ========================================
-- 2. СОЗДАНИЕ ТАБЛИЦ АУДИТА И БЕЗОПАСНОСТИ
-- ========================================

-- Таблица логов аудита
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    admin_id INTEGER,
    action VARCHAR(255),
    details JSONB,
    entity_type VARCHAR(50),
    entity_id INTEGER,
    old_value JSONB,
    new_value JSONB,
    ip_address VARCHAR(45),
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица действий администраторов
CREATE TABLE IF NOT EXISTS admin_actions (
    id SERIAL PRIMARY KEY,
    admin_id INTEGER NOT NULL,
    action VARCHAR(255) NOT NULL,
    details JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица сессий
CREATE TABLE IF NOT EXISTS sessions (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(255) UNIQUE NOT NULL,
    admin_id INTEGER,
    ip_address VARCHAR(45),
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);

-- Таблица попыток входа
CREATE TABLE IF NOT EXISTS login_attempts (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255),
    ip_address VARCHAR(45),
    success BOOLEAN,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица резервных кодов 2FA
CREATE TABLE IF NOT EXISTS backup_codes (
    id SERIAL PRIMARY KEY,
    admin_id INTEGER,
    code VARCHAR(50),
    used BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ========================================
-- 3. СОЗДАНИЕ ИНДЕКСОВ ДЛЯ ПРОИЗВОДИТЕЛЬНОСТИ
-- ========================================

-- Индексы для таблицы users
CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);
CREATE INDEX IF NOT EXISTS idx_users_subscription ON users(subscription_id);
CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active) WHERE is_active = true;

-- Индексы для таблицы payments
CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id);
CREATE INDEX IF NOT EXISTS idx_payments_created ON payments(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(payment_status);

-- Индексы для таблицы user_subscriptions
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user ON user_subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_expires ON user_subscriptions(expires_at) WHERE expires_at > NOW();

-- Индексы для таблицы audit_logs
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_admin ON audit_logs(admin_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);

-- Индексы для таблицы admin_actions
CREATE INDEX IF NOT EXISTS idx_admin_actions_admin ON admin_actions(admin_id, created_at DESC);

-- Индексы для таблицы sessions
CREATE INDEX IF NOT EXISTS idx_sessions_admin ON sessions(admin_id);
CREATE INDEX IF NOT EXISTS idx_sessions_active ON sessions(is_active) WHERE is_active = true;

-- Индексы для таблицы promocodes
CREATE INDEX IF NOT EXISTS idx_promocodes_code ON promocodes(code);
CREATE INDEX IF NOT EXISTS idx_promocodes_active ON promocodes(is_active) WHERE is_active = true;

-- ========================================
-- 4. ДОБАВЛЕНИЕ ОТСУТСТВУЮЩИХ КОЛОНОК
-- ========================================

-- Добавляем колонки в users (если их нет)
ALTER TABLE users ADD COLUMN IF NOT EXISTS phone VARCHAR(20);
ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(255);
ALTER TABLE users ADD COLUMN IF NOT EXISTS language_code VARCHAR(10) DEFAULT 'ru';
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_blocked BOOLEAN DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS blocked_reason TEXT;
ALTER TABLE users ADD COLUMN IF NOT EXISTS referral_code VARCHAR(50);
ALTER TABLE users ADD COLUMN IF NOT EXISTS referred_by INTEGER;

-- Добавляем колонки в payments
ALTER TABLE payments ADD COLUMN IF NOT EXISTS subscription_id INTEGER;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS user_subscription_id INTEGER;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS promocode_id INTEGER;
ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_status VARCHAR(50);
ALTER TABLE payments ADD COLUMN IF NOT EXISTS refund_amount DECIMAL(10, 2);
ALTER TABLE payments ADD COLUMN IF NOT EXISTS notes TEXT;

-- ========================================
-- 5. СОЗДАНИЕ ФУНКЦИЙ И ТРИГГЕРОВ
-- ========================================

-- Функция для автоматического обновления updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Применяем триггеры к таблицам
DROP TRIGGER IF EXISTS update_users_updated_at ON users;
CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_subscriptions_updated_at ON subscriptions;
CREATE TRIGGER update_subscriptions_updated_at
    BEFORE UPDATE ON subscriptions
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

DROP TRIGGER IF EXISTS update_admins_updated_at ON admins;
CREATE TRIGGER update_admins_updated_at
    BEFORE UPDATE ON admins
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ========================================
-- 6. ВСТАВКА ДЕФОЛТНЫХ ДАННЫХ (если нужно)
-- ========================================

-- Вставляем дефолтные подписки (если их нет)
INSERT INTO subscriptions (name, description_ru, description_en, price_usd, price_stars, bits_limit, loops_limit, is_active)
VALUES
    ('Free', 'Бесплатная подписка', 'Free subscription', 0, 0, 10, 5, true),
    ('Basic', 'Базовая подписка', 'Basic subscription', 9.99, 500, 100, 50, true),
    ('Pro', 'Профессиональная подписка', 'Professional subscription', 19.99, 1000, 500, 200, true),
    ('Premium', 'Премиум подписка', 'Premium subscription', 49.99, 2500, 2000, 1000, true)
ON CONFLICT (id) DO NOTHING;

-- ========================================
-- 7. ФИНАЛЬНАЯ ПРОВЕРКА
-- ========================================

-- Выводим статистику
SELECT 'Tables created' as status, COUNT(*) as count
FROM information_schema.tables
WHERE table_schema = 'public';

SELECT 'Indexes created' as status, COUNT(*) as count
FROM pg_indexes
WHERE schemaname = 'public';

SELECT 'Audit logs entity_type column exists' as check_result,
    EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'audit_logs' AND column_name = 'entity_type'
    ) as result;

-- Конец скрипта
-- Для выполнения: psql -U your_db_user -d telegram_bot -f initialize_database.sql