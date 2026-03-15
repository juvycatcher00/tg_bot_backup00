# Deployment Guide

## Quick Start

```bash
# 1. Clone/upload project to server
scp -r . user@server:/opt/telegram_bot/

# 2. Run installation script
ssh user@server
cd /opt/telegram_bot
sudo ./deploy/scripts/install.sh

# 3. Configure
cp .env.example .env
nano .env  # Fill in your values

# 4. Initialize database
./deploy/scripts/migrate.sh --init

# 5. Start bot
sudo systemctl start telegram-bot
```

## Requirements

- **OS:** Ubuntu 22.04 LTS
- **RAM:** 4 GB minimum
- **CPU:** 2 vCPU minimum
- **Disk:** 80 GB SSD
- **Domain:** For SSL webhooks

## Manual Installation

### 1. System Packages

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.10 python3.10-venv python3-pip \
    postgresql-15 redis-server nginx certbot python3-certbot-nginx \
    git curl build-essential libpq-dev
```

### 2. Create Bot User

```bash
sudo useradd -m -s /bin/bash botuser
sudo mkdir -p /opt/telegram_bot
sudo chown botuser:botuser /opt/telegram_bot
```

### 3. Setup Python Environment

```bash
sudo -u botuser bash
cd /opt/telegram_bot
python3.10 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Setup PostgreSQL

```bash
# Create database user and database
sudo -u postgres psql << SQL
CREATE USER telegram_bot WITH PASSWORD 'your_secure_password';
CREATE DATABASE telegram_bot OWNER telegram_bot;
GRANT ALL PRIVILEGES ON DATABASE telegram_bot TO telegram_bot;
SQL

# Initialize schema
./deploy/scripts/migrate.sh --init
```

### 5. Setup Redis

```bash
sudo systemctl enable redis-server
sudo systemctl start redis-server

# Optional: set password
sudo nano /etc/redis/redis.conf
# Add: requirepass your_redis_password
sudo systemctl restart redis-server
```

### 6. Configure Environment

```bash
cp .env.example .env
nano .env
```

Required variables:
- `BOT_TOKEN` - from @BotFather
- `ADMIN_ID` - your Telegram ID
- `DB_PASSWORD` - PostgreSQL password
- Payment provider credentials

### 7. Setup Systemd Service

```bash
sudo cp deploy/systemd/telegram-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable telegram-bot
```

### 8. Setup Nginx

```bash
# Edit domain name
sudo nano deploy/nginx/telegram-bot.conf
# Replace 'your-domain.com' with your domain

sudo cp deploy/nginx/telegram-bot.conf /etc/nginx/sites-available/
sudo ln -sf /etc/nginx/sites-available/telegram-bot.conf /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 9. Get SSL Certificate

```bash
sudo certbot --nginx -d your-domain.com
```

### 10. Start Bot

```bash
sudo systemctl start telegram-bot
sudo systemctl status telegram-bot
```

## Management Commands

```bash
# Start/Stop/Restart
sudo systemctl start telegram-bot
sudo systemctl stop telegram-bot
sudo systemctl restart telegram-bot

# View logs
sudo journalctl -u telegram-bot -f
tail -f /var/log/telegram_bot/bot.log

# Check status
sudo systemctl status telegram-bot

# Manual backup
./deploy/scripts/backup.sh --full

# Apply migrations
./deploy/scripts/migrate.sh
```

## Monitoring

### Check Bot Health

```bash
# Process status
ps aux | grep python

# Memory usage
free -h

# Database connections
sudo -u postgres psql -c "SELECT count(*) FROM pg_stat_activity WHERE datname='telegram_bot';"

# Redis status
redis-cli ping
redis-cli info clients
```

### Prometheus Metrics

Bot exposes metrics at `http://localhost:8080/metrics`:
- `telegram_messages_total`
- `telegram_commands_total`
- `payment_total{status,method}`
- `database_queries_total`

## Troubleshooting

### Bot won't start

```bash
# Check logs
sudo journalctl -u telegram-bot -n 50

# Test manually
cd /opt/telegram_bot
source venv/bin/activate
python main.py
```

### Database connection errors

```bash
# Check PostgreSQL
sudo systemctl status postgresql
sudo -u postgres psql -c "SELECT 1;"

# Check connection
PGPASSWORD=xxx psql -h localhost -U telegram_bot -d telegram_bot -c "SELECT 1;"
```

### Redis connection errors

```bash
# Check Redis
sudo systemctl status redis-server
redis-cli ping
```

### Webhook not working

```bash
# Check Nginx
sudo nginx -t
sudo systemctl status nginx

# Check SSL
curl -I https://your-domain.com/health

# Check logs
tail -f /var/log/nginx/telegram_bot_error.log
```

## Backup & Restore

### Create Backup

```bash
./deploy/scripts/backup.sh --full
```

### Restore from Backup

```bash
# Restore database
pg_restore -h localhost -U telegram_bot -d telegram_bot /var/backups/telegram_bot/db_YYYYMMDD.dump

# Restore config
tar -xzf /var/backups/telegram_bot/config_YYYYMMDD.tar.gz -C /opt/telegram_bot/
```

## Scaling

For 1000+ users, consider:

1. **Increase Resources:**
   - 8 GB RAM
   - 4 vCPU

2. **Enable PgBouncer:**
   ```bash
   sudo apt install pgbouncer
   # Configure /etc/pgbouncer/pgbouncer.ini
   ```

3. **Redis Optimization:**
   ```bash
   # In /etc/redis/redis.conf
   maxmemory 1gb
   maxmemory-policy allkeys-lru
   ```

4. **Database Indexes:**
   ```bash
   ./deploy/scripts/migrate.sh  # Applies all performance indexes
   ```

## Security Checklist

- [ ] Change default PostgreSQL password
- [ ] Enable Redis password
- [ ] Configure firewall (ufw)
- [ ] Enable fail2ban
- [ ] Regular backups configured
- [ ] SSL certificate installed
- [ ] Secrets not in git (.env in .gitignore)
- [ ] Bot tokens rotated periodically
