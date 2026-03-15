#!/bin/bash
# =============================================================================
# Database Migration Script
# =============================================================================
# Applies all migrations in order
# Usage: ./migrate.sh [--init]
# =============================================================================

set -e

BOT_DIR="/opt/telegram_bot"
MIGRATIONS_DIR="$BOT_DIR/migrations"

# Load environment variables
if [ -f "$BOT_DIR/.env" ]; then
    source "$BOT_DIR/.env"
elif [ -f ".env" ]; then
    source ".env"
    BOT_DIR="."
    MIGRATIONS_DIR="./migrations"
fi

# Default values
DB_HOST=${DB_HOST:-localhost}
DB_PORT=${DB_PORT:-5432}
DB_NAME=${DB_NAME:-telegram_bot}
DB_USER=${DB_USER:-telegram_bot}

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${GREEN}=== Database Migration ===${NC}"

# Create migrations tracking table
PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" << 'SQL'
CREATE TABLE IF NOT EXISTS schema_migrations (
    id SERIAL PRIMARY KEY,
    migration_name VARCHAR(255) NOT NULL UNIQUE,
    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
SQL

# Initialize database (create full schema)
if [ "$1" == "--init" ]; then
    echo -e "${YELLOW}Initializing database with full schema...${NC}"
    
    if [ -f "$BOT_DIR/database_schema.sql" ]; then
        # Remove the \restrict line if present
        grep -v '\\restrict' "$BOT_DIR/database_schema.sql" > /tmp/schema_clean.sql
        PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" < /tmp/schema_clean.sql
        rm /tmp/schema_clean.sql
        echo -e "${GREEN}Schema initialized successfully${NC}"
    else
        echo -e "${RED}database_schema.sql not found!${NC}"
        exit 1
    fi
    
    # Mark all migrations as applied (since schema includes everything)
    for migration in $(ls "$MIGRATIONS_DIR"/*.sql 2>/dev/null | sort); do
        migration_name=$(basename "$migration")
        PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c \
            "INSERT INTO schema_migrations (migration_name) VALUES ('$migration_name') ON CONFLICT DO NOTHING;"
    done
    
    echo -e "${GREEN}All migrations marked as applied${NC}"
    exit 0
fi

# Apply pending migrations
echo -e "${YELLOW}Checking for pending migrations...${NC}"

applied=0
for migration in $(ls "$MIGRATIONS_DIR"/*.sql 2>/dev/null | sort); do
    migration_name=$(basename "$migration")
    
    # Check if already applied
    exists=$(PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -tAc \
        "SELECT 1 FROM schema_migrations WHERE migration_name = '$migration_name';")
    
    if [ -z "$exists" ]; then
        echo -e "${YELLOW}Applying: $migration_name${NC}"
        
        # Apply migration
        if PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" < "$migration"; then
            # Record migration
            PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c \
                "INSERT INTO schema_migrations (migration_name) VALUES ('$migration_name');"
            echo -e "${GREEN}Applied: $migration_name${NC}"
            ((applied++))
        else
            echo -e "${RED}Failed: $migration_name${NC}"
            exit 1
        fi
    fi
done

if [ $applied -eq 0 ]; then
    echo -e "${GREEN}No pending migrations${NC}"
else
    echo -e "${GREEN}Applied $applied migration(s)${NC}"
fi

# Show migration status
echo ""
echo "Applied migrations:"
PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c \
    "SELECT migration_name, applied_at FROM schema_migrations ORDER BY id DESC LIMIT 10;"
