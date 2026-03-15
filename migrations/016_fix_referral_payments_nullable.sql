--
-- Миграция 016: Исправление constraint для referral_payments
-- Дата: 2025-10-17
-- Описание: Делаем promocode_id и promocode_code nullable для автоматических платежей
--

-- ============================================
-- ПРОБЛЕМА:
-- promocode_id помечен как NOT NULL, но для автоматических платежей
-- (когда пользователь привязан к партнеру напрямую) промокода может не быть
-- ============================================

-- Сделать promocode_id nullable
ALTER TABLE referral_payments
ALTER COLUMN promocode_id DROP NOT NULL;

-- Сделать promocode_code nullable
ALTER TABLE referral_payments
ALTER COLUMN promocode_code DROP NOT NULL;

-- Обновить триггер для корректной работы с NULL
CREATE OR REPLACE FUNCTION update_promocode_statistics()
RETURNS TRIGGER AS $$
BEGIN
    -- Проверяем, что promocode_id не NULL перед обновлением
    IF NEW.promocode_id IS NULL THEN
        RETURN NEW;
    END IF;

    -- При добавлении новой оплаты обновляем статистику промокода
    IF (TG_OP = 'INSERT' AND NEW.status = 'completed') THEN
        UPDATE partner_promocodes
        SET
            total_uses = total_uses + 1,
            total_earned = total_earned + NEW.payment_amount,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = NEW.promocode_id;
    END IF;

    -- При отмене оплаты вычитаем из статистики
    IF (TG_OP = 'UPDATE' AND OLD.status = 'completed' AND NEW.status IN ('cancelled', 'refunded')) THEN
        UPDATE partner_promocodes
        SET
            total_uses = GREATEST(total_uses - 1, 0),
            total_earned = GREATEST(total_earned - NEW.payment_amount, 0),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = NEW.promocode_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Обновить индекс для работы с NULL значениями
DROP INDEX IF EXISTS idx_referral_payments_promocode;
CREATE INDEX idx_referral_payments_promocode ON referral_payments(promocode_id)
WHERE promocode_id IS NOT NULL;

-- Комментарии
COMMENT ON COLUMN referral_payments.promocode_id IS
'ID промокода (NULL для автоматических платежей без промокода)';
COMMENT ON COLUMN referral_payments.promocode_code IS
'Код промокода (NULL для автоматических платежей без промокода)';

-- Логирование
DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 016: Исправление constraint для referral_payments';
    RAISE NOTICE '📝 Изменения:';
    RAISE NOTICE '   - promocode_id теперь может быть NULL';
    RAISE NOTICE '   - promocode_code теперь может быть NULL';
    RAISE NOTICE '   - Обновлен триггер update_promocode_statistics для работы с NULL';
    RAISE NOTICE '   - Обновлен индекс idx_referral_payments_promocode';
END $$;
