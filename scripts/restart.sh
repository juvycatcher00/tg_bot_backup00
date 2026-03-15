#!/bin/bash
# Bot restart script

echo '🔄 Restarting bot...'
echo '===================='

# Остановка текущего процесса
PID=$(pgrep -f 'python.*main.py')
if [ ! -z "$PID" ]; then
    echo "Stopping current process (PID: $PID)..."
    kill -SIGTERM $PID
    sleep 3
    
    # Проверка что процесс остановлен
    if kill -0 $PID 2>/dev/null; then
        echo "Process still running, force stopping..."
        kill -SIGKILL $PID
    fi
else
    echo "No running process found"
fi

# Запуск нового процесса
echo "Starting bot..."
cd /home/juvycatcher/projects/main_bot
source venv312/bin/activate
nohup python3 main.py > bot_output.log 2>&1 &

# Проверка запуска
sleep 2
NEW_PID=$(pgrep -f 'python.*main.py')
if [ ! -z "$NEW_PID" ]; then
    echo "✅ Bot started successfully with PID: $NEW_PID"
    echo "==========================================="
    echo "Checking logs..."
    tail -10 logs/detailed.log
else
    echo "❌ Failed to start bot!"
    exit 1
fi
SCRIPT_END' && chmod +x /home/juvycatcher/projects/main_bot/scripts/restart.sh && echo 'Restart script created'
