-- Migration: Add custom limits to user_subscriptions
-- Добавление кастомных лимитов для пользователей

BEGIN;

-- Добавляем поля для кастомных лимитов
ALTER TABLE user_subscriptions
ADD COLUMN IF NOT EXISTS custom_beats_limit INTEGER DEFAULT NULL,
ADD COLUMN IF NOT EXISTS custom_loops_limit INTEGER DEFAULT NULL,
ADD COLUMN IF NOT EXISTS is_permanent BOOLEAN DEFAULT FALSE;

-- Добавляем комментарии
COMMENT ON COLUMN user_subscriptions.custom_beats_limit IS 'Кастомный лимит битов (переопределяет лимит подписки)';
COMMENT ON COLUMN user_subscriptions.custom_loops_limit IS 'Кастомный лимит лупов (переопределяет лимит подписки)';
COMMENT ON COLUMN user_subscriptions.is_permanent IS 'Постоянная подписка (не сбрасывается)';

-- Добавляем индекс для быстрого поиска кастомных лимитов
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_custom_limits
ON user_subscriptions (user_id)
WHERE custom_beats_limit IS NOT NULL OR custom_loops_limit IS NOT NULL;

COMMIT;

-- Проверка
SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_name = 'user_subscriptions'
AND column_name IN ('custom_beats_limit', 'custom_loops_limit', 'is_permanent');
