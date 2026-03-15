--
-- Обновление доступа к артистам и продюсерам для FREE подписки
-- Дата: 2025-10-15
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

-- ============================================
-- Проверка результатов
-- ============================================
SELECT 'PRODUCERS - FREE ACCESS:' as section;
SELECT id, name, required_subscription_level
FROM producers
WHERE required_subscription_level = 1 AND is_active = true
ORDER BY name;

SELECT 'PRODUCERS - BLOCKED FOR FREE:' as section;
SELECT id, name, required_subscription_level
FROM producers
WHERE required_subscription_level > 1 AND is_active = true
ORDER BY name;

SELECT 'ARTISTS - FREE ACCESS:' as section;
SELECT id, name, category, required_subscription_level
FROM artists
WHERE required_subscription_level = 1 AND is_active = true
ORDER BY category, name;

SELECT 'ARTISTS - BLOCKED FOR FREE:' as section;
SELECT id, name, category, required_subscription_level
FROM artists
WHERE required_subscription_level > 1 AND is_active = true
ORDER BY category, name;

-- Итоговая статистика
SELECT
    'SUMMARY' as section,
    COUNT(CASE WHEN required_subscription_level = 1 THEN 1 END) as free_access,
    COUNT(CASE WHEN required_subscription_level > 1 THEN 1 END) as blocked
FROM producers WHERE is_active = true;

SELECT
    'SUMMARY' as section,
    category,
    COUNT(CASE WHEN required_subscription_level = 1 THEN 1 END) as free_access,
    COUNT(CASE WHEN required_subscription_level > 1 THEN 1 END) as blocked
FROM artists WHERE is_active = true
GROUP BY category
ORDER BY category;
