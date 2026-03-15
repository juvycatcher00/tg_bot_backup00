-- ═══════════════════════════════════════════════════════════
-- Performance indexes для поддержки 1000+ пользователей
-- ═══════════════════════════════════════════════════════════

-- Проверяем существующие индексы
SELECT schemaname, tablename, indexname, indexdef 
FROM pg_indexes 
WHERE schemaname = 'public' 
ORDER BY tablename, indexname;

-- USERS таблица (самая критичная)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_telegram_id 
    ON users(telegram_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_subscription_id 
    ON users(subscription_id) WHERE subscription_id IS NOT NULL;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_active 
    ON users(is_active) WHERE is_active = true;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_referral_code 
    ON users(referral_code) WHERE referral_code IS NOT NULL;

-- Composite индекс для частых запросов
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_active_subscription 
    ON users(is_active, subscription_id, subscription_expiry) 
    WHERE is_active = true;

-- PAYMENTS таблица
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_user_id 
    ON payments(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_status 
    ON payments(status);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_created_at 
    ON payments(created_at DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_status_created 
    ON payments(status, created_at DESC);

-- USER_SUBSCRIPTIONS таблица
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_subscriptions_user_id 
    ON user_subscriptions(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_subscriptions_subscription_id 
    ON user_subscriptions(subscription_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_subscriptions_expires 
    ON user_subscriptions(expires_at) WHERE expires_at IS NOT NULL;

-- PROMOCODES таблица
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_code 
    ON promocodes(code);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_active 
    ON promocodes(is_active, expires_at) WHERE is_active = true;

-- USED_PROMOCODES таблица
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_used_promocodes_user_id 
    ON used_promocodes(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_used_promocodes_promocode_id 
    ON used_promocodes(promocode_id);

-- ARTISTS и PRODUCERS
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_artists_active 
    ON artists(is_active) WHERE is_active = true;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_producers_active 
    ON producers(is_active) WHERE is_active = true;

-- FAVORITE_ARTISTS и FAVORITE_PRODUCERS
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_favorite_artists_user_id 
    ON favorite_artists(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_favorite_producers_user_id 
    ON favorite_producers(user_id);

-- AUDIT_LOGS (для мониторинга)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_audit_logs_user_id 
    ON audit_logs(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_audit_logs_timestamp 
    ON audit_logs(timestamp DESC);

-- PARTNER таблицы
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_partner_promocodes_partner_id 
    ON partner_promocodes(partner_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_partner_promocodes_code 
    ON partner_promocodes(code);

-- ═══════════════════════════════════════════════════════════
-- Анализ таблиц после создания индексов
-- ═══════════════════════════════════════════════════════════

ANALYZE users;
ANALYZE payments;
ANALYZE user_subscriptions;
ANALYZE promocodes;
ANALYZE used_promocodes;
ANALYZE artists;
ANALYZE producers;
ANALYZE favorite_artists;
ANALYZE favorite_producers;

-- Статистика по индексам
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_scan as index_scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched
FROM pg_stat_user_indexes 
WHERE schemaname = 'public'
ORDER BY idx_scan DESC;

-- ═══════════════════════════════════════════════════════════
-- Применить:
-- psql -U juvycatcher -h localhost -d telegram_bot -f add_performance_indexes.sql
-- ═══════════════════════════════════════════════════════════
