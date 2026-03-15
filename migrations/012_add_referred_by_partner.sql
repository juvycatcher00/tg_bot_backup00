--
-- Миграция 012: Добавление постоянной связи пользователь-партнер
-- Дата: 2025-10-13
-- Описание: Добавление поля referred_by_partner_id для автоматического сплита платежей
--

-- Добавляем колонку для хранения ID партнера, который привел пользователя
ALTER TABLE users
ADD COLUMN IF NOT EXISTS referred_by_partner_id INTEGER DEFAULT NULL,
ADD CONSTRAINT fk_referred_by_partner
    FOREIGN KEY (referred_by_partner_id)
    REFERENCES users(id)
    ON DELETE SET NULL;

-- Добавляем индекс для быстрого поиска рефералов партнера
CREATE INDEX IF NOT EXISTS idx_users_referred_by_partner
ON users(referred_by_partner_id)
WHERE referred_by_partner_id IS NOT NULL;

-- Добавляем колонку для хранения процента сплита (может отличаться от текущего payment_split промокода)
-- Сохраняем процент на момент привлечения, чтобы он не менялся при изменении промокода
ALTER TABLE users
ADD COLUMN IF NOT EXISTS partner_payment_split INTEGER DEFAULT 20 CHECK (partner_payment_split >= 0 AND partner_payment_split <= 100);

-- Комментарии
COMMENT ON COLUMN users.referred_by_partner_id IS 'ID партнера, который привел этого пользователя (для автоматического сплита платежей)';
COMMENT ON COLUMN users.partner_payment_split IS 'Процент сплита для партнера (сохраняется на момент первого использования промокода)';

-- Обновляем существующих пользователей, которые уже использовали партнерские промокоды
-- Связываем их с партнерами на основе их первого платежа с партнерским промокодом
WITH first_partner_payment AS (
    SELECT DISTINCT ON (rp.user_id)
        rp.user_id,
        rp.partner_id,
        pc.payment_split
    FROM referral_payments rp
    JOIN partner_promocodes pc ON rp.promocode_id = pc.id
    WHERE rp.status = 'completed'
    ORDER BY rp.user_id, rp.payment_date ASC
)
UPDATE users u
SET
    referred_by_partner_id = fpp.partner_id,
    partner_payment_split = COALESCE(fpp.payment_split, 20)
FROM first_partner_payment fpp
WHERE u.id = fpp.user_id
  AND u.referred_by_partner_id IS NULL;  -- Обновляем только если еще не установлено

-- Вывод сообщения об успешной миграции
DO $$
DECLARE
    updated_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO updated_count
    FROM users
    WHERE referred_by_partner_id IS NOT NULL;

    RAISE NOTICE '✅ Миграция 012: Добавлена постоянная связь пользователь-партнер';
    RAISE NOTICE '📊 Обновлено пользователей с привязкой к партнеру: %', updated_count;
    RAISE NOTICE '🔗 Добавлены:';
    RAISE NOTICE '   - users.referred_by_partner_id (ID партнера)';
    RAISE NOTICE '   - users.partner_payment_split (процент сплита)';
    RAISE NOTICE '   - Индекс idx_users_referred_by_partner';
END $$;
