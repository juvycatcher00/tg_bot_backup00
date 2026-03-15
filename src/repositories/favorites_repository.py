"""
Favorites repository for user favorites database operations.
"""

from typing import Any, Dict, List

from src.repositories.base import BaseRepository


class FavoritesRepository(BaseRepository):
    """Repository for user favorites database operations."""

    async def add_artist(self, user_id: int, artist_id: int) -> bool:
        """Add artist to user's favorites."""
        return await self._db.add_favorite_artist(user_id, artist_id)

    async def add_producer(self, user_id: int, producer_id: int) -> bool:
        """Add producer to user's favorites."""
        return await self._db.add_favorite_producer(user_id, producer_id)

    async def remove_artist(self, user_id: int, artist_id: int) -> bool:
        """Remove artist from user's favorites."""
        return await self._db.remove_favorite_artist(user_id, artist_id)

    async def remove_producer(self, user_id: int, producer_id: int) -> bool:
        """Remove producer from user's favorites."""
        return await self._db.remove_favorite_producer(user_id, producer_id)

    async def get_artists(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's favorite artists."""
        return await self._db.get_favorite_artists(user_id)

    async def get_producers(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's favorite producers."""
        return await self._db.get_favorite_producers(user_id)

    async def is_artist_favorite(self, user_id: int, artist_id: int) -> bool:
        """Check if artist is in user's favorites."""
        return await self._db.is_favorite_artist(user_id, artist_id)

    async def is_producer_favorite(self, user_id: int, producer_id: int) -> bool:
        """Check if producer is in user's favorites."""
        return await self._db.is_favorite_producer(user_id, producer_id)
