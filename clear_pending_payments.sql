-- SQL скрипт для очистки всех pending платежей
-- ВНИМАНИЕ: Этот скрипт удалит ВСЕ платежи со статусом 'pending'

-- Проверяем количество pending платежей перед удалением
SELECT COUNT(*) as pending_payments_count FROM payments WHERE status = 'pending';

-- Удаляем все pending платежи
DELETE FROM payments WHERE status = 'pending';

-- Проверяем результат
SELECT COUNT(*) as remaining_pending_payments FROM payments WHERE status = 'pending';

-- Показываем общую статистику по платежам
SELECT status, COUNT(*) as count FROM payments GROUP BY status ORDER BY status;

