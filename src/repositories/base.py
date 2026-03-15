"""
Base repository class with common database operations.
"""

import logging
from typing import Any, Dict, List, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from database_postgresql_pgbouncer import DatabasePgBouncer

logger = logging.getLogger(__name__)


def safe_dict(record) -> Optional[Dict[str, Any]]:
    """Convert asyncpg Record to dict safely."""
    if record is None:
        return None
    return dict(record)


class BaseRepository:
    """
    Base class for all repositories.

    Provides common database operations and connection management.
    All domain-specific repositories should inherit from this class.
    """

    def __init__(self, db: 'DatabasePgBouncer'):
        """
        Initialize repository with database connection.

        Args:
            db: DatabasePgBouncer instance for connection management
        """
        self._db = db
        self._logger = logging.getLogger(self.__class__.__name__)

    @property
    def db(self) -> 'DatabasePgBouncer':
        """Access to the database instance."""
        return self._db

    async def execute(self, query: str, *args, **kwargs) -> str:
        """Execute a query without returning results."""
        return await self._db.execute(query, *args, **kwargs)

    async def fetch(self, query: str, *args, **kwargs) -> List[Dict[str, Any]]:
        """Fetch multiple rows as list of dicts."""
        records = await self._db.fetch(query, *args, **kwargs)
        return [safe_dict(r) for r in records] if records else []

    async def fetchrow(self, query: str, *args, **kwargs) -> Optional[Dict[str, Any]]:
        """Fetch a single row as dict."""
        record = await self._db.fetchrow(query, *args, **kwargs)
        return safe_dict(record)

    async def fetchval(self, query: str, *args, **kwargs) -> Any:
        """Fetch a single value."""
        return await self._db.fetchval(query, *args, **kwargs)

    async def get_connection(self):
        """Get a connection from the pool."""
        return await self._db.get_connection()

    async def release_connection(self, conn):
        """Release a connection back to the pool."""
        await self._db.release_connection(conn)
