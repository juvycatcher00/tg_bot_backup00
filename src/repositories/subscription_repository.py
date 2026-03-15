"""
Subscription repository for subscription-related database operations.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository


class SubscriptionRepository(BaseRepository):
    """Repository for subscription-related database operations."""

    async def get_by_id(
        self,
        subscription_id: int,
        include_inactive: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Get subscription by ID."""
        return await self._db.get_subscription(subscription_id, include_inactive)

    async def get_all(self) -> List[Dict[str, Any]]:
        """Get all subscriptions."""
        return await self._db.get_all_subscriptions()

    async def get_active(self) -> List[Dict[str, Any]]:
        """Get active subscriptions."""
        return await self._db.get_subscriptions()

    async def get_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Get subscription by name."""
        return await self._db.get_subscription_by_name(name)

    async def assign_to_user(self, telegram_id: int, subscription_id: int) -> bool:
        """Assign subscription to user."""
        return await self._db.assign_subscription(telegram_id, subscription_id)

    async def extend_user_subscription(
        self,
        telegram_id: int,
        subscription_id: int = None,
        days: int = 30
    ) -> bool:
        """Extend user's subscription."""
        return await self._db.extend_subscription(telegram_id, subscription_id, days)

    async def get_user_info(
        self,
        telegram_id: int,
        force_refresh: bool = False
    ) -> Optional[Dict[str, Any]]:
        """Get user's subscription info."""
        return await self._db.get_user_subscription_info(telegram_id, force_refresh)

    async def can_change(
        self,
        telegram_id: int,
        new_subscription_id: int,
        lang: str = 'ru'
    ) -> tuple:
        """Check if user can change subscription."""
        return await self._db.can_change_subscription(
            telegram_id, new_subscription_id, lang
        )

    async def get_available_actions(
        self,
        current_level: int,
        lang: str = 'ru'
    ) -> Dict[str, Any]:
        """Get available subscription actions for user's level."""
        return await self._db.get_available_subscription_actions(current_level, lang)

    async def update_name(
        self,
        subscription_id: int,
        name_ru: str = None,
        name_en: str = None
    ) -> bool:
        """Update subscription name."""
        return await self._db.update_subscription_name(subscription_id, name_ru, name_en)

    async def update_description(
        self,
        subscription_id: int,
        description_ru: str = None,
        description_en: str = None
    ) -> bool:
        """Update subscription description."""
        return await self._db.update_subscription_description(
            subscription_id, description_ru, description_en
        )

    async def update_price(
        self,
        subscription_id: int,
        price_ru: str = None,
        price_en: str = None
    ) -> bool:
        """Update subscription price."""
        return await self._db.update_subscription_price(subscription_id, price_ru, price_en)

    async def update_limits(
        self,
        subscription_id: int,
        beats_limit: int = None,
        loops_limit: int = None
    ) -> bool:
        """Update subscription limits."""
        return await self._db.update_subscription_limits(
            subscription_id, beats_limit, loops_limit
        )

    async def update_price_xtr(self, subscription_id: int, price_xtr: int) -> bool:
        """Update subscription Telegram Stars price."""
        return await self._db.update_subscription_price_xtr(subscription_id, price_xtr)
