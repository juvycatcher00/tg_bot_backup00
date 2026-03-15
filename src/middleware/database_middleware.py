#!/usr/bin/env python3
"""
Database Middleware for Dependency Injection.

ARCHITECTURE FIX: Decouples handlers from direct database imports.

Instead of:
    from database_postgresql_pgbouncer import get_database
    db = await get_database()

Handlers can now use:
    async def my_handler(message: Message, db: DatabasePgBouncer):
        user = await db.get_user(message.from_user.id)

Or from data dict:
    async def my_handler(message: Message, **data):
        db = data['db']
        user = await db.get_user(message.from_user.id)
"""

import logging
from typing import Any, Dict, Callable, Awaitable, Optional, TYPE_CHECKING

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

if TYPE_CHECKING:
    from database_postgresql_pgbouncer import DatabasePgBouncer

logger = logging.getLogger(__name__)

# Global database instance holder
_db_instance: Optional['DatabasePgBouncer'] = None


def set_database_instance(db: 'DatabasePgBouncer') -> None:
    """
    Set the global database instance for middleware injection.

    Should be called once during bot initialization:
        db = await get_database()
        set_database_instance(db)
    """
    global _db_instance
    _db_instance = db
    logger.info("Database instance set for middleware injection")


def get_database_instance() -> Optional['DatabasePgBouncer']:
    """Get the database instance (for use in middleware)."""
    return _db_instance


class DatabaseMiddleware(BaseMiddleware):
    """
    Middleware that injects database instance into handler data.

    This enables dependency injection pattern for handlers,
    making them more testable and loosely coupled.

    Usage:
        # In bot setup:
        dp.message.middleware(DatabaseMiddleware())
        dp.callback_query.middleware(DatabaseMiddleware())

        # In handlers:
        async def my_handler(message: Message, db: DatabasePgBouncer):
            user = await db.get_user(message.from_user.id)
    """

    def __init__(self, db: 'DatabasePgBouncer' = None):
        """
        Initialize middleware.

        Args:
            db: Optional database instance. If not provided, uses global instance.
        """
        super().__init__()
        self._db = db

    @property
    def db(self) -> Optional['DatabasePgBouncer']:
        """Get database instance (local or global)."""
        return self._db or _db_instance

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        """Inject database into handler data."""
        db = self.db

        if db is None:
            # Lazy import as fallback
            try:
                from database_postgresql_pgbouncer import get_database
                db = await get_database()
            except Exception as e:
                logger.error(f"Failed to get database: {e}")
                raise

        # Inject database instance
        data['db'] = db

        # Also inject repositories for convenient access
        data['users'] = db.users
        data['payments'] = db.payments
        data['subscriptions'] = db.subscriptions
        data['promocodes'] = db.promocodes
        data['artists_producers'] = db.artists_producers
        data['favorites'] = db.favorites
        data['limits'] = db.limits
        data['admins'] = db.admins
        data['partners'] = db.partners

        return await handler(event, data)


# Convenience function for handlers that still need direct access
async def get_db() -> 'DatabasePgBouncer':
    """
    Get database instance.

    Prefer using dependency injection via middleware instead:
        async def handler(message: Message, db: DatabasePgBouncer):
            ...

    This function is for cases where DI is not available.
    """
    db = get_database_instance()
    if db is not None:
        return db

    # Fallback to traditional import
    from database_postgresql_pgbouncer import get_database
    return await get_database()
