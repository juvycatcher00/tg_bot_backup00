#!/bin/bash
# ═══════════════════════════════════════════════════════════
# Применение очистки БД для продакшена
# ═══════════════════════════════════════════════════════════

echo 
echo "════════════════════════════════════════════════════════════"
echo "⚠️  ВНИМАНИЕ! Это удалит все тестовые данные из БД"
echo "════════════════════════════════════════════════════════════"
echo ""
echo "Будет удалено:"
echo "  - 53 пользователя"
echo "  - 59 audit logs"
echo "  - 7 user subscriptions"
echo "  - 5 payments"
echo "  - + другие связанные данные"
echo ""
echo "Останется:"
echo "  ✅ 110 артистов"
echo "  ✅ 17 продюсеров"
echo "  ✅ 4 плана подписок"
echo "  ✅ Промокоды и реквизиты"
echo ""
read -p "Продолжить? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Отменено"
    exit 0
fi

echo ""
echo "📝 Создаю версию с COMMIT..."

# Создаем версию скрипта с COMMIT
sed 's/^ROLLBACK;/-- ROLLBACK;/' cleanup_production_v2.sql > cleanup_production_COMMIT.sql
sed -i 's/^-- COMMIT;/COMMIT;/' cleanup_production_COMMIT.sql

echo "✅ Скрипт подготовлен"
echo ""
echo "🚀 Выполняю очистку..."
echo ""

PGPASSWORD=kk228 psql -U juvycatcher -h localhost -d telegram_bot -f cleanup_production_COMMIT.sql

echo ""
echo "════════════════════════════════════════════════════════════"
echo "✅ ОЧИСТКА ЗАВЕРШЕНА!"
echo "База данных готова к продакшену"
echo "════════════════════════════════════════════════════════════"
echo ""

# Удаляем временный файл
rm cleanup_production_COMMIT.sql

