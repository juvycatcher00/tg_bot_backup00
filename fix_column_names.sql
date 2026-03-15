-- Скрипт для исправления названий колонок в базе данных
-- Запускать: psql -U juvycatcher -d telegram_bot -f fix_column_names.sql

-- 1. Исправляем колонку result в audit_logs
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS result VARCHAR(50);

-- 2. Добавляем колонку name в subscriptions если её нет другого имени
-- Сначала проверим какие колонки есть
\d subscriptions

-- Если колонка subscription_name существует, создадим alias
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'subscriptions'
        AND column_name = 'subscription_name'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'subscriptions'
        AND column_name = 'name'
    ) THEN
        ALTER TABLE subscriptions RENAME COLUMN subscription_name TO name;
    END IF;
END $$;

-- 3. Добавляем колонки в payments если их нет
ALTER TABLE payments ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;

-- 4. Добавляем колонку is_active в users
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;

-- 5. Добавляем колонку payment_status в payments
ALTER TABLE payments ADD COLUMN IF NOT EXISTS payment_status VARCHAR(50);

-- 6. Добавляем колонки created_at в audit_logs и admin_actions если их нет
-- (уже должны быть созданы, но проверим)
ALTER TABLE audit_logs ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE admin_actions ALTER COLUMN created_at SET DEFAULT CURRENT_TIMESTAMP;

-- 7. Создаем таблицу user_permissions если её нет
CREATE TABLE IF NOT EXISTS user_permissions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    ar_access BOOLEAN DEFAULT FALSE,
    special_features JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP
);

-- Создаем индекс
CREATE INDEX IF NOT EXISTS idx_user_permissions_user_id ON user_permissions(user_id);

-- 8. Обновляем структуру subscriptions если нужно
ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS name VARCHAR(255);

-- Если есть данные в subscription_name, копируем их в name
UPDATE subscriptions SET name = subscription_name
WHERE name IS NULL AND subscription_name IS NOT NULL;

-- 9. Проверка и вывод результата
SELECT
    'audit_logs.result' as check_item,
    EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'audit_logs' AND column_name = 'result'
    ) as exists;

SELECT
    'subscriptions.name' as check_item,
    EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'subscriptions' AND column_name = 'name'
    ) as exists;

SELECT
    'user_permissions table' as check_item,
    EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_name = 'user_permissions'
    ) as exists;

-- Показать структуру таблиц
\d+ subscriptions
\d+ audit_logs
\d+ user_permissions