-- ═══════════════════════════════════════════════════════════════
-- Миграция 021: Добавление поддержки оплаты через Selfwork.ru
-- Дата: 2025-10-29
-- Описание: Расширение таблицы payments для поддержки нового метода оплаты
-- ═══════════════════════════════════════════════════════════════

BEGIN;

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 1: Добавление новых полей в таблицу payments
-- ═══════════════════════════════════════════════════════════════

\echo '═══════════════════════════════════════════════════════════════'
\echo 'Миграция 021: Добавление поддержки Selfwork.ru'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''

-- Метод оплаты (telegram_stars, selfwork_card, manual)
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS payment_method VARCHAR(50) DEFAULT 'telegram_stars';

-- Внешний ID платежа (order_id в Selfwork.ru, payment_id в Telegram)
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS external_payment_id VARCHAR(255);

-- URL для оплаты
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS payment_url TEXT;

-- Провайдер платежа (telegram, selfwork, manual)
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS payment_provider VARCHAR(50);

-- Сумма в рублях
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS amount_rub DECIMAL(10,2);

-- Валюта платежа
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS currency VARCHAR(10) DEFAULT 'RUB';

-- Дополнительные данные о платеже (JSON)
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS payment_metadata JSONB;

-- Время истечения ссылки на оплату
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS expires_at TIMESTAMP WITHOUT TIME ZONE;

-- Фактическое время оплаты
ALTER TABLE payments
ADD COLUMN IF NOT EXISTS paid_at TIMESTAMP WITHOUT TIME ZONE;

\echo '✅ Добавлены новые колонки'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 2: Обновление существующих записей
-- ═══════════════════════════════════════════════════════════════

\echo 'Обновление существующих записей...'

-- Устанавливаем значения по умолчанию для существующих записей
UPDATE payments
SET
    payment_method = 'telegram_stars',
    payment_provider = 'telegram'
WHERE payment_method IS NULL OR payment_provider IS NULL;

\echo '✅ Обновлены существующие записи'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 3: Создание индексов для быстрого поиска
-- ═══════════════════════════════════════════════════════════════

\echo 'Создание индексов...'

-- Индекс по external_payment_id для поиска по order_id
CREATE INDEX IF NOT EXISTS idx_payments_external_id
ON payments(external_payment_id)
WHERE external_payment_id IS NOT NULL;

-- Индекс по payment_provider для фильтрации по провайдеру
CREATE INDEX IF NOT EXISTS idx_payments_provider
ON payments(payment_provider);

-- Индекс по payment_method для фильтрации по методу
CREATE INDEX IF NOT EXISTS idx_payments_method
ON payments(payment_method);

-- Составной индекс для webhook обработки (провайдер + статус + дата)
CREATE INDEX IF NOT EXISTS idx_payments_provider_status_created
ON payments(payment_provider, status, created_at DESC);

-- Индекс для поиска истекших платежей
CREATE INDEX IF NOT EXISTS idx_payments_expires_at
ON payments(expires_at)
WHERE expires_at IS NOT NULL AND status = 'pending';

\echo '✅ Созданы индексы'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 4: Добавление комментариев к полям
-- ═══════════════════════════════════════════════════════════════

COMMENT ON COLUMN payments.payment_method IS 'Метод оплаты: telegram_stars, selfwork_card, manual';
COMMENT ON COLUMN payments.external_payment_id IS 'ID платежа во внешней системе (order_id в Selfwork.ru)';
COMMENT ON COLUMN payments.payment_url IS 'Ссылка на страницу оплаты';
COMMENT ON COLUMN payments.payment_provider IS 'Провайдер: telegram, selfwork, manual';
COMMENT ON COLUMN payments.amount_rub IS 'Сумма в рублях';
COMMENT ON COLUMN payments.currency IS 'Валюта платежа (RUB, USD, EUR)';
COMMENT ON COLUMN payments.payment_metadata IS 'Дополнительная информация о платеже в формате JSON';
COMMENT ON COLUMN payments.expires_at IS 'Время истечения ссылки на оплату';
COMMENT ON COLUMN payments.paid_at IS 'Фактическое время оплаты';

\echo '✅ Добавлены комментарии'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 5: Проверка целостности данных
-- ═══════════════════════════════════════════════════════════════

DO $$
DECLARE
    invalid_records INTEGER;
    total_records INTEGER;
BEGIN
    -- Проверка записей без payment_provider
    SELECT COUNT(*) INTO invalid_records
    FROM payments
    WHERE payment_provider IS NULL;

    IF invalid_records > 0 THEN
        RAISE NOTICE 'Found % records without payment_provider, setting to telegram', invalid_records;
        UPDATE payments
        SET payment_provider = 'telegram'
        WHERE payment_provider IS NULL;
    END IF;

    -- Проверка записей без payment_method
    SELECT COUNT(*) INTO invalid_records
    FROM payments
    WHERE payment_method IS NULL;

    IF invalid_records > 0 THEN
        RAISE NOTICE 'Found % records without payment_method, setting to telegram_stars', invalid_records;
        UPDATE payments
        SET payment_method = 'telegram_stars'
        WHERE payment_method IS NULL;
    END IF;

    -- Подсчет общего количества записей
    SELECT COUNT(*) INTO total_records FROM payments;
    RAISE NOTICE 'Total payments in database: %', total_records;
END $$;

\echo ''
\echo '✅ Проверка целостности данных завершена'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 6: Статистика после миграции
-- ═══════════════════════════════════════════════════════════════

\echo '═══════════════════════════════════════════════════════════════'
\echo 'СТАТИСТИКА ПОСЛЕ МИГРАЦИИ:'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''

SELECT
    'Общее количество платежей' as metric,
    COUNT(*)::TEXT as value
FROM payments
UNION ALL
SELECT
    'Платежи через Telegram Stars' as metric,
    COUNT(*)::TEXT as value
FROM payments
WHERE payment_provider = 'telegram'
UNION ALL
SELECT
    'Платежи через Selfwork.ru' as metric,
    COUNT(*)::TEXT as value
FROM payments
WHERE payment_provider = 'selfwork'
UNION ALL
SELECT
    'Платежи со статусом pending' as metric,
    COUNT(*)::TEXT as value
FROM payments
WHERE status = 'pending'
UNION ALL
SELECT
    'Платежи со статусом completed' as metric,
    COUNT(*)::TEXT as value
FROM payments
WHERE status = 'completed'
ORDER BY metric;

\echo ''
\echo '═══════════════════════════════════════════════════════════════'
\echo 'ДОБАВЛЕННЫЕ КОЛОНКИ:'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''

SELECT
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns
WHERE table_name = 'payments'
AND column_name IN (
    'payment_method',
    'external_payment_id',
    'payment_url',
    'payment_provider',
    'amount_rub',
    'currency',
    'payment_metadata',
    'expires_at',
    'paid_at'
)
ORDER BY column_name;

\echo ''
\echo '═══════════════════════════════════════════════════════════════'
\echo 'СОЗДАННЫЕ ИНДЕКСЫ:'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''

SELECT
    indexname,
    tablename
FROM pg_indexes
WHERE tablename = 'payments'
AND indexname LIKE 'idx_payments_%'
AND indexname IN (
    'idx_payments_external_id',
    'idx_payments_provider',
    'idx_payments_method',
    'idx_payments_provider_status_created',
    'idx_payments_expires_at'
)
ORDER BY indexname;

COMMIT;

\echo ''
\echo '═══════════════════════════════════════════════════════════════'
\echo '✅ Миграция 021 успешно применена!'
\echo 'База данных готова к интеграции с Selfwork.ru'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''
