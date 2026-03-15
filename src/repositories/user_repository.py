"""
User repository for user-related database operations.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """
    Repository for user-related database operations.

    Handles:
    - User CRUD operations
    - User lookup and search
    - Agreement acceptance
    - Activity tracking
    """

    async def get_by_telegram_id(
        self,
        telegram_id: int,
        force_refresh: bool = False
    ) -> Optional[Dict[str, Any]]:
        """
        Get user by Telegram ID.

        Args:
            telegram_id: User's Telegram ID
            force_refresh: Skip cache if True

        Returns:
            User dict or None
        """
        # Delegate to main db for now (uses caching logic)
        return await self._db.get_user(telegram_id, force_refresh)

    async def get_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Get user by internal database ID."""
        return await self.fetchrow(
            "SELECT * FROM users WHERE id = $1",
            user_id
        )

    async def get_all(self) -> List[Dict[str, Any]]:
        """Get all users."""
        return await self.fetch("SELECT * FROM users ORDER BY id")

    async def get_count(self) -> int:
        """Get total user count."""
        return await self.fetchval("SELECT COUNT(*) FROM users") or 0

    async def get_active(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get active users with valid subscriptions."""
        return await self.fetch("""
            SELECT u.*, s.name_ru as subscription_name
            FROM users u
            LEFT JOIN subscriptions s ON u.subscription_id = s.id
            WHERE u.is_active = true
            AND u.subscription_expiry > NOW()
            ORDER BY u.subscription_expiry DESC
            LIMIT $1
        """, limit)

    async def create(
        self,
        telegram_id: int,
        username: str = None,
        nickname: str = None,
        lang: str = 'ru',
        referred_by_user_id: int = None
    ) -> int:
        """
        Create a new user.

        Returns:
            New user's ID
        """
        return await self.fetchval("""
            INSERT INTO users (telegram_id, username, nickname, lang, referred_by_user_id, created_at)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (telegram_id) DO UPDATE SET
                username = COALESCE(EXCLUDED.username, users.username),
                nickname = COALESCE(EXCLUDED.nickname, users.nickname)
            RETURNING id
        """, telegram_id, username, nickname, lang, referred_by_user_id, datetime.now())

    async def create_if_not_exists(
        self,
        telegram_id: int,
        username: str = None,
        nickname: str = None,
        lang: str = 'ru',
        referred_by_user_id: int = None
    ) -> int:
        """Create user if not exists, return user ID."""
        # Delegate to main db (complex logic with referrals)
        return await self._db.create_user_if_not_exists(
            telegram_id, username, nickname, lang, referred_by_user_id
        )

    async def update(self, telegram_id: int, **kwargs) -> bool:
        """
        Update user fields.

        Args:
            telegram_id: User's Telegram ID
            **kwargs: Fields to update

        Returns:
            True if updated successfully
        """
        return await self._db.update_user(telegram_id, **kwargs)

    async def has_accepted_agreement(self, user_id: int) -> bool:
        """Check if user has accepted the agreement."""
        result = await self.fetchval(
            "SELECT agreement_accepted FROM users WHERE id = $1",
            user_id
        )
        return bool(result)

    async def accept_agreement(self, user_id: int, lang: str = None) -> bool:
        """Mark user as having accepted the agreement."""
        if lang:
            await self.execute(
                "UPDATE users SET agreement_accepted = true, lang = $2 WHERE id = $1",
                user_id, lang
            )
        else:
            await self.execute(
                "UPDATE users SET agreement_accepted = true WHERE id = $1",
                user_id
            )
        return True

    async def get_by_subscription_ids(self, subscription_ids: list) -> List[Dict[str, Any]]:
        """Get users with specific subscription IDs."""
        if not subscription_ids:
            return []
        return await self.fetch("""
            SELECT * FROM users
            WHERE subscription_id = ANY($1::int[])
        """, subscription_ids)

    async def search_by_username(self, username: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Search users by username pattern."""
        return await self.fetch("""
            SELECT * FROM users
            WHERE username ILIKE $1
            ORDER BY username
            LIMIT $2
        """, f"%{username}%", limit)

    async def get_activity_logs(
        self,
        telegram_id: int,
        limit: int = 50,
        offset: int = 0,
        action_type: str = None
    ) -> List[Dict[str, Any]]:
        """Get user activity logs."""
        return await self._db.get_user_activity_logs(
            telegram_id, limit, offset, action_type
        )

    async def get_activity_stats(self, telegram_id: int) -> Dict[str, Any]:
        """Get user activity statistics."""
        return await self._db.get_user_activity_stats(telegram_id)
