#!/bin/bash
# ═══════════════════════════════════════════════════════════
# Создание backup БД перед очисткой
# ═══════════════════════════════════════════════════════════

BACKUP_DIR="~/backups"
BACKUP_FILE="backup_before_cleanup_$(date +%Y%m%d_%H%M%S).sql"

echo ""
echo "════════════════════════════════════════════════════════════"
echo "📦 Создание backup базы данных"
echo "════════════════════════════════════════════════════════════"
echo ""

# Создаем директорию для backups
mkdir -p $BACKUP_DIR

echo "📝 Создаю backup..."
echo "   Файл: $BACKUP_FILE"
echo ""

# Создаем backup
PGPASSWORD=kk228 pg_dump -U juvycatcher -h localhost telegram_bot > $BACKUP_DIR/$BACKUP_FILE

if [ $? -eq 0 ]; then
    BACKUP_SIZE=$(du -h $BACKUP_DIR/$BACKUP_FILE | cut -f1)
    echo "✅ Backup создан успешно!"
    echo "   Путь: $BACKUP_DIR/$BACKUP_FILE"
    echo "   Размер: $BACKUP_SIZE"
    echo ""
    echo "💡 Для восстановления используйте:"
    echo "   PGPASSWORD=kk228 psql -U juvycatcher -h localhost -d telegram_bot < $BACKUP_DIR/$BACKUP_FILE"
else
    echo "❌ Ошибка при создании backup!"
    exit 1
fi

echo ""
echo "════════════════════════════════════════════════════════════"

