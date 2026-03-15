#!/usr/bin/env python3
"""
Payment Service - Business logic for payment processing.

SOLID Principles Applied:
- SRP: Only handles payment business logic (no DB queries, no notifications)
- DIP: Depends on abstractions (IPaymentRepository, INotificationService)
- OCP: New payment methods can be added via strategy pattern

This service orchestrates payment flow but delegates:
- Persistence → PaymentRepository
- Notifications → NotificationService
- Subscriptions → SubscriptionService
"""

import logging
from typing import Any, Dict, Optional, TYPE_CHECKING
from datetime import datetime

from src.core.interfaces import IPaymentService

if TYPE_CHECKING:
    from src.repositories import PaymentRepository, SubscriptionRepository
    from aiogram import Bot

logger = logging.getLogger(__name__)


class PaymentService(IPaymentService):
    """
    Concrete payment service implementation.

    Responsibilities (SRP):
    - Payment creation validation
    - Payment processing orchestration
    - Payment status management

    Does NOT handle (delegated):
    - Database queries (→ PaymentRepository)
    - User notifications (→ Bot/NotificationService)
    - Subscription management (→ SubscriptionService)
    """

    def __init__(
        self,
        payment_repo: 'PaymentRepository',
        subscription_repo: 'SubscriptionRepository',
        bot: 'Bot' = None
    ):
        """
        Initialize with dependencies (DIP).

        Args:
            payment_repo: Payment repository for persistence
            subscription_repo: Subscription repository
            bot: Telegram bot for notifications (optional)
        """
        self._payments = payment_repo
        self._subscriptions = subscription_repo
        self._bot = bot

    async def create_payment(
        self,
        user_id: int,
        subscription_id: int,
        method: str,
        promocode: Optional[str] = None,
        is_extension: bool = False
    ) -> Dict[str, Any]:
        """
        Create a new payment.

        Args:
            user_id: Database user ID
            subscription_id: Subscription to purchase
            method: Payment method (card, crypto, stars, etc.)
            promocode: Optional promocode
            is_extension: Whether this extends existing subscription

        Returns:
            Created payment info with id and status
        """
        # Validate subscription exists
        subscription = await self._subscriptions.get_by_id(subscription_id)
        if not subscription:
            return {'success': False, 'error': 'subscription_not_found'}

        # Check for existing pending payment
        has_pending = await self._payments.user_has_pending(user_id)
        if has_pending:
            return {'success': False, 'error': 'pending_payment_exists'}

        # Create payment record
        payment_id = await self._payments.create(
            user_id=user_id,
            subscription_id=subscription_id,
            method=method,
            promocode=promocode,
            is_extension=is_extension
        )

        logger.info(f"Payment created: id={payment_id}, user={user_id}, sub={subscription_id}")

        return {
            'success': True,
            'payment_id': payment_id,
            'status': 'pending',
            'subscription': subscription
        }

    async def process_successful_payment(
        self,
        payment_id: int,
        activate_subscription: bool = True
    ) -> Dict[str, Any]:
        """
        Process a successful payment.

        RACE CONDITION FIX: Uses atomic payment processing with SELECT FOR UPDATE
        to prevent double-spending and duplicate subscription activation.

        Orchestrates:
        1. Atomically check and update payment status (with row locking)
        2. Activate/extend subscription (if requested)
        3. Return result for notification (caller handles notification)

        Args:
            payment_id: Payment to process
            activate_subscription: Whether to activate subscription

        Returns:
            Processing result with user info for notifications
        """
        # RACE CONDITION FIX: Use atomic processing instead of check-then-update
        atomic_result = await self._payments.process_atomically(payment_id)

        if not atomic_result.get('success'):
            error = atomic_result.get('error', 'unknown_error')
            logger.error(f"Atomic payment processing failed: {payment_id}, error: {error}")
            return {'success': False, 'error': error}

        # If already processed, return early (race condition was prevented)
        if atomic_result.get('already_processed'):
            logger.warning(f"Payment already completed (race condition prevented): {payment_id}")
            return {
                'success': True,
                'already_processed': True,
                'payment': atomic_result.get('payment')
            }

        payment = atomic_result.get('payment', {})

        result = {
            'success': True,
            'payment': payment,
            'user_id': payment.get('user_id'),
            'telegram_id': payment.get('telegram_id'),
            'subscription_activated': False
        }

        # Activate subscription if requested
        if activate_subscription:
            telegram_id = payment.get('telegram_id')
            subscription_id = payment.get('subscription_id')
            is_extension = payment.get('is_extension', False)

            if is_extension:
                # Extend existing subscription
                success = await self._subscriptions.extend_user_subscription(
                    telegram_id, days=30
                )
            else:
                # Assign new subscription
                success = await self._subscriptions.assign_to_user(
                    telegram_id, subscription_id
                )

            result['subscription_activated'] = success

            if success:
                logger.info(
                    f"Subscription {'extended' if is_extension else 'activated'}: "
                    f"user={telegram_id}, sub={subscription_id}"
                )

        return result

    async def process_failed_payment(
        self,
        payment_id: int,
        reason: str = None
    ) -> bool:
        """
        Process a failed payment.

        Args:
            payment_id: Payment that failed
            reason: Failure reason for logging

        Returns:
            True if processed successfully
        """
        payment = await self._payments.get_by_id(payment_id)
        if not payment:
            logger.error(f"Failed payment not found: {payment_id}")
            return False

        await self._payments.update_status(payment_id, 'failed')

        logger.info(f"Payment failed: id={payment_id}, reason={reason}")
        return True

    async def get_payment_status(self, payment_id: int) -> Dict[str, Any]:
        """
        Get current payment status with details.

        Args:
            payment_id: Payment to check

        Returns:
            Payment status info
        """
        payment = await self._payments.get_details(payment_id)
        if not payment:
            return {'found': False}

        return {
            'found': True,
            'id': payment_id,
            'status': payment.get('status'),
            'method': payment.get('method'),
            'subscription_id': payment.get('subscription_id'),
            'created_at': payment.get('created_at'),
            'user_id': payment.get('user_id')
        }

    async def validate_payment(self, payment_id: int) -> tuple:
        """
        Validate payment can be processed.

        Args:
            payment_id: Payment to validate

        Returns:
            (is_valid, error_message or None)
        """
        payment = await self._payments.get_by_id(payment_id)

        if not payment:
            return False, "Payment not found"

        if payment.get('status') == 'completed':
            return False, "Payment already completed"

        if payment.get('status') == 'failed':
            return False, "Payment has failed"

        if payment.get('status') == 'cancelled':
            return False, "Payment was cancelled"

        # Validate subscription still exists
        subscription = await self._subscriptions.get_by_id(payment.get('subscription_id'))
        if not subscription:
            return False, "Subscription no longer available"

        return True, None

    async def cancel_payment(self, payment_id: int, reason: str = None) -> bool:
        """
        Cancel a pending payment.

        Args:
            payment_id: Payment to cancel
            reason: Cancellation reason

        Returns:
            True if cancelled successfully
        """
        payment = await self._payments.get_by_id(payment_id)
        if not payment:
            return False

        if payment.get('status') != 'pending':
            logger.warning(f"Cannot cancel non-pending payment: {payment_id}")
            return False

        await self._payments.update_status(payment_id, 'cancelled')
        logger.info(f"Payment cancelled: id={payment_id}, reason={reason}")
        return True


# Factory function for easy instantiation
async def get_payment_service(db=None, bot=None) -> PaymentService:
    """
    Factory function to create PaymentService with dependencies.

    Args:
        db: Database instance (if None, gets from middleware)
        bot: Bot instance (if None, gets current)

    Returns:
        Configured PaymentService instance
    """
    if db is None:
        from src.core.dependencies import get_db
        db = await get_db()

    if bot is None:
        from aiogram import Bot
        bot = Bot.get_current()

    return PaymentService(
        payment_repo=db.payments,
        subscription_repo=db.subscriptions,
        bot=bot
    )
