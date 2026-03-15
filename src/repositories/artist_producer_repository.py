"""
Artist and Producer repository for content-related database operations.
"""

from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository


class ArtistProducerRepository(BaseRepository):
    """Repository for artist and producer database operations."""

    # ==================== ARTISTS ====================

    async def get_all_artists(self) -> List[Dict[str, Any]]:
        """Get all active artists."""
        return await self._db.get_all_artists()

    async def get_artists(self) -> List[Dict[str, Any]]:
        """Get artists list."""
        return await self._db.get_artists()

    async def get_artists_by_category(self, category: str) -> List[Dict[str, Any]]:
        """Get artists by category."""
        return await self._db.get_artists_by_category(category)

    async def check_artist_access(
        self,
        user_id: int,
        artist_id: int
    ) -> Optional[Dict[str, Any]]:
        """Check if user has access to artist."""
        return await self._db.check_artist_access(user_id, artist_id)

    async def get_artists_with_access(
        self,
        user_id: int,
        category: str = None
    ) -> List[Dict[str, Any]]:
        """Get artists that user has access to."""
        return await self._db.get_artists_with_access(user_id, category)

    async def get_artist_by_id(self, artist_id: int) -> Optional[Dict[str, Any]]:
        """Get artist by ID."""
        return await self.fetchrow(
            "SELECT * FROM artists WHERE id = $1",
            artist_id
        )

    # ==================== PRODUCERS ====================

    async def get_all_producers(self) -> List[Dict[str, Any]]:
        """Get all active producers."""
        return await self._db.get_all_producers()

    async def get_producers(self) -> List[Dict[str, Any]]:
        """Get producers list."""
        return await self._db.get_producers()

    async def check_producer_access(
        self,
        user_id: int,
        producer_id: int
    ) -> Optional[Dict[str, Any]]:
        """Check if user has access to producer."""
        return await self._db.check_producer_access(user_id, producer_id)

    async def get_producers_with_access(self, user_id: int) -> List[Dict[str, Any]]:
        """Get producers that user has access to."""
        return await self._db.get_producers_with_access(user_id)

    async def get_producer_by_id(self, producer_id: int) -> Optional[Dict[str, Any]]:
        """Get producer by ID."""
        return await self.fetchrow(
            "SELECT * FROM producers WHERE id = $1",
            producer_id
        )
