--
-- Миграция 010: Реферальная система с промокодами
-- Дата: 2025-10-10
-- Описание: Создание таблиц для системы рефералов и партнерских промокодов
--

-- =====================================================
-- 1. ТАБЛИЦА ПАРТНЕРСКИХ ПРОМОКОДОВ
-- =====================================================

CREATE TABLE IF NOT EXISTS partner_promocodes (
    id SERIAL PRIMARY KEY,

    -- Связь с партнером
    partner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,

    -- Код промокода (уникальный)
    code VARCHAR(50) NOT NULL UNIQUE,

    -- Описание (например, имя партнера "Иванов")
    description TEXT,

    -- Статистика
    total_uses INTEGER DEFAULT 0,              -- Всего использований
    total_earned NUMERIC(10,2) DEFAULT 0.00,   -- Общая заработанная сумма

    -- Настройки
    is_active BOOLEAN DEFAULT true,            -- Активен ли промокод
    max_uses INTEGER,                          -- Максимум использований (NULL = неограничено)
    expires_at TIMESTAMP,                      -- Дата истечения (NULL = бессрочный)

    -- Временные метки
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL  -- Кто создал промокод (админ)
);

-- Индексы для быстрого поиска
CREATE INDEX idx_partner_promocodes_code ON partner_promocodes(code) WHERE is_active = true;
CREATE INDEX idx_partner_promocodes_partner ON partner_promocodes(partner_id);
CREATE INDEX idx_partner_promocodes_active ON partner_promocodes(is_active, expires_at);

-- Триггер для автоматического обновления updated_at
CREATE TRIGGER update_partner_promocodes_updated_at
    BEFORE UPDATE ON partner_promocodes
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Комментарии
COMMENT ON TABLE partner_promocodes IS 'Партнерские промокоды с отслеживанием заработка';
COMMENT ON COLUMN partner_promocodes.partner_id IS 'ID партнера из таблицы users (роль partner)';
COMMENT ON COLUMN partner_promocodes.code IS 'Уникальный код промокода (IVAN2025, PETROV2025, и т.д.)';
COMMENT ON COLUMN partner_promocodes.total_earned IS 'Общая сумма, заработанная партнером через этот промокод';


-- =====================================================
-- 2. ТАБЛИЦА ИСПОЛЬЗОВАНИЯ ПРОМОКОДОВ
-- =====================================================

CREATE TABLE IF NOT EXISTS referral_payments (
    id SERIAL PRIMARY KEY,

    -- Связь с основной оплатой
    payment_id INTEGER NOT NULL REFERENCES payments(id) ON DELETE CASCADE,

    -- Данные о реферале
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,

    -- Данные о партнере и промокоде
    partner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    promocode_id INTEGER NOT NULL REFERENCES partner_promocodes(id) ON DELETE CASCADE,
    promocode_code VARCHAR(50) NOT NULL,  -- Дублируем для истории

    -- Финансовая информация
    payment_amount NUMERIC(10,2) NOT NULL,
    subscription_id INTEGER REFERENCES subscriptions(id),
    subscription_name VARCHAR(255),        -- Дублируем для истории

    -- Статус
    status VARCHAR(50) DEFAULT 'completed',  -- completed, cancelled, refunded

    -- Временные метки
    payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Индексы для аналитики
CREATE INDEX idx_referral_payments_partner ON referral_payments(partner_id, payment_date DESC);
CREATE INDEX idx_referral_payments_user ON referral_payments(user_id);
CREATE INDEX idx_referral_payments_promocode ON referral_payments(promocode_id);
CREATE INDEX idx_referral_payments_payment ON referral_payments(payment_id);
CREATE INDEX idx_referral_payments_status ON referral_payments(status, payment_date DESC) WHERE status = 'completed';

-- Комментарии
COMMENT ON TABLE referral_payments IS 'История использования партнерских промокодов и оплат';
COMMENT ON COLUMN referral_payments.payment_id IS 'Связь с основной таблицей payments';
COMMENT ON COLUMN referral_payments.user_id IS 'Пользователь, который использовал промокод';
COMMENT ON COLUMN referral_payments.partner_id IS 'Партнер, владелец промокода';


-- =====================================================
-- 3. ОБНОВЛЕНИЕ ТАБЛИЦЫ USERS
-- =====================================================

-- Добавляем поле для роли партнера, если его ещё нет
DO $$
BEGIN
    -- Проверяем, существует ли роль 'partner' в констрейнте
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'users_role_check'
        AND conrelid = 'users'::regclass
    ) THEN
        -- Если констрейнта нет, создаем его с поддержкой роли partner
        ALTER TABLE users
        ADD CONSTRAINT users_role_check
        CHECK (role IN ('user', 'admin', 'moderator', 'super_admin', 'partner'));
    ELSE
        -- Если констрейнт существует, удаляем и пересоздаем с новой ролью
        ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
        ALTER TABLE users
        ADD CONSTRAINT users_role_check
        CHECK (role IN ('user', 'admin', 'moderator', 'super_admin', 'partner'));
    END IF;
END $$;

COMMENT ON COLUMN users.role IS 'Роль пользователя: user, admin, moderator, super_admin, partner';


-- =====================================================
-- 4. ОБНОВЛЕНИЕ ТАБЛИЦЫ PAYMENTS
-- =====================================================

-- Добавляем поле partner_promocode_id, если его нет
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='payments' AND column_name='partner_promocode_id'
    ) THEN
        ALTER TABLE payments
        ADD COLUMN partner_promocode_id INTEGER REFERENCES partner_promocodes(id) ON DELETE SET NULL;

        CREATE INDEX idx_payments_partner_promocode ON payments(partner_promocode_id)
        WHERE partner_promocode_id IS NOT NULL;
    END IF;
END $$;

COMMENT ON COLUMN payments.partner_promocode_id IS 'Ссылка на использованный партнерский промокод';


-- =====================================================
-- 5. ПРЕДСТАВЛЕНИЕ ДЛЯ АНАЛИТИКИ ПАРТНЕРОВ
-- =====================================================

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

    -- Последняя активность
    MAX(rp.payment_date) AS last_payment_date,

    -- Средний чек
    COALESCE(AVG(CASE WHEN rp.status = 'completed' THEN rp.payment_amount END), 0) AS avg_payment

FROM users u
LEFT JOIN partner_promocodes pc ON u.id = pc.partner_id
LEFT JOIN referral_payments rp ON pc.id = rp.promocode_id
WHERE u.role = 'partner'
GROUP BY u.id, u.telegram_id, u.username, u.nickname;

COMMENT ON VIEW partner_statistics IS 'Статистика партнеров: промокоды, рефералы, заработок';


-- =====================================================
-- 6. ФУНКЦИЯ ДЛЯ ОБНОВЛЕНИЯ СТАТИСТИКИ ПРОМОКОДА
-- =====================================================

CREATE OR REPLACE FUNCTION update_promocode_statistics()
RETURNS TRIGGER AS $$
BEGIN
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

-- Триггер на таблицу referral_payments
CREATE TRIGGER trigger_update_promocode_statistics
    AFTER INSERT OR UPDATE ON referral_payments
    FOR EACH ROW
    EXECUTE FUNCTION update_promocode_statistics();


-- =====================================================
-- 7. ФУНКЦИЯ ДЛЯ ПРОВЕРКИ ВАЛИДНОСТИ ПРОМОКОДА
-- =====================================================

CREATE OR REPLACE FUNCTION is_promocode_valid(p_code VARCHAR)
RETURNS TABLE (
    is_valid BOOLEAN,
    promocode_id INTEGER,
    partner_id INTEGER,
    message TEXT
) AS $$
DECLARE
    v_promocode partner_promocodes%ROWTYPE;
BEGIN
    -- Ищем промокод
    SELECT * INTO v_promocode
    FROM partner_promocodes
    WHERE code = UPPER(p_code);

    -- Промокод не найден
    IF NOT FOUND THEN
        RETURN QUERY SELECT false, NULL::INTEGER, NULL::INTEGER, 'Промокод не найден'::TEXT;
        RETURN;
    END IF;

    -- Промокод неактивен
    IF NOT v_promocode.is_active THEN
        RETURN QUERY SELECT false, v_promocode.id, v_promocode.partner_id,
                           'Промокод деактивирован'::TEXT;
        RETURN;
    END IF;

    -- Проверка срока действия
    IF v_promocode.expires_at IS NOT NULL AND v_promocode.expires_at < CURRENT_TIMESTAMP THEN
        RETURN QUERY SELECT false, v_promocode.id, v_promocode.partner_id,
                           'Срок действия промокода истек'::TEXT;
        RETURN;
    END IF;

    -- Проверка лимита использований
    IF v_promocode.max_uses IS NOT NULL AND v_promocode.total_uses >= v_promocode.max_uses THEN
        RETURN QUERY SELECT false, v_promocode.id, v_promocode.partner_id,
                           'Достигнут лимит использований промокода'::TEXT;
        RETURN;
    END IF;

    -- Проверка, что партнер активен
    IF NOT EXISTS (
        SELECT 1 FROM users
        WHERE id = v_promocode.partner_id
        AND role = 'partner'
        AND is_active = true
    ) THEN
        RETURN QUERY SELECT false, v_promocode.id, v_promocode.partner_id,
                           'Партнер неактивен'::TEXT;
        RETURN;
    END IF;

    -- Промокод валиден
    RETURN QUERY SELECT true, v_promocode.id, v_promocode.partner_id,
                       'Промокод действителен'::TEXT;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION is_promocode_valid IS 'Проверяет валидность промокода и возвращает детали';


-- =====================================================
-- 8. ТЕСТОВЫЕ ДАННЫЕ (ОПЦИОНАЛЬНО)
-- =====================================================

-- Добавляем пример партнера (ТОЛЬКО если нет пользователей с ролью partner)
-- DO $$
-- BEGIN
--     IF NOT EXISTS (SELECT 1 FROM users WHERE role = 'partner') THEN
--         -- Создаем тестового партнера
--         INSERT INTO users (telegram_id, username, nickname, role, lang)
--         VALUES (999999999, 'test_partner', 'Тестовый Партнер', 'partner', 'ru')
--         ON CONFLICT (telegram_id) DO NOTHING;
--     END IF;
-- END $$;


-- =====================================================
-- КОНЕЦ МИГРАЦИИ
-- =====================================================

-- Вывод сообщения об успешной миграции
DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 010: Реферальная система успешно применена';
    RAISE NOTICE '📊 Созданные таблицы:';
    RAISE NOTICE '   - partner_promocodes (партнерские промокоды)';
    RAISE NOTICE '   - referral_payments (история использования промокодов)';
    RAISE NOTICE '📈 Созданные представления:';
    RAISE NOTICE '   - partner_statistics (статистика партнеров)';
    RAISE NOTICE '🔧 Созданные функции:';
    RAISE NOTICE '   - is_promocode_valid() (проверка промокода)';
    RAISE NOTICE '   - update_promocode_statistics() (обновление статистики)';
END $$;
