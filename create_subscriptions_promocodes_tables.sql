-- Создание таблицы подписок (обновленная структура)
CREATE TABLE IF NOT EXISTS subscriptions (
    id SERIAL PRIMARY KEY,
    name_ru TEXT NOT NULL,
    name_en TEXT NOT NULL,
    description_ru TEXT,
    description_en TEXT,
    price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    duration_days INTEGER NOT NULL DEFAULT 30,
    features_ru TEXT[] DEFAULT '{}', -- Дополнительные возможности в массиве
    features_en TEXT[] DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    price_ru DECIMAL(10,2),
    price_en DECIMAL(10,2),
    beats_limit INTEGER DEFAULT NULL, -- Лимит битов
    loops_limit INTEGER DEFAULT NULL   -- Лимит лупов
);

-- Создание таблицы промокодов (обновленная структура)
CREATE TABLE IF NOT EXISTS promocodes (
    id SERIAL PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    discount_percent INTEGER NOT NULL CHECK (discount_percent >= 0 AND discount_percent <= 100),
    max_uses INTEGER DEFAULT NULL, -- NULL = без ограничений
    current_uses INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP DEFAULT NULL,
    used_at TIMESTAMP DEFAULT NULL
);

-- Создание индексов для оптимизации
CREATE INDEX IF NOT EXISTS idx_subscriptions_name_ru ON subscriptions(name_ru);
CREATE INDEX IF NOT EXISTS idx_subscriptions_name_en ON subscriptions(name_en);
CREATE INDEX IF NOT EXISTS idx_subscriptions_active ON subscriptions(is_active);
CREATE INDEX IF NOT EXISTS idx_promocodes_code ON promocodes(code);
CREATE INDEX IF NOT EXISTS idx_promocodes_expires ON promocodes(expires_at);

-- Добавление триггера для обновления updated_at в subscriptions
CREATE OR REPLACE FUNCTION update_subscriptions_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_subscriptions_updated_at
    BEFORE UPDATE ON subscriptions
    FOR EACH ROW
    EXECUTE FUNCTION update_subscriptions_updated_at();

-- Вставка базовых подписок
INSERT INTO subscriptions (id, name_ru, name_en, description_ru, description_en, price, price_ru, price_en, price_xtr, duration_days, beats_limit, loops_limit, features_ru, features_en, is_active) VALUES
(0, 'Free', 'Free', '2 бита и 1 луп в неделю', '2 beats & 1 loop per week', 0.00, 0.00, 0.00, 0, 30, 8, 4, ARRAY['2 бита и 1 луп в неделю', '8 битов и 4 лупа в месяц'], ARRAY['2 beats & 1 loop per week', '8 beats & 4 loops per month'], false),
(1, 'Стандартная', 'Standard', '2 бита и 2 лупа в день', '2 beats & 2 loops per day', 9.99, 9.99, 9.99, 750, 30, 60, 60, ARRAY['2 бита и 2 лупа в день', '60 битов и 60 лупов в месяц'], ARRAY['2 beats & 2 loops per day', '60 beats & 60 loops per month'], true),
(2, 'Премиум', 'Premium', '5 битов и 3 лупа в день', '5 beats & 3 loops per day', 19.99, 19.99, 19.99, 1000, 30, 150, 90, ARRAY['5 битов и 3 лупа в день', '150 битов и 90 лупов в месяц'], ARRAY['5 beats & 3 loops per day', '150 beats & 90 loops per month'], true),
(3, 'Премиум+', 'Premium+', '10 битов и 10 лупов в день', '10 beats & 10 loops per day', 39.99, 39.99, 39.99, 2500, 30, 300, 300, ARRAY['10 битов и 10 лупов в день', '300 битов и 300 лупов в месяц', 'Доступ в A&R канал с материалом для рассылки'], ARRAY['10 beats & 10 loops per day', '300 beats & 300 loops per month', 'Access to A&R channel with material for a&r on your part'], true),
(4, 'A&R', 'A&R', 'Доступ к A&R каналу', 'Access to A&R channel', 0.00, 0.00, 0.00, 0, 30, 0, 0, ARRAY['Доступ к A&R каналу', 'Эксклюзивный контент'], ARRAY['Access to A&R channel', 'Exclusive content'], false)
ON CONFLICT (id) DO UPDATE SET
    name_ru = EXCLUDED.name_ru,
    name_en = EXCLUDED.name_en,
    description_ru = EXCLUDED.description_ru,
    description_en = EXCLUDED.description_en,
    price = EXCLUDED.price,
    price_ru = EXCLUDED.price_ru,
    price_en = EXCLUDED.price_en,
    price_xtr = EXCLUDED.price_xtr,
    beats_limit = EXCLUDED.beats_limit,
    loops_limit = EXCLUDED.loops_limit,
    features_ru = EXCLUDED.features_ru,
    features_en = EXCLUDED.features_en,
    is_active = EXCLUDED.is_active;

-- Вставка тестовых промокодов
INSERT INTO promocodes (code, discount_percent, max_uses, expires_at) VALUES
('WELCOME10', 10, 100, '2024-12-31 23:59:59'),
('SUMMER20', 20, 50, '2024-08-31 23:59:59'),
('PREMIUM50', 50, 10, '2024-06-30 23:59:59')
ON CONFLICT (code) DO NOTHING;
