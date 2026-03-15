-- ========================================
-- ПОЛНАЯ ОЧИСТКА БАЗЫ ДАННЫХ ДЛЯ ТЕСТИРОВАНИЯ
-- ========================================
-- Дата: 2025-10-17
-- Описание: Удаляет все тестовые данные, оставляя только admin и базовые справочники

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

-- 2. УДАЛЕНИЕ ПОЛЬЗОВАТЕЛЕЙ (КРОМЕ АДМИНА)

-- Удаляем всех пользователей кроме id=1 (juvycatcher - admin)
DELETE FROM users WHERE id > 1;

-- Сбрасываем sequence для пользователей
ALTER SEQUENCE users_id_seq RESTART WITH 2;

-- 3. СБРОС ДАННЫХ АДМИНА

-- Сбрасываем админа на FREE подписку для чистого теста
UPDATE users
SET
    subscription_id = 1,  -- FREE подписка
    subscription_expiry = NULL,
    referred_by = NULL,
    referred_by_partner_id = NULL,
    referred_by_user_id = NULL,
    used_referral_discount = false,
    referral_code = NULL,  -- Будет сгенерирован заново при первом использовании
    partner_payment_split = 20,
    first_subscription_expired = false,
    role = 'partner'  -- Восстанавливаем роль партнера
WHERE id = 1;

-- 4. ВЫВОД СТАТИСТИКИ

SELECT
    'Очистка завершена!' as status,
    (SELECT COUNT(*) FROM users) as total_users,
    (SELECT COUNT(*) FROM payments) as total_payments,
    (SELECT COUNT(*) FROM partner_promocodes) as total_promocodes,
    (SELECT COUNT(*) FROM referral_rewards) as total_referral_rewards;

COMMIT;

-- ========================================
-- РЕЗУЛЬТАТ:
-- - Оставлен только admin (id=1) с FREE подпиской
-- - Все тестовые данные удалены
-- - Sequences сброшены
-- - База готова к чистому тестированию
-- ========================================
