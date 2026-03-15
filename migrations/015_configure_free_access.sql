--
-- Миграция 015: Настройка доступа к артистам и продюсерам для FREE подписки
-- Дата: 2025-10-15
-- Описание: Ограничение доступа для бесплатной подписки
--

-- ============================================
-- PRODUCERS: Сначала заблокируем всех (level=2)
-- ============================================
UPDATE producers SET required_subscription_level = 2 WHERE is_active = true;

-- Разблокируем только разрешенных для FREE (level=1):
-- 808 Melo, Cashmoney ap
UPDATE producers SET required_subscription_level = 1
WHERE name IN ('808 Melo', 'Cashmoney ap') AND is_active = true;

-- ============================================
-- ARTISTS: Сначала заблокируем всех (level=2)
-- ============================================
UPDATE artists SET required_subscription_level = 2 WHERE is_active = true;

-- ============================================
-- UNDERGROUND: Разблокируем только:
-- Lil Tracy, Strick, T-Shyne
-- ============================================
UPDATE artists SET required_subscription_level = 1
WHERE category = 'UNDERGROUND'
AND name IN ('Lil Tracy', 'Strick', 'T-Shyne')
AND is_active = true;

-- ============================================
-- RU: Разблокируем только:
-- Жак-Энтони, Крип-а-Крип, Джиган, 5opka
-- ============================================
UPDATE artists SET required_subscription_level = 1
WHERE category = 'RU'
AND name IN ('Жак-Энтони', 'Крип-а-Крип', 'Джиган', '5opka')
AND is_active = true;

-- ============================================
-- MAJOR: Разблокируем только:
-- Baby drill, YN Jay, Quin Nfn
-- ============================================
UPDATE artists SET required_subscription_level = 1
WHERE category = 'MAJOR'
AND name IN ('Baby drill', 'YN Jay', 'Quin Nfn')
AND is_active = true;

-- Логирование
DO $$
DECLARE
    producers_free INTEGER;
    producers_blocked INTEGER;
    artists_major_free INTEGER;
    artists_major_blocked INTEGER;
    artists_ru_free INTEGER;
    artists_ru_blocked INTEGER;
    artists_underground_free INTEGER;
    artists_underground_blocked INTEGER;
BEGIN
    -- Подсчет продюсеров
    SELECT COUNT(*) INTO producers_free FROM producers WHERE required_subscription_level = 1 AND is_active = true;
    SELECT COUNT(*) INTO producers_blocked FROM producers WHERE required_subscription_level > 1 AND is_active = true;

    -- Подсчет артистов MAJOR
    SELECT COUNT(*) INTO artists_major_free FROM artists WHERE category = 'MAJOR' AND required_subscription_level = 1 AND is_active = true;
    SELECT COUNT(*) INTO artists_major_blocked FROM artists WHERE category = 'MAJOR' AND required_subscription_level > 1 AND is_active = true;

    -- Подсчет артистов RU
    SELECT COUNT(*) INTO artists_ru_free FROM artists WHERE category = 'RU' AND required_subscription_level = 1 AND is_active = true;
    SELECT COUNT(*) INTO artists_ru_blocked FROM artists WHERE category = 'RU' AND required_subscription_level > 1 AND is_active = true;

    -- Подсчет артистов UNDERGROUND
    SELECT COUNT(*) INTO artists_underground_free FROM artists WHERE category = 'UNDERGROUND' AND required_subscription_level = 1 AND is_active = true;
    SELECT COUNT(*) INTO artists_underground_blocked FROM artists WHERE category = 'UNDERGROUND' AND required_subscription_level > 1 AND is_active = true;

    RAISE NOTICE '✅ Миграция 015: Настройка доступа для FREE подписки';
    RAISE NOTICE '📊 PRODUCERS: % доступно, % заблокировано', producers_free, producers_blocked;
    RAISE NOTICE '📊 ARTISTS MAJOR: % доступно, % заблокировано', artists_major_free, artists_major_blocked;
    RAISE NOTICE '📊 ARTISTS RU: % доступно, % заблокировано', artists_ru_free, artists_ru_blocked;
    RAISE NOTICE '📊 ARTISTS UNDERGROUND: % доступно, % заблокировано', artists_underground_free, artists_underground_blocked;
END $$;
