#!/bin/bash
# Start Telegram Bot with all dependencies

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Starting Telegram Bot${NC}"
echo -e "${BLUE}========================================${NC}"

# 1. Check PostgreSQL
echo ""
echo "1. Checking PostgreSQL..."
if pg_isready -q; then
    echo -e "${GREEN}✅ PostgreSQL is running${NC}"
else
    echo -e "${RED}❌ PostgreSQL is not running${NC}"
    echo "Please start PostgreSQL first"
    exit 1
fi

# 2. Ensure PgBouncer is running
echo ""
echo "2. Checking PgBouncer..."
./ensure_pgbouncer.sh
if [ $? -ne 0 ]; then
    echo -e "${RED}❌ PgBouncer startup failed${NC}"
    exit 1
fi

# 3. Check Redis (optional)
echo ""
echo "3. Checking Redis..."
if redis-cli ping &> /dev/null; then
    echo -e "${GREEN}✅ Redis is running${NC}"
else
    echo -e "${YELLOW}⚠️  Redis is not running (optional)${NC}"
fi

# 4. Apply database migrations
echo ""
echo "4. Applying database migrations..."
if [ -f "apply_migrations.sh" ]; then
    ./apply_migrations.sh
else
    echo -e "${YELLOW}⚠️  No migration script found${NC}"
fi

# 5. Activate virtual environment
echo ""
echo "5. Activating virtual environment..."
if [ -f "venv/bin/activate" ]; then
    source venv/bin/activate
    echo -e "${GREEN}✅ Virtual environment activated${NC}"
else
    echo -e "${RED}❌ Virtual environment not found${NC}"
    exit 1
fi

# 6. Check required environment variables
echo ""
echo "6. Checking environment variables..."
if [ -z "$BOT_TOKEN" ]; then
    if [ -f ".env" ]; then
        # Safer way to load env variables - prevent command injection
        set -a
        source .env
        set +a
        echo -e "${GREEN}✅ Environment variables loaded from .env${NC}"
    else
        echo -e "${RED}❌ BOT_TOKEN not set and .env file not found${NC}"
        exit 1
    fi
else
    echo -e "${GREEN}✅ Environment variables already set${NC}"
fi

# 7. Start the bot
echo ""
echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Starting bot...${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Run the bot with automatic restart on failure
while true; do
    python main.py

    EXIT_CODE=$?
    if [ $EXIT_CODE -eq 0 ]; then
        echo -e "${GREEN}Bot stopped normally${NC}"
        break
    else
        echo -e "${RED}Bot crashed with exit code $EXIT_CODE${NC}"
        echo -e "${YELLOW}Restarting in 5 seconds...${NC}"
        sleep 5
    fi
done