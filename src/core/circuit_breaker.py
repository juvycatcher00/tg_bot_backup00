#!/usr/bin/env python3
"""
Circuit Breaker Pattern Implementation

FIX #20: Prevents cascading failures when external services are unavailable.
Implements the three states: CLOSED (normal), OPEN (failing), HALF_OPEN (testing).

Usage:
    from src.core.circuit_breaker import circuit_breaker, CircuitBreaker

    # As decorator
    @circuit_breaker(name="payment_api", failure_threshold=5, recovery_timeout=60)
    async def call_payment_api():
        ...

    # As context manager
    async with CircuitBreaker("crypto_api") as cb:
        if cb.can_execute():
            result = await make_request()
            cb.record_success()
        else:
            raise CircuitOpenError("Service unavailable")
"""

import asyncio
import time
from enum import Enum
from typing import Dict, Optional, Callable, Any
from functools import wraps
from dataclasses import dataclass, field
from logger import get_logger

logger = get_logger("circuit_breaker")


class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"      # Normal operation, requests pass through
    OPEN = "open"          # Failing, requests are blocked
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitOpenError(Exception):
    """Raised when circuit is open and request is blocked"""
    def __init__(self, service_name: str, retry_after: float = 0):
        self.service_name = service_name
        self.retry_after = retry_after
        super().__init__(f"Circuit open for {service_name}, retry after {retry_after:.1f}s")


@dataclass
class CircuitBreakerState:
    """State holder for a single circuit breaker"""
    name: str
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0
    last_success_time: float = 0

    # Configuration
    failure_threshold: int = 5  # Failures before opening
    success_threshold: int = 2  # Successes in half-open before closing
    recovery_timeout: float = 60.0  # Seconds before trying half-open

    # Statistics
    total_calls: int = 0
    total_failures: int = 0
    total_blocked: int = 0


class CircuitBreakerRegistry:
    """Global registry for all circuit breakers"""

    _instance: Optional['CircuitBreakerRegistry'] = None
    _lock: asyncio.Lock = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._breakers: Dict[str, CircuitBreakerState] = {}
            cls._instance._lock = asyncio.Lock()
        return cls._instance

    def get_or_create(
        self,
        name: str,
        failure_threshold: int = 5,
        success_threshold: int = 2,
        recovery_timeout: float = 60.0
    ) -> CircuitBreakerState:
        """Get or create a circuit breaker by name"""
        if name not in self._breakers:
            self._breakers[name] = CircuitBreakerState(
                name=name,
                failure_threshold=failure_threshold,
                success_threshold=success_threshold,
                recovery_timeout=recovery_timeout
            )
        return self._breakers[name]

    def get_all_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for all circuit breakers"""
        return {
            name: {
                'state': cb.state.value,
                'failure_count': cb.failure_count,
                'success_count': cb.success_count,
                'total_calls': cb.total_calls,
                'total_failures': cb.total_failures,
                'total_blocked': cb.total_blocked
            }
            for name, cb in self._breakers.items()
        }

    def reset(self, name: str):
        """Reset a circuit breaker to closed state"""
        if name in self._breakers:
            cb = self._breakers[name]
            cb.state = CircuitState.CLOSED
            cb.failure_count = 0
            cb.success_count = 0
            logger.info(f"Circuit breaker '{name}' manually reset")


# Global registry instance
_registry = CircuitBreakerRegistry()


class CircuitBreaker:
    """
    Circuit breaker for protecting against cascading failures.

    FIX #20: Use this for all external service calls (payment APIs, etc.)
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        success_threshold: int = 2,
        recovery_timeout: float = 60.0
    ):
        self.cb = _registry.get_or_create(
            name,
            failure_threshold,
            success_threshold,
            recovery_timeout
        )

    def can_execute(self) -> bool:
        """Check if request can be executed"""
        current_time = time.time()

        if self.cb.state == CircuitState.CLOSED:
            return True

        if self.cb.state == CircuitState.OPEN:
            # Check if recovery timeout has passed
            time_since_failure = current_time - self.cb.last_failure_time
            if time_since_failure >= self.cb.recovery_timeout:
                # Transition to half-open
                self.cb.state = CircuitState.HALF_OPEN
                self.cb.success_count = 0
                logger.info(f"Circuit '{self.cb.name}' transitioning to HALF_OPEN after {time_since_failure:.1f}s")
                return True
            return False

        if self.cb.state == CircuitState.HALF_OPEN:
            # Allow limited requests in half-open state
            return True

        return False

    def record_success(self):
        """Record a successful call"""
        self.cb.total_calls += 1
        self.cb.last_success_time = time.time()

        if self.cb.state == CircuitState.HALF_OPEN:
            self.cb.success_count += 1
            if self.cb.success_count >= self.cb.success_threshold:
                # Transition to closed
                self.cb.state = CircuitState.CLOSED
                self.cb.failure_count = 0
                logger.info(f"Circuit '{self.cb.name}' CLOSED after {self.cb.success_count} successes")

        elif self.cb.state == CircuitState.CLOSED:
            # Reset failure count on success
            self.cb.failure_count = 0

    def record_failure(self, error: Optional[Exception] = None):
        """Record a failed call"""
        self.cb.total_calls += 1
        self.cb.total_failures += 1
        self.cb.failure_count += 1
        self.cb.last_failure_time = time.time()

        if self.cb.state == CircuitState.HALF_OPEN:
            # Any failure in half-open immediately opens circuit
            self.cb.state = CircuitState.OPEN
            logger.warning(f"Circuit '{self.cb.name}' OPENED from HALF_OPEN due to failure: {error}")

        elif self.cb.state == CircuitState.CLOSED:
            if self.cb.failure_count >= self.cb.failure_threshold:
                self.cb.state = CircuitState.OPEN
                logger.warning(
                    f"Circuit '{self.cb.name}' OPENED after {self.cb.failure_count} failures. "
                    f"Will retry in {self.cb.recovery_timeout}s"
                )

    def record_blocked(self):
        """Record a blocked request (circuit open)"""
        self.cb.total_blocked += 1

    def get_retry_after(self) -> float:
        """Get seconds until circuit might close"""
        if self.cb.state != CircuitState.OPEN:
            return 0
        elapsed = time.time() - self.cb.last_failure_time
        return max(0, self.cb.recovery_timeout - elapsed)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.record_failure(exc_val)
        return False  # Don't suppress exceptions


def circuit_breaker(
    name: str,
    failure_threshold: int = 5,
    success_threshold: int = 2,
    recovery_timeout: float = 60.0,
    fallback: Optional[Callable] = None
):
    """
    Decorator to wrap async functions with circuit breaker protection.

    FIX #20: Apply to all external API calls.

    Args:
        name: Unique name for this circuit
        failure_threshold: Number of failures before opening circuit
        success_threshold: Number of successes in half-open before closing
        recovery_timeout: Seconds before attempting recovery
        fallback: Optional function to call when circuit is open

    Example:
        @circuit_breaker(name="cryptobot_api", failure_threshold=3, recovery_timeout=30)
        async def check_invoice(invoice_id: int):
            async with aiohttp.ClientSession() as session:
                return await session.get(...)
    """
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            cb = CircuitBreaker(name, failure_threshold, success_threshold, recovery_timeout)

            if not cb.can_execute():
                cb.record_blocked()
                retry_after = cb.get_retry_after()
                logger.warning(f"Circuit '{name}' is OPEN, blocking call to {func.__name__}")

                if fallback:
                    return await fallback(*args, **kwargs) if asyncio.iscoroutinefunction(fallback) else fallback(*args, **kwargs)

                raise CircuitOpenError(name, retry_after)

            try:
                result = await func(*args, **kwargs)
                cb.record_success()
                return result
            except Exception as e:
                cb.record_failure(e)
                raise

        return wrapper
    return decorator


def get_circuit_stats() -> Dict[str, Dict[str, Any]]:
    """Get statistics for all circuit breakers"""
    return _registry.get_all_stats()


def reset_circuit(name: str):
    """Reset a specific circuit breaker"""
    _registry.reset(name)


# Pre-configured circuit breakers for common services
PAYMENT_CIRCUIT_CONFIG = {
    'failure_threshold': 3,
    'success_threshold': 2,
    'recovery_timeout': 30.0  # 30 seconds
}

API_CIRCUIT_CONFIG = {
    'failure_threshold': 5,
    'success_threshold': 3,
    'recovery_timeout': 60.0  # 1 minute
}
