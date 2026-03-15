#!/bin/bash
# =============================================================================
# Telegram Bot Installation Script
# =============================================================================
# Usage: sudo ./install.sh
# =============================================================================

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Configuration
BOT_USER="botuser"
BOT_DIR="/opt/telegram_bot"
VENV_DIR="$BOT_DIR/venv"
LOG_DIR="/var/log/telegram_bot"
BACKUP_DIR="/var/backups/telegram_bot"

echo -e "${GREEN}=== Telegram Bot Installation ===${NC}"

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}Please run as root (sudo ./install.sh)${NC}"
    exit 1
fi

# Update system
echo -e "${YELLOW}Updating system packages...${NC}"
apt update && apt upgrade -y

# Install required packages
echo -e "${YELLOW}Installing dependencies...${NC}"
apt install -y \
    python3.10 \
    python3.10-venv \
    python3-pip \
    postgresql-15 \
    postgresql-contrib-15 \
    redis-server \
    nginx \
    certbot \
    python3-certbot-nginx \
    git \
    curl \
    wget \
    htop \
    build-essential \
    libpq-dev \
    supervisor

# Create bot user if not exists
if ! id "$BOT_USER" &>/dev/null; then
    echo -e "${YELLOW}Creating user $BOT_USER...${NC}"
    useradd -m -s /bin/bash "$BOT_USER"
fi

# Create directories
echo -e "${YELLOW}Creating directories...${NC}"
mkdir -p "$BOT_DIR"
mkdir -p "$LOG_DIR"
mkdir -p "$BACKUP_DIR"
mkdir -p "$BOT_DIR/logs"

# Set permissions
chown -R "$BOT_USER:$BOT_USER" "$BOT_DIR"
chown -R "$BOT_USER:$BOT_USER" "$LOG_DIR"
chown -R "$BOT_USER:$BOT_USER" "$BACKUP_DIR"

# Copy bot files (if running from source directory)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(dirname "$(dirname "$SCRIPT_DIR")")"

if [ -f "$SOURCE_DIR/main.py" ]; then
    echo -e "${YELLOW}Copying bot files...${NC}"
    rsync -av --exclude='venv' --exclude='__pycache__' --exclude='.git' \
        "$SOURCE_DIR/" "$BOT_DIR/"
    chown -R "$BOT_USER:$BOT_USER" "$BOT_DIR"
fi

# Create virtual environment
echo -e "${YELLOW}Creating Python virtual environment...${NC}"
sudo -u "$BOT_USER" python3.10 -m venv "$VENV_DIR"

# Install Python dependencies
echo -e "${YELLOW}Installing Python dependencies...${NC}"
sudo -u "$BOT_USER" "$VENV_DIR/bin/pip" install --upgrade pip
sudo -u "$BOT_USER" "$VENV_DIR/bin/pip" install -r "$BOT_DIR/requirements.txt"

# Configure PostgreSQL
echo -e "${YELLOW}Configuring PostgreSQL...${NC}"
sudo -u postgres psql -c "CREATE USER telegram_bot WITH PASSWORD 'CHANGE_ME_IMMEDIATELY';" 2>/dev/null || true
sudo -u postgres psql -c "CREATE DATABASE telegram_bot OWNER telegram_bot;" 2>/dev/null || true
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE telegram_bot TO telegram_bot;" 2>/dev/null || true

# Configure Redis
echo -e "${YELLOW}Configuring Redis...${NC}"
systemctl enable redis-server
systemctl start redis-server

# Install systemd service
echo -e "${YELLOW}Installing systemd service...${NC}"
cp "$BOT_DIR/deploy/systemd/telegram-bot.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable telegram-bot

# Install Nginx configuration
echo -e "${YELLOW}Configuring Nginx...${NC}"
cp "$BOT_DIR/deploy/nginx/telegram-bot.conf" /etc/nginx/sites-available/
ln -sf /etc/nginx/sites-available/telegram-bot.conf /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# Setup log rotation
echo -e "${YELLOW}Configuring log rotation...${NC}"
cat > /etc/logrotate.d/telegram-bot << EOF
$LOG_DIR/*.log {
    daily
    missingok
    rotate 14
    compress
    delaycompress
    notifempty
    create 0640 $BOT_USER $BOT_USER
    sharedscripts
    postrotate
        systemctl reload telegram-bot > /dev/null 2>&1 || true
    endscript
}
EOF

# Setup daily backup cron
echo -e "${YELLOW}Setting up daily backups...${NC}"
cat > /etc/cron.d/telegram-bot-backup << EOF
0 3 * * * $BOT_USER $BOT_DIR/deploy/scripts/backup.sh >> $LOG_DIR/backup.log 2>&1
EOF

# Configure firewall
echo -e "${YELLOW}Configuring firewall...${NC}"
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo ""
echo -e "${GREEN}=== Installation Complete ===${NC}"
echo ""
echo -e "${YELLOW}IMPORTANT: Next steps:${NC}"
echo "1. Copy .env.example to .env and configure:"
echo "   cp $BOT_DIR/.env.example $BOT_DIR/.env"
echo "   nano $BOT_DIR/.env"
echo ""
echo "2. Change PostgreSQL password:"
echo "   sudo -u postgres psql -c \"ALTER USER telegram_bot PASSWORD 'your_secure_password';\""
echo ""
echo "3. Initialize database:"
echo "   $BOT_DIR/deploy/scripts/migrate.sh"
echo ""
echo "4. Get SSL certificate:"
echo "   certbot --nginx -d your-domain.com"
echo ""
echo "5. Start the bot:"
echo "   systemctl start telegram-bot"
echo ""
echo "6. Check status:"
echo "   systemctl status telegram-bot"
echo "   journalctl -u telegram-bot -f"
