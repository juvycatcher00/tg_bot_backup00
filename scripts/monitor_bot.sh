#!/bin/bash
# Bot monitoring script

while true; do
    clear
    echo "========================================="
    echo "📊 BOT MONITORING - $(date '+%H:%M:%S')"
    echo "========================================="

    # Процесс
    echo -e "\n🤖 PROCESS STATUS:"
    PID=$(pgrep -f "python.*main.py")
    if [ ! -z "$PID" ]; then
        echo "✅ Bot is running (PID: $PID)"
        ps aux | grep -E "python.*main.py" | grep -v grep | awk '{print "  CPU:", $3"%", "MEM:", $4"%", "TIME:", $10}'
    else
        echo "❌ Bot is not running!"
    fi

    # Использование памяти
    echo -e "\n💾 MEMORY USAGE:"
    free -h | grep -E "Mem|Swap"

    # Дисковое пространство
    echo -e "\n📁 DISK USAGE:"
    df -h / | tail -1

    # База данных
    echo -e "\n🗄️  DATABASE:"
    echo "Users in DB: $(echo 'SELECT COUNT(*) FROM users;' | psql -U juvycatcher -d telegram_bot -t 2>/dev/null || echo 'N/A')"
    echo "Active connections: $(echo 'SELECT COUNT(*) FROM pg_stat_activity;' | psql -U juvycatcher -d telegram_bot -t 2>/dev/null || echo 'N/A')"

    # Redis
    echo -e "\n📦 REDIS:"
    redis-cli ping > /dev/null 2>&1 && echo "✅ Redis is running" || echo "❌ Redis is down"
    redis-cli INFO clients 2>/dev/null | grep connected_clients || echo "  N/A"

    # Последние логи
    echo -e "\n📝 LATEST LOGS:"
    tail -5 /home/juvycatcher/projects/main_bot/logs/detailed.log 2>/dev/null || echo "No logs available"

    echo -e "\n========================================="
    echo "Press Ctrl+C to exit | Refreshing in 5s..."

    sleep 5
done