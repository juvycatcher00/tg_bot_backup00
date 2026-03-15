--
-- Миграция 025: Добавление trigger_type в referral_rewards
-- Дата: 2025-01-22
-- Описание: Добавить тип триггера (first_file/payment) и сделать payment_id nullable
--

BEGIN;

-- ============================================
-- ДОБАВЛЕНИЕ КОЛОНКИ trigger_type
-- ============================================

-- Добавить колонку trigger_type
ALTER TABLE referral_rewards
ADD COLUMN IF NOT EXISTS trigger_type VARCHAR(20) DEFAULT 'first_file';

-- Комментарий к колонке
COMMENT ON COLUMN referral_rewards.trigger_type IS
'Тип триггера награды: first_file (при первом файле) или payment (при платеже)';

-- Обновить существующие записи - они все были за payment
UPDATE referral_rewards
SET trigger_type = 'payment'
WHERE trigger_type IS NULL OR trigger_type = 'first_file';

-- ============================================
-- УБЕДИТЬСЯ ЧТО payment_id МОЖЕТ БЫТЬ NULL
-- ============================================

-- payment_id уже nullable по миграции 016, но на всякий случай
ALTER TABLE referral_rewards
ALTER COLUMN payment_id DROP NOT NULL;

-- ============================================
-- ЛОГИРОВАНИЕ
-- ============================================

DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 025: trigger_type в referral_rewards';
    RAISE NOTICE '';
    RAISE NOTICE '📝 Изменения:';
    RAISE NOTICE '   - Добавлена колонка trigger_type (first_file/payment)';
    RAISE NOTICE '   - payment_id теперь nullable (награды по первому файлу)';
    RAISE NOTICE '';
    RAISE NOTICE '🎁 Теперь награда реферера начисляется при первом файле, не платеже';
    RAISE NOTICE '';
END $$;

COMMIT;
