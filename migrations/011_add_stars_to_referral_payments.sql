--
-- Миграция 011: Добавление поля для звезд в referral_payments
-- Дата: 2025-10-12
-- Описание: Добавление колонки payment_amount_stars для учета заработка партнеров в звездах
--

-- Добавляем колонку для суммы в звездах
ALTER TABLE referral_payments
ADD COLUMN IF NOT EXISTS payment_amount_stars INTEGER DEFAULT 0;

-- Добавляем индекс для быстрой аналитики
CREATE INDEX IF NOT EXISTS idx_referral_payments_stars
ON referral_payments(partner_id, payment_amount_stars)
WHERE status = 'completed' AND payment_amount_stars > 0;

-- Добавляем колонку в partner_promocodes для учета заработка в звездах
ALTER TABLE partner_promocodes
ADD COLUMN IF NOT EXISTS total_earned_stars INTEGER DEFAULT 0;

-- Комментарии
COMMENT ON COLUMN referral_payments.payment_amount_stars IS 'Сумма платежа партнеру в звездах Telegram (XTR)';
COMMENT ON COLUMN partner_promocodes.total_earned_stars IS 'Общая заработанная сумма в звездах Telegram';

-- Обновляем триггер для обновления статистики промокода (теперь с учетом звезд)
CREATE OR REPLACE FUNCTION update_promocode_statistics()
RETURNS TRIGGER AS $$
BEGIN
    -- При добавлении новой оплаты обновляем статистику промокода
    IF (TG_OP = 'INSERT' AND NEW.status = 'completed') THEN
        UPDATE partner_promocodes
        SET
            total_uses = total_uses + 1,
            total_earned = total_earned + NEW.payment_amount,
            total_earned_stars = total_earned_stars + COALESCE(NEW.payment_amount_stars, 0),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = NEW.promocode_id;
    END IF;

    -- При отмене оплаты вычитаем из статистики
    IF (TG_OP = 'UPDATE' AND OLD.status = 'completed' AND NEW.status IN ('cancelled', 'refunded')) THEN
        UPDATE partner_promocodes
        SET
            total_uses = GREATEST(total_uses - 1, 0),
            total_earned = GREATEST(total_earned - NEW.payment_amount, 0),
            total_earned_stars = GREATEST(total_earned_stars - COALESCE(NEW.payment_amount_stars, 0), 0),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = NEW.promocode_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Обновляем представление partner_statistics для учета звезд
DROP VIEW IF EXISTS partner_statistics;

CREATE OR REPLACE VIEW partner_statistics AS
SELECT
    u.id AS partner_id,
    u.telegram_id AS partner_telegram_id,
    u.username AS partner_username,
    u.nickname AS partner_nickname,

    -- Статистика по промокодам
    COUNT(DISTINCT pc.id) AS total_promocodes,
    COUNT(DISTINCT CASE WHEN pc.is_active THEN pc.id END) AS active_promocodes,

    -- Статистика по рефералам
    COUNT(DISTINCT rp.user_id) AS total_referrals,
    COUNT(rp.id) AS total_payments,
    COALESCE(SUM(CASE WHEN rp.status = 'completed' THEN rp.payment_amount ELSE 0 END), 0) AS total_earned,
    COALESCE(SUM(CASE WHEN rp.status = 'completed' THEN rp.payment_amount_stars ELSE 0 END), 0) AS total_earned_stars,

    -- Последняя активность
    MAX(rp.payment_date) AS last_payment_date,

    -- Средний чек
    COALESCE(AVG(CASE WHEN rp.status = 'completed' THEN rp.payment_amount END), 0) AS avg_payment,
    COALESCE(AVG(CASE WHEN rp.status = 'completed' THEN rp.payment_amount_stars END), 0) AS avg_payment_stars

FROM users u
LEFT JOIN partner_promocodes pc ON u.id = pc.partner_id
LEFT JOIN referral_payments rp ON pc.id = rp.promocode_id
WHERE u.role = 'partner'
GROUP BY u.id, u.telegram_id, u.username, u.nickname;

COMMENT ON VIEW partner_statistics IS 'Статистика партнеров с учетом заработка в $ и звездах';

-- Вывод сообщения об успешной миграции
DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 011: Добавлены поля для звезд в referral_payments';
    RAISE NOTICE '📊 Обновлены:';
    RAISE NOTICE '   - referral_payments.payment_amount_stars';
    RAISE NOTICE '   - partner_promocodes.total_earned_stars';
    RAISE NOTICE '   - partner_statistics view (с учетом звезд)';
    RAISE NOTICE '   - update_promocode_statistics() trigger (с учетом звезд)';
END $$;
