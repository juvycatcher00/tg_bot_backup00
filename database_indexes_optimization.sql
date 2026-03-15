-- 🚀 ОПТИМИЗАЦИЯ БАЗЫ ДАННЫХ: ДОБАВЛЕНИЕ ИНДЕКСОВ
-- Приоритет 1: Критические улучшения производительности

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ USERS
-- ============================================

-- Основной индекс для поиска пользователей по Telegram ID
CREATE INDEX IF NOT EXISTS idx_users_telegram_id 
ON users(telegram_id);

-- Индекс для поиска по имени пользователя
CREATE INDEX IF NOT EXISTS idx_users_username 
ON users(username);

-- Индекс для поиска по email
CREATE INDEX IF NOT EXISTS idx_users_email 
ON users(email);

-- Индекс для поиска по статусу
CREATE INDEX IF NOT EXISTS idx_users_status 
ON users(status);

-- Составной индекс для активных пользователей
CREATE INDEX IF NOT EXISTS idx_users_active_status 
ON users(status, created_at) 
WHERE status = 'active';

-- Индекс для поиска по дате создания
CREATE INDEX IF NOT EXISTS idx_users_created_at 
ON users(created_at);

-- Индекс для поиска по последней активности
CREATE INDEX IF NOT EXISTS idx_users_last_activity 
ON users(last_activity);

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ SUBSCRIPTIONS
-- ============================================

-- Основной индекс для поиска подписок пользователя
CREATE INDEX IF NOT EXISTS idx_subscriptions_user_id 
ON subscriptions(user_id);

-- Индекс для поиска активных подписок
CREATE INDEX IF NOT EXISTS idx_subscriptions_active 
ON subscriptions(user_id, status) 
WHERE status = 'active';

-- Индекс для поиска по типу подписки
CREATE INDEX IF NOT EXISTS idx_subscriptions_type 
ON subscriptions(subscription_type);

-- Индекс для поиска по дате начала
CREATE INDEX IF NOT EXISTS idx_subscriptions_start_date 
ON subscriptions(start_date);

-- Индекс для поиска по дате окончания
CREATE INDEX IF NOT EXISTS idx_subscriptions_end_date 
ON subscriptions(end_date);

-- Составной индекс для активных подписок с датой окончания
CREATE INDEX IF NOT EXISTS idx_subscriptions_active_end 
ON subscriptions(status, end_date) 
WHERE status = 'active';

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ PAYMENTS
-- ============================================

-- Основной индекс для поиска платежей пользователя
CREATE INDEX IF NOT EXISTS idx_payments_user_id 
ON payments(user_id);

-- Индекс для поиска по статусу платежа
CREATE INDEX IF NOT EXISTS idx_payments_status 
ON payments(status);

-- Индекс для поиска по типу платежа
CREATE INDEX IF NOT EXISTS idx_payments_type 
ON payments(payment_type);

-- Индекс для поиска по дате платежа
CREATE INDEX IF NOT EXISTS idx_payments_payment_date 
ON payments(payment_date);

-- Индекс для поиска по сумме платежа
CREATE INDEX IF NOT EXISTS idx_payments_amount 
ON payments(amount);

-- Составной индекс для успешных платежей
CREATE INDEX IF NOT EXISTS idx_payments_successful 
ON payments(user_id, status, payment_date) 
WHERE status = 'completed';

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ MESSAGES
-- ============================================

-- Основной индекс для поиска сообщений пользователя
CREATE INDEX IF NOT EXISTS idx_messages_user_id 
ON messages(user_id);

-- Индекс для поиска по типу сообщения
CREATE INDEX IF NOT EXISTS idx_messages_type 
ON messages(message_type);

-- Индекс для поиска по статусу сообщения
CREATE INDEX IF NOT EXISTS idx_messages_status 
ON messages(status);

-- Индекс для поиска по дате сообщения
CREATE INDEX IF NOT EXISTS idx_messages_created_at 
ON messages(created_at);

-- Составной индекс для активных сообщений
CREATE INDEX IF NOT EXISTS idx_messages_active 
ON messages(user_id, status, created_at) 
WHERE status = 'sent';

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ PROMOCODES
-- ============================================

-- Индекс для поиска промокода по коду
CREATE INDEX IF NOT EXISTS idx_promocodes_code 
ON promocodes(code);

-- Индекс для поиска активных промокодов
CREATE INDEX IF NOT EXISTS idx_promocodes_active 
ON promocodes(status) 
WHERE status = 'active';

-- Индекс для поиска по типу промокода
CREATE INDEX IF NOT EXISTS idx_promocodes_type 
ON promocodes(promo_type);

-- Индекс для поиска по дате создания
CREATE INDEX IF NOT EXISTS idx_promocodes_created_at 
ON promocodes(created_at);

-- Индекс для поиска по дате окончания
CREATE INDEX IF NOT EXISTS idx_promocodes_expires_at 
ON promocodes(expires_at);

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ USER_PROMOCODE_USAGE
-- ============================================

-- Индекс для поиска использования промокодов пользователем
CREATE INDEX IF NOT EXISTS idx_user_promocode_usage_user_id 
ON user_promocode_usage(user_id);

-- Индекс для поиска по промокоду
CREATE INDEX IF NOT EXISTS idx_user_promocode_usage_promocode_id 
ON user_promocode_usage(promocode_id);

-- Индекс для поиска по дате использования
CREATE INDEX IF NOT EXISTS idx_user_promocode_usage_used_at 
ON user_promocode_usage(used_at);

-- Составной индекс для предотвращения повторного использования
CREATE INDEX IF NOT EXISTS idx_user_promocode_usage_unique 
ON user_promocode_usage(user_id, promocode_id);

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ ADMIN_ACTIONS
-- ============================================

-- Индекс для поиска действий администратора
CREATE INDEX IF NOT EXISTS idx_admin_actions_admin_id 
ON admin_actions(admin_id);

-- Индекс для поиска по типу действия
CREATE INDEX IF NOT EXISTS idx_admin_actions_action_type 
ON admin_actions(action_type);

-- Индекс для поиска по дате действия
CREATE INDEX IF NOT EXISTS idx_admin_actions_created_at 
ON admin_actions(created_at);

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ SYSTEM_LOGS
-- ============================================

-- Индекс для поиска логов по уровню
CREATE INDEX IF NOT EXISTS idx_system_logs_level 
ON system_logs(level);

-- Индекс для поиска по модулю
CREATE INDEX IF NOT EXISTS idx_system_logs_module 
ON system_logs(module);

-- Индекс для поиска по дате
CREATE INDEX IF NOT EXISTS idx_system_logs_created_at 
ON system_logs(created_at);

-- Составной индекс для критических ошибок
CREATE INDEX IF NOT EXISTS idx_system_logs_critical 
ON system_logs(level, created_at) 
WHERE level IN ('ERROR', 'CRITICAL');

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ USER_SESSIONS
-- ============================================

-- Индекс для поиска сессий пользователя
CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id 
ON user_sessions(user_id);

-- Индекс для поиска активных сессий
CREATE INDEX IF NOT EXISTS idx_user_sessions_active 
ON user_sessions(user_id, is_active) 
WHERE is_active = true;

-- Индекс для поиска по дате создания сессии
CREATE INDEX IF NOT EXISTS idx_user_sessions_created_at 
ON user_sessions(created_at);

-- Индекс для поиска по дате последней активности
CREATE INDEX IF NOT EXISTS idx_user_sessions_last_activity 
ON user_sessions(last_activity);

-- ============================================
-- ИНДЕКСЫ ДЛЯ ТАБЛИЦЫ NOTIFICATIONS
-- ============================================

-- Индекс для поиска уведомлений пользователя
CREATE INDEX IF NOT EXISTS idx_notifications_user_id 
ON notifications(user_id);

-- Индекс для поиска по типу уведомления
CREATE INDEX IF NOT EXISTS idx_notifications_type 
ON notifications(notification_type);

-- Индекс для поиска по статусу
CREATE INDEX IF NOT EXISTS idx_notifications_status 
ON notifications(status);

-- Индекс для поиска по дате создания
CREATE INDEX IF NOT EXISTS idx_notifications_created_at 
ON notifications(created_at);

-- Составной индекс для непрочитанных уведомлений
CREATE INDEX IF NOT EXISTS idx_notifications_unread 
ON notifications(user_id, status, created_at) 
WHERE status = 'unread';

-- ============================================
-- ДОПОЛНИТЕЛЬНЫЕ ОПТИМИЗАЦИИ
-- ============================================

-- Обновление статистики таблиц для оптимизатора запросов
ANALYZE users;
ANALYZE subscriptions;
ANALYZE payments;
ANALYZE messages;
ANALYZE promocodes;
ANALYZE user_promocode_usage;
ANALYZE admin_actions;
ANALYZE system_logs;
ANALYZE user_sessions;
ANALYZE notifications;

-- ============================================
-- ПРОВЕРКА СОЗДАННЫХ ИНДЕКСОВ
-- ============================================

-- Запрос для проверки всех созданных индексов
SELECT 
    schemaname,
    tablename,
    indexname,
    indexdef
FROM pg_indexes 
WHERE schemaname = 'public'
ORDER BY tablename, indexname;

-- ============================================
-- СТАТИСТИКА ИСПОЛЬЗОВАНИЯ ИНДЕКСОВ
-- ============================================

-- Запрос для мониторинга использования индексов
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_scan as index_scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched
FROM pg_stat_user_indexes 
ORDER BY idx_scan DESC;

-- ============================================
-- КОММЕНТАРИИ К ИНДЕКСАМ
-- ============================================

COMMENT ON INDEX idx_users_telegram_id IS 'Основной индекс для поиска пользователей по Telegram ID';
COMMENT ON INDEX idx_subscriptions_user_id IS 'Индекс для поиска подписок пользователя';
COMMENT ON INDEX idx_payments_user_id IS 'Индекс для поиска платежей пользователя';
COMMENT ON INDEX idx_messages_user_id IS 'Индекс для поиска сообщений пользователя';
COMMENT ON INDEX idx_promocodes_code IS 'Индекс для поиска промокода по коду';
COMMENT ON INDEX idx_user_promocode_usage_user_id IS 'Индекс для поиска использования промокодов пользователем';
COMMENT ON INDEX idx_admin_actions_admin_id IS 'Индекс для поиска действий администратора';
COMMENT ON INDEX idx_system_logs_level IS 'Индекс для поиска логов по уровню';
COMMENT ON INDEX idx_user_sessions_user_id IS 'Индекс для поиска сессий пользователя';
COMMENT ON INDEX idx_notifications_user_id IS 'Индекс для поиска уведомлений пользователя';
