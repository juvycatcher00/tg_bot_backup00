-- ===================================================
-- МИГРАЦИЯ 012: Добавление поддержки рублей (RUB) для партнерских платежей
-- ===================================================
-- Дата: 2025-11-07
-- Описание: Добавляет поля для отслеживания рублевых заработков партнеров
-- ===================================================

-- 1. Добавить поле для рублевых заработков в таблицу partner_promocodes
ALTER TABLE partner_promocodes
ADD COLUMN IF NOT EXISTS total_earned_rub NUMERIC(10,2) DEFAULT 0.00;

-- 2. Добавить поле для рублевых платежей в таблицу referral_payments
ALTER TABLE referral_payments
ADD COLUMN IF NOT EXISTS payment_amount_rub NUMERIC(10,2) DEFAULT 0.00;

-- 3. Обновить триггер для автоматического подсчета total_earned_rub
-- Сначала удаляем старый триггер и функцию
DROP TRIGGER IF EXISTS update_promocode_statistics_trigger ON referral_payments;
DROP FUNCTION IF EXISTS update_promocode_statistics();

-- Создаем новую функцию триггера с поддержкой рублей
CREATE OR REPLACE FUNCTION update_promocode_statistics()
RETURNS TRIGGER AS $$
BEGIN
    -- Обновляем статистику промокода при добавлении нового платежа
    IF TG_OP = 'INSERT' THEN
        UPDATE partner_promocodes
        SET 
            total_uses = total_uses + 1,
            total_earned = total_earned + COALESCE(NEW.payment_amount, 0),
            total_earned_stars = total_earned_stars + COALESCE(NEW.payment_amount_stars, 0),
            total_earned_rub = total_earned_rub + COALESCE(NEW.payment_amount_rub, 0),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = NEW.promocode_id;
    END IF;
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Создаем триггер
CREATE TRIGGER update_promocode_statistics_trigger
AFTER INSERT ON referral_payments
FOR EACH ROW
EXECUTE FUNCTION update_promocode_statistics();

-- 4. Добавить комментарии к новым полям
COMMENT ON COLUMN partner_promocodes.total_earned_rub IS 'Общая сумма заработанных рублей партнером';
COMMENT ON COLUMN referral_payments.payment_amount_rub IS 'Сумма платежа партнера в рублях';

-- 5. Вывести информацию о миграции
DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 012 успешно применена';
    RAISE NOTICE '   - Добавлено поле total_earned_rub в partner_promocodes';
    RAISE NOTICE '   - Добавлено поле payment_amount_rub в referral_payments';
    RAISE NOTICE '   - Обновлен триггер update_promocode_statistics для подсчета рублей';
END $$;
