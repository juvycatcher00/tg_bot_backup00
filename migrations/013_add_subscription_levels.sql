--
-- Миграция 013: Добавление уровней подписок для артистов и продюсеров
-- Дата: 2025-10-13
-- Описание: Система ограничения доступа к контенту по уровню подписки
--

-- Добавляем поле required_subscription_level в таблицу artists
ALTER TABLE artists
ADD COLUMN IF NOT EXISTS required_subscription_level INTEGER DEFAULT 1
CHECK (required_subscription_level >= 1 AND required_subscription_level <= 3);

-- Добавляем поле required_subscription_level в таблицу producers
ALTER TABLE producers
ADD COLUMN IF NOT EXISTS required_subscription_level INTEGER DEFAULT 1
CHECK (required_subscription_level >= 1 AND required_subscription_level <= 3);

-- Индексы для оптимизации запросов
CREATE INDEX IF NOT EXISTS idx_artists_subscription_level
ON artists(required_subscription_level)
WHERE is_active = true;

CREATE INDEX IF NOT EXISTS idx_producers_subscription_level
ON producers(required_subscription_level)
WHERE is_active = true;

-- Комментарии
COMMENT ON COLUMN artists.required_subscription_level IS
'Минимальный уровень подписки для доступа: 1=Free (все), 2=PRO+PREMIUM, 3=только PREMIUM';

COMMENT ON COLUMN producers.required_subscription_level IS
'Минимальный уровень подписки для доступа: 1=Free (все), 2=PRO+PREMIUM, 3=только PREMIUM';

-- Логирование
DO $$
DECLARE
    artists_count INTEGER;
    producers_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO artists_count FROM artists;
    SELECT COUNT(*) INTO producers_count FROM producers;

    RAISE NOTICE '✅ Миграция 013: Добавлены уровни подписок';
    RAISE NOTICE '📊 Обновлено артистов: %', artists_count;
    RAISE NOTICE '📊 Обновлено продюсеров: %', producers_count;
    RAISE NOTICE '🔒 По умолчанию все доступны для Free подписки (level=1)';
    RAISE NOTICE '💡 Для ограничения доступа измените required_subscription_level на 2 или 3';
END $$;
