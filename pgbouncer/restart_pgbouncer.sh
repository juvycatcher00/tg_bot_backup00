#!/bin/bash

echo "===================================="
echo "🔄 PgBouncer Restart Script"
echo "===================================="

# Текущий PID
OLD_PID=

if [ -n "" ]; then
    echo "📊 Текущая статистика PgBouncer:"
    PGPASSWORD=kk228 psql -h localhost -p 6432 -U postgres -d pgbouncer -c 'SHOW STATS;' 2>/dev/null
    
    echo -e "\n🛑 Остановка PgBouncer (PID: )..."
    kill -TERM 
    sleep 2
    
    # Проверяем, остановился ли процесс
    if ps -p  > /dev/null 2>&1; then
        echo "⚠️  Процесс не остановился, принудительная остановка..."
        kill -9 
        sleep 1
    fi
else
    echo "⚠️  PgBouncer не запущен или PID файл не найден"
fi

# Запускаем с новой конфигурацией
echo -e "\n🚀 Запуск PgBouncer с оптимизированной конфигурацией..."
/usr/sbin/pgbouncer -d pgbouncer_optimized.ini

sleep 2

# Проверяем статус
NEW_PID=
if [ -n "" ]; then
    echo "✅ PgBouncer успешно запущен (PID: )"
    
    echo -e "\n📊 Новая конфигурация:"
    PGPASSWORD=kk228 psql -h localhost -p 6432 -U postgres -d pgbouncer -c 'SHOW CONFIG;' 2>/dev/null | grep -E 'max_client_conn|default_pool_size|max_db_connections'
    
    echo -e "\n✅ Проверка подключения:"
    PGPASSWORD=kk228 psql -h localhost -p 6432 -U postgres -d pgbouncer -c 'SHOW POOLS;' 2>/dev/null
else
    echo "❌ Ошибка запуска PgBouncer!"
    echo "Проверьте логи: tail -100 pgbouncer.log"
    exit 1
fi

echo -e "\n===================================="
echo "✅ PgBouncer перезапущен успешно!"
echo "===================================="
