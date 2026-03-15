"""
Limits repository for user limits database operations.
"""

from typing import Any, Dict

from src.repositories.base import BaseRepository


class LimitsRepository(BaseRepository):
    """Repository for user limits database operations."""

    async def get_user_limits(self, telegram_id: int) -> Dict[str, Any]:
        """Get user's current limits."""
        return await self._db.get_user_limits(telegram_id)

    async def use_limit(self, telegram_id: int, limit_type: str) -> bool:
        """Use one unit of a limit type."""
        return await self._db.use_limit(telegram_id, limit_type)

    async def use_multiple(
        self,
        telegram_id: int,
        limit_type: str,
        amount: int
    ) -> bool:
        """Use multiple units of a limit type."""
        return await self._db.use_multiple_limits(telegram_id, limit_type, amount)

    async def reset_daily(self) -> bool:
        """Reset daily limits for all users."""
        return await self._db.reset_daily_limits()

    async def reset_user_limits(self, user_id: int) -> bool:
        """Reset limits for a specific user."""
        return await self._db.reset_user_limits(user_id)

    async def increment_beats_used(self, telegram_id: int, amount: int = 1) -> bool:
        """Increment user's beats used counter."""
        return await self._db.increment_user_bits_used(telegram_id, amount)

    async def increment_loops_used(self, telegram_id: int, amount: int = 1) -> bool:
        """Increment user's loops used counter."""
        return await self._db.increment_user_loops_used(telegram_id, amount)

    async def check_hourly_unlimited(
        self,
        telegram_id: int,
        limit_type: str,
        amount: int = 1
    ) -> tuple:
        """Check hourly limit for unlimited subscription."""
        return await self._db.check_hourly_limit_unlimited(
            telegram_id, limit_type, amount
        )

    async def get_last_reset_date(self):
        """Get last limit reset date."""
        return await self._db.get_last_limit_reset_date()

    async def record_reset(
        self,
        reset_count: int,
        reset_type: str = 'scheduled',
        notes: str = None
    ):
        """Record a limit reset event."""
        return await self._db.record_limit_reset(reset_count, reset_type, notes)

    async def refresh_user_view(self, telegram_id: int = None):
        """Refresh user limits materialized view."""
        return await self._db.refresh_user_limits_view(telegram_id)
