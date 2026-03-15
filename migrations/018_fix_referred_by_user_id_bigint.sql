-- Migration 018: Fix referred_by_user_id data type
-- Change from INTEGER to BIGINT to support large Telegram IDs

-- Шаг 1: Удаляем VIEW который зависит от колонки
DROP VIEW IF EXISTS referral_statistics;

-- Шаг 2: Изменяем тип колонки referred_by_user_id на BIGINT
ALTER TABLE users
ALTER COLUMN referred_by_user_id TYPE BIGINT;

-- Комментарий для ясности
COMMENT ON COLUMN users.referred_by_user_id IS 'Telegram ID пользователя-реферера (BIGINT для поддержки больших ID)';

-- Шаг 3: Пересоздаём VIEW с правильными типами
CREATE OR REPLACE VIEW referral_statistics AS
SELECT
    u.id AS user_id,
    u.telegram_id,
    u.referral_code,
    COUNT(DISTINCT ref.id) AS total_referred,
    COUNT(DISTINCT CASE
        WHEN ref.used_referral_discount = true THEN ref.id
        ELSE NULL
    END) AS paid_count,
    COUNT(DISTINCT rr.id) AS rewards_count,
    MAX(rr.created_at) AS last_reward_date
FROM users u
LEFT JOIN users ref ON ref.referred_by_user_id = u.id
LEFT JOIN referral_rewards rr ON rr.referrer_id = u.id
GROUP BY u.id, u.telegram_id, u.referral_code;

-- Комментарий для VIEW
COMMENT ON VIEW referral_statistics IS 'Статистика реферальной программы по пользователям';
