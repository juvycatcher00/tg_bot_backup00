-- ========================================
-- ПОЛНАЯ ОЧИСТКА БАЗЫ ДАННЫХ ДЛЯ ТЕСТИРОВАНИЯ
-- ========================================
-- Дата: 2025-10-17
-- Описание: Удаляет все тестовые данные для финального теста реферальной системы

BEGIN;

-- 1. УДАЛЕНИЕ ЗАВИСИМЫХ ДАННЫХ (в правильном порядке)

-- Удаляем временные UNLIMITED апгрейды (реферальные награды)
DELETE FROM temporary_unlimited_upgrades WHERE id > 0;

-- Удаляем реферальные награды
DELETE FROM referral_rewards WHERE id > 0;
ALTER SEQUENCE referral_rewards_id_seq RESTART WITH 1;

-- Удаляем реферальные платежи
DELETE FROM referral_payments WHERE id > 0;
ALTER SEQUENCE referral_payments_id_seq RESTART WITH 1;

-- Удаляем использования промокодов
DELETE FROM used_promocodes WHERE id > 0;
ALTER SEQUENCE used_promocodes_id_seq RESTART WITH 1;

-- Удаляем платежи
DELETE FROM payments WHERE id > 0;
ALTER SEQUENCE payments_id_seq RESTART WITH 1;

-- Удаляем подписки пользователей
DELETE FROM user_subscriptions WHERE id > 0;
ALTER SEQUENCE user_subscriptions_id_seq RESTART WITH 1;

-- Удаляем A&R ссылки
DELETE FROM ar_invite_links WHERE id > 0;
ALTER SEQUENCE ar_invite_links_id_seq RESTART WITH 1;

-- Удаляем промокоды партнеров
DELETE FROM partner_promocodes WHERE id > 0;
ALTER SEQUENCE partner_promocodes_id_seq RESTART WITH 1;

-- Удаляем обычные промокоды
DELETE FROM promocodes WHERE id > 0;
ALTER SEQUENCE promocodes_id_seq RESTART WITH 1;

-- Удаляем избранных артистов и продюсеров
DELETE FROM favorite_artists WHERE id > 0;
ALTER SEQUENCE favorite_artists_id_seq RESTART WITH 1;

DELETE FROM favorite_producers WHERE id > 0;
ALTER SEQUENCE favorite_producers_id_seq RESTART WITH 1;

-- Удаляем логи аудита
DELETE FROM audit_logs WHERE id > 0;
ALTER SEQUENCE audit_logs_id_seq RESTART WITH 1;

-- Удаляем файлы пользователей
DELETE FROM user_files WHERE id > 0;
ALTER SEQUENCE user_files_id_seq RESTART WITH 1;

-- 2. УДАЛЕНИЕ РЕФЕРАЛЬНЫХ СВЯЗЕЙ

-- ВАЖНО: Сначала обнуляем все реферальные связи для избежания foreign key constraint
UPDATE users SET
    referred_by = NULL,
    referred_by_partner_id = NULL,
    referred_by_user_id = NULL
WHERE id > 0;

-- 3. УДАЛЕНИЕ ВСЕХ ПОЛЬЗОВАТЕЛЕЙ

-- Удаляем ВСЕХ пользователей (включая админа для чистого теста)
DELETE FROM users WHERE id > 0;

-- Сбрасываем sequence для пользователей
ALTER SEQUENCE users_id_seq RESTART WITH 1;

-- 4. ВЫВОД СТАТИСТИКИ

SELECT
    'Очистка завершена!' as status,
    (SELECT COUNT(*) FROM users) as total_users,
    (SELECT COUNT(*) FROM payments) as total_payments,
    (SELECT COUNT(*) FROM partner_promocodes) as total_promocodes,
    (SELECT COUNT(*) FROM referral_rewards) as total_referral_rewards,
    (SELECT COUNT(*) FROM referral_payments) as total_referral_payments;

COMMIT;

-- ========================================
-- РЕЗУЛЬТАТ:
-- - ВСЕ пользователи удалены (включая админа)
-- - Все тестовые данные удалены
-- - Sequences сброшены
-- - База готова к чистому финальному тестированию
-- ========================================
