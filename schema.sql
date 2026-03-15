-- ===================================================
-- TELEGRAM BOT DATABASE SCHEMA
-- Полная схема базы данных для Telegram бота
-- ===================================================

-- Включить расширение для UUID (если нужно)
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ===================================================
-- 1. ТАБЛИЦА ПОЛЬЗОВАТЕЛЕЙ
-- ===================================================

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    telegram_id BIGINT UNIQUE NOT NULL,
    username VARCHAR(255),
    first_name VARCHAR(255),
    last_name VARCHAR(255),
    language_code VARCHAR(10) DEFAULT 'ru',
    is_premium BOOLEAN DEFAULT FALSE,
    is_bot BOOLEAN DEFAULT FALSE,
    registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    is_blocked BOOLEAN DEFAULT FALSE,
    referral_code VARCHAR(50) UNIQUE,
    referred_by BIGINT REFERENCES users(id)
);

-- Индексы для users
CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_is_premium ON users(is_premium);
CREATE INDEX IF NOT EXISTS idx_users_registration_date ON users(registration_date);

-- ===================================================
-- 2. ТАБЛИЦА ПОДПИСОК (ТАРИФЫ)
-- ===================================================

CREATE TABLE IF NOT EXISTS subscriptions (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    name_ru VARCHAR(100),
    name_en VARCHAR(100),
    description_ru TEXT,
    description_en TEXT,
    price DECIMAL(10, 2) NOT NULL,
    price_xtr INTEGER,  -- Цена в Telegram Stars
    duration_days INTEGER NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    features JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Данные по умолчанию для подписок
INSERT INTO subscriptions (id, name, name_ru, name_en, price, price_xtr, duration_days, description_ru, description_en)
VALUES
    (1, 'BASIC', 'BASIC', 'BASIC', 9.99, 100, 30, 'Базовая подписка на месяц', 'Basic subscription for 1 month'),
    (2, 'PRO', 'PRO', 'PRO', 19.99, 200, 30, 'Профессиональная подписка', 'Professional subscription'),
    (3, 'PREMIUM', 'PREMIUM', 'PREMIUM', 29.99, 300, 30, 'Премиум подписка', 'Premium subscription')
ON CONFLICT (id) DO NOTHING;

-- ===================================================
-- 3. ТАБЛИЦА АКТИВНЫХ ПОДПИСОК ПОЛЬЗОВАТЕЛЕЙ
-- ===================================================

CREATE TABLE IF NOT EXISTS user_subscriptions (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(id) ON DELETE CASCADE,
    subscription_id INTEGER REFERENCES subscriptions(id),
    start_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_date TIMESTAMP NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    auto_renew BOOLEAN DEFAULT FALSE,
    payment_method VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы для user_subscriptions
CREATE INDEX IF NOT EXISTS idx_user_subs_user_id ON user_subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_user_subs_is_active ON user_subscriptions(is_active);
CREATE INDEX IF NOT EXISTS idx_user_subs_end_date ON user_subscriptions(end_date);

-- ===================================================
-- 4. ТАБЛИЦА АРТИСТОВ
-- ===================================================

CREATE TABLE IF NOT EXISTS artists (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    bio TEXT,
    reference TEXT,  -- Референс (ссылка или описание)
    max_people INTEGER DEFAULT 1,  -- Максимальное количество людей
    category VARCHAR(20) DEFAULT 'UNDERGROUND',  -- RU, USA, UNDERGROUND
    image_url TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы для artists
CREATE INDEX IF NOT EXISTS idx_artists_name ON artists(name);
CREATE INDEX IF NOT EXISTS idx_artists_category ON artists(category);
CREATE INDEX IF NOT EXISTS idx_artists_is_active ON artists(is_active);

-- ===================================================
-- 5. ТАБЛИЦА ПРОДЮСЕРОВ
-- ===================================================

CREATE TABLE IF NOT EXISTS producers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    bio TEXT,
    reference TEXT,  -- Референс (ссылка или описание)
    max_people INTEGER DEFAULT 1,  -- Максимальное количество людей
    image_url TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы для producers
CREATE INDEX IF NOT EXISTS idx_producers_name ON producers(name);
CREATE INDEX IF NOT EXISTS idx_producers_is_active ON producers(is_active);

-- ===================================================
-- 6. ТАБЛИЦА ПРОМОКОДОВ
-- ===================================================

CREATE TABLE IF NOT EXISTS promocodes (
    id SERIAL PRIMARY KEY,
    code VARCHAR(50) UNIQUE NOT NULL,
    discount_percent DECIMAL(5, 2),
    discount_amount DECIMAL(10, 2),
    max_uses INTEGER,
    current_uses INTEGER DEFAULT 0,
    valid_from TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    valid_until TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by BIGINT REFERENCES users(id)
);

-- Индексы для promocodes
CREATE INDEX IF NOT EXISTS idx_promocodes_code ON promocodes(code);
CREATE INDEX IF NOT EXISTS idx_promocodes_is_active ON promocodes(is_active);

-- ===================================================
-- 7. ТАБЛИЦА ИСПОЛЬЗОВАННЫХ ПРОМОКОДОВ
-- ===================================================

CREATE TABLE IF NOT EXISTS promocode_usage (
    id BIGSERIAL PRIMARY KEY,
    promocode_id INTEGER REFERENCES promocodes(id),
    user_id BIGINT REFERENCES users(id),
    used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    discount_applied DECIMAL(10, 2)
);

-- Уникальный индекс - один промокод один раз на пользователя
CREATE UNIQUE INDEX IF NOT EXISTS idx_promocode_usage_unique
ON promocode_usage(promocode_id, user_id);

-- ===================================================
-- 8. ТАБЛИЦА ПЛАТЕЖЕЙ
-- ===================================================

CREATE TABLE IF NOT EXISTS payments (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(id),
    subscription_id INTEGER REFERENCES subscriptions(id),
    amount DECIMAL(10, 2) NOT NULL,
    currency VARCHAR(10) DEFAULT 'USD',
    status VARCHAR(50) DEFAULT 'pending',  -- pending, completed, failed, refunded
    payment_method VARCHAR(50),  -- card, crypto, stars
    transaction_id VARCHAR(255) UNIQUE,
    provider_payment_charge_id VARCHAR(255),
    telegram_payment_charge_id VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    metadata JSONB
);

-- Индексы для payments
CREATE INDEX IF NOT EXISTS idx_payments_user_id ON payments(user_id);
CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);
CREATE INDEX IF NOT EXISTS idx_payments_created_at ON payments(created_at);

-- ===================================================
-- 9. ТАБЛИЦА СЕССИЙ/СОСТОЯНИЙ ПОЛЬЗОВАТЕЛЕЙ
-- ===================================================

CREATE TABLE IF NOT EXISTS user_states (
    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    state VARCHAR(100),
    data JSONB,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ===================================================
-- 10. ТАБЛИЦА УВЕДОМЛЕНИЙ
-- ===================================================

CREATE TABLE IF NOT EXISTS notifications (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(id),
    title VARCHAR(255),
    message TEXT NOT NULL,
    type VARCHAR(50) DEFAULT 'info',  -- info, warning, success, error
    is_read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    read_at TIMESTAMP
);

-- Индексы для notifications
CREATE INDEX IF NOT EXISTS idx_notifications_user_id ON notifications(user_id);
CREATE INDEX IF NOT EXISTS idx_notifications_is_read ON notifications(is_read);
CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at);

-- ===================================================
-- 11. ТАБЛИЦА ЛОГОВ ДЕЙСТВИЙ (АУДИТ)
-- ===================================================

CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT REFERENCES users(id),
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(50),  -- user, subscription, payment, etc.
    entity_id BIGINT,
    old_value JSONB,
    new_value JSONB,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы для audit_log
CREATE INDEX IF NOT EXISTS idx_audit_log_user_id ON audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_action ON audit_log(action);
CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at);

-- ===================================================
-- 12. ТАБЛИЦА НАСТРОЕК БОТА
-- ===================================================

CREATE TABLE IF NOT EXISTS bot_settings (
    key VARCHAR(100) PRIMARY KEY,
    value TEXT,
    description TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Настройки по умолчанию
INSERT INTO bot_settings (key, value, description) VALUES
    ('maintenance_mode', 'false', 'Режим технического обслуживания'),
    ('registration_enabled', 'true', 'Разрешена ли регистрация новых пользователей'),
    ('default_language', 'ru', 'Язык по умолчанию'),
    ('support_chat_link', '', 'Ссылка на чат поддержки')
ON CONFLICT (key) DO NOTHING;

-- ===================================================
-- ТРИГГЕРЫ ДЛЯ АВТОМАТИЧЕСКОГО ОБНОВЛЕНИЯ updated_at
-- ===================================================

-- Функция для обновления updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Триггер для subscriptions
DROP TRIGGER IF EXISTS update_subscriptions_updated_at ON subscriptions;
CREATE TRIGGER update_subscriptions_updated_at
    BEFORE UPDATE ON subscriptions
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Триггер для artists
DROP TRIGGER IF EXISTS update_artists_updated_at ON artists;
CREATE TRIGGER update_artists_updated_at
    BEFORE UPDATE ON artists
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Триггер для producers
DROP TRIGGER IF EXISTS update_producers_updated_at ON producers;
CREATE TRIGGER update_producers_updated_at
    BEFORE UPDATE ON producers
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Триггер для user_states
DROP TRIGGER IF EXISTS update_user_states_updated_at ON user_states;
CREATE TRIGGER update_user_states_updated_at
    BEFORE UPDATE ON user_states
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- ===================================================
-- ПРЕДСТАВЛЕНИЯ (VIEWS) ДЛЯ УДОБНЫХ ЗАПРОСОВ
-- ===================================================

-- Представление активных подписок с информацией о пользователях
CREATE OR REPLACE VIEW active_user_subscriptions AS
SELECT
    us.id,
    us.user_id,
    u.telegram_id,
    u.username,
    us.subscription_id,
    s.name as subscription_name,
    us.start_date,
    us.end_date,
    us.is_active,
    (us.end_date > CURRENT_TIMESTAMP) as is_valid
FROM user_subscriptions us
JOIN users u ON us.user_id = u.id
JOIN subscriptions s ON us.subscription_id = s.id
WHERE us.is_active = true;

-- Представление статистики пользователей
CREATE OR REPLACE VIEW user_statistics AS
SELECT
    COUNT(*) as total_users,
    COUNT(*) FILTER (WHERE is_premium = true) as premium_users,
    COUNT(*) FILTER (WHERE is_active = true) as active_users,
    COUNT(*) FILTER (WHERE DATE(registration_date) = CURRENT_DATE) as new_today,
    COUNT(*) FILTER (WHERE registration_date > CURRENT_TIMESTAMP - INTERVAL '7 days') as new_this_week
FROM users;

-- ===================================================
-- КОММЕНТАРИИ К ТАБЛИЦАМ
-- ===================================================

COMMENT ON TABLE users IS 'Таблица пользователей Telegram бота';
COMMENT ON TABLE subscriptions IS 'Доступные подписки (тарифы)';
COMMENT ON TABLE user_subscriptions IS 'Активные подписки пользователей';
COMMENT ON TABLE artists IS 'База артистов для сервиса';
COMMENT ON TABLE producers IS 'База продюсеров для сервиса';
COMMENT ON TABLE promocodes IS 'Промокоды и скидки';
COMMENT ON TABLE payments IS 'История платежей';
COMMENT ON TABLE notifications IS 'Системные уведомления для пользователей';
COMMENT ON TABLE audit_log IS 'Журнал действий пользователей (аудит)';

-- ===================================================
-- ГОТОВО!
-- ===================================================

-- Вывести список созданных таблиц
SELECT
    schemaname,
    tablename,
    tableowner
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;
