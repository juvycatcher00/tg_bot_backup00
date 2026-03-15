#!/bin/bash
# =============================================================================
# Telegram Bot Backup Script
# =============================================================================
# Creates backups of database and configuration
# Usage: ./backup.sh [--full]
# =============================================================================

set -e

# Configuration
BOT_DIR="/opt/telegram_bot"
BACKUP_DIR="/var/backups/telegram_bot"
DATE=$(date +%Y%m%d_%H%M%S)
KEEP_DAYS=7

# Load environment variables
if [ -f "$BOT_DIR/.env" ]; then
    source "$BOT_DIR/.env"
fi

# Default values if not set
DB_HOST=${DB_HOST:-localhost}
DB_PORT=${DB_PORT:-5432}
DB_NAME=${DB_NAME:-telegram_bot}
DB_USER=${DB_USER:-telegram_bot}

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}=== Starting Backup ===${NC}"
echo "Date: $(date)"

# Create backup directory
mkdir -p "$BACKUP_DIR"

# Database backup
echo -e "${YELLOW}Backing up database...${NC}"
PGPASSWORD="$DB_PASSWORD" pg_dump \
    -h "$DB_HOST" \
    -p "$DB_PORT" \
    -U "$DB_USER" \
    -d "$DB_NAME" \
    --format=custom \
    --compress=9 \
    -f "$BACKUP_DIR/db_${DATE}.dump"

echo "Database backup: $BACKUP_DIR/db_${DATE}.dump"

# Configuration backup
echo -e "${YELLOW}Backing up configuration...${NC}"
tar -czf "$BACKUP_DIR/config_${DATE}.tar.gz" \
    -C "$BOT_DIR" \
    .env \
    2>/dev/null || echo "Warning: .env not found"

echo "Config backup: $BACKUP_DIR/config_${DATE}.tar.gz"

# Full backup (optional)
if [ "$1" == "--full" ]; then
    echo -e "${YELLOW}Creating full backup...${NC}"
    tar -czf "$BACKUP_DIR/full_${DATE}.tar.gz" \
        --exclude='venv' \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        --exclude='.git' \
        --exclude='logs/*.log' \
        -C "$(dirname "$BOT_DIR")" \
        "$(basename "$BOT_DIR")"
    echo "Full backup: $BACKUP_DIR/full_${DATE}.tar.gz"
fi

# Cleanup old backups
echo -e "${YELLOW}Cleaning up old backups...${NC}"
find "$BACKUP_DIR" -name "db_*.dump" -mtime +$KEEP_DAYS -delete
find "$BACKUP_DIR" -name "config_*.tar.gz" -mtime +$KEEP_DAYS -delete
find "$BACKUP_DIR" -name "full_*.tar.gz" -mtime +$KEEP_DAYS -delete

# Show backup statistics
echo ""
echo -e "${GREEN}=== Backup Complete ===${NC}"
echo "Backups in $BACKUP_DIR:"
ls -lh "$BACKUP_DIR" | tail -10
echo ""
echo "Total size: $(du -sh "$BACKUP_DIR" | cut -f1)"
