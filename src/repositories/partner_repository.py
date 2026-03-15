"""
Partner repository for partner/referral-related database operations.
"""

from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository


class PartnerRepository(BaseRepository):
    """Repository for partner and referral database operations."""

    async def validate_promocode(self, code: str) -> Optional[Dict[str, Any]]:
        """Validate partner promocode."""
        return await self._db.validate_partner_promocode(code)

    async def get_promocode_data(self, code: str) -> Optional[Dict[str, Any]]:
        """Get partner promocode data."""
        return await self._db.get_partner_promocode_data(code)

    async def link_user_to_partner(
        self,
        user_id: int,
        partner_id: int,
        payment_split: int
    ) -> bool:
        """Link user to partner."""
        return await self._db.link_user_to_partner(user_id, partner_id, payment_split)

    async def get_user_partner(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Get partner info for a user."""
        return await self._db.get_user_partner(user_id)

    async def get_statistics(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Get partner statistics."""
        return await self._db.get_partner_statistics(telegram_id)

    async def get_promocodes_paginated(
        self,
        telegram_id: int,
        limit: int = 10,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get partner's promocodes paginated."""
        return await self._db.get_partner_promocodes_paginated(
            telegram_id, limit, offset
        )

    async def get_promocodes_count(self, telegram_id: int) -> int:
        """Get count of partner's promocodes."""
        return await self._db.get_partner_promocodes_count(telegram_id)

    async def get_referrals_paginated(
        self,
        telegram_id: int,
        limit: int = 10,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get partner's referrals paginated."""
        return await self._db.get_partner_referrals_paginated(
            telegram_id, limit, offset
        )

    async def get_referrals_count(self, telegram_id: int) -> int:
        """Get count of partner's referrals."""
        return await self._db.get_partner_referrals_count(telegram_id)

    async def record_payment(
        self,
        payment_id: int,
        user_id: int,
        partner_id: int,
        promocode_id: int,
        promocode_code: str,
        payment_amount: float,
        subscription_id: int,
        subscription_name: str,
        payment_amount_stars: int = 0,
        payment_amount_rub: float = 0
    ) -> bool:
        """Record a referral payment."""
        return await self._db.record_referral_payment(
            payment_id=payment_id,
            user_id=user_id,
            partner_id=partner_id,
            promocode_id=promocode_id,
            promocode_code=promocode_code,
            payment_amount=payment_amount,
            subscription_id=subscription_id,
            subscription_name=subscription_name,
            payment_amount_stars=payment_amount_stars,
            payment_amount_rub=payment_amount_rub
        )

    async def can_reward_referrer(
        self,
        user_id: int,
        referrer_id: int
    ) -> bool:
        """Check if referrer can be rewarded."""
        return await self._db.can_reward_referrer(user_id, referrer_id)

    async def create_temporary_unlimited(
        self,
        user_id: int,
        original_subscription_id: int,
        expires_at
    ) -> int:
        """Create temporary unlimited upgrade."""
        return await self._db.create_temporary_unlimited_upgrade(
            user_id, original_subscription_id, expires_at
        )

    async def get_expired_unlimited_upgrades(self, now) -> List[Dict[str, Any]]:
        """Get expired unlimited upgrades."""
        return await self._db.get_expired_unlimited_upgrades(now)

    async def mark_unlimited_reverted(
        self,
        upgrade_id: int,
        skip_revert: bool = False
    ):
        """Mark unlimited upgrade as reverted."""
        return await self._db.mark_unlimited_upgrade_reverted(upgrade_id, skip_revert)

    async def get_referral_stats(self, user_id: int) -> Dict[str, int]:
        """Get referral statistics for user."""
        return await self._db.get_referral_stats(user_id)

    async def get_user_referrals(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's referrals."""
        return await self._db.get_user_referrals(user_id)
