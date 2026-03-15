#!/bin/bash
#═══════════════════════════════════════════════════════════════
# Автоматический backup PostgreSQL БД
# Частота: каждые 3 дня (через cron)
# Хранение: 7 дней
#═══════════════════════════════════════════════════════════════

set -e  # Остановка при ошибке

# Конфигурация
DB_NAME="telegram_bot"
DB_USER="juvycatcher"
DB_HOST="localhost"
DB_PASSWORD="kk228"
BACKUP_DIR="$HOME/backups/postgres"
RETENTION_DAYS=7
LOG_FILE="$BACKUP_DIR/backup.log"

# Создаём директорию для бэкапов
mkdir -p "$BACKUP_DIR"

# Имя файла с timestamp
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="$BACKUP_DIR/${DB_NAME}_${TIMESTAMP}.sql.gz"

# Логирование
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

log "═══════════════════════════════════════════════════════════"
log "🔄 Начало создания backup БД: $DB_NAME"

# Экспорт переменной для pg_dump
export PGPASSWORD="$DB_PASSWORD"

# Создание backup с сжатием
if pg_dump -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME"     --format=plain     --no-owner     --no-privileges     --verbose     2>&1 | gzip > "$BACKUP_FILE"; then
    
    BACKUP_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    log "✅ Backup успешно создан: $BACKUP_FILE"
    log "📦 Размер: $BACKUP_SIZE"
    
    # Проверка целостности архива
    if gzip -t "$BACKUP_FILE" 2>/dev/null; then
        log "✅ Целостность архива проверена"
    else
        log "❌ ОШИБКА: Архив повреждён!"
        exit 1
    fi
else
    log "❌ ОШИБКА при создании backup"
    exit 1
fi

# Удаление старых backup'ов (старше $RETENTION_DAYS дней)
log "🗑️  Удаление backup'ов старше $RETENTION_DAYS дней..."
DELETED_COUNT=$(find "$BACKUP_DIR" -name "*.sql.gz" -type f -mtime +$RETENTION_DAYS -delete -print | wc -l)

if [ "$DELETED_COUNT" -gt 0 ]; then
    log "🗑️  Удалено старых backup'ов: $DELETED_COUNT"
else
    log "ℹ️  Старых backup'ов для удаления не найдено"
fi

# Статистика
TOTAL_BACKUPS=$(find "$BACKUP_DIR" -name "*.sql.gz" -type f | wc -l)
TOTAL_SIZE=$(du -sh "$BACKUP_DIR" | cut -f1)

log "📊 Статистика:"
log "   Всего backup'ов: $TOTAL_BACKUPS"
log "   Общий размер: $TOTAL_SIZE"
log "✅ Backup завершён успешно"
log "═══════════════════════════════════════════════════════════"

# Очистка
unset PGPASSWORD

exit 0
