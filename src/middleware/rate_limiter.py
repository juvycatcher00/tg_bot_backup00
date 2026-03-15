"""
Rate Limiting Middleware for Telegram Bot
Prevents DDoS and spam attacks by limiting request frequency
"""

import time
import asyncio
from typing import Dict, Any, Callable, Awaitable
from collections import defaultdict
from datetime import datetime, timedelta

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, InlineQuery
from aiogram.dispatcher.flags import get_flag

import logging
logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseMiddleware):
    """
    Rate limiting middleware with multiple strategies:
    - Per-user rate limiting
    - Per-chat rate limiting
    - Global rate limiting
    - Custom limits for specific handlers
    """

    def __init__(
        self,
        default_limit: int = 30,  # Default requests per window
        window: int = 60,  # Window in seconds
        ban_duration: int = 300,  # Ban duration in seconds for violators
        storage_backend: str = "memory"  # Can be "memory" or "redis"
    ):
        self.default_limit = default_limit
        self.window = window
        self.ban_duration = ban_duration
        self.storage_backend = storage_backend

        # In-memory storage (for small bots)
        self.user_requests = defaultdict(list)  # user_id -> [timestamps]
        self.banned_users = {}  # user_id -> unban_timestamp
        self.chat_requests = defaultdict(list)  # chat_id -> [timestamps]

        # Statistics
        self.stats = {
            'blocked_requests': 0,
            'total_requests': 0,
            'unique_users': set(),
            'banned_users_count': 0
        }

        # Счетчики для автоматической очистки памяти
        self._cleanup_counter = 0
        self._cleanup_threshold = 100  # Очистка каждые 100 запросов

        # Максимальные размеры для предотвращения утечек памяти
        self.MAX_TRACKED_USERS = 10000
        self.MAX_TRACKED_CHATS = 1000
        self._violations = defaultdict(lambda: {'count': 0, 'timestamp': time.time()})
        
        # Progressive ban durations (in seconds)
        self.progressive_bans = [20, 40, 120]  # 20 sec, 40 sec, 2 min

    def _auto_cleanup_if_needed(self):
        """Автоматическая очистка каждые N запросов для предотвращения утечек памяти"""
        self._cleanup_counter += 1
        if self._cleanup_counter >= self._cleanup_threshold:
            self._cleanup_expired_data()
            self._cleanup_counter = 0

    def _cleanup_expired_data(self):
        """Очистка устаревших данных"""
        current_time = time.time()

        # Очистка user_requests
        expired_users = []
        for user_id, timestamps in self.user_requests.items():
            # Удаляем старые timestamps
            self.user_requests[user_id] = [
                ts for ts in timestamps if current_time - ts < self.window
            ]
            if not self.user_requests[user_id]:
                expired_users.append(user_id)

        for user_id in expired_users:
            del self.user_requests[user_id]

        # Очистка chat_requests
        expired_chats = []
        for chat_id, timestamps in self.chat_requests.items():
            self.chat_requests[chat_id] = [
                ts for ts in timestamps if current_time - ts < self.window
            ]
            if not self.chat_requests[chat_id]:
                expired_chats.append(chat_id)

        for chat_id in expired_chats:
            del self.chat_requests[chat_id]

        # Очистка expired bans
        expired_bans = [
            user_id for user_id, unban_time in self.banned_users.items()
            if current_time >= unban_time
        ]
        for user_id in expired_bans:
            del self.banned_users[user_id]

        # Очистка violations
        expired_violations = []
        for key, data in self._violations.items():
            if current_time - data['timestamp'] > self.window:
                expired_violations.append(key)

        for key in expired_violations:
            del self._violations[key]

        # Emergency cleanup если превышены лимиты
        if len(self.user_requests) > self.MAX_TRACKED_USERS:
            # Удаляем 20% самых старых записей
            sorted_users = sorted(
                self.user_requests.items(),
                key=lambda x: max(x[1]) if x[1] else 0
            )
            to_remove = int(len(sorted_users) * 0.2)
            for user_id, _ in sorted_users[:to_remove]:
                del self.user_requests[user_id]
            logger.warning(f"⚠️ Emergency cleanup: removed {to_remove} users from rate limiter")

        if len(self.chat_requests) > self.MAX_TRACKED_CHATS:
            sorted_chats = sorted(
                self.chat_requests.items(),
                key=lambda x: max(x[1]) if x[1] else 0
            )
            to_remove = int(len(sorted_chats) * 0.2)
            for chat_id, _ in sorted_chats[:to_remove]:
                del self.chat_requests[chat_id]

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any]
    ) -> Any:
        """Main middleware handler"""

        # Автоматическая очистка для предотвращения утечек памяти
        self._auto_cleanup_if_needed()

        # Extract user and chat information
        user_id = None
        chat_id = None

        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
            chat_id = event.chat.id if event.chat else None
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None
            chat_id = event.message.chat.id if event.message and event.message.chat else None
        elif isinstance(event, InlineQuery):
            user_id = event.from_user.id if event.from_user else None

        if not user_id:
            # No user ID found, pass through
            return await handler(event, data)

        # Update statistics
        self.stats['total_requests'] += 1
        self.stats['unique_users'].add(user_id)

        # Check if user is banned
        if await self._is_banned(user_id):
            logger.warning(f"Blocked request from banned user {user_id}")
            self.stats['blocked_requests'] += 1
            # Silently drop the request
            return None

        # Get custom rate limit for this handler if specified
        rate_limit = get_flag(data, "rate_limit")
        limit = rate_limit.get("limit", self.default_limit) if rate_limit else self.default_limit
        window = rate_limit.get("window", self.window) if rate_limit else self.window

        # Check rate limit
        if not await self._check_rate_limit(user_id, limit, window):
            # Rate limit exceeded
            violations = await self._increment_violations(user_id)

            if violations >= 3:  # Ban after 3 violations
                await self._ban_user(user_id)
                logger.warning(f"User {user_id} banned for rate limit violations")

                # Send warning message
                if isinstance(event, Message):
                    try:
                        await event.answer(
                            "⛔ You have been temporarily banned for excessive requests.\n"
                            f"Please wait {self.ban_duration // 60} minutes."
                        )
                    except Exception as e:
                        logger.debug(f"Failed to send ban message: {e}")
                        pass
            else:
                logger.warning(f"Rate limit exceeded for user {user_id} (violation #{violations})")

                # Send rate limit message
                if isinstance(event, Message):
                    try:
                        await event.answer(
                            "⚠️ Too many requests! Please slow down.\n"
                            f"Warning {violations}/3"
                        )
                    except Exception as e:
                        logger.debug(f"Failed to send rate limit warning: {e}")
                        pass

            self.stats['blocked_requests'] += 1
            return None

        # Check chat rate limit for group chats
        if chat_id and chat_id < 0:  # Negative chat_id means group chat
            if not await self._check_chat_rate_limit(chat_id, limit * 5, window):  # 5x limit for groups
                logger.warning(f"Chat rate limit exceeded for chat {chat_id}")
                self.stats['blocked_requests'] += 1
                return None

        # All checks passed, continue to handler
        return await handler(event, data)

    async def _check_rate_limit(self, user_id: int, limit: int, window: int) -> bool:
        """Check if user is within rate limit"""
        current_time = time.time()

        # Clean old timestamps
        self.user_requests[user_id] = [
            ts for ts in self.user_requests[user_id]
            if current_time - ts < window
        ]

        # Check limit
        if len(self.user_requests[user_id]) >= limit:
            return False

        # Add current request
        self.user_requests[user_id].append(current_time)
        return True

    async def _check_chat_rate_limit(self, chat_id: int, limit: int, window: int) -> bool:
        """Check if chat is within rate limit"""
        current_time = time.time()

        # Clean old timestamps
        self.chat_requests[chat_id] = [
            ts for ts in self.chat_requests[chat_id]
            if current_time - ts < window
        ]

        # Check limit
        if len(self.chat_requests[chat_id]) >= limit:
            return False

        # Add current request
        self.chat_requests[chat_id].append(current_time)
        return True

    async def _is_banned(self, user_id: int) -> bool:
        """Check if user is banned"""
        if user_id not in self.banned_users:
            return False

        current_time = time.time()
        if current_time >= self.banned_users[user_id]:
            # Ban expired
            del self.banned_users[user_id]
            return False

        return True

    async def _ban_user(self, user_id: int):
        """Ban user for specified duration"""
        self.banned_users[user_id] = time.time() + self.ban_duration
        self.stats['banned_users_count'] += 1

    async def _ban_user_progressive(self, user_id: int, duration: int):
        """Ban user for progressive duration"""
        self.banned_users[user_id] = time.time() + duration
        self.stats['banned_users_count'] += 1

    async def _increment_violations(self, user_id: int) -> int:
        """Track rate limit violations"""
        # Simple in-memory counter (reset after window)
        violations_key = f"violations_{user_id}"

        current_time = time.time()
        if current_time - self._violations[violations_key]['timestamp'] > self.window:
            # Reset violations after window
            self._violations[violations_key] = {'count': 1, 'timestamp': current_time}
        else:
            self._violations[violations_key]['count'] += 1

        return self._violations[violations_key]['count']

    def get_stats(self) -> Dict[str, Any]:
        """Get middleware statistics"""
        return {
            'blocked_requests': self.stats['blocked_requests'],
            'total_requests': self.stats['total_requests'],
            'unique_users': len(self.stats['unique_users']),
            'banned_users': len(self.banned_users),
            'block_rate': (
                f"{(self.stats['blocked_requests'] / self.stats['total_requests'] * 100):.2f}%"
                if self.stats['total_requests'] > 0 else "0%"
            )
        }


class ThrottleMiddleware(BaseMiddleware):
    """
    Simple throttle middleware for specific actions
    Usage: @router.message(flags={"throttle": {"rate": 1}})
    """

    def __init__(self):
        self.last_action = {}  # user_id -> {action -> timestamp}
        self._cleanup_counter = 0
        self._cleanup_threshold = 100
        self.MAX_TRACKED_ACTIONS = 5000

    def _cleanup_old_actions(self):
        """Очистка старых действий для предотвращения утечки памяти"""
        self._cleanup_counter += 1
        if self._cleanup_counter >= self._cleanup_threshold:
            current_time = time.time()
            # Удаляем записи старше 1 часа
            expired_keys = [
                key for key, timestamp in self.last_action.items()
                if current_time - timestamp > 3600
            ]
            for key in expired_keys:
                del self.last_action[key]

            # Emergency cleanup если превышен лимит
            if len(self.last_action) > self.MAX_TRACKED_ACTIONS:
                sorted_actions = sorted(self.last_action.items(), key=lambda x: x[1])
                to_remove = int(len(sorted_actions) * 0.2)
                for key, _ in sorted_actions[:to_remove]:
                    del self.last_action[key]

            self._cleanup_counter = 0

    async def __call__(
        self,
        handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: Dict[str, Any]
    ) -> Any:
        # Автоматическая очистка
        self._cleanup_old_actions()

        throttle_config = get_flag(data, "throttle")
        if not throttle_config:
            return await handler(event, data)

        rate = throttle_config.get("rate", 1)  # Seconds between actions

        user_id = None
        if isinstance(event, Message):
            user_id = event.from_user.id if event.from_user else None
        elif isinstance(event, CallbackQuery):
            user_id = event.from_user.id if event.from_user else None

        if not user_id:
            return await handler(event, data)

        action = throttle_config.get("action", "default")
        key = f"{user_id}:{action}"

        current_time = time.time()
        if key in self.last_action:
            if current_time - self.last_action[key] < rate:
                # Too fast, ignore
                logger.debug(f"Throttled action {action} for user {user_id}")
                return None

        self.last_action[key] = current_time
        return await handler(event, data)


# Helper decorator for handlers
def rate_limit(limit: int = 10, window: int = 60):
    """
    Decorator to set custom rate limit for specific handlers

    Usage:
        @rate_limit(limit=5, window=30)
        @router.message()
        async def handler(message: Message):
            ...
    """
    def decorator(func):
        func.__rate_limit__ = {"limit": limit, "window": window}
        return func
    return decorator