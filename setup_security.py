#!/usr/bin/env python3
"""
Security Setup for Telegram Bot
Integrates all security middleware and configurations
"""

from aiogram import Dispatcher
from src.middleware.rate_limiter import RateLimitMiddleware, ThrottleMiddleware
from src.middleware.security_middleware import (
    AntiFloodMiddleware,
    InputValidationMiddleware,
    AuthenticationMiddleware,
    LoggingMiddleware
)


def setup_security_middleware(dp: Dispatcher, db):
    """
    Setup all security middleware for the bot

    Args:
        dp: Aiogram Dispatcher instance
        db: Database instance for authentication checks
    """

    # Order matters! Middleware are executed in the order they are registered

    # 1. Logging - log everything for audit
    dp.message.middleware(LoggingMiddleware(log_level="INFO"))
    dp.callback_query.middleware(LoggingMiddleware(log_level="INFO"))

    # 2. Rate limiting - prevent DDoS
    rate_limiter = RateLimitMiddleware(
        default_limit=30,  # 30 requests per minute
        window=60,
        ban_duration=300  # 5 minute ban for violations
    )
    dp.message.middleware(rate_limiter)
    dp.callback_query.middleware(rate_limiter)
    dp.inline_query.middleware(rate_limiter)

    # 3. Anti-flood - prevent spam
    dp.message.middleware(AntiFloodMiddleware(rate=0.5))  # 0.5 seconds between messages

    # 4. Authentication - check if user is banned
    dp.message.middleware(AuthenticationMiddleware(db))
    dp.callback_query.middleware(AuthenticationMiddleware(db))

    # 5. Input validation - sanitize user input
    dp.message.middleware(InputValidationMiddleware())
    dp.callback_query.middleware(InputValidationMiddleware())

    # 6. Throttling for specific actions
    dp.message.middleware(ThrottleMiddleware())
    dp.callback_query.middleware(ThrottleMiddleware())

    print("✅ Security middleware configured")


# Example usage in handlers
"""
from src.middleware.rate_limiter import rate_limit

# Custom rate limit for specific handler
@rate_limit(limit=5, window=60)  # 5 requests per minute
@router.message(Command("expensive_operation"))
async def expensive_handler(message: Message):
    # This handler has custom rate limit
    pass

# Throttled action
@router.message(Command("download"), flags={"throttle": {"rate": 10, "action": "download"}})
async def download_handler(message: Message):
    # User can only call this once per 10 seconds
    pass
"""


if __name__ == "__main__":
    print("""
    Security Middleware Setup Instructions:

    1. In your main.py file, import this module:
       from setup_security import setup_security_middleware

    2. After creating the Dispatcher, call:
       setup_security_middleware(dp, database)

    3. For custom rate limits on handlers:
       @rate_limit(limit=5, window=60)
       @router.message()
       async def handler(message: Message):
           pass

    4. Monitor security stats:
       stats = rate_limiter.get_stats()
       print(f"Blocked: {stats['blocked_requests']}")

    5. Configure environment variables in .env:
       RATE_LIMIT_DEFAULT=30
       RATE_LIMIT_WINDOW=60
       BAN_DURATION=300
    """)