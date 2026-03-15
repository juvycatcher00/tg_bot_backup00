#!/bin/bash
cd ~/projects/main_bot
pkill -9 -f "python3 main.py"
sleep 3
rm -rf __pycache__ src/__pycache__ src/*/__pycache__
nohup python3 main.py > bot_merchant_updated.log 2>&1 &
sleep 5
if pgrep -f "python3 main.py" > /dev/null; then
    echo "✅ Bot restarted with new merchant ID: 0499246"
    echo "PID: $(pgrep -f 'python3 main.py')"
    tail -20 bot_merchant_updated.log
else
    echo "❌ Bot failed to start"
    tail -50 bot_merchant_updated.log
fi
