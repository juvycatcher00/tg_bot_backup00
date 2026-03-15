import os
from dataclasses import dataclass
from typing import List, Optional
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

@dataclass
class Config:
    # Bot Configuration
    BOT_TOKEN: str = os.getenv('BOT_TOKEN', '')

    # SECURITY: These values must be set in environment variables
    # No default values in production to prevent security issues
    _admin_id_env = os.getenv('ADMIN_ID')
    ADMIN_ID: int = int(_admin_id_env) if _admin_id_env else 0

    _support_id_env = os.getenv('SUPPORT_ID')
    SUPPORT_ID: int = int(_support_id_env) if _support_id_env else 0

    _support_chat_id_env = os.getenv('SUPPORT_CHAT_ID')
    SUPPORT_CHAT_ID: int = int(_support_chat_id_env) if _support_chat_id_env else 0

    _ar_channel_id_env = os.getenv('AR_CHANNEL_ID')
    AR_CHANNEL_ID: int = int(_ar_channel_id_env) if _ar_channel_id_env else 0

    # Security: Admin panel toggle (default: disabled for security)
    ADMIN_PANEL_ENABLED: bool = os.getenv('ADMIN_PANEL_ENABLED', 'false').lower() == 'true'

    _admin_user_id_env = os.getenv('ADMIN_USER_ID')
    ADMIN_USER_ID: int = int(_admin_user_id_env) if _admin_user_id_env else 0
    
    # Groups and Channels - SECURITY FIX: Moved to environment variables
    _beats_group_env = os.getenv('BEATS_GROUP')
    BEATS_GROUP: int = int(_beats_group_env) if _beats_group_env else 0

    _loops_group_env = os.getenv('LOOPS_GROUP')
    LOOPS_GROUP: int = int(_loops_group_env) if _loops_group_env else 0

    _screenshots_group_env = os.getenv('SCREENSHOTS_GROUP')
    SCREENSHOTS_GROUP: int = int(_screenshots_group_env) if _screenshots_group_env else 0

    _anr_group_env = os.getenv('ANR_GROUP')
    ANR_GROUP: int = int(_anr_group_env) if _anr_group_env else 0

    # Required channel for subscription check during registration
    REQUIRED_CHANNEL: str = os.getenv('REQUIRED_CHANNEL', '@obmennikbyali')

    # Group IDs for file processing (aliases for backward compatibility)
    BEATS_GROUP_ID: int = BEATS_GROUP
    LOOPS_GROUP_ID: int = LOOPS_GROUP
    
    # Agreements
    AGREEMENT_RU: str = "https://telegra.ph/POLZOVATELSKOE-SOGLASHENIE-08-18-7"
    AGREEMENT_ENG: str = "https://telegra.ph/USER-AGREEMENT-08-18-12"
    
    # PostgreSQL Database Configuration
    DB_HOST: str = os.getenv('DB_HOST', 'localhost')
    DB_PORT: str = os.getenv('DB_PORT', '5432')
    DB_USER: str = os.getenv('DB_USER', 'postgres')

    # SECURITY: DB_PASSWORD must be set in environment variables
    # Empty default is a security risk - will be validated below
    DB_PASSWORD: str = os.getenv('DB_PASSWORD', '')

    DB_NAME: str = os.getenv('DB_NAME', 'telegram_bot')
    DATABASE_URL: str = os.getenv('DATABASE_URL', '')
    
    # Legacy SQLite support (for backward compatibility)
    DATABASE_PATH: str = "bot_database.db"
    
    # Timezone
    TIMEZONE: str = "Europe/Moscow"
    
    # Database Type
    USE_POSTGRESQL: bool = os.getenv('USE_POSTGRESQL', 'false').lower() == 'true'  # Use PostgreSQL; set to False to use SQLite
    
    # Logging Configuration
    LOG_LEVEL: str = os.getenv('LOG_LEVEL', 'INFO').upper()
    LOG_TO_FILE: bool = os.getenv('LOG_TO_FILE', 'true').lower() == 'true'
    LOG_TO_CONSOLE: bool = os.getenv('LOG_TO_CONSOLE', 'true').lower() == 'true'
    LOG_MAX_SIZE: int = int(os.getenv('LOG_MAX_SIZE', '10485760'))  # 10MB in bytes
    LOG_BACKUP_COUNT: int = int(os.getenv('LOG_BACKUP_COUNT', '5'))
    LOG_DETAILED: bool = os.getenv('LOG_DETAILED', 'true').lower() == 'true'
    
    # Health Check Configuration
    HEALTH_CHECK_ENABLED: bool = os.getenv('HEALTH_CHECK_ENABLED', 'false').lower() == 'true'  # По умолчанию отключен
    HEALTH_CHECK_HOST: str = os.getenv('HEALTH_CHECK_HOST', '127.0.0.1')
    HEALTH_CHECK_PORT: int = int(os.getenv('HEALTH_CHECK_PORT', '8081'))
    HEALTH_CHECK_TIMEOUT: int = int(os.getenv('HEALTH_CHECK_TIMEOUT', '10'))
    
    # Enhanced Database Configuration
    DB_MAX_CONNECTIONS: int = int(os.getenv('DB_MAX_CONNECTIONS', '150'))
    DB_MIN_CONNECTIONS: int = int(os.getenv('DB_MIN_CONNECTIONS', '15'))
    DB_CONNECTION_TIMEOUT: int = int(os.getenv('DB_CONNECTION_TIMEOUT', '10'))
    DB_COMMAND_TIMEOUT: int = int(os.getenv('DB_COMMAND_TIMEOUT', '30'))
    DB_STATEMENT_TIMEOUT: int = int(os.getenv('DB_STATEMENT_TIMEOUT', '15000'))
    
    # Performance Configuration
    MAX_CONCURRENT_REQUESTS: int = int(os.getenv('MAX_CONCURRENT_REQUESTS', '100'))
    REQUEST_TIMEOUT: int = int(os.getenv('REQUEST_TIMEOUT', '30'))
    
    # Monitoring Configuration
    METRICS_ENABLED: bool = os.getenv('METRICS_ENABLED', 'true').lower() == 'true'
    METRICS_PORT: int = int(os.getenv('METRICS_PORT', '8082'))

    # Photo Cache Configuration
    # Use empty string fallback to None for proper handling
    MAIN_MENU_FILE_ID: str = os.getenv('MAIN_MENU_FILE_ID') or None
    MAIN_MENU_PHOTO_PATH: str = os.getenv('MAIN_MENU_PHOTO_PATH') or 'pic/main_menu.png'

    # Key Rotation Configuration
    KEY_ROTATION_ENABLED: bool = os.getenv('KEY_ROTATION_ENABLED', 'true').lower() == 'true'
    KEY_ROTATION_INTERVAL_DAYS: int = int(os.getenv('KEY_ROTATION_INTERVAL_DAYS', '90'))
    KEY_ROTATION_WARN_DAYS: int = int(os.getenv('KEY_ROTATION_WARN_DAYS', '7'))
    KEY_HISTORY_FILE: str = os.getenv('KEY_HISTORY_FILE', 'key_history.json')

    # CSRF Protection Configuration
    # SECURITY FIX: Token lifetime reduced from 3600s to 600s (10 minutes)
    # Shorter lifetime limits the window for replay attacks
    CSRF_PROTECTION_ENABLED: bool = os.getenv('CSRF_PROTECTION_ENABLED', 'true').lower() == 'true'
    CSRF_TOKEN_LIFETIME: int = int(os.getenv('CSRF_TOKEN_LIFETIME', '600'))  # 10 minutes default

    # Metrics Alerts Configuration
    METRICS_ALERTS_ENABLED: bool = os.getenv('METRICS_ALERTS_ENABLED', 'true').lower() == 'true'
    ALERT_ADMIN_CHAT_IDS: str = os.getenv('ALERT_ADMIN_CHAT_IDS', '')  # Comma-separated list
    ALERT_RATE_LIMIT_WARNING: float = float(os.getenv('ALERT_RATE_LIMIT_WARNING', '50.0'))
    ALERT_RATE_LIMIT_CRITICAL: float = float(os.getenv('ALERT_RATE_LIMIT_CRITICAL', '75.0'))
    ALERT_DB_POOL_WARNING: float = float(os.getenv('ALERT_DB_POOL_WARNING', '70.0'))
    ALERT_DB_POOL_CRITICAL: float = float(os.getenv('ALERT_DB_POOL_CRITICAL', '85.0'))
    ALERT_MEMORY_WARNING: float = float(os.getenv('ALERT_MEMORY_WARNING', '75.0'))
    ALERT_MEMORY_CRITICAL: float = float(os.getenv('ALERT_MEMORY_CRITICAL', '85.0'))

    # ============================================================
    # SELFWORK.RU API CONFIGURATION (Самозанятые.рф)
    # ============================================================
    SELFWORK_API_KEY: str = os.getenv('SELFWORK_API_KEY', '')
    SELFWORK_MERCHANT_ID: str = os.getenv('SELFWORK_MERCHANT_ID', '')
    SELFWORK_API_URL: str = os.getenv(
        'SELFWORK_API_URL',
        'https://pro.selfwork.ru'
    )
    SELFWORK_RETURN_URL: str = os.getenv(
        'SELFWORK_RETURN_URL',
        'https://t.me/your_bot'
    )
    SELFWORK_WEBHOOK_URL: str = os.getenv(
        'SELFWORK_WEBHOOK_URL',
        'https://your-domain.com/webhook/selfwork'
    )
    SELFWORK_ENABLED: bool = os.getenv('SELFWORK_ENABLED', 'false').lower() == 'true'  # Disabled, using Aaio instead

    # ============================================================
    # CRYPTOCLOUD API CONFIGURATION (Криптовалюта)
    # Docs: https://docs.cryptocloud.plus/ru/api-reference-v2
    # ============================================================
    CRYPTOCLOUD_API_KEY: str = os.getenv('CRYPTOCLOUD_API_KEY', '')
    CRYPTOCLOUD_SHOP_ID: str = os.getenv('CRYPTOCLOUD_SHOP_ID', '')
    CRYPTOCLOUD_SECRET_KEY: str = os.getenv('CRYPTOCLOUD_SECRET_KEY', '')
    CRYPTOCLOUD_API_URL: str = os.getenv(
        'CRYPTOCLOUD_API_URL',
        'https://api.cryptocloud.plus/v2'
    )
    CRYPTOCLOUD_WEBHOOK_URL: str = os.getenv(
        'CRYPTOCLOUD_WEBHOOK_URL',
        'https://juvycatcher.ru/webhook/cryptocloud'
    )
    CRYPTOCLOUD_ENABLED: bool = os.getenv('CRYPTOCLOUD_ENABLED', 'true').lower() == 'true'

    # ============================================================
    # CRYPTOBOT (Crypto Pay) API CONFIGURATION
    # Docs: https://help.crypt.bot/crypto-pay-api
    # ============================================================
    CRYPTOBOT_API_TOKEN: str = os.getenv('CRYPTOBOT_API_TOKEN', '')
    CRYPTOBOT_ENABLED: bool = os.getenv('CRYPTOBOT_ENABLED', 'false').lower() == 'true'
    CRYPTOBOT_NETWORK: str = os.getenv('CRYPTOBOT_NETWORK', 'MAIN_NET')  # MAIN_NET or TEST_NET

    # ============================================================
    # AAIO API CONFIGURATION (Карты/СБП для РФ)
    # Docs: https://wiki.aaio.so/
    # ============================================================
    AAIO_API_KEY: str = os.getenv('AAIO_API_KEY', '')
    AAIO_MERCHANT_ID: str = os.getenv('AAIO_MERCHANT_ID', '')
    AAIO_SECRET_KEY_1: str = os.getenv('AAIO_SECRET_KEY_1', '')  # Для подписи заказа
    AAIO_SECRET_KEY_2: str = os.getenv('AAIO_SECRET_KEY_2', '')  # Для проверки webhook
    AAIO_API_URL: str = os.getenv(
        'AAIO_API_URL',
        'https://aaio.so'
    )
    AAIO_WEBHOOK_URL: str = os.getenv(
        'AAIO_WEBHOOK_URL',
        'https://juvycatcher.ru/webhook/aaio'
    )
    AAIO_ENABLED: bool = os.getenv('AAIO_ENABLED', 'true').lower() == 'true'

    # ============================================================
    # YOOMONEY API CONFIGURATION (ЮMoney - бывш. Яндекс.Деньги)
    # Docs: https://yoomoney.ru/docs/payment-buttons/using-api/forms
    # ============================================================
    YOOMONEY_WALLET: str = os.getenv('YOOMONEY_WALLET', '')  # Номер кошелька (receiver)
    YOOMONEY_NOTIFICATION_SECRET: str = os.getenv('YOOMONEY_NOTIFICATION_SECRET', '')  # Секрет для проверки уведомлений
    YOOMONEY_CLIENT_ID: str = os.getenv('YOOMONEY_CLIENT_ID', '')  # OAuth client_id (опционально)
    YOOMONEY_CLIENT_SECRET: str = os.getenv('YOOMONEY_CLIENT_SECRET', '')  # OAuth client_secret (опционально)
    YOOMONEY_SUCCESS_URL: str = os.getenv(
        'YOOMONEY_SUCCESS_URL',
        'https://t.me/jc_anr_bot'  # URL редиректа после успешной оплаты
    )
    YOOMONEY_WEBHOOK_URL: str = os.getenv(
        'YOOMONEY_WEBHOOK_URL',
        'http://juvycatcher.ru/webhook/yoomoney'  # HTTP - HTTPS не работает на прокси
    )
    YOOMONEY_ENABLED: bool = os.getenv('YOOMONEY_ENABLED', 'false').lower() == 'true'

    # Webhook Configuration
    WEBHOOK_HOST: str = os.getenv('WEBHOOK_HOST', '0.0.0.0')
    WEBHOOK_PORT: int = int(os.getenv('WEBHOOK_PORT', '8443'))
    WEBHOOK_PATH: str = os.getenv('WEBHOOK_PATH', '/webhook/selfwork')


# Initialize config
config = Config()

# Validate critical configuration
if not config.BOT_TOKEN:
    print("\n" + "="*60)
    print("⚠️  BOT_TOKEN не найден!")
    print("="*60)
    print("\nИспользуйте один из способов:")
    print("\n1. Установите переменную окружения:")
    print("   export BOT_TOKEN='ваш_токен_от_BotFather'")
    print("\n2. Запустите с токеном:")
    print("   BOT_TOKEN='ваш_токен' python main.py")
    print("\n3. Добавьте в .env файл:")
    print("   BOT_TOKEN=ваш_токен")
    print("="*60 + "\n")
    raise ValueError("BOT_TOKEN is required!")

# SECURITY: Validate critical IDs and credentials in production
_environment = os.getenv('ENVIRONMENT', 'production')
_is_production = _environment.lower() == 'production'

if _is_production:
    _missing_vars = []
    _security_warnings = []

    # SECURITY FIX #2: DB_PASSWORD is REQUIRED in production
    if config.USE_POSTGRESQL:
        if not config.DB_PASSWORD:
            _missing_vars.append('DB_PASSWORD (CRITICAL: Empty password is a security risk!)')
        elif len(config.DB_PASSWORD) < 12:
            _security_warnings.append('DB_PASSWORD should be at least 12 characters')

    if config.ADMIN_ID == 0:
        _missing_vars.append('ADMIN_ID')

    if config.SUPPORT_ID == 0:
        _missing_vars.append('SUPPORT_ID')

    if config.SUPPORT_CHAT_ID == 0:
        _missing_vars.append('SUPPORT_CHAT_ID')

    if config.ADMIN_USER_ID == 0:
        _missing_vars.append('ADMIN_USER_ID')

    # SECURITY FIX #1: Group IDs must be set in production
    if config.BEATS_GROUP == 0:
        _missing_vars.append('BEATS_GROUP')

    if config.LOOPS_GROUP == 0:
        _missing_vars.append('LOOPS_GROUP')

    if config.SCREENSHOTS_GROUP == 0:
        _missing_vars.append('SCREENSHOTS_GROUP')

    if config.ANR_GROUP == 0:
        _missing_vars.append('ANR_GROUP')

    if _security_warnings:
        print("\n" + "="*60)
        print("⚠️  SECURITY WARNINGS:")
        print("="*60)
        for warning in _security_warnings:
            print(f"  - {warning}")
        print("="*60 + "\n")

    if _missing_vars:
        print("\n" + "="*60)
        print("🔒 SECURITY ERROR: Missing critical environment variables!")
        print("="*60)
        print("\nThe following variables must be set in production:")
        for var in _missing_vars:
            print(f"  - {var}")
        print("\nAdd these to your .env file or set as environment variables.")
        print("="*60 + "\n")
        raise ValueError(f"Production requires: {', '.join(_missing_vars)}")

# Admin IDs list for easier management (legacy support)
# SECURITY FIX #11: This is ONLY for emergency fallback when DB is unavailable
ADMIN_IDS = [config.ADMIN_ID]


# Legacy function for backward compatibility
import warnings
def is_admin(user_id: int) -> bool:
    """
    ⚠️ DEPRECATED - DO NOT USE IN NEW CODE

    SECURITY FIX #11: This function uses hardcoded ADMIN_IDS list which bypasses
    the database role system. This is a security risk because:
    1. Admin changes require code deployment instead of DB update
    2. No audit trail for admin access
    3. Can't be revoked without restart

    Use instead:
        db = await get_database()
        is_admin = await db.is_admin(user_id)
        is_super = await db.is_super_admin(user_id)

    This function should ONLY be used when database is completely unavailable.
    """
    import logging
    logger = logging.getLogger(__name__)
    warnings.warn(
        "is_admin() is deprecated. Use db.is_admin() for proper role checking.",
        DeprecationWarning,
        stacklevel=2
    )
    logger.warning(f"⚠️ DEPRECATED: Using hardcoded admin check for user {user_id} - use db.is_admin() instead!")
    return user_id in ADMIN_IDS


def get_beats_group() -> int:
    """Get beats group ID"""
    return config.BEATS_GROUP


def get_loops_group() -> int:
    """Get loops group ID"""
    return config.LOOPS_GROUP


def get_screenshots_group() -> int:
    """Get screenshots group ID"""
    return config.SCREENSHOTS_GROUP


def get_beats_group_id() -> int:
    """Get beats group ID for file processing"""
    return config.BEATS_GROUP_ID


def get_loops_group_id() -> int:
    """Get loops group ID for file processing"""
    return config.LOOPS_GROUP_ID


def get_database_config() -> dict:
    """Get database configuration based on USE_POSTGRESQL setting"""
    if config.USE_POSTGRESQL:
        return {
            'type': 'postgresql',
            'host': config.DB_HOST,
            'port': config.DB_PORT,
            'user': config.DB_USER,
            'password': config.DB_PASSWORD,
            'database': config.DB_NAME,
            'url': config.DATABASE_URL
        }
    else:
        return {
            'type': 'sqlite',
            'path': config.DATABASE_PATH
        }