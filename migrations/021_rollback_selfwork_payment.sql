-- ═══════════════════════════════════════════════════════════════
-- Откат миграции 021: Удаление поддержки Selfwork.ru
-- Дата: 2025-10-29
-- Описание: Откат изменений для оплаты через Selfwork.ru
-- ═══════════════════════════════════════════════════════════════

BEGIN;

\echo '═══════════════════════════════════════════════════════════════'
\echo 'Откат миграции 021: Удаление поддержки Selfwork.ru'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 1: Удаление индексов
-- ═══════════════════════════════════════════════════════════════

\echo 'Удаление индексов...'

DROP INDEX IF EXISTS idx_payments_external_id;
DROP INDEX IF EXISTS idx_payments_provider;
DROP INDEX IF EXISTS idx_payments_method;
DROP INDEX IF EXISTS idx_payments_provider_status_created;
DROP INDEX IF EXISTS idx_payments_expires_at;

\echo '✅ Индексы удалены'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 2: Удаление добавленных столбцов
-- ═══════════════════════════════════════════════════════════════

\echo 'Удаление добавленных колонок...'

ALTER TABLE payments
DROP COLUMN IF EXISTS payment_method,
DROP COLUMN IF EXISTS external_payment_id,
DROP COLUMN IF EXISTS payment_url,
DROP COLUMN IF EXISTS payment_provider,
DROP COLUMN IF EXISTS amount_rub,
DROP COLUMN IF EXISTS currency,
DROP COLUMN IF EXISTS payment_metadata,
DROP COLUMN IF EXISTS expires_at,
DROP COLUMN IF EXISTS paid_at;

\echo '✅ Колонки удалены'
\echo ''

-- ═══════════════════════════════════════════════════════════════
-- ШАГ 3: Проверка отката
-- ═══════════════════════════════════════════════════════════════

\echo '═══════════════════════════════════════════════════════════════'
\echo 'ПРОВЕРКА ОТКАТА:'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''

SELECT
    column_name,
    data_type
FROM information_schema.columns
WHERE table_name = 'payments'
ORDER BY ordinal_position;

COMMIT;

\echo ''
\echo '═══════════════════════════════════════════════════════════════'
\echo '✅ Откат миграции 021 успешно выполнен!'
\echo '═══════════════════════════════════════════════════════════════'
\echo ''
