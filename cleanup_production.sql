-- ═══════════════════════════════════════════════════════════════
-- ОЧИСТКА БД ДЛЯ PRODUCTION
-- Удаляет все тестовые данные пользователей
-- НЕ трогает: подписки, артистов, продюсеров, промокоды
-- ═══════════════════════════════════════════════════════════════

BEGIN;

-- Показываем что будет удалено
SELECT '=== ЧТО БУДЕТ УДАЛЕНО ===' as message;

SELECT 'users' as table_name, COUNT(*) as records_to_delete FROM users
UNION ALL SELECT 'payments', COUNT(*) FROM payments
UNION ALL SELECT 'user_subscriptions', COUNT(*) FROM user_subscriptions
UNION ALL SELECT 'used_promocodes', COUNT(*) FROM used_promocodes
UNION ALL SELECT 'favorite_artists', COUNT(*) FROM favorite_artists
UNION ALL SELECT 'favorite_producers', COUNT(*) FROM favorite_producers
UNION ALL SELECT 'sessions', COUNT(*) FROM sessions
UNION ALL SELECT 'audit_logs', COUNT(*) FROM audit_logs
UNION ALL SELECT 'user_files', COUNT(*) FROM user_files
UNION ALL SELECT 'login_attempts', COUNT(*) FROM login_attempts
UNION ALL SELECT 'backup_codes', COUNT(*) FROM backup_codes
UNION ALL SELECT 'referral_payments', COUNT(*) FROM referral_payments
UNION ALL SELECT 'referral_statistics', COUNT(*) FROM referral_statistics
UNION ALL SELECT 'user_agreements', COUNT(*) FROM user_agreements
UNION ALL SELECT 'user_permissions', COUNT(*) FROM user_permissions
UNION ALL SELECT 'users_backup_limits', COUNT(*) FROM users_backup_limits
UNION ALL SELECT 'temporary_unlimited_upgrades', COUNT(*) FROM temporary_unlimited_upgrades
UNION ALL SELECT 'ar_invite_links', COUNT(*) FROM ar_invite_links
UNION ALL SELECT 'admin_actions', COUNT(*) FROM admin_actions
ORDER BY table_name;

-- Удаление в правильном порядке (учитываем foreign keys)

-- 1. Удаляем зависимые записи
DELETE FROM user_files;
DELETE FROM user_permissions;
DELETE FROM user_agreements;
DELETE FROM backup_codes;
DELETE FROM login_attempts;
DELETE FROM sessions;
DELETE FROM audit_logs;
DELETE FROM admin_actions;

-- 2. Удаляем данные пользователей
DELETE FROM favorite_artists;
DELETE FROM favorite_producers;
DELETE FROM used_promocodes;
DELETE FROM referral_payments;
DELETE FROM referral_statistics;
DELETE FROM temporary_unlimited_upgrades;
DELETE FROM users_backup_limits;
DELETE FROM ar_invite_links;

-- 3. Удаляем подписки и платежи
DELETE FROM user_subscriptions;
DELETE FROM payments;

-- 4. Удаляем пользователей (последними!)
DELETE FROM users;

-- Сбрасываем sequences для auto-increment ID
ALTER SEQUENCE IF EXISTS users_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS payments_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS user_subscriptions_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS audit_logs_id_seq RESTART WITH 1;

-- Показываем результат
SELECT '=== РЕЗУЛЬТАТ ОЧИСТКИ ===' as message;

SELECT 'users' as table_name, COUNT(*) as remaining_records FROM users
UNION ALL SELECT 'payments', COUNT(*) FROM payments
UNION ALL SELECT 'user_subscriptions', COUNT(*) FROM user_subscriptions
UNION ALL SELECT 'used_promocodes', COUNT(*) FROM used_promocodes
UNION ALL SELECT 'sessions', COUNT(*) FROM sessions
UNION ALL SELECT 'audit_logs', COUNT(*) FROM audit_logs
ORDER BY table_name;

-- Показываем что ОСТАЛОСЬ (справочники)
SELECT '=== ЧТО СОХРАНЕНО (справочники) ===' as message;

SELECT 'subscriptions' as table_name, COUNT(*) as records FROM subscriptions
UNION ALL SELECT 'artists', COUNT(*) FROM artists
UNION ALL SELECT 'producers', COUNT(*) FROM producers
UNION ALL SELECT 'promocodes', COUNT(*) FROM promocodes
UNION ALL SELECT 'admins', COUNT(*) FROM admins
ORDER BY table_name;

-- ВАЖНО: Раскомментируйте следующую строку для применения изменений
-- COMMIT;

-- По умолчанию делаем ROLLBACK для безопасности
ROLLBACK;

SELECT '⚠️  ИЗМЕНЕНИЯ НЕ ПРИМЕНЕНЫ (ROLLBACK)!' as warning;
SELECT 'Для применения раскомментируйте COMMIT в скрипте' as instruction;
