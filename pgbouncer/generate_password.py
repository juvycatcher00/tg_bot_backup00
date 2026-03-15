#!/usr/bin/env python3
"""
Generate MD5 hashed passwords for PgBouncer
"""

import hashlib
import getpass
import sys


def generate_pgbouncer_md5(password: str, username: str) -> str:
    """
    Generate MD5 hash for PgBouncer authentication
    Format: md5 + md5(password + username)
    """
    combined = f"{password}{username}"
    hash_obj = hashlib.md5(combined.encode('utf-8'))
    return f"md5{hash_obj.hexdigest()}"


def main():
    print("PgBouncer MD5 Password Generator")
    print("=" * 40)

    # Get username
    username = input("Enter username: ").strip()
    if not username:
        print("Error: Username cannot be empty")
        sys.exit(1)

    # Get password (hidden input)
    password = getpass.getpass("Enter password: ").strip()
    if not password:
        print("Error: Password cannot be empty")
        sys.exit(1)

    # Confirm password
    password_confirm = getpass.getpass("Confirm password: ").strip()
    if password != password_confirm:
        print("Error: Passwords do not match")
        sys.exit(1)

    # Generate hash
    md5_hash = generate_pgbouncer_md5(password, username)

    print(f"\n✅ Generated MD5 hash for user '{username}':")
    print(f"   {md5_hash}")

    print(f"\n📝 Add this line to pgbouncer/userlist.txt:")
    print(f'   "{username}" "{md5_hash}"')

    print(f"\n⚠️  Make sure pgbouncer.ini has:")
    print(f"   auth_type = md5")

    print(f"\n🔒 Security reminder:")
    print(f"   - Never commit userlist.txt to git")
    print(f"   - Use strong passwords")
    print(f"   - Rotate passwords regularly")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nCancelled.")
        sys.exit(0)
    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)