-- Индексы для оптимизации производительности PostgreSQL
-- Telegram Bot Database Optimization

-- =====================================================
-- 1. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ USERS
-- =====================================================

-- Основной индекс по telegram_id (самый частый поиск)
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_telegram_id
ON users(telegram_id);

-- Индекс по username для быстрого поиска
CREATE INDEX IF NOT EXISTS idx_users_username
ON users(username)
WHERE username IS NOT NULL;

-- Индекс по subscription_id для фильтрации по подпискам
CREATE INDEX IF NOT EXISTS idx_users_subscription_id
ON users(subscription_id)
WHERE subscription_id IS NOT NULL;

-- Составной индекс для админских запросов
CREATE INDEX IF NOT EXISTS idx_users_admin_composite
ON users(is_admin, subscription_id)
WHERE is_admin = true;

-- Индекс по дате регистрации для отчетов
CREATE INDEX IF NOT EXISTS idx_users_created_at
ON users(created_at DESC);

-- Индекс по никнейму для поиска
CREATE INDEX IF NOT EXISTS idx_users_nickname
ON users(nickname)
WHERE nickname IS NOT NULL;

-- =====================================================
-- 2. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ PAYMENTS
-- =====================================================

-- Индекс по user_id для истории платежей
CREATE INDEX IF NOT EXISTS idx_payments_user_id
ON payments(user_id);

-- Индекс по статусу для фильтрации
CREATE INDEX IF NOT EXISTS idx_payments_status
ON payments(status)
WHERE status IN ('pending', 'processing');

-- Составной индекс для поиска платежей пользователя по статусу
CREATE INDEX IF NOT EXISTS idx_payments_user_status
ON payments(user_id, status);

-- Индекс по дате создания для отчетов
CREATE INDEX IF NOT EXISTS idx_payments_created_at
ON payments(created_at DESC);

-- Индекс по типу платежа
CREATE INDEX IF NOT EXISTS idx_payments_payment_type
ON payments(payment_type)
WHERE payment_type IS NOT NULL;

-- PERFORMANCE FIX: Индекс по external_payment_id (order_id) для webhook lookup
-- Критически важен для быстрого поиска платежей по order_id
CREATE UNIQUE INDEX IF NOT EXISTS idx_payments_external_payment_id_unique
ON payments(external_payment_id)
WHERE external_payment_id IS NOT NULL;

-- Составной индекс для проверки статуса по external_payment_id
CREATE INDEX IF NOT EXISTS idx_payments_external_id_status
ON payments(external_payment_id, status)
WHERE external_payment_id IS NOT NULL;

-- =====================================================
-- 2.1. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ SUBMISSIONS (rating calculations)
-- =====================================================

-- Индекс по user_id для подсчета submissions пользователя
CREATE INDEX IF NOT EXISTS idx_submissions_user_id
ON submissions(user_id);

-- PERFORMANCE FIX: Индекс по artist_id для rating calculations
CREATE INDEX IF NOT EXISTS idx_submissions_artist_id
ON submissions(artist_id)
WHERE artist_id IS NOT NULL;

-- PERFORMANCE FIX: Индекс по producer_id для rating calculations
CREATE INDEX IF NOT EXISTS idx_submissions_producer_id
ON submissions(producer_id)
WHERE producer_id IS NOT NULL;

-- Индекс по дате создания
CREATE INDEX IF NOT EXISTS idx_submissions_created_at
ON submissions(created_at);

-- Составной индекс для artist rating queries (artist_id + created_at)
CREATE INDEX IF NOT EXISTS idx_submissions_artist_month
ON submissions(artist_id, created_at)
WHERE artist_id IS NOT NULL;

-- Составной индекс для producer rating queries (producer_id + created_at)
CREATE INDEX IF NOT EXISTS idx_submissions_producer_month
ON submissions(producer_id, created_at)
WHERE producer_id IS NOT NULL;

-- =====================================================
-- 3. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ PROMOCODES
-- =====================================================

-- Уникальный индекс по коду промокода
CREATE UNIQUE INDEX IF NOT EXISTS idx_promocodes_code
ON promocodes(code);

-- Индекс для активных промокодов
CREATE INDEX IF NOT EXISTS idx_promocodes_active
ON promocodes(is_active, expires_at)
WHERE is_active = true;

-- Индекс по subscription_id
CREATE INDEX IF NOT EXISTS idx_promocodes_subscription
ON promocodes(subscription_id)
WHERE subscription_id IS NOT NULL;

-- =====================================================
-- 4. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ PROMOCODE_USES
-- =====================================================

-- Составной индекс для проверки использования
CREATE UNIQUE INDEX IF NOT EXISTS idx_promocode_uses_unique
ON promocode_uses(user_id, promocode_id);

-- Индекс по promocode_id для подсчета использований
CREATE INDEX IF NOT EXISTS idx_promocode_uses_promocode
ON promocode_uses(promocode_id);

-- Индекс по дате использования
CREATE INDEX IF NOT EXISTS idx_promocode_uses_used_at
ON promocode_uses(used_at DESC);

-- =====================================================
-- 5. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ ADMINS
-- =====================================================

-- Уникальный индекс по telegram_id
CREATE UNIQUE INDEX IF NOT EXISTS idx_admins_telegram_id
ON admins(telegram_id);

-- Индекс по роли для фильтрации
CREATE INDEX IF NOT EXISTS idx_admins_role
ON admins(role)
WHERE role IS NOT NULL;

-- =====================================================
-- 6. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ FILES/CONTENT
-- =====================================================

-- Если есть таблица files
CREATE INDEX IF NOT EXISTS idx_files_user_id
ON files(user_id);

CREATE INDEX IF NOT EXISTS idx_files_type
ON files(file_type)
WHERE file_type IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_files_created_at
ON files(created_at DESC);

-- =====================================================
-- 7. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ USER_SESSIONS
-- =====================================================

-- Индекс по user_id для сессий
CREATE INDEX IF NOT EXISTS idx_sessions_user_id
ON user_sessions(user_id);

-- Индекс по времени последней активности
CREATE INDEX IF NOT EXISTS idx_sessions_last_activity
ON user_sessions(last_activity DESC);

-- Составной индекс для активных сессий
CREATE INDEX IF NOT EXISTS idx_sessions_active
ON user_sessions(user_id, is_active)
WHERE is_active = true;

-- =====================================================
-- 8. ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ SUBSCRIPTIONS
-- =====================================================

-- Индекс по активности подписки
CREATE INDEX IF NOT EXISTS idx_subscriptions_active
ON subscriptions(is_active)
WHERE is_active = true;

-- Индекс по цене для фильтрации
CREATE INDEX IF NOT EXISTS idx_subscriptions_price
ON subscriptions(price_ru, price_en);

-- =====================================================
-- 9. СПЕЦИАЛЬНЫЕ ИНДЕКСЫ ДЛЯ ПОЛНОТЕКСТОВОГО ПОИСКА
-- =====================================================

-- Полнотекстовый индекс для поиска по сообщениям (если есть)
-- CREATE INDEX IF NOT EXISTS idx_messages_search
-- ON messages USING gin(to_tsvector('russian', message_text));

-- =====================================================
-- 10. PARTIAL ИНДЕКСЫ ДЛЯ ЧАСТО ИСПОЛЬЗУЕМЫХ ФИЛЬТРОВ
-- =====================================================

-- Частичный индекс для пользователей с активной подпиской
CREATE INDEX IF NOT EXISTS idx_users_active_subscription
ON users(telegram_id, subscription_end_date)
WHERE subscription_end_date > CURRENT_TIMESTAMP;

-- Частичный индекс для пользователей с лимитами
CREATE INDEX IF NOT EXISTS idx_users_with_limits
ON users(telegram_id, beats_left, loops_left)
WHERE beats_left > 0 OR loops_left > 0;

-- =====================================================
-- 11. АНАЛИЗ И ОПТИМИЗАЦИЯ
-- =====================================================

-- Обновление статистики для планировщика запросов
ANALYZE users;
ANALYZE payments;
ANALYZE submissions;
ANALYZE promocodes;
ANALYZE promocode_uses;
ANALYZE admins;
ANALYZE subscriptions;

-- =====================================================
-- 12. НАСТРОЙКА АВТОВАКУУМА
-- =====================================================

-- Агрессивные настройки автовакуума для часто обновляемых таблиц
ALTER TABLE users SET (autovacuum_vacuum_scale_factor = 0.1);
ALTER TABLE payments SET (autovacuum_vacuum_scale_factor = 0.1);
ALTER TABLE submissions SET (autovacuum_vacuum_scale_factor = 0.1);
ALTER TABLE user_sessions SET (autovacuum_vacuum_scale_factor = 0.05);

-- =====================================================
-- ПРОВЕРКА СУЩЕСТВУЮЩИХ ИНДЕКСОВ
-- =====================================================

-- Запрос для просмотра всех индексов:
-- SELECT indexname, tablename, indexdef
-- FROM pg_indexes
-- WHERE schemaname = 'public'
-- ORDER BY tablename, indexname;

-- Запрос для поиска неиспользуемых индексов:
-- SELECT schemaname, tablename, indexname, idx_scan
-- FROM pg_stat_user_indexes
-- WHERE idx_scan = 0
-- ORDER BY schemaname, tablename;

-- Запрос для поиска дублирующих индексов:
-- SELECT a.indexname as index1, b.indexname as index2
-- FROM pg_indexes a
-- JOIN pg_indexes b ON a.tablename = b.tablename
--   AND a.indexname < b.indexname
--   AND a.indexdef = b.indexdef;