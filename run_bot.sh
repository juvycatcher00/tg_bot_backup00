#!/bin/bash

echo "🚀 Starting Telegram Bot with Production Enhancements"
echo "======================================================"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install/upgrade dependencies
echo "📦 Installing dependencies..."
pip install -q --upgrade pip
pip install -q aiohttp prometheus-client 2>/dev/null

# Check if logs directory exists
if [ ! -d "logs" ]; then
    echo "📁 Creating logs directory..."
    mkdir -p logs
fi

# Export Python path
export PYTHONPATH="${PYTHONPATH}:$(pwd)"

# Run the bot
echo "🤖 Starting bot..."
echo "📊 Metrics will be available at: http://localhost:9090/metrics"
echo "📝 Audit logs will be saved to: logs/audit.log"
echo "======================================================"

python main.py