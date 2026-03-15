"""
Admin repository for admin/role-related database operations.
"""

from typing import Any, Dict, Optional

from src.repositories.base import BaseRepository


class AdminRepository(BaseRepository):
    """Repository for admin and role database operations."""

    async def get_role(self, telegram_id: int, use_cache: bool = True) -> str:
        """Get user's role."""
        return await self._db.get_user_role(telegram_id, use_cache)

    async def is_admin(self, telegram_id: int) -> bool:
        """Check if user is admin."""
        return await self._db.is_admin(telegram_id)

    async def is_super_admin(self, telegram_id: int) -> bool:
        """Check if user is super admin."""
        return await self._db.is_super_admin(telegram_id)

    async def is_moderator(self, telegram_id: int) -> bool:
        """Check if user is moderator."""
        return await self._db.is_moderator(telegram_id)

    async def can_manage_subscriptions(self, telegram_id: int) -> bool:
        """Check if user can manage subscriptions."""
        return await self._db.can_manage_subscriptions(telegram_id)

    async def can_manage_requisites(self, telegram_id: int) -> bool:
        """Check if user can manage requisites."""
        return await self._db.can_manage_requisites(telegram_id)

    async def can_manage_admins(self, telegram_id: int) -> bool:
        """Check if user can manage admins."""
        return await self._db.can_manage_admins(telegram_id)

    async def can_manage_users(self, telegram_id: int) -> bool:
        """Check if user can manage users."""
        return await self._db.can_manage_users(telegram_id)

    async def can_manage_limits(self, telegram_id: int) -> bool:
        """Check if user can manage limits."""
        return await self._db.can_manage_limits(telegram_id)

    async def can_manage_promocodes(self, telegram_id: int) -> bool:
        """Check if user can manage promocodes."""
        return await self._db.can_manage_promocodes(telegram_id)

    async def can_manage_artists_producers(self, telegram_id: int) -> bool:
        """Check if user can manage artists/producers."""
        return await self._db.can_manage_artists_producers(telegram_id)

    async def get_requisites_ru(self) -> Optional[Dict[str, Any]]:
        """Get Russian requisites."""
        return await self._db.get_requisites_ru()

    async def get_requisites_eng(self) -> Optional[Dict[str, Any]]:
        """Get English requisites."""
        return await self._db.get_requisites_eng()

    async def update_eng_requisites(
        self,
        paypal_email: str,
        stripe_link: str,
        cashapp_username: str = None,
        apple_pay_info: str = None
    ) -> bool:
        """Update English requisites."""
        return await self._db.update_eng_requisites(
            paypal_email, stripe_link, cashapp_username, apple_pay_info
        )
