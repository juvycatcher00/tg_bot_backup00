-- ================================================================================
-- SQL ОПТИМИЗАЦИЯ ДЛЯ ПОВЫШЕНИЯ ПРОИЗВОДИТЕЛЬНОСТИ
-- Создано на основе анализа от 2025-10-17
-- ================================================================================

-- ПРОБЛЕМА #1: High Sequential Scans на user_subscriptions (78,606 scans)
-- Решение: Создать covering index для частых JOIN запросов

-- Covering index для JOIN между users и user_subscriptions
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_subscriptions_covering 
ON user_subscriptions (user_id) 
INCLUDE (subscription_id, expires_at, custom_beats_limit, custom_loops_limit, is_active);

-- Комментарий: Этот индекс покрывает все столбцы, используемые в JOIN,
-- что позволит PostgreSQL выполнять index-only scans вместо sequential scans

-- ПРОБЛЕМА #2: Sequential scans на users (23,536 scans)
-- Уже есть idx_users_limits_covering, но добавим оптимизацию для JOIN

-- Оптимизированный индекс для частых запросов пользователей
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_active_lookup
ON users (telegram_id, is_active)
WHERE is_active = true
INCLUDE (id, subscription_id, subscription_expiry);

-- ПРОБЛЕМА #3: Sequential scans на subscriptions (10,080 scans)
-- Решение: Индекс для быстрого поиска активных подписок

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_subscriptions_active_details
ON subscriptions (id, is_active)
WHERE is_active = true
INCLUDE (beats_limit, loops_limit, duration_days);

-- ================================================================================
-- АНАЛИЗ МЕДЛЕННЫХ ЗАПРОСОВ
-- ================================================================================

-- Включить логирование медленных запросов (>100ms)
ALTER SYSTEM SET log_min_duration_statement = 100;

-- Включить статистику выполнения запросов
ALTER SYSTEM SET track_activities = on;
ALTER SYSTEM SET track_counts = on;
ALTER SYSTEM SET track_io_timing = on;

-- Применить настройки (требует перезагрузки PostgreSQL)
-- SELECT pg_reload_conf();

-- ================================================================================
-- МАТЕРИАЛИЗОВАННОЕ ПРЕДСТАВЛЕНИЕ для часто используемых JOIN
-- ================================================================================

-- Создать материализованное представление для пользователей с подписками
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_user_subscription_details AS
SELECT 
    u.id as user_id,
    u.telegram_id,
    u.is_active as user_active,
    us.subscription_id,
    us.expires_at,
    us.custom_beats_limit,
    us.custom_loops_limit,
    s.beats_limit as default_beats_limit,
    s.loops_limit as default_loops_limit,
    COALESCE(us.custom_beats_limit, s.beats_limit) as effective_beats_limit,
    COALESCE(us.custom_loops_limit, s.loops_limit) as effective_loops_limit
FROM users u
LEFT JOIN user_subscriptions us ON u.id = us.user_id
LEFT JOIN subscriptions s ON us.subscription_id = s.id
WHERE u.is_active = true;

-- Создать индексы на материализованном представлении
CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_user_subscription_telegram_id 
ON mv_user_subscription_details (telegram_id);

CREATE INDEX IF NOT EXISTS idx_mv_user_subscription_user_id 
ON mv_user_subscription_details (user_id);

-- Настроить автоматическое обновление (можно запускать через cron или scheduler)
-- REFRESH MATERIALIZED VIEW CONCURRENTLY mv_user_subscription_details;

-- ================================================================================
-- VACUUM И ANALYZE для оптимизации
-- ================================================================================

-- Полная очистка и анализ критических таблиц
VACUUM FULL ANALYZE users;
VACUUM FULL ANALYZE user_subscriptions;
VACUUM FULL ANALYZE subscriptions;

-- Автоматический VACUUM (настройки PostgreSQL)
ALTER SYSTEM SET autovacuum = on;
ALTER SYSTEM SET autovacuum_vacuum_scale_factor = 0.1;
ALTER SYSTEM SET autovacuum_analyze_scale_factor = 0.05;

-- ================================================================================
-- МОНИТОРИНГ ПРОИЗВОДИТЕЛЬНОСТИ
-- ================================================================================

-- Запрос для мониторинга медленных запросов
CREATE OR REPLACE VIEW v_slow_queries AS
SELECT 
    query,
    calls,
    total_exec_time,
    mean_exec_time,
    max_exec_time,
    rows
FROM pg_stat_statements
WHERE mean_exec_time > 100
ORDER BY mean_exec_time DESC
LIMIT 20;

-- Запрос для мониторинга использования индексов
CREATE OR REPLACE VIEW v_index_usage AS
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_scan,
    idx_tup_read,
    idx_tup_fetch
FROM pg_stat_user_indexes
WHERE idx_scan < 100
ORDER BY idx_scan ASC;

-- Запрос для мониторинга bloat (раздутия) таблиц
CREATE OR REPLACE VIEW v_table_bloat AS
SELECT
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size,
    n_dead_tup,
    n_live_tup,
    ROUND(100.0 * n_dead_tup / NULLIF(n_live_tup + n_dead_tup, 0), 2) as dead_ratio
FROM pg_stat_user_tables
WHERE n_dead_tup > 0
ORDER BY n_dead_tup DESC;

-- ================================================================================
-- НАСТРОЙКИ PostgreSQL для лучшей производительности
-- ================================================================================

-- Увеличить shared_buffers (25% от RAM = ~500MB для сервера с 2GB RAM)
ALTER SYSTEM SET shared_buffers = '512MB';

-- Увеличить work_mem для сложных запросов (per connection)
ALTER SYSTEM SET work_mem = '16MB';

-- Увеличить effective_cache_size (50-75% RAM)
ALTER SYSTEM SET effective_cache_size = '1GB';

-- Оптимизация для SSD дисков
ALTER SYSTEM SET random_page_cost = 1.1;
ALTER SYSTEM SET effective_io_concurrency = 200;

-- Увеличить количество параллельных операций
ALTER SYSTEM SET max_worker_processes = 4;
ALTER SYSTEM SET max_parallel_workers_per_gather = 2;
ALTER SYSTEM SET max_parallel_workers = 4;

-- ================================================================================
-- ПРИМЕНЕНИЕ ИЗМЕНЕНИЙ
-- ================================================================================

-- ВАЖНО: После выполнения ALTER SYSTEM команд необходимо перезагрузить PostgreSQL
-- sudo systemctl restart postgresql

-- Обновить статистику планировщика
ANALYZE;

-- ================================================================================
-- ТЕСТИРОВАНИЕ ПРОИЗВОДИТЕЛЬНОСТИ ЗАПРОСОВ
-- ================================================================================

-- Пример: тестирование типичного запроса с EXPLAIN ANALYZE
EXPLAIN (ANALYZE, BUFFERS, TIMING) 
SELECT u.*, us.* 
FROM users u 
LEFT JOIN user_subscriptions us ON u.id = us.user_id 
WHERE u.telegram_id = 123456789;

-- Проверка использования индексов
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_scan as index_scans,
    idx_tup_read as tuples_read,
    idx_tup_fetch as tuples_fetched
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
ORDER BY idx_scan DESC;

-- ================================================================================
-- CRON ЗАДАЧИ для регулярного обслуживания
-- ================================================================================

-- Добавить в crontab для обновления материализованного представления каждые 5 минут:
-- */5 * * * * psql -U juvycatcher -d telegram_bot -c 'REFRESH MATERIALIZED VIEW CONCURRENTLY mv_user_subscription_details;'

-- Добавить в crontab для VACUUM каждую ночь в 3:00:
-- 0 3 * * * psql -U juvycatcher -d telegram_bot -c 'VACUUM ANALYZE;'

-- ================================================================================
-- КОНЕЦ ФАЙЛА
-- ================================================================================
