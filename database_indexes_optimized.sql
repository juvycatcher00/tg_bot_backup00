-- 🚀 ОПТИМИЗИРОВАННЫЕ ИНДЕКСЫ ДЛЯ TELEGRAM БОТА
-- Основано на реальной структуре БД и частых запросах

-- ============================================
-- КРИТИЧЕСКИЕ ИНДЕКСЫ (ПРИОРИТЕТ 1)
-- ============================================

-- 1. USERS TABLE - Самые частые запросы
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_telegram_id 
ON users(telegram_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_subscription_id 
ON users(subscription_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_subscription_expiry 
ON users(subscription_expiry) 
WHERE subscription_expiry IS NOT NULL;

-- Составной индекс для активных подписок
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_active_subscription 
ON users(subscription_id, subscription_expiry) 
WHERE subscription_id > 0 AND subscription_expiry > CURRENT_TIMESTAMP;

-- 2. PAYMENTS TABLE - Критично для платежных операций
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_user_id 
ON payments(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_status 
ON payments(status);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_timestamp 
ON payments(timestamp);

-- Составной индекс для pending платежей
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_pending 
ON payments(user_id, status, timestamp) 
WHERE status = 'pending';

-- 3. PROMOCODES TABLE - Часто используется
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_code 
ON promocodes(code);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_active 
ON promocodes(is_active, expires_at) 
WHERE is_active = true;

-- 4. USED_PROMOCODES TABLE - Проверка повторного использования
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_used_promocodes_user_promocode 
ON used_promocodes(user_id, promocode_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_used_promocodes_promocode 
ON used_promocodes(promocode_id);

-- 5. ADMIN_ROLES TABLE - Проверка прав доступа
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_admin_roles_telegram_id 
ON admin_roles(telegram_id, is_active) 
WHERE is_active = true;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_admin_roles_role 
ON admin_roles(role, is_active) 
WHERE is_active = true;

-- ============================================
-- ВАЖНЫЕ ИНДЕКСЫ (ПРИОРИТЕТ 2)
-- ============================================

-- 6. USER_FILES TABLE - Отслеживание загруженных файлов
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_files_user_id 
ON user_files(user_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_files_timestamp 
ON user_files(timestamp);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_files_type 
ON user_files(file_type, timestamp);

-- 7. SUBSCRIPTIONS TABLE - Информация о тарифах
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_subscriptions_active 
ON subscriptions(id) 
WHERE beats_limit > 0 OR loops_limit > 0;

-- 8. USER_AGREEMENTS TABLE - Проверка принятия соглашений
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_agreements_user_id 
ON user_agreements(user_id);

-- ============================================
-- ДОПОЛНИТЕЛЬНЫЕ ИНДЕКСЫ (ПРИОРИТЕТ 3)
-- ============================================

-- 9. Индексы для аналитики и отчетов
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_created_at 
ON users(created_at);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_lang 
ON users(lang);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_method 
ON payments(method);

-- Составной индекс для статистики платежей
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_stats 
ON payments(method, status, timestamp);

-- 10. Индексы для производительности поиска
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_username 
ON users(username) 
WHERE username IS NOT NULL;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_nickname 
ON users(nickname) 
WHERE nickname IS NOT NULL;

-- 11. Индексы для очистки данных
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_used_promocodes_used_at 
ON used_promocodes(used_at);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_old 
ON payments(timestamp) 
WHERE status IN ('completed', 'cancelled') AND timestamp < CURRENT_TIMESTAMP - INTERVAL '1 year';

-- ============================================
-- ЧАСТИЧНЫЕ ИНДЕКСЫ ДЛЯ ОПТИМИЗАЦИИ
-- ============================================

-- Только для пользователей с активными подписками
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_with_subscription 
ON users(telegram_id, subscription_id, subscription_expiry) 
WHERE subscription_id > 0;

-- Только для активных промокодов с ограничениями
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_with_limits 
ON promocodes(code, max_uses, subscription_id) 
WHERE is_active = true AND max_uses IS NOT NULL;

-- Только для недавних платежей
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_recent 
ON payments(user_id, status, timestamp) 
WHERE timestamp > CURRENT_TIMESTAMP - INTERVAL '30 days';

-- ============================================
-- УНИКАЛЬНЫЕ ОГРАНИЧЕНИЯ
-- ============================================

-- Предотвращение дублирования использования промокодов
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS idx_unique_promocode_usage 
ON used_promocodes(user_id, promocode_id);

-- Уникальность telegram_id в admin_roles
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS idx_unique_admin_telegram_id 
ON admin_roles(telegram_id) 
WHERE is_active = true;

-- ============================================
-- ТЕКСТОВЫЕ ИНДЕКСЫ ДЛЯ ПОИСКА
-- ============================================

-- Полнотекстовый поиск по никнеймам (PostgreSQL)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_nickname_text 
ON users USING gin(to_tsvector('russian', coalesce(nickname, '')));

-- Поиск по промокодам (регистронезависимый)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_code_lower 
ON promocodes(lower(code));

-- ============================================
-- ОБНОВЛЕНИЕ СТАТИСТИКИ
-- ============================================

-- Обновляем статистику для оптимизатора запросов PostgreSQL
ANALYZE users;
ANALYZE subscriptions;
ANALYZE payments;
ANALYZE promocodes;
ANALYZE used_promocodes;
ANALYZE admin_roles;
ANALYZE user_files;
ANALYZE user_agreements;

-- ============================================
-- ПРОВЕРКА СОЗДАННЫХ ИНДЕКСОВ
-- ============================================

-- Запрос для проверки всех индексов
SELECT 
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes 
WHERE schemaname = 'public'
    AND tablename IN ('users', 'subscriptions', 'payments', 'promocodes', 'used_promocodes', 'admin_roles', 'user_files', 'user_agreements')
ORDER BY tablename, indexname;

-- ============================================
-- МОНИТОРИНГ ИСПОЛЬЗОВАНИЯ ИНДЕКСОВ
-- ============================================

-- Статистика использования индексов
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_scan as scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched,
    CASE 
        WHEN idx_scan = 0 THEN 'UNUSED'
        WHEN idx_scan < 100 THEN 'LOW_USAGE'
        WHEN idx_scan < 1000 THEN 'MEDIUM_USAGE'
        ELSE 'HIGH_USAGE'
    END as usage_level
FROM pg_stat_user_indexes 
WHERE schemaname = 'public'
ORDER BY idx_scan DESC;

-- Размеры индексов
SELECT 
    schemaname,
    tablename,
    indexname,
    pg_size_pretty(pg_total_relation_size(indexrelid)) as index_size
FROM pg_stat_user_indexes 
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(indexrelid) DESC;
