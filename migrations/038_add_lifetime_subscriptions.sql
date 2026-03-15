-- Migration: Add lifetime subscriptions support
-- Date: 2026-01-26

-- 1. Добавить флаг is_lifetime в user_subscriptions
ALTER TABLE user_subscriptions
ADD COLUMN IF NOT EXISTS is_lifetime BOOLEAN DEFAULT false;

-- 2. Добавить цены lifetime в subscriptions
ALTER TABLE subscriptions
ADD COLUMN IF NOT EXISTS price_lifetime NUMERIC(10,2) DEFAULT NULL;

ALTER TABLE subscriptions
ADD COLUMN IF NOT EXISTS price_lifetime_xtr INTEGER DEFAULT NULL;

-- 3. Индекс для быстрого поиска lifetime подписок
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_lifetime
ON user_subscriptions(user_id, is_lifetime)
WHERE is_lifetime = true;

-- 4. Комментарии
COMMENT ON COLUMN user_subscriptions.is_lifetime IS 'True если подписка бессрочная (lifetime)';
COMMENT ON COLUMN subscriptions.price_lifetime IS 'Цена бессрочной подписки в рублях';
COMMENT ON COLUMN subscriptions.price_lifetime_xtr IS 'Цена бессрочной подписки в XTR (Telegram Stars)';

-- 5. Обновить существующие подписки - установить NULL для price_lifetime (будет настроено через админку)
-- PRO (id=2), PREMIUM (id=3), UNLIMITED (id=4)
UPDATE subscriptions SET price_lifetime = NULL, price_lifetime_xtr = NULL WHERE id IN (2, 3, 4);

-- Для Free (id=1) lifetime не нужен
UPDATE subscriptions SET price_lifetime = NULL, price_lifetime_xtr = NULL WHERE id = 1;

SELECT 'Migration 038_add_lifetime_subscriptions completed' as status;
