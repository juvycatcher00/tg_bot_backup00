-- ═══════════════════════════════════════════════════════════
-- ОЧИСТКА БАЗЫ ДАННЫХ ДЛЯ ПРОДАКШЕНА
-- Удаляет всех тестовых пользователей, платежи и связанные данные
-- Сохраняет: подписки (планы), артистов, продюсеров, промокоды
-- ═══════════════════════════════════════════════════════════

BEGIN;

-- Показать что будет удалено
SELECT 'users' as table_name, COUNT(*) as records_to_delete FROM users
UNION ALL SELECT 'payments', COUNT(*) FROM payments
UNION ALL SELECT 'user_subscriptions', COUNT(*) FROM user_subscriptions
UNION ALL SELECT 'audit_logs', COUNT(*) FROM audit_logs
UNION ALL SELECT 'user_files', COUNT(*) FROM user_files
UNION ALL SELECT 'user_permissions', COUNT(*) FROM user_permissions
UNION ALL SELECT 'referral_payments', COUNT(*) FROM referral_payments
UNION ALL SELECT 'users_backup_limits', COUNT(*) FROM users_backup_limits
UNION ALL SELECT 'user_agreements', COUNT(*) FROM user_agreements
UNION ALL SELECT 'used_promocodes', COUNT(*) FROM used_promocodes
UNION ALL SELECT 'partner_users', COUNT(*) FROM partner_users
UNION ALL SELECT 'favorite_artists', COUNT(*) FROM favorite_artists
UNION ALL SELECT 'favorite_producers', COUNT(*) FROM favorite_producers
ORDER BY records_to_delete DESC;

-- Удаление в правильном порядке (учитывая foreign keys)
-- Сначала зависимые таблицы, потом главные

-- Пользовательские файлы и данные
DELETE FROM user_files;
DELETE FROM user_permissions;
DELETE FROM user_agreements;
DELETE FROM users_backup_limits;

-- Избранные артисты и продюсеры
DELETE FROM favorite_artists;
DELETE FROM favorite_producers;

-- Партнерские данные
DELETE FROM partner_users;

-- Использованные промокоды
DELETE FROM used_promocodes;

-- Рефералы
DELETE FROM referral_payments;
-- NOTE: referral_statistics - это VIEW, не удаляем

-- Аудит логи
DELETE FROM audit_logs;

-- Подписки пользователей
DELETE FROM user_subscriptions;

-- Платежи
DELETE FROM payments;

-- Пользователи (главная таблица)
DELETE FROM users;

-- Сброс AUTO_INCREMENT счетчиков
ALTER SEQUENCE IF EXISTS users_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS payments_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS user_subscriptions_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS audit_logs_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS user_files_id_seq RESTART WITH 1;

-- Показать что осталось (reference data)
SELECT 'subscriptions' as table_name, COUNT(*) as records_remaining FROM subscriptions
UNION ALL SELECT 'artists', COUNT(*) FROM artists
UNION ALL SELECT 'producers', COUNT(*) FROM producers
UNION ALL SELECT 'promocodes', COUNT(*) FROM promocodes
UNION ALL SELECT 'partner_promocodes', COUNT(*) FROM partner_promocodes
UNION ALL SELECT 'partners', COUNT(*) FROM partners
ORDER BY records_remaining DESC;

-- ⚠️  ПО УМОЛЧАНИЮ: ROLLBACK (безопасно для тестирования)
-- Измените на COMMIT; когда будете готовы применить изменения

ROLLBACK;
-- COMMIT;

-- ═══════════════════════════════════════════════════════════
-- После успешного тестирования:
-- 1. Измените ROLLBACK; на COMMIT;
-- 2. Запустите скрипт повторно
-- ═══════════════════════════════════════════════════════════
