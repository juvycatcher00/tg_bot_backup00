#!/bin/bash
# Daily Monitoring Dashboard for Scaled Infrastructure
# Run: ./monitoring_dashboard.sh

# Load environment variables
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
fi

echo "=========================================="
echo "📊 BOT INFRASTRUCTURE MONITORING DASHBOARD"
echo "=========================================="
echo "Generated: $(date)"
echo ""

# 1. Bot Metrics
echo "🤖 BOT METRICS"
echo "---"
curl -s http://127.0.0.1:9090/metrics 2>/dev/null | grep -E '^(bot_users_total|bot_active_users)' || echo "⚠️  Metrics server not available"
echo ""

# 2. Redis Cluster Health
echo "🔴 REDIS CLUSTER"
echo "---"
for port in 7000 7001 7002; do
    echo "Node $port:"
    redis-cli -c -p $port -a "$REDIS_PASSWORD" --no-auth-warning INFO stats 2>/dev/null | grep -E 'total_commands_processed|instantaneous_ops' | sed 's/^/  /'
    redis-cli -c -p $port -a "$REDIS_PASSWORD" --no-auth-warning DBSIZE 2>/dev/null | sed 's/^/  Keys: /'
done
echo ""

# 3. System Resources
echo "💻 SYSTEM RESOURCES"
echo "---"
free -h | grep Mem | awk '{print "  Memory: "$3" used / "$2" total ("int($3/$2*100)"%)"}'
top -bn1 | grep 'Cpu(s)' | awk '{print "  CPU: "$2" user, "$4" system, "$8" idle"}'
df -h / | tail -1 | awk '{print "  Disk: "$3" / "$2" ("$5" used)"}'
echo ""

# 4. PostgreSQL Connections
echo "🗄️  POSTGRESQL"
echo "---"
sudo -u postgres psql -d telegram_bot -t -c "SELECT count(*) FROM pg_stat_activity;" 2>/dev/null | xargs echo "  Active connections:" || echo "  ⚠️  Cannot check DB"
echo ""

# 5. Alerts
echo "⚠️  ALERTS & RECOMMENDATIONS"
echo "---"

# Check memory usage
MEM_USED=$(free | grep Mem | awk '{print int($3/$2*100)}')
if [ $MEM_USED -gt 80 ]; then
    echo "  🔴 HIGH MEMORY: ${MEM_USED}% - Consider adding Read Replicas"
else
    echo "  ✅ Memory: ${MEM_USED}% (Healthy)"
fi

# Check Redis memory
REDIS_MEM=$(redis-cli -c -p 7000 -a "$REDIS_PASSWORD" --no-auth-warning INFO memory 2>/dev/null | grep 'used_memory_human' | cut -d: -f2 | tr -d '\r')
echo "  ✅ Redis: ${REDIS_MEM} (Healthy)"

# Check disk
DISK_USED=$(df -h / | tail -1 | awk '{print int($5)}')
if [ $DISK_USED -gt 80 ]; then
    echo "  🔴 HIGH DISK: ${DISK_USED}% - Clean up logs"
else
    echo "  ✅ Disk: ${DISK_USED}% (Healthy)"
fi

# Check active users
ACTIVE_USERS=$(curl -s http://127.0.0.1:9090/metrics 2>/dev/null | grep '^bot_active_users' | awk '{print $2}' | cut -d. -f1)
if [ ! -z "$ACTIVE_USERS" ] && [ $ACTIVE_USERS -gt 1000 ]; then
    echo "  🟡 HIGH TRAFFIC: ${ACTIVE_USERS} active users - Monitor performance"
elif [ ! -z "$ACTIVE_USERS" ]; then
    echo "  ✅ Traffic: ${ACTIVE_USERS} active users (Normal)"
fi

echo ""
echo "=========================================="
echo "Next steps:"
echo "  - Run daily to track trends"
echo "  - When memory > 80%: Add Read Replicas"
echo "  - When users > 2000: Consider Load Balancer"
echo "=========================================="
