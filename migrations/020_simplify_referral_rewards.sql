--
-- Миграция 020: Упрощение реферальной системы
-- Дата: 2025-10-17
-- Описание: Убрать месячный лимит наград - теперь реферер получает награду только ОДИН раз от приглашенного
--

BEGIN;

-- ============================================
-- ИЗМЕНЕНИЕ УНИКАЛЬНОГО ИНДЕКСА
-- ============================================

-- Удалить старый индекс с месячным ограничением
DROP INDEX IF EXISTS idx_referral_rewards_monthly_unique;

-- Создать новый уникальный индекс: 1 награда ВСЕГО от 1 приглашенного для 1 реферера
CREATE UNIQUE INDEX IF NOT EXISTS idx_referral_rewards_once_unique
ON referral_rewards(referrer_id, referred_user_id);

-- Обновить комментарий к индексу
COMMENT ON INDEX idx_referral_rewards_once_unique IS
'Уникальное ограничение: 1 награда ВСЕГО (не в месяц) от каждого приглашенного для каждого реферера';

-- ============================================
-- ОБНОВЛЕНИЕ ФУНКЦИИ can_reward_referrer
-- ============================================

-- Удалить старую функцию
DROP FUNCTION IF EXISTS can_reward_referrer(INTEGER, INTEGER, VARCHAR);

-- Создать новую функцию БЕЗ параметра reward_month
CREATE OR REPLACE FUNCTION can_reward_referrer(
    p_referrer_id INTEGER,
    p_referred_user_id INTEGER
) RETURNS BOOLEAN AS $$
DECLARE
    v_exists BOOLEAN;
BEGIN
    -- Проверить существование ЛЮБОЙ награды (не только в этом месяце)
    SELECT EXISTS(
        SELECT 1 FROM referral_rewards
        WHERE referrer_id = p_referrer_id
          AND referred_user_id = p_referred_user_id
    ) INTO v_exists;

    RETURN NOT v_exists;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION can_reward_referrer IS
'Проверяет, можно ли начислить награду рефереру (ограничение 1 раз ВСЕГО от 1 пользователя)';

-- ============================================
-- ОБНОВЛЕНИЕ КОММЕНТАРИЕВ
-- ============================================

COMMENT ON TABLE referral_rewards IS
'История реферальных наград - ограничение 1 награда ВСЕГО от каждого приглашенного (без месячного лимита)';

COMMENT ON COLUMN referral_rewards.reward_month IS
'Месяц в формате YYYY-MM (сохранено для истории, но больше не используется для ограничений)';

-- ============================================
-- ЛОГИРОВАНИЕ
-- ============================================

DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 020: Упрощение реферальной системы';
    RAISE NOTICE '';
    RAISE NOTICE '📝 Изменения:';
    RAISE NOTICE '   - Удален месячный лимит наград';
    RAISE NOTICE '   - Теперь: 1 награда ВСЕГО от приглашенного (не 1 раз в месяц)';
    RAISE NOTICE '';
    RAISE NOTICE '🔧 Обновлено функций: 1';
    RAISE NOTICE '   - can_reward_referrer() - теперь без параметра reward_month';
    RAISE NOTICE '';
    RAISE NOTICE '📊 Обновлено индексов: 1';
    RAISE NOTICE '   - idx_referral_rewards_once_unique - теперь (referrer_id, referred_user_id)';
    RAISE NOTICE '';
    RAISE NOTICE '🎁 Новая логика:';
    RAISE NOTICE '   - Реферер получает UNLIMITED на 1 день ОДИН раз от каждого приглашенного';
    RAISE NOTICE '   - Нет месячного ограничения';
    RAISE NOTICE '';
END $$;

COMMIT;
