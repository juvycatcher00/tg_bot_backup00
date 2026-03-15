#!/usr/bin/env bash
# Script to generate MD5 hashed passwords for PgBouncer

set -e

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo "PgBouncer MD5 Password Generator"
echo "================================"

# Function to generate MD5 hash for PgBouncer
generate_pgbouncer_md5() {
    local password="$1"
    local username="$2"

    # PgBouncer expects: md5 + md5(password + username)
    local hash=$(echo -n "${password}${username}" | md5sum | cut -d' ' -f1)
    echo "md5${hash}"
}

# Read username
read -p "Enter username: " username
if [[ -z "$username" ]]; then
    echo "Username cannot be empty"
    exit 1
fi

# Read password securely
read -s -p "Enter password: " password
echo
if [[ -z "$password" ]]; then
    echo "Password cannot be empty"
    exit 1
fi

# Generate hash
hash=$(generate_pgbouncer_md5 "$password" "$username")

echo -e "\n${GREEN}Generated MD5 hash for user '$username':${NC}"
echo "$hash"

echo -e "\n${YELLOW}Add this line to userlist.txt:${NC}"
echo "\"$username\" \"$hash\""

echo -e "\n${YELLOW}Make sure pgbouncer.ini has:${NC}"
echo "auth_type = md5"