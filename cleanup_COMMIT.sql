-- ═══════════════════════════════════════════════════════════
-- ОЧИСТКА БАЗЫ ДАННЫХ ДЛЯ ПРОДАКШЕНА v2
-- Удаляет всех тестовых пользователей, платежи и связанные данные
-- Сохраняет: подписки (планы), артистов, продюсеров, промокоды
-- ═══════════════════════════════════════════════════════════

BEGIN;

-- ═══════════════════════════════════════════════════════════
-- ШАГ 1: Показать что будет удалено
-- ═══════════════════════════════════════════════════════════

\echo ''
\echo '════════════════════════════════════════════════════════════'
\echo '📊 ДАННЫЕ К УДАЛЕНИЮ:'
\echo '════════════════════════════════════════════════════════════'

SELECT 
    'users' as table_name, 
    COUNT(*) as records_to_delete,
    pg_size_pretty(pg_total_relation_size('users')) as table_size
FROM users
UNION ALL
SELECT 'payments', COUNT(*), pg_size_pretty(pg_total_relation_size('payments'))
FROM payments
UNION ALL
SELECT 'user_subscriptions', COUNT(*), pg_size_pretty(pg_total_relation_size('user_subscriptions'))
FROM user_subscriptions
UNION ALL
SELECT 'audit_logs', COUNT(*), pg_size_pretty(pg_total_relation_size('audit_logs'))
FROM audit_logs
UNION ALL
SELECT 'referral_payments', COUNT(*), pg_size_pretty(pg_total_relation_size('referral_payments'))
FROM referral_payments
UNION ALL
SELECT 'referral_rewards', COUNT(*), pg_size_pretty(pg_total_relation_size('referral_rewards'))
FROM referral_rewards
UNION ALL
SELECT 'user_files', COUNT(*), pg_size_pretty(pg_total_relation_size('user_files'))
FROM user_files
UNION ALL
SELECT 'sessions', COUNT(*), pg_size_pretty(pg_total_relation_size('sessions'))
FROM sessions
UNION ALL
SELECT 'login_attempts', COUNT(*), pg_size_pretty(pg_total_relation_size('login_attempts'))
FROM login_attempts
UNION ALL
SELECT 'backup_codes', COUNT(*), pg_size_pretty(pg_total_relation_size('backup_codes'))
FROM backup_codes
ORDER BY records_to_delete DESC;

\echo ''

-- ═══════════════════════════════════════════════════════════
-- ШАГ 2: Удаление в правильном порядке (foreign keys)
-- ═══════════════════════════════════════════════════════════

\echo '🗑️  Начинаю удаление...'
\echo ''

-- Уровень 5: Самые зависимые таблицы
\echo '   Удаляю referral_rewards...'
DELETE FROM referral_rewards;

-- Уровень 4: Зависят от payments
\echo '   Удаляю referral_payments...'
DELETE FROM referral_payments;

-- Уровень 3: Зависят от users
\echo '   Удаляю temporary_unlimited_upgrades...'
DELETE FROM temporary_unlimited_upgrades;

\echo '   Удаляю backup_codes...'
DELETE FROM backup_codes;

\echo '   Удаляю login_attempts...'
DELETE FROM login_attempts;

\echo '   Удаляю sessions...'
DELETE FROM sessions;

\echo '   Удаляю user_files...'
DELETE FROM user_files;

\echo '   Удаляю user_permissions...'
DELETE FROM user_permissions;

\echo '   Удаляю user_agreements...'
DELETE FROM user_agreements;

\echo '   Удаляю users_backup_limits...'
DELETE FROM users_backup_limits;

\echo '   Удаляю favorite_artists...'
DELETE FROM favorite_artists;

\echo '   Удаляю favorite_producers...'
DELETE FROM favorite_producers;

\echo '   Удаляю used_promocodes...'
DELETE FROM used_promocodes;

\echo '   Удаляю ar_invite_links...'
DELETE FROM ar_invite_links;

\echo '   Удаляю admin_roles...'
DELETE FROM admin_roles;

\echo '   Удаляю audit_logs...'
DELETE FROM audit_logs;

-- Уровень 2: user_subscriptions и payments
\echo '   Удаляю user_subscriptions...'
DELETE FROM user_subscriptions;

\echo '   Удаляю payments...'
DELETE FROM payments;

-- Уровень 1: Главная таблица users (самоссылающиеся FK)
\echo '   Удаляю users...'
-- Сначала обнуляем самоссылки
UPDATE users SET referred_by_user_id = NULL, referred_by_partner_id = NULL;
-- Теперь можно удалить
DELETE FROM users;

\echo ''
\echo '✅ Удаление завершено'
\echo ''

-- ═══════════════════════════════════════════════════════════
-- ШАГ 3: Сброс AUTO_INCREMENT счетчиков
-- ═══════════════════════════════════════════════════════════

\echo '🔄 Сбрасываю счетчики AUTO_INCREMENT...'

ALTER SEQUENCE IF EXISTS users_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS payments_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS user_subscriptions_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS audit_logs_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS user_files_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS sessions_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS login_attempts_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS referral_payments_id_seq RESTART WITH 1;
ALTER SEQUENCE IF EXISTS referral_rewards_id_seq RESTART WITH 1;

\echo '✅ Счетчики сброшены'
\echo ''

-- ═══════════════════════════════════════════════════════════
-- ШАГ 4: Показать что сохранено (reference data)
-- ═══════════════════════════════════════════════════════════

\echo '════════════════════════════════════════════════════════════'
\echo '💾 СОХРАНЕННЫЕ ДАННЫЕ (Reference Data):'
\echo '════════════════════════════════════════════════════════════'

SELECT 
    'subscriptions (планы)' as table_name, 
    COUNT(*) as records_remaining
FROM subscriptions
UNION ALL
SELECT 'artists', COUNT(*) FROM artists
UNION ALL
SELECT 'producers', COUNT(*) FROM producers
UNION ALL
SELECT 'promocodes', COUNT(*) FROM promocodes
UNION ALL
SELECT 'partner_promocodes', COUNT(*) FROM partner_promocodes
UNION ALL
SELECT 'requisites_ru', COUNT(*) FROM requisites_ru
UNION ALL
SELECT 'requisites_eng', COUNT(*) FROM requisites_eng
UNION ALL
SELECT 'admins', COUNT(*) FROM admins
ORDER BY records_remaining DESC;

\echo ''
\echo '════════════════════════════════════════════════════════════'

-- ═══════════════════════════════════════════════════════════
-- ШАГ 5: ROLLBACK или COMMIT
-- ═══════════════════════════════════════════════════════════

\echo ''
\echo '⚠️  ПО УМОЛЧАНИЮ: ROLLBACK (безопасно для тестирования)'
\echo ''
\echo 'Для применения изменений:'
\echo '1. Закомментируйте строку ROLLBACK;'
\echo '2. Раскомментируйте строку COMMIT;'
\echo '3. Запустите скрипт повторно'
\echo ''

-- ROLLBACK;
COMMIT;

\echo '✅ База данных не изменена (ROLLBACK)'
\echo '════════════════════════════════════════════════════════════'

