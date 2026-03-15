-- Migration 019: Fix all referral-related INTEGER fields to BIGINT
-- Change referred_by and referred_by_partner_id from INTEGER to BIGINT

-- Изменяем тип колонки referred_by на BIGINT
ALTER TABLE users
ALTER COLUMN referred_by TYPE BIGINT;

-- Изменяем тип колонки referred_by_partner_id на BIGINT
ALTER TABLE users
ALTER COLUMN referred_by_partner_id TYPE BIGINT;

-- Комментарии для ясности
COMMENT ON COLUMN users.referred_by IS 'Telegram ID пользователя-реферера (DEPRECATED, use referred_by_user_id)';
COMMENT ON COLUMN users.referred_by_partner_id IS 'Telegram ID партнера-реферера (BIGINT для поддержки больших ID)';
