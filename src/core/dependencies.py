#!/usr/bin/env python3
"""
Dependency injection utilities for handlers.

ARCHITECTURE FIX: Provides clean dependency access without tight coupling.

This module provides utilities for accessing dependencies in handlers
without creating tight coupling to specific implementations.

Usage in handlers:
    # Option 1: Parameter injection (recommended)
    async def my_handler(message: Message, db: DatabasePgBouncer):
        user = await db.get_user(message.from_user.id)

    # Option 2: From data dict
    async def my_handler(message: Message, **data):
        db = get_db_from_data(data)
        user = await db.get_user(message.from_user.id)

    # Option 3: Async getter (for legacy code migration)
    async def my_handler(message: Message):
        db = await get_db()
        user = await db.get_user(message.from_user.id)
"""

from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from database_postgresql_pgbouncer import DatabasePgBouncer


def get_db_from_data(data: Dict[str, Any]) -> 'DatabasePgBouncer':
    """
    Get database from handler data dict.

    Args:
        data: Handler data dictionary (injected by middleware)

    Returns:
        DatabasePgBouncer instance

    Raises:
        KeyError: If db not found in data (middleware not configured)

    Example:
        async def handler(message: Message, **data):
            db = get_db_from_data(data)
            user = await db.get_user(message.from_user.id)
    """
    db = data.get('db')
    if db is None:
        raise KeyError(
            "Database not found in handler data. "
            "Ensure DatabaseMiddleware is registered before this handler."
        )
    return db


def get_user_from_data(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Get prefetched user from handler data.

    Args:
        data: Handler data dictionary

    Returns:
        User dict or None if not prefetched
    """
    return data.get('user')


def get_user_lang(data: Dict[str, Any], default: str = 'ru') -> str:
    """
    Get user language from handler data.

    Args:
        data: Handler data dictionary
        default: Default language if not found

    Returns:
        Language code ('ru' or 'en')
    """
    return data.get('user_lang', default)


async def get_db() -> 'DatabasePgBouncer':
    """
    Get database instance asynchronously.

    This is a convenience function for migration from direct imports.
    Prefer using dependency injection via middleware instead.

    Returns:
        DatabasePgBouncer instance

    Example:
        # Legacy (still works):
        from src.core.dependencies import get_db
        db = await get_db()

        # Preferred:
        async def handler(message: Message, db: DatabasePgBouncer):
            ...
    """
    from src.middleware.database_middleware import get_db as _get_db
    return await _get_db()


# Re-export for convenience
__all__ = [
    'get_db_from_data',
    'get_user_from_data',
    'get_user_lang',
    'get_db',
]
