#!/usr/bin/env python3
"""
Secure configuration module for passwords and sensitive data.
Loads all passwords from environment variables.
"""
import os
from typing import Optional

class SecureConfig:
    """Secure configuration for database and service passwords"""
    
    @staticmethod
    def get_postgres_password() -> str:
        """Get PostgreSQL password from environment"""
        password = os.environ.get('POSTGRES_PASSWORD', os.environ.get('DB_PASSWORD', ''))
        if not password:
            raise ValueError('POSTGRES_PASSWORD or DB_PASSWORD environment variable not set')
        return password
    
    @staticmethod
    def get_redis_password() -> str:
        """Get Redis password from environment"""
        password = os.environ.get('REDIS_PASSWORD', '')
        if not password:
            raise ValueError('REDIS_PASSWORD environment variable not set')
        return password
    
    @staticmethod
    def get_db_config() -> dict:
        """Get complete database configuration"""
        return {
            'host': os.environ.get('DB_HOST', 'localhost'),
            'port': int(os.environ.get('DB_PORT', '5432')),
            'user': os.environ.get('DB_USER', 'postgres'),
            'password': SecureConfig.get_postgres_password(),
            'database': os.environ.get('DB_NAME', 'telegram_bot')
        }
    
    @staticmethod
    def get_redis_config() -> dict:
        """Get complete Redis configuration"""
        return {
            'host': os.environ.get('REDIS_HOST', 'localhost'),
            'port': int(os.environ.get('REDIS_PORT', '6379')),
            'password': SecureConfig.get_redis_password(),
            'decode_responses': True
        }

# For backward compatibility - load passwords on import if available
try:
    # Try to load from .env file if exists
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Export convenience functions
def get_postgres_password() -> str:
    return SecureConfig.get_postgres_password()

def get_redis_password() -> str:
    return SecureConfig.get_redis_password()

def get_db_config() -> dict:
    return SecureConfig.get_db_config()

def get_redis_config() -> dict:
    return SecureConfig.get_redis_config()
