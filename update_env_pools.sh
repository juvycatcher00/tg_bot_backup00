#!/bin/bash
# Обновляем только настройки пулов, не трогая токены

sed -i 's/^DB_POOL_MIN=.*/DB_POOL_MIN=150/' .env
sed -i 's/^DB_POOL_MAX=.*/DB_POOL_MAX=250/' .env
sed -i 's/^DB_MIN_CONNECTIONS=.*/DB_MIN_CONNECTIONS=150/' .env
sed -i 's/^PGBOUNCER_POOL_MIN=.*/PGBOUNCER_POOL_MIN=150/' .env
sed -i 's/^DB_COMMAND_TIMEOUT=.*/DB_COMMAND_TIMEOUT=60/' .env
sed -i 's/^DB_QUERY_TIMEOUT=.*/DB_QUERY_TIMEOUT=30/' .env
sed -i 's/^REDIS_SOCKET_TIMEOUT=.*/REDIS_SOCKET_TIMEOUT=15/' .env
sed -i 's/^REDIS_SOCKET_CONNECT_TIMEOUT=.*/REDIS_SOCKET_CONNECT_TIMEOUT=15/' .env

# Добавляем DB_POOL_MIN и DB_POOL_MAX если их нет
grep -q '^DB_POOL_MIN=' .env || sed -i '/^# Database pool settings/a DB_POOL_MIN=150' .env
grep -q '^DB_POOL_MAX=' .env || sed -i '/^DB_POOL_MIN=/a DB_POOL_MAX=250' .env

echo '✅ Настройки пулов обновлены'
