"""
Promocode repository for promocode-related database operations.
"""

from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository


class PromocodeRepository(BaseRepository):
    """Repository for promocode-related database operations."""

    async def get_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        """Get promocode by code."""
        return await self._db.get_promocode(code)

    async def get_all(self) -> List[Dict[str, Any]]:
        """Get all promocodes."""
        return await self._db.get_all_promocodes()

    async def get_active(self) -> List[Dict[str, Any]]:
        """Get active promocodes."""
        return await self._db.get_active_promocodes()

    async def list_all(self) -> List[Dict[str, Any]]:
        """List all promocodes."""
        return await self._db.list_promocodes()

    async def is_valid(
        self,
        code: str,
        user_id: int,
        subscription_id: int = None
    ) -> tuple:
        """Check if promocode is valid for user."""
        return await self._db.is_promocode_valid(code, user_id, subscription_id)

    async def mark_used(self, user_id: int, promocode_id: int) -> bool:
        """Mark promocode as used by user."""
        return await self._db.mark_promocode_used(user_id, promocode_id)

    async def create(
        self,
        code: str,
        discount_percent: int,
        subscription_id: int = None,
        max_uses: int = None,
        expires_at=None
    ) -> int:
        """Create a new promocode."""
        return await self.fetchval("""
            INSERT INTO promocodes (code, discount_percent, subscription_id, max_uses, expires_at, is_active)
            VALUES ($1, $2, $3, $4, $5, true)
            RETURNING id
        """, code, discount_percent, subscription_id, max_uses, expires_at)

    async def deactivate(self, code: str) -> bool:
        """Deactivate a promocode."""
        result = await self.execute(
            "UPDATE promocodes SET is_active = false WHERE code = $1",
            code
        )
        return 'UPDATE 1' in str(result)

    async def get_usage_count(self, promocode_id: int) -> int:
        """Get usage count for a promocode."""
        return await self.fetchval(
            "SELECT COUNT(*) FROM promocode_uses WHERE promocode_id = $1",
            promocode_id
        ) or 0
