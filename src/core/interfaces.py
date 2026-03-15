#!/usr/bin/env python3
"""
Abstract interfaces (Protocols) for Dependency Inversion Principle.

SOLID FIX: These protocols define abstractions that handlers and services
depend on instead of concrete implementations.

Usage:
    # Instead of:
    from database_postgresql_pgbouncer import DatabasePgBouncer
    def my_handler(db: DatabasePgBouncer): ...

    # Use:
    from src.core.interfaces import IUserRepository
    def my_handler(users: IUserRepository): ...

This allows:
- Dependency injection
- Easy mocking for tests
- Swapping implementations without changing handlers
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Protocol, runtime_checkable
from datetime import datetime


# =============================================================================
# DATABASE ABSTRACTIONS
# =============================================================================

@runtime_checkable
class IDatabase(Protocol):
    """Abstract database interface."""

    async def execute(self, query: str, *args) -> str: ...
    async def fetch(self, query: str, *args) -> List[Dict[str, Any]]: ...
    async def fetchrow(self, query: str, *args) -> Optional[Dict[str, Any]]: ...
    async def fetchval(self, query: str, *args) -> Any: ...


# =============================================================================
# REPOSITORY ABSTRACTIONS
# =============================================================================

@runtime_checkable
class IUserRepository(Protocol):
    """Abstract user repository interface."""

    async def get_by_telegram_id(self, telegram_id: int) -> Optional[Dict[str, Any]]: ...
    async def get_by_id(self, user_id: int) -> Optional[Dict[str, Any]]: ...
    async def create(self, telegram_id: int, **kwargs) -> int: ...
    async def update(self, telegram_id: int, **kwargs) -> bool: ...


@runtime_checkable
class IPaymentRepository(Protocol):
    """Abstract payment repository interface."""

    async def create(self, user_id: int, subscription_id: int, method: str, **kwargs) -> int: ...
    async def get_by_id(self, payment_id: int) -> Optional[Dict[str, Any]]: ...
    async def update_status(self, payment_id: int, status: str) -> bool: ...
    async def get_by_external_id(self, external_id: str) -> Optional[Dict[str, Any]]: ...


@runtime_checkable
class ISubscriptionRepository(Protocol):
    """Abstract subscription repository interface."""

    async def get_by_id(self, subscription_id: int) -> Optional[Dict[str, Any]]: ...
    async def get_all(self) -> List[Dict[str, Any]]: ...
    async def assign_to_user(self, telegram_id: int, subscription_id: int) -> bool: ...
    async def extend_user_subscription(self, telegram_id: int, days: int) -> bool: ...


# =============================================================================
# SERVICE ABSTRACTIONS
# =============================================================================

class IPaymentService(ABC):
    """
    Abstract payment service interface.

    SRP: Handles only payment-related business logic.
    DIP: Handlers depend on this abstraction, not concrete implementation.
    """

    @abstractmethod
    async def create_payment(
        self,
        user_id: int,
        subscription_id: int,
        method: str,
        promocode: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new payment."""
        pass

    @abstractmethod
    async def process_successful_payment(
        self,
        payment_id: int,
        activate_subscription: bool = True
    ) -> Dict[str, Any]:
        """Process a successful payment - activate subscription, send notifications."""
        pass

    @abstractmethod
    async def process_failed_payment(self, payment_id: int, reason: str = None) -> bool:
        """Process a failed payment."""
        pass

    @abstractmethod
    async def get_payment_status(self, payment_id: int) -> Dict[str, Any]:
        """Get current payment status with details."""
        pass

    @abstractmethod
    async def validate_payment(self, payment_id: int) -> tuple:
        """Validate payment can be processed. Returns (is_valid, error_message)."""
        pass


class ISubscriptionService(ABC):
    """
    Abstract subscription service interface.

    SRP: Handles only subscription-related business logic.
    """

    @abstractmethod
    async def get_available_subscriptions(self, user_id: int, lang: str = 'ru') -> List[Dict[str, Any]]:
        """Get subscriptions available for user."""
        pass

    @abstractmethod
    async def can_user_subscribe(self, user_id: int, subscription_id: int) -> tuple:
        """Check if user can subscribe. Returns (can_subscribe, reason)."""
        pass

    @abstractmethod
    async def activate_subscription(self, user_id: int, subscription_id: int) -> bool:
        """Activate subscription for user."""
        pass

    @abstractmethod
    async def extend_subscription(self, user_id: int, days: int) -> bool:
        """Extend user's current subscription."""
        pass

    @abstractmethod
    async def get_user_subscription_info(self, user_id: int) -> Dict[str, Any]:
        """Get user's current subscription info."""
        pass


class INotificationService(ABC):
    """
    Abstract notification service interface.

    SRP: Handles only sending notifications to users.
    """

    @abstractmethod
    async def send_payment_success(self, user_id: int, payment_info: Dict[str, Any]) -> bool:
        """Send payment success notification."""
        pass

    @abstractmethod
    async def send_payment_failed(self, user_id: int, reason: str = None) -> bool:
        """Send payment failed notification."""
        pass

    @abstractmethod
    async def send_subscription_expiring(self, user_id: int, days_left: int) -> bool:
        """Send subscription expiring notification."""
        pass

    @abstractmethod
    async def send_subscription_expired(self, user_id: int) -> bool:
        """Send subscription expired notification."""
        pass


class IPromocodeService(ABC):
    """
    Abstract promocode service interface.

    SRP: Handles only promocode validation and application.
    """

    @abstractmethod
    async def validate(self, code: str, user_id: int, subscription_id: int = None) -> tuple:
        """Validate promocode. Returns (is_valid, error_or_discount_info)."""
        pass

    @abstractmethod
    async def apply(self, code: str, user_id: int, subscription_id: int) -> Dict[str, Any]:
        """Apply promocode and return discount info."""
        pass

    @abstractmethod
    async def mark_used(self, code: str, user_id: int) -> bool:
        """Mark promocode as used by user."""
        pass


class ICacheService(ABC):
    """
    Abstract cache service interface.

    DIP: Services depend on this abstraction instead of concrete Redis/memory cache.
    """

    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache."""
        pass

    @abstractmethod
    async def set(self, key: str, value: Any, ttl: int = None) -> bool:
        """Set value in cache."""
        pass

    @abstractmethod
    async def delete(self, key: str) -> bool:
        """Delete value from cache."""
        pass

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if key exists in cache."""
        pass


class IConfigProvider(ABC):
    """
    Abstract configuration provider interface.

    DIP: Services depend on this abstraction instead of direct config import.
    """

    @abstractmethod
    def get(self, key: str, default: Any = None) -> Any:
        """Get configuration value."""
        pass

    @abstractmethod
    def get_required(self, key: str) -> Any:
        """Get required configuration value (raises if missing)."""
        pass


# =============================================================================
# SERVICE LOCATOR (for transitional period)
# =============================================================================

class ServiceContainer:
    """
    Simple service container for dependency injection.

    Usage:
        # Registration (at startup):
        container = ServiceContainer()
        container.register(IPaymentService, ConcretePaymentService(db, cache))

        # Resolution (in handlers):
        payment_service = container.resolve(IPaymentService)
    """

    _instance = None
    _services: Dict[type, Any] = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._services = {}
        return cls._instance

    def register(self, interface: type, implementation: Any) -> None:
        """Register a service implementation."""
        self._services[interface] = implementation

    def resolve(self, interface: type) -> Any:
        """Resolve a service by its interface."""
        if interface not in self._services:
            raise KeyError(f"Service {interface.__name__} not registered")
        return self._services[interface]

    def is_registered(self, interface: type) -> bool:
        """Check if service is registered."""
        return interface in self._services

    def clear(self) -> None:
        """Clear all registered services (for testing)."""
        self._services.clear()


# Global container instance
_container = ServiceContainer()


def get_container() -> ServiceContainer:
    """Get the global service container."""
    return _container


def register_service(interface: type, implementation: Any) -> None:
    """Register a service in the global container."""
    _container.register(interface, implementation)


def resolve_service(interface: type) -> Any:
    """Resolve a service from the global container."""
    return _container.resolve(interface)
