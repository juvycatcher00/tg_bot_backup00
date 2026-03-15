#!/usr/bin/env python3
"""
Input validation module for Telegram bot handlers
Provides comprehensive validation for user input to prevent injection attacks and errors

SECURITY: Uses WHITELIST approach - only allows known-good characters for each field type.
This is more secure than blacklist (blocking bad patterns) which can be bypassed.
"""

import re
import html
import secrets
from typing import Optional, Any, Union, List, Dict
from datetime import datetime
from decimal import Decimal
from logger import get_logger

logger = get_logger("input_validation")

class InputValidator:
    """Comprehensive input validator for all handler types

    SECURITY APPROACH: Whitelist validation
    - Each field type has a strict regex that only allows expected characters
    - No blacklist patterns (can be bypassed with encoding/comments)
    - asyncpg provides parameterized queries as primary SQL injection defense
    """

    # WHITELIST Regex patterns - only allow expected characters for each field type
    PATTERNS = {
        # Numeric IDs - only digits
        'telegram_id': re.compile(r'^[1-9]\d{0,14}$'),
        'subscription_id': re.compile(r'^[0-9]{1,10}$'),
        'payment_id': re.compile(r'^[0-9]{1,10}$'),

        # Usernames/identifiers - alphanumeric + limited special chars
        'username': re.compile(r'^@?[a-zA-Z0-9_]{5,32}$'),
        'nickname': re.compile(r'^[a-zA-Z0-9А-Яа-яЁё_.\- ]{1,50}$'),
        'promocode': re.compile(r'^[A-Z0-9]{3,20}$'),
        'file_id': re.compile(r'^[A-Za-z0-9_\-]{10,200}$'),

        # Structured formats
        'email': re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'),
        'phone': re.compile(r'^[+]?[0-9\-\(\)\s]{7,20}$'),
        'card_number': re.compile(r'^\d{13,19}$'),
        'amount': re.compile(r'^\d{1,10}(\.\d{1,2})?$'),
        'language': re.compile(r'^(ru|en)$'),

        # Callback data - alphanumeric + underscore only (strict whitelist)
        'callback_data': re.compile(r'^[a-zA-Z0-9_:]{1,64}$'),

        # Safe text - allows common chars but blocks control characters
        'safe_text': re.compile(r'^[\w\s\-.,!?@#%&*()\[\]{}:;\'\"+=/<>№₽$€£¥А-Яа-яЁё]+$', re.UNICODE),
    }

    # XSS detection (still useful for logging/alerting, not primary defense)
    XSS_PATTERN = re.compile(r'(<script|javascript:|onerror=|onclick=|<iframe|<embed|<object)', re.IGNORECASE)

    # Maximum lengths for different fields
    MAX_LENGTHS = {
        'nickname': 50,
        'username': 32,
        'message': 4096,
        'callback_data': 64,
        'file_name': 255,
        'description': 500,
        'bank_name': 100,
        'account_name': 100,
        'promocode': 20,
        'invite_code': 10,
    }

    @classmethod
    def sanitize_html(cls, text: str) -> str:
        """Escape HTML special characters to prevent XSS"""
        if not text:
            return ""
        return html.escape(str(text))

    @classmethod
    def generate_secure_token(cls, nbytes: int = 32) -> str:
        """Generate cryptographically secure random token

        Uses secrets module which is designed for security-sensitive operations.
        Default 32 bytes = 256 bits of entropy.
        """
        return secrets.token_urlsafe(nbytes)

    @classmethod
    def generate_session_token(cls) -> str:
        """Generate secure session token (43 chars, 256-bit entropy)"""
        return secrets.token_urlsafe(32)

    @classmethod
    def validate_telegram_id(cls, user_id: Any) -> Optional[int]:
        """Validate and convert Telegram user ID"""
        try:
            user_id_str = str(user_id)
            if cls.PATTERNS['telegram_id'].match(user_id_str):
                return int(user_id_str)
        except (ValueError, TypeError):
            pass
        logger.warning(f"Invalid Telegram ID: {user_id}")
        return None

    @classmethod
    def validate_username(cls, username: str) -> Optional[str]:
        """Validate Telegram username"""
        if not username:
            return None

        username = username.strip()
        if not username.startswith('@'):
            username = '@' + username

        if cls.PATTERNS['username'].match(username):
            return username[1:] if username.startswith('@') else username

        logger.warning(f"Invalid username format: {username}")
        return None

    @classmethod
    def validate_nickname(cls, nickname: str) -> Optional[str]:
        """Validate and sanitize nickname using WHITELIST approach

        Security: Only allows characters matching the whitelist pattern.
        No blacklist - if it doesn't match whitelist, it's rejected.
        """
        if not nickname:
            return None

        nickname = nickname.strip()[:cls.MAX_LENGTHS['nickname']]

        # WHITELIST validation - only allow expected characters
        if not cls.PATTERNS['nickname'].match(nickname):
            logger.warning(f"Invalid nickname format (whitelist rejection): {nickname[:20]}...")
            return None

        # Log XSS attempts for monitoring (but whitelist already blocks them)
        if cls.XSS_PATTERN.search(nickname):
            logger.warning(f"XSS pattern detected in nickname: {nickname[:20]}...")
            return None

        return cls.sanitize_html(nickname)

    @classmethod
    def validate_promocode(cls, code: str) -> Optional[str]:
        """Validate promocode format"""
        if not code:
            return None

        code = code.strip().upper()[:cls.MAX_LENGTHS['promocode']]

        if cls.PATTERNS['promocode'].match(code):
            return code

        logger.warning(f"Invalid promocode format: {code}")
        return None

    @classmethod
    def validate_email(cls, email: str) -> Optional[str]:
        """Validate email address"""
        if not email:
            return None

        email = email.strip().lower()

        if cls.PATTERNS['email'].match(email):
            return email

        logger.warning(f"Invalid email format: {email}")
        return None

    @classmethod
    def validate_phone(cls, phone: str) -> Optional[str]:
        """Validate phone number"""
        if not phone:
            return None

        phone = phone.strip()

        if cls.PATTERNS['phone'].match(phone):
            return phone

        logger.warning(f"Invalid phone format: {phone}")
        return None

    @classmethod
    def validate_amount(cls, amount: Any) -> Optional[Decimal]:
        """Validate monetary amount"""
        try:
            amount_str = str(amount)
            if cls.PATTERNS['amount'].match(amount_str):
                decimal_amount = Decimal(amount_str)
                if decimal_amount > 0 and decimal_amount <= 1000000:
                    return decimal_amount
        except (ValueError, TypeError):
            pass

        logger.warning(f"Invalid amount: {amount}")
        return None

    @classmethod
    def validate_file_id(cls, file_id: str) -> Optional[str]:
        """Validate Telegram file ID"""
        if not file_id:
            return None

        file_id = file_id.strip()

        if cls.PATTERNS['file_id'].match(file_id):
            return file_id

        logger.warning(f"Invalid file ID format: {file_id}")
        return None

    @classmethod
    def validate_subscription_id(cls, sub_id: Any) -> Optional[int]:
        """Validate subscription ID"""
        try:
            sub_id_str = str(sub_id)
            if cls.PATTERNS['subscription_id'].match(sub_id_str):
                return int(sub_id_str)
        except (ValueError, TypeError):
            pass

        logger.warning(f"Invalid subscription ID: {sub_id}")
        return None

    @classmethod
    def validate_payment_id(cls, payment_id: Any) -> Optional[int]:
        """Validate payment ID"""
        try:
            payment_id_str = str(payment_id)
            if cls.PATTERNS['payment_id'].match(payment_id_str):
                return int(payment_id_str)
        except (ValueError, TypeError):
            pass

        logger.warning(f"Invalid payment ID: {payment_id}")
        return None

    @classmethod
    def validate_language(cls, lang: str) -> Optional[str]:
        """Validate language code"""
        if not lang:
            return None

        lang = lang.strip().lower()

        if cls.PATTERNS['language'].match(lang):
            return lang

        logger.warning(f"Invalid language code: {lang}")
        return None

    @classmethod
    def validate_callback_data(cls, data: str) -> Optional[str]:
        """Validate callback query data using WHITELIST approach

        Security: Callback data should only contain alphanumeric, underscore, colon.
        This is a strict whitelist - any other characters are rejected.
        """
        if not data:
            return None

        data = data.strip()[:cls.MAX_LENGTHS['callback_data']]

        # WHITELIST validation - only alphanumeric + underscore + colon
        if not cls.PATTERNS['callback_data'].match(data):
            logger.warning(f"Invalid callback data format (whitelist rejection): {data[:20]}...")
            return None

        return data

    @classmethod
    def validate_message_text(cls, text: str) -> Optional[str]:
        """Validate and sanitize message text

        Note: Message text allows more characters than other fields.
        HTML is escaped to prevent XSS.
        """
        if not text:
            return None

        text = text.strip()[:cls.MAX_LENGTHS['message']]

        # Log XSS attempts for monitoring
        if cls.XSS_PATTERN.search(text):
            logger.warning(f"XSS pattern detected in message: {text[:50]}...")
            # Don't reject - just sanitize and log
            # Users may legitimately discuss code/HTML

        return cls.sanitize_html(text)

    @classmethod
    def validate_bank_card(cls, card_number: str) -> Optional[str]:
        """Validate bank card number (basic check)"""
        if not card_number:
            return None

        # Remove spaces and dashes
        card_number = card_number.replace(' ', '').replace('-', '')

        if cls.PATTERNS['card_number'].match(card_number):
            # Mask middle digits for security
            if len(card_number) >= 12:
                return card_number[:4] + '*' * (len(card_number) - 8) + card_number[-4:]
            return card_number

        logger.warning(f"Invalid card number format")
        return None

    @classmethod
    def validate_date(cls, date_str: str, format: str = "%Y-%m-%d") -> Optional[datetime]:
        """Validate date string"""
        try:
            return datetime.strptime(date_str, format)
        except (ValueError, TypeError):
            logger.warning(f"Invalid date format: {date_str}")
            return None

    @classmethod
    def validate_list_input(cls, items: List[Any], validator_func: callable) -> List[Any]:
        """Validate list of items using specified validator"""
        validated_items = []
        for item in items:
            validated_item = validator_func(item)
            if validated_item is not None:
                validated_items.append(validated_item)
        return validated_items

    @classmethod
    def validate_dict_input(cls, data: Dict[str, Any], schema: Dict[str, callable]) -> Dict[str, Any]:
        """Validate dictionary input against schema"""
        validated_data = {}
        for key, validator_func in schema.items():
            if key in data:
                validated_value = validator_func(data[key])
                if validated_value is not None:
                    validated_data[key] = validated_value
        return validated_data

    @classmethod
    def check_rate_limit_bypass(cls, text: str) -> bool:
        """Check if text contains rate limit bypass attempts"""
        bypass_patterns = [
            r'(\x00|\x01|\x02)',  # Null bytes
            r'(.)\1{50,}',  # Repeated characters
            r'[^\x20-\x7E\u0400-\u04FF]',  # Non-printable characters
        ]

        for pattern in bypass_patterns:
            if re.search(pattern, text):
                logger.warning(f"Rate limit bypass attempt detected")
                return True

        return False

    @classmethod
    def validate_file_upload(cls, file_name: str, file_size: int, allowed_extensions: List[str] = None) -> bool:
        """Validate file upload parameters"""
        if not file_name:
            return False

        # Check file name length
        if len(file_name) > cls.MAX_LENGTHS['file_name']:
            logger.warning(f"File name too long: {len(file_name)}")
            return False

        # Check for directory traversal
        if '..' in file_name or '/' in file_name or '\\' in file_name:
            logger.warning(f"Directory traversal attempt in file name: {file_name}")
            return False

        # Check file extension if specified
        if allowed_extensions:
            ext = file_name.split('.')[-1].lower() if '.' in file_name else ''
            if ext not in allowed_extensions:
                logger.warning(f"Invalid file extension: {ext}")
                return False

        # Check file size (max 50MB)
        if file_size > 50 * 1024 * 1024:
            logger.warning(f"File too large: {file_size}")
            return False

        return True

    @classmethod
    def parse_callback_safe(
        cls,
        callback_data: str,
        expected_parts: int,
        part_types: Optional[List[str]] = None
    ) -> Optional[List[str]]:
        """Safely parse callback data with validation

        Args:
            callback_data: Raw callback data string
            expected_parts: Minimum number of parts expected after split by '_'
            part_types: Optional list of validation types for each part (e.g., ['str', 'int', 'int'])

        Returns:
            List of validated parts or None if validation fails

        Example:
            # Parse "artist_123" expecting ['artist', '123']
            parts = InputValidator.parse_callback_safe(callback.data, 2, ['str', 'int'])
            if parts:
                action, artist_id = parts[0], int(parts[1])

        SECURITY FIX #5: Prevents IndexError from unsafe callback parsing
        """
        if not callback_data:
            logger.warning("Empty callback data")
            return None

        # Validate callback format
        validated = cls.validate_callback_data(callback_data)
        if not validated:
            logger.warning(f"Invalid callback data format: {callback_data[:20]}")
            return None

        # Split and validate part count
        parts = validated.split("_")
        if len(parts) < expected_parts:
            logger.warning(
                f"Callback has {len(parts)} parts, expected at least {expected_parts}: {callback_data}"
            )
            return None

        # Validate part types if specified
        if part_types:
            for i, expected_type in enumerate(part_types):
                if i >= len(parts):
                    break

                part = parts[i]

                if expected_type == 'int':
                    if not part.isdigit():
                        logger.warning(f"Part {i} should be int but got: {part}")
                        return None
                elif expected_type == 'str':
                    if not part or not part.replace('_', '').isalnum():
                        logger.warning(f"Part {i} should be str but got invalid: {part}")
                        return None

        return parts

    @classmethod
    def extract_id_from_callback(cls, callback_data: str, prefix: str) -> Optional[int]:
        """
        VALIDATION FIX #13: Safely extract integer ID from callback data.

        Handles common patterns like:
        - "prefix_123" -> 123
        - "some_prefix_456" -> 456
        - "mod_approve_789" -> 789

        Args:
            callback_data: Raw callback data string
            prefix: The prefix to remove (e.g., "mod_approve_", "page_")

        Returns:
            Integer ID or None if extraction/validation fails

        Example:
            id = InputValidator.extract_id_from_callback(callback.data, "mod_approve_")
            if id is None:
                await callback.answer("Invalid data")
                return
        """
        if not callback_data or not prefix:
            return None

        try:
            # Remove prefix and get the ID part
            if callback_data.startswith(prefix):
                id_str = callback_data[len(prefix):]
            else:
                # Try to find ID at the end after splitting
                parts = callback_data.split("_")
                id_str = parts[-1] if parts else ""

            # Validate it's a positive integer
            if id_str.isdigit() and len(id_str) <= 10:
                return int(id_str)

        except (ValueError, IndexError, AttributeError) as e:
            logger.warning(f"Failed to extract ID from callback '{callback_data}' with prefix '{prefix}': {e}")

        return None

    @classmethod
    def extract_page_from_callback(cls, callback_data: str) -> Optional[int]:
        """
        VALIDATION FIX #13: Safely extract page number from callback data.

        Handles patterns like:
        - "artists_page_3" -> 3
        - "partner_payments:5" -> 5
        - "page_10" -> 10

        Returns:
            Page number (1-based) or None if invalid
        """
        if not callback_data:
            return None

        try:
            # Try colon separator first (partner_payments:5)
            if ":" in callback_data:
                parts = callback_data.split(":")
                page_str = parts[-1]
            # Then try underscore (artists_page_3)
            elif "_page_" in callback_data:
                page_str = callback_data.split("_page_")[-1]
            # Finally try last part after underscore
            else:
                parts = callback_data.split("_")
                page_str = parts[-1]

            if page_str.isdigit():
                page = int(page_str)
                if 1 <= page <= 10000:  # Reasonable page limit
                    return page

        except (ValueError, IndexError, AttributeError) as e:
            logger.warning(f"Failed to extract page from callback '{callback_data}': {e}")

        return None


# Convenience decorator for input validation
def validate_input(**validators):
    """
    Decorator to validate handler inputs

    Usage:
    @validate_input(user_id='telegram_id', text='message_text')
    async def handler(message: Message):
        ...
    """
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # Extract message or callback query from args
            message_or_query = args[0] if args else None

            if message_or_query:
                # Validate specified fields
                for field, validator_name in validators.items():
                    value = getattr(message_or_query, field, None)
                    if value and hasattr(InputValidator, f'validate_{validator_name}'):
                        validator_func = getattr(InputValidator, f'validate_{validator_name}')
                        validated = validator_func(value)
                        if validated is None:
                            logger.warning(f"Validation failed for {field}: {value}")
                            return None

            return await func(*args, **kwargs)

        return wrapper
    return decorator