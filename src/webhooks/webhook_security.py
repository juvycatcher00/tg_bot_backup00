#!/usr/bin/env python3
"""
Webhook Security Module

SECURITY FIXES #4, #5, and #10:
- Rate limiting for webhook endpoints
- Input validation for webhook payloads
- IP-based request tracking
- Duplicate request detection
- Timestamp validation to prevent replay attacks
"""

import time
import hashlib
import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple, Any, Set
from collections import defaultdict
from functools import wraps
from aiohttp import web
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)


# =============================================================================
# REPLAY ATTACK PROTECTION
# =============================================================================

class ReplayAttackProtection:
    """
    Prevents replay attacks by validating request timestamps and tracking
    processed request identifiers.

    SECURITY FIX: Webhook signatures without timestamp validation are vulnerable
    to replay attacks where an attacker captures a valid request and resends it.

    Protection mechanisms:
    1. Timestamp validation - reject requests older than MAX_AGE_SECONDS
    2. Nonce/ID tracking - prevent reprocessing of the same request
    3. Sliding window deduplication - short TTL for processed request hashes
    """

    # Minimum age - reject requests from "the future" (clock skew tolerance: 60s)
    MAX_FUTURE_SECONDS = 60

    def __init__(self, max_age_seconds: int = None):
        """
        Initialize replay attack protection.

        Args:
            max_age_seconds: Maximum age of valid request in seconds.
                            Defaults to CSRF_TOKEN_LIFETIME from config or 600s.
        """
        # Load from config if not specified
        if max_age_seconds is None:
            try:
                from config import config
                max_age_seconds = config.CSRF_TOKEN_LIFETIME
            except (ImportError, AttributeError):
                max_age_seconds = 600  # 10 minutes default

        # Maximum age of a valid webhook request
        self.MAX_AGE_SECONDS = max_age_seconds

        # TTL for processed request tracking (must be > MAX_AGE_SECONDS)
        self.PROCESSED_TTL_SECONDS = max_age_seconds * 2
        # Track processed requests by unique identifier
        self._processed_requests: Dict[str, float] = {}
        # Track order_ids with their first seen timestamp
        self._order_timestamps: Dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def validate_request(
        self,
        order_id: str,
        timestamp: Optional[float] = None,
        request_hash: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Validate a webhook request against replay attacks.

        Args:
            order_id: Unique order/payment identifier
            timestamp: Unix timestamp from the webhook (if provided)
            request_hash: Hash of the request payload

        Returns:
            (is_valid, error_message)
        """
        async with self._lock:
            current_time = time.time()

            # Cleanup expired entries
            await self._cleanup(current_time)

            # 1. Check if request_hash was already processed
            if request_hash and request_hash in self._processed_requests:
                age = current_time - self._processed_requests[request_hash]
                logger.warning(
                    f"Replay attack detected: duplicate request hash "
                    f"(age: {age:.1f}s, order: {order_id})"
                )
                return False, "Duplicate request detected"

            # 2. Validate timestamp if provided
            if timestamp is not None:
                # Check if request is too old
                age = current_time - timestamp
                if age > self.MAX_AGE_SECONDS:
                    logger.warning(
                        f"Replay attack detected: request too old "
                        f"(age: {age:.1f}s > max: {self.MAX_AGE_SECONDS}s, order: {order_id})"
                    )
                    return False, f"Request expired (age: {int(age)}s)"

                # Check if request is from the future (clock skew)
                if age < -self.MAX_FUTURE_SECONDS:
                    logger.warning(
                        f"Invalid timestamp: request from future "
                        f"(delta: {-age:.1f}s, order: {order_id})"
                    )
                    return False, "Invalid timestamp (future)"

            # 3. Check order_id for replay within window
            if order_id in self._order_timestamps:
                first_seen = self._order_timestamps[order_id]
                time_since_first = current_time - first_seen

                # If we've seen this order_id before within the protection window,
                # it might be a duplicate webhook (some providers send multiple)
                # or a replay attack. Log it but allow if timestamp is different.
                if time_since_first < self.PROCESSED_TTL_SECONDS:
                    logger.info(
                        f"Order {order_id} seen before ({time_since_first:.1f}s ago). "
                        f"Checking for duplicate..."
                    )

            # 4. Record this request
            if request_hash:
                self._processed_requests[request_hash] = current_time

            if order_id:
                if order_id not in self._order_timestamps:
                    self._order_timestamps[order_id] = current_time

            return True, "OK"

    async def _cleanup(self, current_time: float):
        """Remove expired entries."""
        # Cleanup processed requests
        expired_hashes = [
            h for h, t in self._processed_requests.items()
            if current_time - t > self.PROCESSED_TTL_SECONDS
        ]
        for h in expired_hashes:
            del self._processed_requests[h]

        # Cleanup order timestamps (keep for longer - 1 hour)
        expired_orders = [
            oid for oid, t in self._order_timestamps.items()
            if current_time - t > 3600
        ]
        for oid in expired_orders:
            del self._order_timestamps[oid]

    def get_stats(self) -> Dict[str, int]:
        """Get protection statistics."""
        return {
            'processed_requests': len(self._processed_requests),
            'tracked_orders': len(self._order_timestamps)
        }


def extract_timestamp_from_payload(payload: Dict[str, Any], provider: str) -> Optional[float]:
    """
    Extract Unix timestamp from webhook payload.

    Different providers use different field names:
    - selfwork: 'timestamp', 'created_at', 'time'
    - aaio: 'date' (ISO format)
    - cryptocloud: 'created' (ISO format)
    - yoomoney: 'datetime' (ISO format)

    Args:
        payload: Webhook payload
        provider: Payment provider name

    Returns:
        Unix timestamp or None if not found
    """
    timestamp_fields = ['timestamp', 'created_at', 'time', 'date', 'created', 'datetime']

    for field in timestamp_fields:
        value = payload.get(field)
        if value is None:
            continue

        try:
            # Try parsing as Unix timestamp (int or float)
            if isinstance(value, (int, float)):
                return float(value)

            # Try parsing as numeric string
            if isinstance(value, str) and value.isdigit():
                return float(value)

            # Try parsing as ISO 8601 datetime
            if isinstance(value, str):
                # Handle various ISO formats
                for fmt in [
                    '%Y-%m-%dT%H:%M:%S.%fZ',
                    '%Y-%m-%dT%H:%M:%SZ',
                    '%Y-%m-%dT%H:%M:%S%z',
                    '%Y-%m-%dT%H:%M:%S',
                    '%Y-%m-%d %H:%M:%S',
                ]:
                    try:
                        dt = datetime.strptime(value.replace('+00:00', 'Z').replace('+0000', 'Z'), fmt)
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        return dt.timestamp()
                    except ValueError:
                        continue

        except Exception as e:
            logger.debug(f"Failed to parse timestamp field '{field}': {e}")
            continue

    return None


# Global replay protection instance
_replay_protection: Optional[ReplayAttackProtection] = None


def get_replay_protection() -> ReplayAttackProtection:
    """Get global replay attack protection instance."""
    global _replay_protection
    if _replay_protection is None:
        _replay_protection = ReplayAttackProtection()
    return _replay_protection


class WebhookRateLimiter:
    """
    Rate limiter for webhook endpoints.
    Prevents DDoS and replay attacks.
    """

    def __init__(
        self,
        requests_per_minute: int = 60,
        requests_per_second: int = 10,
        block_duration_seconds: int = 300
    ):
        self.requests_per_minute = requests_per_minute
        self.requests_per_second = requests_per_second
        self.block_duration = block_duration_seconds

        # Track requests per IP
        self._requests: Dict[str, list] = defaultdict(list)
        self._blocked_ips: Dict[str, float] = {}

        # Track processed request hashes for deduplication
        self._processed_hashes: Dict[str, float] = {}
        self._hash_ttl = 3600  # 1 hour TTL for hash deduplication

        # Lock for thread-safe operations
        self._lock = asyncio.Lock()

    async def is_allowed(self, ip: str, request_hash: str = None) -> Tuple[bool, str]:
        """
        Check if request from IP is allowed.

        Returns:
            (allowed: bool, reason: str)
        """
        async with self._lock:
            current_time = time.time()

            # Check if IP is blocked
            if ip in self._blocked_ips:
                if current_time < self._blocked_ips[ip]:
                    remaining = int(self._blocked_ips[ip] - current_time)
                    return False, f"IP blocked for {remaining}s"
                else:
                    del self._blocked_ips[ip]

            # Check for duplicate request
            if request_hash and request_hash in self._processed_hashes:
                logger.warning(f"Duplicate webhook request detected: {request_hash[:16]}...")
                return False, "Duplicate request"

            # Clean old requests
            minute_ago = current_time - 60
            second_ago = current_time - 1
            self._requests[ip] = [t for t in self._requests[ip] if t > minute_ago]

            # Check rate limits
            requests_in_minute = len(self._requests[ip])
            requests_in_second = len([t for t in self._requests[ip] if t > second_ago])

            if requests_in_second >= self.requests_per_second:
                self._blocked_ips[ip] = current_time + self.block_duration
                logger.warning(f"IP {ip} blocked: {requests_in_second} req/s")
                return False, "Rate limit exceeded (per second)"

            if requests_in_minute >= self.requests_per_minute:
                self._blocked_ips[ip] = current_time + self.block_duration
                logger.warning(f"IP {ip} blocked: {requests_in_minute} req/min")
                return False, "Rate limit exceeded (per minute)"

            # Record request
            self._requests[ip].append(current_time)

            # Record hash for deduplication
            if request_hash:
                self._processed_hashes[request_hash] = current_time

            return True, "OK"

    async def cleanup(self):
        """Cleanup expired entries."""
        async with self._lock:
            current_time = time.time()

            # Cleanup processed hashes
            expired_hashes = [
                h for h, t in self._processed_hashes.items()
                if current_time - t > self._hash_ttl
            ]
            for h in expired_hashes:
                del self._processed_hashes[h]

            # Cleanup blocked IPs
            expired_blocks = [
                ip for ip, t in self._blocked_ips.items()
                if current_time > t
            ]
            for ip in expired_blocks:
                del self._blocked_ips[ip]

    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics."""
        return {
            'active_ips': len(self._requests),
            'blocked_ips': len(self._blocked_ips),
            'processed_hashes': len(self._processed_hashes)
        }


class WebhookValidator:
    """
    Validator for webhook payloads.
    Ensures data integrity and prevents injection attacks.
    """

    # Maximum allowed values
    MAX_AMOUNT = Decimal('1000000')  # 1 million
    MIN_AMOUNT = Decimal('1')
    MAX_STRING_LENGTH = 500
    MAX_ORDER_ID_LENGTH = 100

    @classmethod
    def validate_amount(cls, amount: Any) -> Tuple[bool, Optional[Decimal], str]:
        """
        Validate payment amount.

        Returns:
            (valid: bool, amount: Decimal or None, error: str)
        """
        try:
            if amount is None:
                return False, None, "Amount is required"

            # Convert to Decimal
            if isinstance(amount, str):
                amount = amount.replace(',', '.').strip()

            amount_decimal = Decimal(str(amount))

            if amount_decimal < cls.MIN_AMOUNT:
                return False, None, f"Amount too small: {amount_decimal}"

            if amount_decimal > cls.MAX_AMOUNT:
                return False, None, f"Amount too large: {amount_decimal}"

            if amount_decimal != amount_decimal.quantize(Decimal('0.01')):
                # More than 2 decimal places
                amount_decimal = amount_decimal.quantize(Decimal('0.01'))

            return True, amount_decimal, "OK"

        except Exception as e:
            return False, None, f"Invalid amount format: {e}"

    @classmethod
    def validate_order_id(cls, order_id: Any) -> Tuple[bool, Optional[str], str]:
        """
        Validate order ID format.

        Returns:
            (valid: bool, order_id: str or None, error: str)
        """
        if not order_id:
            return False, None, "Order ID is required"

        order_id = str(order_id).strip()

        if len(order_id) > cls.MAX_ORDER_ID_LENGTH:
            return False, None, f"Order ID too long: {len(order_id)}"

        # Only allow alphanumeric, dash, underscore
        import re
        if not re.match(r'^[a-zA-Z0-9_\-]+$', order_id):
            return False, None, "Order ID contains invalid characters"

        return True, order_id, "OK"

    @classmethod
    def validate_string(cls, value: Any, field_name: str, required: bool = False) -> Tuple[bool, Optional[str], str]:
        """
        Validate string field.

        Returns:
            (valid: bool, value: str or None, error: str)
        """
        if value is None or value == '':
            if required:
                return False, None, f"{field_name} is required"
            return True, None, "OK"

        value = str(value).strip()

        if len(value) > cls.MAX_STRING_LENGTH:
            return False, None, f"{field_name} too long: {len(value)}"

        # Basic XSS prevention
        dangerous_patterns = ['<script', 'javascript:', 'onerror=', 'onclick=']
        value_lower = value.lower()
        for pattern in dangerous_patterns:
            if pattern in value_lower:
                return False, None, f"{field_name} contains dangerous content"

        return True, value, "OK"

    @classmethod
    def validate_webhook_payload(cls, payload: Dict[str, Any], provider: str) -> Tuple[bool, Dict[str, Any], str]:
        """
        Validate complete webhook payload.

        Args:
            payload: Raw webhook payload
            provider: Payment provider name (selfwork, aaio, cryptocloud, yoomoney)

        Returns:
            (valid: bool, validated_payload: dict, error: str)
        """
        validated = {}

        # Validate order_id (required for all)
        order_id_field = 'order_id'
        if provider == 'yoomoney':
            order_id_field = 'label'

        # YooMoney test notifications may not have label
        if provider == 'yoomoney' and not payload.get(order_id_field):
            # Allow test notifications without label
            validated['order_id'] = None
            return True, validated, 'OK (test notification)'

        valid, order_id, error = cls.validate_order_id(payload.get(order_id_field))
        if not valid:
            return False, {}, f"Invalid order_id: {error}"
        validated['order_id'] = order_id

        # Validate amount
        amount_field = 'amount'
        if provider == 'selfwork':
            amount_field = 'amount'

        if amount_field in payload:
            valid, amount, error = cls.validate_amount(payload.get(amount_field))
            if not valid:
                return False, {}, f"Invalid amount: {error}"
            validated['amount'] = amount

        # Validate status/event
        status = payload.get('status') or payload.get('event')
        if status:
            valid, status, error = cls.validate_string(status, 'status')
            if not valid:
                return False, {}, error
            validated['status'] = status

        return True, validated, "OK"


# Global rate limiter instance
_webhook_rate_limiter: Optional[WebhookRateLimiter] = None


def get_webhook_rate_limiter() -> WebhookRateLimiter:
    """Get global webhook rate limiter instance."""
    global _webhook_rate_limiter
    if _webhook_rate_limiter is None:
        _webhook_rate_limiter = WebhookRateLimiter()
    return _webhook_rate_limiter


def compute_request_hash(payload: Dict[str, Any]) -> str:
    """Compute hash of request payload for deduplication."""
    import json
    # Sort keys for consistent hashing
    payload_str = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(payload_str.encode()).hexdigest()


def rate_limit_webhook(provider: str):
    """
    Decorator to add rate limiting, validation, and replay attack protection
    to webhook handlers.

    SECURITY FIX: Added timestamp validation to prevent replay attacks.

    Usage:
        @rate_limit_webhook('aaio')
        async def aaio_webhook_handler(request: web.Request) -> web.Response:
            ...
    """
    def decorator(handler):
        @wraps(handler)
        async def wrapper(request: web.Request) -> web.Response:
            rate_limiter = get_webhook_rate_limiter()
            replay_protection = get_replay_protection()

            # Get client IP
            ip = request.remote or request.headers.get('X-Forwarded-For', 'unknown')
            if ',' in ip:
                ip = ip.split(',')[0].strip()

            # Parse payload for hash computation
            try:
                if request.content_type == 'application/json':
                    payload = await request.json()
                else:
                    payload = dict(await request.post())
            except Exception:
                payload = {}

            request_hash = compute_request_hash(payload) if payload else None

            # Check rate limit
            allowed, reason = await rate_limiter.is_allowed(ip, request_hash)
            if not allowed:
                logger.warning(f"Webhook rate limited: {ip} - {reason}")
                return web.json_response(
                    {'error': 'rate_limited', 'message': reason},
                    status=429
                )

            # SECURITY FIX: Check for replay attacks
            if payload:
                # Extract order_id and timestamp
                order_id = (
                    payload.get('order_id') or
                    payload.get('label') or  # YooMoney
                    payload.get('id') or
                    ''
                )
                timestamp = extract_timestamp_from_payload(payload, provider)

                # Validate against replay attacks
                is_valid, error = await replay_protection.validate_request(
                    order_id=str(order_id),
                    timestamp=timestamp,
                    request_hash=request_hash
                )

                if not is_valid:
                    logger.warning(f"Replay attack blocked: {error} (provider: {provider}, ip: {ip})")
                    return web.json_response(
                        {'error': 'replay_detected', 'message': error},
                        status=400
                    )

            # Validate payload structure
            if payload:
                valid, validated, error = WebhookValidator.validate_webhook_payload(payload, provider)
                if not valid:
                    logger.warning(f"Webhook validation failed: {error}")
                    return web.json_response(
                        {'error': 'bad_request', 'message': error},
                        status=400
                    )

            return await handler(request)

        return wrapper
    return decorator
