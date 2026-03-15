"""
Security Middleware Collection
Comprehensive security middleware for the bot
"""

import hashlib
import hmac
import time
from typing import Dict, Any, Callable, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery

import logging
logger = logging.getLogger(__name__)


class AntiFloodMiddleware(BaseMiddleware):
    """
    Anti-flood protection with exponential backoff
    """

    def __init__(self, rate: float = 0.5):
        """
        :param rate: Minimum seconds between messages
        """
        self.rate = rate
        self.user_timeouts = {}  # user_id -> {last_message_time, timeout}

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any]
    ) -> Any:
        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None

        if not user_id:
            return await handler(event, data)

        current_time = time.time()

        if user_id in self.user_timeouts:
            user_data = self.user_timeouts[user_id]
            time_passed = current_time - user_data['last_message_time']

            if time_passed < user_data['timeout']:
                # Still in timeout, increase timeout (exponential backoff)
                user_data['timeout'] = min(user_data['timeout'] * 2, 60)  # Max 60 seconds
                logger.warning(f"Flood from user {user_id}, timeout increased to {user_data['timeout']}s")
                return None

            # Timeout passed, reduce it
            user_data['timeout'] = max(user_data['timeout'] * 0.9, self.rate)

        self.user_timeouts[user_id] = {
            'last_message_time': current_time,
            'timeout': self.user_timeouts.get(user_id, {}).get('timeout', self.rate)
        }

        return await handler(event, data)


class InputValidationMiddleware(BaseMiddleware):
    """
    Validates and sanitizes user input
    """

    # Dangerous patterns to check for
    DANGEROUS_PATTERNS = [
        r'<script',
        r'javascript:',
        r'data:text/html',
        r'vbscript:',
        r'onload=',
        r'onerror=',
        r'onclick=',
        r'DROP TABLE',
        r'DELETE FROM',
        r'UPDATE .* SET',
        r'INSERT INTO',
        r'--',
        r'/*',
        r'*/',
        r'xp_',
        r'sp_',
        r'0x',
        r'\\x',
        r'../../../',
        r'%00',
        r'%0d%0a',
    ]

    MAX_MESSAGE_LENGTH = 4096
    MAX_CALLBACK_DATA_LENGTH = 64

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any]
    ) -> Any:
        # Validate message text
        if isinstance(event, Message):
            if event.text:
                # Check length
                if len(event.text) > self.MAX_MESSAGE_LENGTH:
                    logger.warning(f"Message too long from user {event.from_user.id}")
                    await event.answer("Message is too long. Please keep it under 4096 characters.")
                    return None

                # Check for dangerous patterns
                text_lower = event.text.lower()
                for pattern in self.DANGEROUS_PATTERNS:
                    if pattern in text_lower:
                        logger.warning(f"Dangerous pattern '{pattern}' from user {event.from_user.id}")
                        await event.answer("Your message contains invalid characters.")
                        return None

        # Validate callback data
        elif isinstance(event, CallbackQuery):
            if event.data and len(event.data) > self.MAX_CALLBACK_DATA_LENGTH:
                logger.warning(f"Callback data too long from user {event.from_user.id}")
                await event.answer("Invalid action.")
                return None

        return await handler(event, data)


class AuthenticationMiddleware(BaseMiddleware):
    """
    Ensures user is authenticated and not banned
    """

    def __init__(self, db):
        self.db = db
        self.banned_users_cache = {}  # Simple cache with TTL
        self.cache_ttl = 300  # 5 minutes
        # MEMORY FIX #15: Add max size to prevent unbounded growth
        self.cache_max_size = 1000

    def _evict_old_cache_entries(self):
        """MEMORY FIX #15: Evict expired and oldest entries from cache."""
        import time
        current_time = time.time()
        expired_keys = []

        # Find expired entries
        for user_id, entry in self.banned_users_cache.items():
            if current_time - entry['timestamp'] >= self.cache_ttl:
                expired_keys.append(user_id)

        # Remove expired entries
        for key in expired_keys:
            del self.banned_users_cache[key]

        # If still over max size, remove oldest entries
        if len(self.banned_users_cache) > self.cache_max_size:
            sorted_entries = sorted(
                self.banned_users_cache.items(),
                key=lambda x: x[1]['timestamp']
            )
            entries_to_remove = len(self.banned_users_cache) - self.cache_max_size
            for user_id, _ in sorted_entries[:entries_to_remove]:
                del self.banned_users_cache[user_id]

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any]
    ) -> Any:
        user_id = None
        if isinstance(event, (Message, CallbackQuery)):
            user_id = event.from_user.id if event.from_user else None

        if not user_id:
            return await handler(event, data)

        # MEMORY FIX #15: Periodically evict old entries
        if len(self.banned_users_cache) > self.cache_max_size // 2:
            self._evict_old_cache_entries()

        # Check banned users cache
        current_time = time.time()
        if user_id in self.banned_users_cache:
            cache_entry = self.banned_users_cache[user_id]
            if current_time - cache_entry['timestamp'] < self.cache_ttl:
                if cache_entry['is_banned']:
                    logger.warning(f"Blocked request from banned user {user_id}")
                    return None
            else:
                # Cache expired, remove it
                del self.banned_users_cache[user_id]

        # Check in database
        try:
            user = await self.db.get_user(user_id)
            if user and user.get('is_blocked'):
                # Update cache
                self.banned_users_cache[user_id] = {
                    'is_banned': True,
                    'timestamp': current_time
                }
                logger.warning(f"Blocked request from banned user {user_id}")
                return None

            # User is not banned, update cache
            self.banned_users_cache[user_id] = {
                'is_banned': False,
                'timestamp': current_time
            }
        except Exception as e:
            logger.error(f"Error checking user ban status: {e}")
            # On error, allow the request but log it
            pass

        # Store user info in data for handlers
        data['user_id'] = user_id
        return await handler(event, data)


class LoggingMiddleware(BaseMiddleware):
    """
    Comprehensive logging of all bot interactions
    """

    def __init__(self, log_level: str = "INFO"):
        self.log_level = log_level

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any]
    ) -> Any:
        user_id = None
        event_type = type(event).__name__

        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
            username = event.from_user.username if event.from_user else "Unknown"
            text = event.text[:50] if event.text else "No text"
            logger.info(f"Message from @{username} ({user_id}): {text}...")

        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None
            username = event.from_user.username if event.from_user else "Unknown"
            data_str = event.data[:30] if event.data else "No data"
            logger.info(f"Callback from @{username} ({user_id}): {data_str}...")

        start_time = time.time()

        try:
            result = await handler(event, data)
            elapsed = time.time() - start_time
            logger.debug(f"Handler completed in {elapsed:.3f}s for user {user_id}")
            return result
        except Exception as e:
            elapsed = time.time() - start_time
            logger.error(f"Handler error after {elapsed:.3f}s for user {user_id}: {e}", exc_info=True)
            raise