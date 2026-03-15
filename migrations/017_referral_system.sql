--
-- Миграция 017: Реферальная система
-- Дата: 2025-10-17
-- Описание: Добавление реферальной системы с ежемесячными наградами UNLIMITED на 1 день
--

-- ============================================
-- ИЗМЕНЕНИЯ В ТАБЛИЦЕ USERS
-- ============================================

-- Добавить поле "кто пригласил"
ALTER TABLE users ADD COLUMN IF NOT EXISTS referred_by_user_id INTEGER REFERENCES users(id);

-- Добавить реферальный код
ALTER TABLE users ADD COLUMN IF NOT EXISTS referral_code VARCHAR(50) UNIQUE;

-- Использована ли реферальная скидка 10%
ALTER TABLE users ADD COLUMN IF NOT EXISTS used_referral_discount BOOLEAN DEFAULT FALSE;

-- Истекла ли первая подписка (для разблокировки промокодов)
ALTER TABLE users ADD COLUMN IF NOT EXISTS first_subscription_expired BOOLEAN DEFAULT FALSE;

-- Индексы для производительности
CREATE INDEX IF NOT EXISTS idx_users_referred_by ON users(referred_by_user_id);
CREATE INDEX IF NOT EXISTS idx_users_referral_code ON users(referral_code) WHERE referral_code IS NOT NULL;

-- Комментарии
COMMENT ON COLUMN users.referred_by_user_id IS
'ID пользователя, пригласившего данного пользователя (NULL если не приглашен)';

COMMENT ON COLUMN users.referral_code IS
'Уникальный реферальный код пользователя для приглашений';

COMMENT ON COLUMN users.used_referral_discount IS
'Использована ли единоразовая скидка 10% за переход по реферальной ссылке';

COMMENT ON COLUMN users.first_subscription_expired IS
'Истекла ли первая подписка (для разблокировки промокодов партнеров)';

-- ============================================
-- ТАБЛИЦА: ВРЕМЕННЫЕ UNLIMITED АПГРЕЙДЫ
-- ============================================

CREATE TABLE IF NOT EXISTS temporary_unlimited_upgrades (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,

    -- Оригинальная подписка (до апгрейда)
    original_subscription_id INTEGER NOT NULL REFERENCES subscriptions(id),
    original_end_date TIMESTAMP,  -- NULL для FREE (бессрочная)

    -- UNLIMITED период
    unlimited_start_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    unlimited_end_date TIMESTAMP NOT NULL,

    -- Статус отката
    reverted BOOLEAN DEFAULT FALSE,
    reverted_at TIMESTAMP,

    -- Метаданные
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_temp_unlimited_user ON temporary_unlimited_upgrades(user_id);
CREATE INDEX IF NOT EXISTS idx_temp_unlimited_expires ON temporary_unlimited_upgrades(unlimited_end_date, reverted)
WHERE reverted = FALSE;

-- Комментарии
COMMENT ON TABLE temporary_unlimited_upgrades IS
'Временные апгрейды до UNLIMITED (1 день) для рефералов - с возвратом к оригинальной подписке';

COMMENT ON COLUMN temporary_unlimited_upgrades.original_subscription_id IS
'ID оригинальной подписки (FREE, PRO, PREMIUM), к которой нужно вернуться после UNLIMITED';

COMMENT ON COLUMN temporary_unlimited_upgrades.original_end_date IS
'Дата окончания оригинальной подписки (NULL для FREE = бессрочная)';

COMMENT ON COLUMN temporary_unlimited_upgrades.reverted IS
'Был ли выполнен откат к оригинальной подписке';

-- ============================================
-- ТАБЛИЦА: ИСТОРИЯ РЕФЕРАЛЬНЫХ НАГРАД
-- ============================================

CREATE TABLE IF NOT EXISTS referral_rewards (
    id SERIAL PRIMARY KEY,

    -- Кто получил награду
    referrer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,

    -- Кто оплатил (приглашенный)
    referred_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,

    -- Связь с платежом
    payment_id INTEGER REFERENCES referral_payments(id) ON DELETE SET NULL,

    -- Месяц награды (для ограничения 1 раз в месяц)
    reward_month VARCHAR(7) NOT NULL,  -- Формат: "2025-10"

    -- Метаданные
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы
CREATE INDEX IF NOT EXISTS idx_referral_rewards_referrer ON referral_rewards(referrer_id);
CREATE INDEX IF NOT EXISTS idx_referral_rewards_referred ON referral_rewards(referred_user_id);
CREATE INDEX IF NOT EXISTS idx_referral_rewards_month ON referral_rewards(reward_month);

-- Уникальный индекс: 1 награда в месяц от 1 приглашенного для 1 реферера
CREATE UNIQUE INDEX IF NOT EXISTS idx_referral_rewards_monthly_unique
ON referral_rewards(referrer_id, referred_user_id, reward_month);

-- Комментарии
COMMENT ON TABLE referral_rewards IS
'История реферальных наград - ограничение 1 награда в месяц от каждого приглашенного';

COMMENT ON COLUMN referral_rewards.reward_month IS
'Месяц в формате YYYY-MM (например, 2025-10) для ограничения 1 награда в месяц';

-- ============================================
-- ФУНКЦИИ ДЛЯ РАБОТЫ С РЕФЕРАЛАМИ
-- ============================================

-- Функция: Проверить возможность начисления награды
CREATE OR REPLACE FUNCTION can_reward_referrer(
    p_referrer_id INTEGER,
    p_referred_user_id INTEGER,
    p_reward_month VARCHAR(7)
) RETURNS BOOLEAN AS $$
DECLARE
    v_exists BOOLEAN;
BEGIN
    -- Проверить существование награды за этот месяц
    SELECT EXISTS(
        SELECT 1 FROM referral_rewards
        WHERE referrer_id = p_referrer_id
          AND referred_user_id = p_referred_user_id
          AND reward_month = p_reward_month
    ) INTO v_exists;

    RETURN NOT v_exists;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION can_reward_referrer IS
'Проверяет, можно ли начислить награду рефереру (ограничение 1 раз в месяц от 1 пользователя)';

-- ============================================
-- ТРИГГЕРЫ ДЛЯ АВТОМАТИЧЕСКОЙ ОЧИСТКИ
-- ============================================

-- Функция триггера: Автоматическая очистка старых записей апгрейдов
CREATE OR REPLACE FUNCTION cleanup_old_unlimited_upgrades()
RETURNS TRIGGER AS $$
BEGIN
    -- Удалить записи старше 30 дней (reverted = TRUE)
    DELETE FROM temporary_unlimited_upgrades
    WHERE reverted = TRUE
      AND reverted_at < CURRENT_TIMESTAMP - INTERVAL '30 days';

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Триггер на вставку новой записи
CREATE TRIGGER trigger_cleanup_unlimited_upgrades
AFTER INSERT ON temporary_unlimited_upgrades
FOR EACH STATEMENT
EXECUTE FUNCTION cleanup_old_unlimited_upgrades();

-- ============================================
-- ПРЕДСТАВЛЕНИЯ (VIEWS) ДЛЯ СТАТИСТИКИ
-- ============================================

-- View: Статистика рефералов для каждого пользователя
CREATE OR REPLACE VIEW referral_statistics AS
SELECT
    u.id as user_id,
    u.telegram_id,
    u.referral_code,

    -- Количество приглашенных
    COUNT(DISTINCT ref.id) as total_referred,

    -- Количество оплативших
    COUNT(DISTINCT CASE WHEN ref.used_referral_discount = TRUE THEN ref.id END) as paid_count,

    -- Количество наград
    COUNT(DISTINCT rr.id) as rewards_count,

    -- Последняя награда
    MAX(rr.created_at) as last_reward_date

FROM users u
LEFT JOIN users ref ON ref.referred_by_user_id = u.id
LEFT JOIN referral_rewards rr ON rr.referrer_id = u.id
GROUP BY u.id, u.telegram_id, u.referral_code;

COMMENT ON VIEW referral_statistics IS
'Статистика реферальной программы для каждого пользователя';

-- ============================================
-- ДАННЫЕ ПО УМОЛЧАНИЮ
-- ============================================

-- Генерация реферальных кодов для существующих пользователей
DO $$
DECLARE
    r RECORD;
    v_code VARCHAR(50);
BEGIN
    FOR r IN SELECT id, telegram_id FROM users WHERE referral_code IS NULL
    LOOP
        -- Генерация кода на основе telegram_id
        v_code := 'REF' || encode(r.telegram_id::text::bytea, 'base64');
        v_code := replace(v_code, '=', '');

        UPDATE users SET referral_code = v_code WHERE id = r.id;
    END LOOP;

    RAISE NOTICE 'Generated referral codes for existing users';
END $$;

-- ============================================
-- ЛОГИРОВАНИЕ
-- ============================================

DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 017: Реферальная система';
    RAISE NOTICE '';
    RAISE NOTICE '📝 Добавлено в таблицу users:';
    RAISE NOTICE '   - referred_by_user_id (кто пригласил)';
    RAISE NOTICE '   - referral_code (реферальный код)';
    RAISE NOTICE '   - used_referral_discount (использована ли скидка 10%%)';
    RAISE NOTICE '   - first_subscription_expired (для промокодов)';
    RAISE NOTICE '';
    RAISE NOTICE '📊 Создано таблиц: 2';
    RAISE NOTICE '   - temporary_unlimited_upgrades';
    RAISE NOTICE '   - referral_rewards (с ежемесячным ограничением)';
    RAISE NOTICE '';
    RAISE NOTICE '🔧 Создано функций: 1';
    RAISE NOTICE '   - can_reward_referrer() - проверка ежемесячного лимита';
    RAISE NOTICE '';
    RAISE NOTICE '📈 Создано представлений: 1';
    RAISE NOTICE '   - referral_statistics - статистика по рефералам';
    RAISE NOTICE '';
    RAISE NOTICE '🎁 Особенности:';
    RAISE NOTICE '   - Скидка 10%% для приглашенных (все валюты)';
    RAISE NOTICE '   - UNLIMITED на 1 день для реферера';
    RAISE NOTICE '   - Ограничение: 1 награда в месяц от 1 приглашенного';
    RAISE NOTICE '   - Возврат времени после UNLIMITED (freeze time)';
    RAISE NOTICE '';
END $$;
