#!/bin/bash
# Простой скрипт запуска JC AnR Bot

echo "======================================"
echo "🚀 JC AnR Bot - Быстрый запуск"
echo "======================================"

# Активируем виртуальное окружение если есть
if [ -d "venv" ]; then
    source venv/bin/activate
    echo "✅ Виртуальное окружение активировано"
fi

# Загружаем переменные из .env если файл есть
if [ -f ".env" ]; then
    export $(grep -v '^#' .env | xargs)
    echo "✅ Конфигурация загружена из .env"
fi

# Проверяем токен
if [ -z "$BOT_TOKEN" ]; then
    echo ""
    echo "❌ ERROR: BOT_TOKEN не найден!"
    echo ""
    echo "Добавьте токен в файл .env:"
    echo "BOT_TOKEN=ваш_токен_от_BotFather"
    exit 1
fi

echo "✅ Токен найден"
echo ""
echo "Запускаю бота..."
echo "Для остановки нажмите Ctrl+C"
echo "======================================"
echo ""

# Запускаем бота
python main.py