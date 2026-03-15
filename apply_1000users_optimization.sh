#!/bin/bash
# ═══════════════════════════════════════════════════════════
# Скрипт применения оптимизаций для 1000+ пользователей
# ═══════════════════════════════════════════════════════════

set -e  # Остановить при ошибке

echo '════════════════════════════════════════════════════════════'
echo '🚀 Применение оптимизаций для 1000+ пользователей'
echo '════════════════════════════════════════════════════════════'

# Проверка прав root
if [ "501" -ne 0 ]; then 
    echo '❌ Запустите скрипт с sudo'
    exit 1
fi

# Backup текущих конфигураций
echo ''
echo '📦 Создание backup конфигураций...'
mkdir -p /tmp/config_backup_20251020_184926
BACKUP_DIR="/tmp/config_backup_20251020_184926"

cp /etc/postgresql/14/main/postgresql.conf "/"
cp /etc/pgbouncer/pgbouncer.ini "/" 2>/dev/null || true
cp /etc/redis/redis.conf "/"

echo "✅ Backup создан в: "

# PostgreSQL оптимизация
echo ''
echo '🐘 Применение PostgreSQL оптимизаций...'

# Добавляем настройки в конец файла
cat >> /etc/postgresql/14/main/postgresql.conf << 'PGEOF'

# ═══ Performance tuning для 1000+ users ═══
max_connections = 300
shared_buffers = 2GB
effective_cache_size = 6GB
work_mem = 8MB
maintenance_work_mem = 512MB
random_page_cost = 1.1
effective_io_concurrency = 200
max_worker_processes = 8
max_parallel_workers = 8
wal_buffers = 16MB
checkpoint_completion_target = 0.9
PGEOF

echo '✅ PostgreSQL конфигурация обновлена'

# PgBouncer оптимизация
echo ''
echo '🔄 Применение PgBouncer оптимизаций...'

if [ -f /etc/pgbouncer/pgbouncer.ini ]; then
    sed -i 's/max_client_conn = .*/max_client_conn = 2000/' /etc/pgbouncer/pgbouncer.ini
    sed -i 's/default_pool_size = .*/default_pool_size = 50/' /etc/pgbouncer/pgbouncer.ini
    sed -i 's/max_db_connections = .*/max_db_connections = 300/' /etc/pgbouncer/pgbouncer.ini
    echo '✅ PgBouncer конфигурация обновлена'
else
    echo '⚠️  PgBouncer не установлен, пропускаем'
fi

# Redis оптимизация
echo ''
echo '🔴 Применение Redis оптимизаций...'

if [ -f /etc/redis/redis.conf ]; then
    # Добавляем настройки
    cat >> /etc/redis/redis.conf << 'REDISEOF'

# ═══ Performance tuning для 1000+ users ═══
maxmemory 2gb
maxmemory-policy allkeys-lru
maxclients 10000
io-threads 4
io-threads-do-reads yes
REDISEOF
    echo '✅ Redis конфигурация обновлена'
else
    echo '⚠️  Redis не установлен, пропускаем'
fi

# Добавление индексов БД
echo ''
echo '📊 Добавление индексов производительности...'

if [ -f add_performance_indexes.sql ]; then
    sudo -u postgres psql -d telegram_bot -f add_performance_indexes.sql
    echo '✅ Индексы добавлены'
else
    echo '⚠️  Файл add_performance_indexes.sql не найден, пропускаем'
fi

# Перезапуск сервисов
echo ''
echo '🔄 Перезапуск сервисов...'

systemctl restart postgresql
echo '✅ PostgreSQL перезапущен'

if systemctl is-active --quiet pgbouncer; then
    systemctl restart pgbouncer
    echo '✅ PgBouncer перезапущен'
fi

if systemctl is-active --quiet redis; then
    systemctl restart redis
    echo '✅ Redis перезапущен'
fi

# Проверка статуса
echo ''
echo '📋 Проверка статуса сервисов:'
systemctl status postgresql --no-pager | head -3
systemctl status redis --no-pager | head -3

echo ''
echo '════════════════════════════════════════════════════════════'
echo '✅ Оптимизация завершена успешно!'
echo '════════════════════════════════════════════════════════════'
echo ''
echo 'Рекомендуется:'
echo '1. Проверить логи: journalctl -xe'
echo '2. Перезапустить бота: systemctl restart telegram-bot'
echo '3. Провести стресс-тест: python3 final_stress_test.py'
echo ''
echo "Backup конфигураций: "
