"""
Retry Utilities for External Service Calls.

RELIABILITY FIX: Provides robust retry logic with exponential backoff
for external service calls (HTTP APIs, Telegram bot messages, etc.).

Features:
- Exponential backoff with jitter
- Configurable retry count and delays
- Exception-specific retry decisions
- Async-first design
- Detailed logging
"""

import asyncio
import logging
import random
from functools import wraps
from typing import (
    Any,
    Callable,
    Optional,
    Sequence,
    Type,
    TypeVar,
    Union
)

import aiohttp
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError
)

logger = logging.getLogger(__name__)

T = TypeVar('T')


# =============================================================================
# RETRY CONFIGURATION
# =============================================================================

class RetryConfig:
    """Configuration for retry behavior."""

    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 30.0,
        exponential_base: float = 2.0,
        jitter: bool = True
    ):
        """
        Initialize retry configuration.

        Args:
            max_attempts: Maximum number of attempts (including first try)
            base_delay: Initial delay between retries in seconds
            max_delay: Maximum delay cap in seconds
            exponential_base: Base for exponential backoff
            jitter: Add random jitter to prevent thundering herd
        """
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter

    def calculate_delay(self, attempt: int) -> float:
        """
        Calculate delay for given attempt number.

        Args:
            attempt: Current attempt number (0-indexed)

        Returns:
            Delay in seconds
        """
        delay = self.base_delay * (self.exponential_base ** attempt)
        delay = min(delay, self.max_delay)

        if self.jitter:
            # Add up to 25% jitter
            jitter_range = delay * 0.25
            delay += random.uniform(-jitter_range, jitter_range)

        return max(0.1, delay)  # Minimum 100ms


# Default configurations
DEFAULT_CONFIG = RetryConfig(max_attempts=3, base_delay=1.0)
AGGRESSIVE_CONFIG = RetryConfig(max_attempts=5, base_delay=0.5, max_delay=60.0)
CONSERVATIVE_CONFIG = RetryConfig(max_attempts=2, base_delay=2.0)


# =============================================================================
# RETRYABLE EXCEPTIONS
# =============================================================================

# HTTP exceptions that warrant retry
HTTP_RETRYABLE_EXCEPTIONS: tuple = (
    aiohttp.ClientConnectorError,
    aiohttp.ServerConnectionError,
    aiohttp.ServerDisconnectedError,
    aiohttp.ServerTimeoutError,
    asyncio.TimeoutError,
    ConnectionResetError,
    ConnectionRefusedError,
    ConnectionError,
)

# Telegram exceptions that warrant retry
TELEGRAM_RETRYABLE_EXCEPTIONS: tuple = (
    TelegramNetworkError,
    TelegramServerError,
    TelegramRetryAfter,
)

# All retryable exceptions
ALL_RETRYABLE_EXCEPTIONS = HTTP_RETRYABLE_EXCEPTIONS + TELEGRAM_RETRYABLE_EXCEPTIONS


def is_retryable_exception(exc: Exception) -> bool:
    """
    Check if exception is retryable.

    Args:
        exc: Exception to check

    Returns:
        True if should retry
    """
    # Direct instance check
    if isinstance(exc, ALL_RETRYABLE_EXCEPTIONS):
        return True

    # Check for HTTP status codes that warrant retry
    if isinstance(exc, aiohttp.ClientResponseError):
        # 429 Too Many Requests, 5xx Server Errors
        return exc.status == 429 or exc.status >= 500

    # TelegramRetryAfter needs special handling
    if isinstance(exc, TelegramRetryAfter):
        return True

    return False


def get_retry_delay_from_exception(exc: Exception, default: float) -> float:
    """
    Get retry delay from exception (e.g., Retry-After header).

    Args:
        exc: Exception that occurred
        default: Default delay if not specified

    Returns:
        Delay in seconds
    """
    if isinstance(exc, TelegramRetryAfter):
        return exc.retry_after

    return default


# =============================================================================
# RETRY DECORATOR
# =============================================================================

def with_retry(
    config: Optional[RetryConfig] = None,
    retryable_exceptions: Optional[Sequence[Type[Exception]]] = None,
    on_retry: Optional[Callable[[Exception, int], None]] = None
):
    """
    Decorator to add retry logic to async functions.

    Args:
        config: Retry configuration (uses DEFAULT_CONFIG if not provided)
        retryable_exceptions: Exceptions that trigger retry
        on_retry: Callback called on each retry (exception, attempt)

    Returns:
        Decorated function
    """
    if config is None:
        config = DEFAULT_CONFIG

    if retryable_exceptions is None:
        retryable_exceptions = ALL_RETRYABLE_EXCEPTIONS

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            last_exception = None

            for attempt in range(config.max_attempts):
                try:
                    return await func(*args, **kwargs)

                except Exception as exc:
                    last_exception = exc

                    # Check if retryable
                    if not isinstance(exc, tuple(retryable_exceptions)) and not is_retryable_exception(exc):
                        logger.warning(f"{func.__name__}: Non-retryable exception: {type(exc).__name__}")
                        raise

                    # Check if more attempts available
                    if attempt >= config.max_attempts - 1:
                        logger.error(
                            f"{func.__name__}: All {config.max_attempts} attempts failed. "
                            f"Last error: {exc}"
                        )
                        raise

                    # Calculate delay
                    delay = get_retry_delay_from_exception(exc, config.calculate_delay(attempt))

                    logger.warning(
                        f"{func.__name__}: Attempt {attempt + 1}/{config.max_attempts} failed "
                        f"({type(exc).__name__}: {exc}). Retrying in {delay:.2f}s..."
                    )

                    # Call retry callback if provided
                    if on_retry:
                        try:
                            on_retry(exc, attempt)
                        except Exception as callback_exc:
                            logger.warning(f"Retry callback error: {callback_exc}")

                    await asyncio.sleep(delay)

            # Should not reach here, but just in case
            raise last_exception

        return wrapper
    return decorator


# =============================================================================
# RETRY CONTEXT MANAGER
# =============================================================================

class RetryContext:
    """
    Context manager for retry logic.

    Usage:
        async with RetryContext(config) as ctx:
            for attempt in ctx:
                try:
                    result = await some_operation()
                    break
                except SomeException as e:
                    if not ctx.should_retry(e):
                        raise
    """

    def __init__(self, config: Optional[RetryConfig] = None):
        self.config = config or DEFAULT_CONFIG
        self.attempt = 0
        self.last_exception = None

    def __iter__(self):
        self.attempt = 0
        return self

    def __next__(self) -> int:
        if self.attempt >= self.config.max_attempts:
            if self.last_exception:
                raise self.last_exception
            raise StopIteration

        current = self.attempt
        self.attempt += 1
        return current

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return False

    def should_retry(self, exc: Exception) -> bool:
        """Check if should retry and handle delay."""
        self.last_exception = exc

        if not is_retryable_exception(exc):
            return False

        if self.attempt >= self.config.max_attempts:
            return False

        return True

    async def wait_before_retry(self, exc: Optional[Exception] = None):
        """Wait before next retry attempt."""
        delay = self.config.calculate_delay(self.attempt - 1)
        if exc:
            delay = get_retry_delay_from_exception(exc, delay)

        logger.info(f"Waiting {delay:.2f}s before retry attempt {self.attempt + 1}")
        await asyncio.sleep(delay)


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

async def retry_async(
    func: Callable[..., T],
    *args,
    config: Optional[RetryConfig] = None,
    **kwargs
) -> T:
    """
    Execute async function with retry logic.

    Args:
        func: Async function to execute
        *args: Positional arguments
        config: Retry configuration
        **kwargs: Keyword arguments

    Returns:
        Function result
    """
    cfg = config or DEFAULT_CONFIG

    @with_retry(config=cfg)
    async def wrapper():
        return await func(*args, **kwargs)

    return await wrapper()


async def retry_http_request(
    session: aiohttp.ClientSession,
    method: str,
    url: str,
    config: Optional[RetryConfig] = None,
    **kwargs
) -> aiohttp.ClientResponse:
    """
    Execute HTTP request with retry logic.

    Args:
        session: aiohttp ClientSession
        method: HTTP method (GET, POST, etc.)
        url: Request URL
        config: Retry configuration
        **kwargs: Additional request arguments

    Returns:
        aiohttp ClientResponse
    """
    cfg = config or DEFAULT_CONFIG

    @with_retry(config=cfg, retryable_exceptions=HTTP_RETRYABLE_EXCEPTIONS)
    async def make_request():
        async with session.request(method, url, **kwargs) as response:
            # Raise for 5xx errors to trigger retry
            if response.status >= 500:
                raise aiohttp.ClientResponseError(
                    response.request_info,
                    response.history,
                    status=response.status,
                    message=f"Server error: {response.status}"
                )
            return response

    return await make_request()


async def retry_telegram_send(
    send_func: Callable[..., T],
    *args,
    config: Optional[RetryConfig] = None,
    **kwargs
) -> T:
    """
    Execute Telegram bot send operation with retry logic.

    Args:
        send_func: Bot send function (e.g., bot.send_message)
        *args: Positional arguments
        config: Retry configuration
        **kwargs: Keyword arguments

    Returns:
        Function result (usually Message)
    """
    cfg = config or RetryConfig(max_attempts=3, base_delay=1.0, max_delay=10.0)

    @with_retry(config=cfg, retryable_exceptions=TELEGRAM_RETRYABLE_EXCEPTIONS)
    async def send():
        return await send_func(*args, **kwargs)

    return await send()
