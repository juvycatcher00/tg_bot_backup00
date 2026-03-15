"""
Input Validation Middleware.

SECURITY FIX: Applies input validation consistently across ALL handlers.

This middleware:
1. Validates callback_data format before handlers receive it
2. Validates message text for XSS/injection attempts
3. Validates user IDs and other common fields
4. Logs suspicious input patterns for security monitoring
5. Blocks malformed requests before they reach handlers

Using middleware ensures validation is applied EVERYWHERE without
modifying individual handlers.
"""

import logging
from typing import Any, Awaitable, Callable, Dict, Optional

from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, Update, TelegramObject

logger = logging.getLogger(__name__)


class InputValidationMiddleware(BaseMiddleware):
    """
    Middleware that validates all incoming user input.

    Applied to both messages and callback queries to ensure
    consistent security across all handlers.
    """

    # Maximum lengths for validation
    MAX_CALLBACK_LENGTH = 64
    MAX_MESSAGE_LENGTH = 4096

    # Dangerous patterns that should be logged/blocked
    DANGEROUS_PATTERNS = [
        '<script',
        'javascript:',
        'onerror=',
        'onclick=',
        'onload=',
        '<iframe',
        '<embed',
        '<object',
        'data:text/html',
        'vbscript:',
    ]

    # Control characters that should never appear in user input
    CONTROL_CHARS = set(chr(i) for i in range(0, 32) if i not in (9, 10, 13))  # Except tab, newline, carriage return

    def __init__(self, strict_mode: bool = False):
        """
        Initialize middleware.

        Args:
            strict_mode: If True, block suspicious requests. If False, just log them.
        """
        self.strict_mode = strict_mode
        self._violation_counts: Dict[int, int] = {}  # user_id -> count
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        """Process event through validation."""

        # Get user ID for logging
        user_id = self._get_user_id(event)

        # Validate based on event type
        if isinstance(event, CallbackQuery):
            is_valid, error = await self._validate_callback(event, user_id)
            if not is_valid:
                if self.strict_mode:
                    logger.warning(f"Blocked callback from user {user_id}: {error}")
                    await event.answer("Invalid request", show_alert=True)
                    return None
                else:
                    logger.warning(f"Suspicious callback from user {user_id}: {error}")

        elif isinstance(event, Message):
            is_valid, error = await self._validate_message(event, user_id)
            if not is_valid:
                if self.strict_mode:
                    logger.warning(f"Blocked message from user {user_id}: {error}")
                    return None
                else:
                    logger.warning(f"Suspicious message from user {user_id}: {error}")

        # Add validation flag to data for handlers to check
        data['input_validated'] = True

        return await handler(event, data)

    def _get_user_id(self, event: TelegramObject) -> int:
        """Extract user ID from event."""
        if isinstance(event, CallbackQuery):
            return event.from_user.id if event.from_user else 0
        elif isinstance(event, Message):
            return event.from_user.id if event.from_user else 0
        return 0

    async def _validate_callback(self, callback: CallbackQuery, user_id: int) -> tuple[bool, str]:
        """
        Validate callback query data.

        Returns:
            (is_valid, error_message)
        """
        data = callback.data

        if not data:
            return True, ""  # Empty callback is OK

        # Check length
        if len(data) > self.MAX_CALLBACK_LENGTH:
            self._record_violation(user_id, "callback_too_long")
            return False, f"Callback too long: {len(data)} > {self.MAX_CALLBACK_LENGTH}"

        # Check for control characters
        if any(c in data for c in self.CONTROL_CHARS):
            self._record_violation(user_id, "callback_control_chars")
            return False, "Callback contains control characters"

        # Check for null bytes
        if '\x00' in data:
            self._record_violation(user_id, "callback_null_byte")
            return False, "Callback contains null byte"

        # Validate format: only alphanumeric, underscore, colon, hyphen allowed
        allowed_chars = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_:-')
        if not all(c in allowed_chars for c in data):
            invalid_chars = [c for c in data if c not in allowed_chars]
            self._record_violation(user_id, "callback_invalid_chars")
            return False, f"Callback contains invalid characters: {invalid_chars[:5]}"

        return True, ""

    async def _validate_message(self, message: Message, user_id: int) -> tuple[bool, str]:
        """
        Validate message content.

        Returns:
            (is_valid, error_message)
        """
        text = message.text or message.caption or ""

        if not text:
            return True, ""  # Empty or media-only message is OK

        # Check length
        if len(text) > self.MAX_MESSAGE_LENGTH:
            self._record_violation(user_id, "message_too_long")
            return False, f"Message too long: {len(text)} > {self.MAX_MESSAGE_LENGTH}"

        # Check for dangerous patterns (XSS attempts)
        text_lower = text.lower()
        for pattern in self.DANGEROUS_PATTERNS:
            if pattern in text_lower:
                self._record_violation(user_id, f"xss_pattern_{pattern[:10]}")
                # Don't block - users might legitimately discuss code
                # But log for monitoring
                logger.info(f"XSS pattern detected from user {user_id}: {pattern}")

        # Check for excessive repeated characters (DoS attempt)
        if self._has_excessive_repeats(text):
            self._record_violation(user_id, "excessive_repeats")
            return False, "Message contains excessive repeated characters"

        # Check for null bytes
        if '\x00' in text:
            self._record_violation(user_id, "message_null_byte")
            return False, "Message contains null byte"

        return True, ""

    def _has_excessive_repeats(self, text: str, threshold: int = 100) -> bool:
        """Check if text has excessively repeated characters."""
        if len(text) < threshold:
            return False

        # Check for any character repeated more than threshold times in a row
        current_char = None
        current_count = 0

        for char in text:
            if char == current_char:
                current_count += 1
                if current_count >= threshold:
                    return True
            else:
                current_char = char
                current_count = 1

        return False

    def _record_violation(self, user_id: int, violation_type: str):
        """Record a validation violation for a user."""
        if user_id not in self._violation_counts:
            self._violation_counts[user_id] = 0
        self._violation_counts[user_id] += 1

        logger.warning(
            f"Input validation violation: user={user_id}, "
            f"type={violation_type}, "
            f"total_violations={self._violation_counts[user_id]}"
        )

    def get_violation_count(self, user_id: int) -> int:
        """Get violation count for a user."""
        return self._violation_counts.get(user_id, 0)

    def reset_violations(self, user_id: int):
        """Reset violation count for a user."""
        if user_id in self._violation_counts:
            del self._violation_counts[user_id]


class SafeCallbackParser:
    """
    Helper class for safe callback data parsing.

    Can be injected into handlers via middleware data.

    Usage in handlers:
        parser = data.get('callback_parser')
        parts = parser.parse(callback.data, min_parts=2)
        if parts is None:
            await callback.answer("Invalid data")
            return
    """

    @staticmethod
    def parse(
        callback_data: str,
        min_parts: int = 1,
        separator: str = "_",
        validate_types: list = None
    ) -> Optional[list]:
        """
        Safely parse callback data.

        Args:
            callback_data: Raw callback string
            min_parts: Minimum number of parts expected
            separator: Separator character
            validate_types: List of expected types ('str', 'int') for each part

        Returns:
            List of parts or None if invalid
        """
        if not callback_data:
            return None

        parts = callback_data.split(separator)

        if len(parts) < min_parts:
            logger.warning(f"Callback has {len(parts)} parts, expected {min_parts}: {callback_data}")
            return None

        if validate_types:
            for i, expected_type in enumerate(validate_types):
                if i >= len(parts):
                    break

                part = parts[i]

                if expected_type == 'int':
                    if not part.isdigit():
                        logger.warning(f"Callback part {i} should be int: {callback_data}")
                        return None

        return parts

    @staticmethod
    def extract_id(callback_data: str, prefix: str = None) -> Optional[int]:
        """
        Extract integer ID from callback data.

        Args:
            callback_data: Raw callback string
            prefix: Optional prefix to strip (e.g., "user_" from "user_123")

        Returns:
            Integer ID or None
        """
        if not callback_data:
            return None

        try:
            if prefix and callback_data.startswith(prefix):
                id_str = callback_data[len(prefix):]
            else:
                # Get last part after underscore
                parts = callback_data.split("_")
                id_str = parts[-1]

            if id_str.isdigit():
                return int(id_str)

        except (ValueError, IndexError):
            pass

        return None

    @staticmethod
    def extract_page(callback_data: str) -> int:
        """
        Extract page number from callback data.

        Handles common patterns:
        - "items_page_3" -> 3
        - "items:3" -> 3

        Returns:
            Page number (defaults to 1 if not found)
        """
        if not callback_data:
            return 1

        try:
            # Try colon separator (items:3)
            if ":" in callback_data:
                parts = callback_data.split(":")
                page_str = parts[-1]
                if page_str.isdigit():
                    return max(1, int(page_str))

            # Try _page_ pattern (items_page_3)
            if "_page_" in callback_data:
                page_str = callback_data.split("_page_")[-1]
                if page_str.isdigit():
                    return max(1, int(page_str))

            # Try last underscore part
            parts = callback_data.split("_")
            if parts[-1].isdigit():
                return max(1, int(parts[-1]))

        except (ValueError, IndexError):
            pass

        return 1


# Middleware with parser injection
class InputValidationWithParserMiddleware(InputValidationMiddleware):
    """
    Extended middleware that also injects SafeCallbackParser into handler data.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        # Inject parser
        data['callback_parser'] = SafeCallbackParser

        # Call parent validation
        return await super().__call__(handler, event, data)
