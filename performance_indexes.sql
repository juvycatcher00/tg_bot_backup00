-- ============================================
-- КРИТИЧЕСКИЕ ИНДЕКСЫ ДЛЯ УЛУЧШЕНИЯ ПРОИЗВОДИТЕЛЬНОСТИ
-- Создано на основе анализа производительности БД
-- ============================================

-- 1. Индексы для таблицы user_subscriptions (83,957 seq_scans!)
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user_id 
    ON user_subscriptions(user_id);
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_subscription_id 
    ON user_subscriptions(subscription_id);
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_expiry 
    ON user_subscriptions(expiry_date);
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user_subscription 
    ON user_subscriptions(user_id, subscription_id);

-- 2. Индексы для таблицы user_files (37,750 seq_scans!)  
CREATE INDEX IF NOT EXISTS idx_user_files_user_id 
    ON user_files(user_id);
CREATE INDEX IF NOT EXISTS idx_user_files_file_type 
    ON user_files(file_type);
CREATE INDEX IF NOT EXISTS idx_user_files_created_at 
    ON user_files(created_at);
CREATE INDEX IF NOT EXISTS idx_user_files_user_type 
    ON user_files(user_id, file_type);

-- 3. Дополнительные индексы для таблицы users
CREATE INDEX IF NOT EXISTS idx_users_subscription_expiry 
    ON users(subscription_expiry) 
    WHERE subscription_expiry IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_users_lang 
    ON users(lang);
CREATE INDEX IF NOT EXISTS idx_users_created_at 
    ON users(created_at);
CREATE INDEX IF NOT EXISTS idx_users_active 
    ON users(telegram_id) 
    WHERE is_active = true;

-- 4. Индексы для таблицы payments
CREATE INDEX IF NOT EXISTS idx_payments_user_id_timestamp 
    ON payments(user_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_payments_status 
    ON payments(status);
CREATE INDEX IF NOT EXISTS idx_payments_timestamp 
    ON payments(timestamp DESC);

-- 5. Индексы для таблицы subscriptions
CREATE INDEX IF NOT EXISTS idx_subscriptions_name 
    ON subscriptions(name);
CREATE INDEX IF NOT EXISTS idx_subscriptions_is_active 
    ON subscriptions(is_active);

-- 6. Индексы для таблицы promocodes
CREATE INDEX IF NOT EXISTS idx_promocodes_code 
    ON promocodes(code);
CREATE INDEX IF NOT EXISTS idx_promocodes_is_active 
    ON promocodes(is_active);

-- 7. Индексы для аудита
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id 
    ON audit_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action 
    ON audit_logs(action);
CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp 
    ON audit_logs(timestamp DESC);

-- 8. Составные индексы для частых JOIN операций
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_compound 
    ON user_subscriptions(user_id, subscription_id, expiry_date);
    
CREATE INDEX IF NOT EXISTS idx_payments_compound 
    ON payments(user_id, status, timestamp);

-- ============================================
-- АНАЛИЗ И ОБНОВЛЕНИЕ СТАТИСТИКИ
-- ============================================
ANALYZE users;
ANALYZE user_subscriptions;
ANALYZE user_files;
ANALYZE payments;
ANALYZE subscriptions;
ANALYZE promocodes;
ANALYZE audit_logs;

-- ============================================
-- ПРОВЕРКА СОЗДАНИЯ ИНДЕКСОВ
-- ============================================
SELECT 
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes 
WHERE schemaname = 'public' 
    AND tablename IN ('users', 'user_subscriptions', 'user_files', 'payments')
ORDER BY tablename, indexname;
