-- ═══════════════════════════════════════════════════════════
-- ОПТИМИЗАЦИЯ MATERIALIZED VIEW
-- ═══════════════════════════════════════════════════════════

-- 1. Создаем уникальный индекс для CONCURRENTLY refresh (если нет)
CREATE UNIQUE INDEX IF NOT EXISTS user_limits_view_user_id_idx 
ON user_limits_view(user_id);

-- 2. Создаем функцию для отложенного обновления
CREATE OR REPLACE FUNCTION refresh_user_limits_debounced()
RETURNS void AS $$
DECLARE
    last_refresh TIMESTAMP;
    current_time TIMESTAMP := now();
BEGIN
    -- Получаем время последнего обновления из специальной таблицы
    SELECT refresh_time INTO last_refresh
    FROM materialized_view_refresh_log
    WHERE view_name = 'user_limits_view'
    ORDER BY refresh_time DESC
    LIMIT 1;

    -- Обновляем только если прошло больше 5 секунд с последнего обновления
    IF last_refresh IS NULL OR (current_time - last_refresh) > interval '5 seconds' THEN
        REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view;
        
        -- Логируем обновление
        INSERT INTO materialized_view_refresh_log (view_name, refresh_time)
        VALUES ('user_limits_view', current_time);
        
        RAISE NOTICE 'Materialized view user_limits_view refreshed';
    ELSE
        RAISE NOTICE 'Skipped refresh (too soon): % seconds since last refresh', 
            EXTRACT(EPOCH FROM (current_time - last_refresh));
    END IF;
END;
$$ LANGUAGE plpgsql;

-- 3. Создаем таблицу для отслеживания обновлений
CREATE TABLE IF NOT EXISTS materialized_view_refresh_log (
    id SERIAL PRIMARY KEY,
    view_name VARCHAR(100) NOT NULL,
    refresh_time TIMESTAMP WITH TIME ZONE DEFAULT now(),
    duration_ms INTEGER
);

-- 4. Создаем индекс для быстрого поиска последнего обновления
CREATE INDEX IF NOT EXISTS idx_mv_refresh_log_view_time 
ON materialized_view_refresh_log(view_name, refresh_time DESC);

-- 5. Настраиваем автоочистку старых логов (оставляем последние 100)
CREATE OR REPLACE FUNCTION cleanup_refresh_log()
RETURNS void AS $$
BEGIN
    DELETE FROM materialized_view_refresh_log
    WHERE id NOT IN (
        SELECT id FROM materialized_view_refresh_log
        ORDER BY refresh_time DESC
        LIMIT 100
    );
END;
$$ LANGUAGE plpgsql;

-- Информация
SELECT 'Оптимизация MATERIALIZED VIEW завершена' as status;
