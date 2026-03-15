#!/bin/bash

# PgBouncer startup script
echo "Starting PgBouncer..."

# Create log directory if it doesn't exist
mkdir -p /Users/juvycatcher/Desktop/main_bot/pgbouncer/logs

# Start PgBouncer
/opt/homebrew/opt/pgbouncer/bin/pgbouncer -d /Users/juvycatcher/Desktop/main_bot/pgbouncer/pgbouncer.ini

echo "PgBouncer started on port 6432"
echo "To check status: psql -p 6432 -U postgres pgbouncer -c 'SHOW POOLS;'"
echo "To stop: killall pgbouncer"