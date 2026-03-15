#!/usr/bin/env bash
# Simple script to create userlist.txt for PgBouncer with plain passwords
# WARNING: Use this only for local development!

echo "Creating userlist.txt for PgBouncer"
echo "===================================="
echo "⚠️  WARNING: Using plain passwords for local development only!"
echo ""

# Create userlist.txt
cat > pgbouncer/userlist.txt << 'EOF'
; PgBouncer userlist file
; Format: "username" "password"
; For local development with trust/plain auth

"juvycatcher" "your_postgres_password"
"postgres" "your_postgres_password"
"pgbouncer" "pgbouncer_stats"
EOF

echo "✅ Created pgbouncer/userlist.txt"
echo ""
echo "📝 Next steps:"
echo "1. Edit pgbouncer/userlist.txt and replace 'your_postgres_password' with your actual PostgreSQL password"
echo "2. Make sure pgbouncer.ini has: auth_type = trust (for plain passwords)"
echo "3. Restart PgBouncer:"
echo "   pkill pgbouncer"
echo "   ./pgbouncer/start_pgbouncer.sh"
echo ""
echo "🔒 For production, use MD5 hashes instead!"
echo "   Run: python3 pgbouncer/setup_md5_auth.py"