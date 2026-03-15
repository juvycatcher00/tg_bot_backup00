#!/bin/bash

echo "═══════════════════════════════════════════════════════════"
echo "🔔 ТЕСТ ДОСТАВКИ АЛЕРТОВ - Полная проверка"
echo "═══════════════════════════════════════════════════════════"
echo ""

# Шаг 1: Генерируем ошибки
echo "🚀 Шаг 1: Генерация тестовых ошибок..."
echo "Запускаю: curl http://localhost:8000/generate_test_errors"
curl -s http://localhost:8000/generate_test_errors &
CURL_PID=$!

echo "⏳ Ожидание 70 секунд (генерация 50 ошибок)..."
sleep 70

# Проверяем завершился ли curl
if ps -p $CURL_PID > /dev/null 2>&1; then
    echo "⚠️  Генератор еще работает, ждем..."
    wait $CURL_PID
fi

echo "✅ Генерация завершена"
echo ""

# Шаг 2: Проверяем метрику
echo "📊 Шаг 2: Проверка метрики telegram_bot_errors_total"
TOTAL=$(curl -s http://localhost:8000/metrics 2>&1 | grep 'telegram_bot_errors_total{' | awk '{sum+=$2} END {print sum}')
echo "Текущее значение: $TOTAL ошибок"
if [ "$TOTAL" -gt 300 ]; then
    echo "✅ Значение > 300 (threshold пройден)"
else
    echo "❌ Значение <= 300 (threshold НЕ пройден)"
fi
echo ""

# Шаг 3: Инструкции по проверке Grafana
echo "═══════════════════════════════════════════════════════════"
echo "🔍 Шаг 3: ПРОВЕРЬТЕ В GRAFANA"
echo "═══════════════════════════════════════════════════════════"
echo ""
echo "1. Откройте: https://juvy4life.grafana.net/alerting/list"
echo ""
echo "2. Найдите алерт 'High Error Rate'"
echo "   Статус должен быть: Firing (красный)"
echo ""
echo "3. Кликните на алерт → вкладка 'History'"
echo "   Проверьте:"
echo "   • Последний State change: Normal → Firing"
echo "   • Timestamp: должен быть свежий (последние 5 мин)"
echo ""
echo "4. Проверьте Contact Points:"
echo "   Grafana → Alerting → Contact points"
echo "   • Убедитесь что настроен хотя бы один (Email/Telegram/Slack)"
echo "   • Нажмите 'Test' чтобы проверить доставку"
echo ""
echo "5. Проверьте Notification Policies:"
echo "   Grafana → Alerting → Notification policies"
echo "   • Default policy должна иметь Contact point"
echo ""
echo "6. Проверьте уведомления:"
echo "   • Email: проверьте почту"
echo "   • Telegram: проверьте бота/канал"
echo "   • Slack: проверьте канал"
echo ""
echo "═══════════════════════════════════════════════════════════"
echo "✅ ТЕСТ ЗАВЕРШЕН"
echo "═══════════════════════════════════════════════════════════"
echo ""
echo "Если НЕ получили уведомление:"
echo "1. Проверьте что Contact Point настроен правильно"
echo "2. Отправьте Test notification из Contact Point"
echo "3. Проверьте Notification Policy связан с Contact Point"
echo "4. Проверьте логи Grafana (если есть доступ)"
echo ""
echo "Текущие метрики:"
echo "  Всего ошибок: $TOTAL"
echo "  Threshold: > 300"
echo "  Status: $([ "$TOTAL" -gt 300 ] && echo '✅ FIRING' || echo '⏸️  NORMAL')"
echo ""
