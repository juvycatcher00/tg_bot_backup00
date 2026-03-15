"""
Payment repository for payment-related database operations.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from src.repositories.base import BaseRepository


class PaymentRepository(BaseRepository):
    """
    Repository for payment-related database operations.

    Handles:
    - Payment CRUD operations
    - Selfwork payments
    - YooMoney payments
    - Payment status updates
    """

    async def create(
        self,
        user_id: int,
        subscription_id: int,
        method: str,
        screenshot_file_id: Optional[str] = None,
        promocode: Optional[str] = None,
        is_extension: bool = False
    ) -> int:
        """Create a new payment record."""
        return await self._db.create_payment(
            user_id, subscription_id, method,
            screenshot_file_id, promocode, is_extension
        )

    async def get_by_id(self, payment_id: int) -> Optional[Dict[str, Any]]:
        """Get payment by ID."""
        return await self._db.get_payment(payment_id)

    async def get_details(self, payment_id: int) -> Optional[Dict[str, Any]]:
        """Get detailed payment info with user and subscription data."""
        return await self._db.get_payment_details(payment_id)

    async def update_status(self, payment_id: int, status: str) -> bool:
        """Update payment status."""
        return await self._db.update_payment_status(payment_id, status)

    async def process_atomically(
        self,
        payment_id: int,
        expected_status: str = 'pending'
    ) -> Dict[str, Any]:
        """
        Process payment atomically with race condition protection.

        Uses SELECT FOR UPDATE to lock the payment row during processing,
        preventing double-spending and duplicate subscription activation.

        Returns:
            Dict with success, already_processed, payment data, or error
        """
        return await self._db.process_payment_atomically(payment_id, expected_status)

    async def get_by_external_id(self, external_payment_id: str) -> Optional[Dict[str, Any]]:
        """Get payment by external payment ID (order_id)."""
        return await self._db.get_payment_by_external_id(external_payment_id)

    async def update_status_by_external_id(
        self,
        external_payment_id: str,
        status: str,
        metadata: Dict[str, Any] = None
    ) -> Optional[int]:
        """Update payment status by external ID."""
        return await self._db.update_payment_status_by_external_id(
            external_payment_id, status, metadata
        )

    async def user_has_pending(self, user_id: int) -> bool:
        """Check if user has pending payment."""
        return await self._db.user_has_pending_payment(user_id)

    async def create_selfwork(
        self,
        user_id: int,
        subscription_id: int,
        external_payment_id: str,
        amount_rub: float,
        subscription_name: str = None,
        is_extension: bool = False
    ) -> int:
        """Create Selfwork payment."""
        return await self._db.create_selfwork_payment(
            user_id, subscription_id, external_payment_id,
            amount_rub, subscription_name, is_extension
        )

    async def create_yoomoney(
        self,
        user_id: int,
        subscription_id: int,
        external_payment_id: str,
        amount_rub: float,
        subscription_name: str = None,
        is_extension: bool = False
    ) -> int:
        """Create YooMoney payment."""
        return await self._db.create_yoomoney_payment(
            user_id, subscription_id, external_payment_id,
            amount_rub, subscription_name, is_extension
        )

    async def get_pending_selfwork(
        self,
        older_than_minutes: int = 30
    ) -> List[Dict[str, Any]]:
        """Get pending Selfwork payments older than specified minutes."""
        return await self._db.get_pending_selfwork_payments(older_than_minutes)

    async def get_user_history(
        self,
        user_id: int,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """Get user's payment history."""
        return await self.fetch("""
            SELECT p.*, s.name_ru, s.name_en
            FROM payments p
            LEFT JOIN subscriptions s ON p.subscription_id = s.id
            WHERE p.user_id = $1
            ORDER BY p.created_at DESC
            LIMIT $2
        """, user_id, limit)

    async def get_by_status(
        self,
        status: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """Get payments by status."""
        return await self.fetch("""
            SELECT p.*, u.telegram_id, u.username
            FROM payments p
            JOIN users u ON p.user_id = u.id
            WHERE p.status = $1
            ORDER BY p.created_at DESC
            LIMIT $2
        """, status, limit)

    async def get_statistics(
        self,
        days: int = 30
    ) -> Dict[str, Any]:
        """Get payment statistics for the last N days."""
        # SECURITY FIX: Use parameterized query instead of string formatting
        # to prevent SQL injection attacks
        if not isinstance(days, int) or days < 1 or days > 365:
            days = 30  # Safe default

        stats = await self.fetchrow("""
            SELECT
                COUNT(*) as total_count,
                COUNT(*) FILTER (WHERE status = 'completed') as completed_count,
                COUNT(*) FILTER (WHERE status = 'pending') as pending_count,
                COUNT(*) FILTER (WHERE status = 'failed') as failed_count,
                COALESCE(SUM(amount_rub) FILTER (WHERE status = 'completed'), 0) as total_rub
            FROM payments
            WHERE created_at >= NOW() - make_interval(days => $1)
        """, days)
        return stats or {}
