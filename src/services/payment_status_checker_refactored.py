"""
Payment Status Checker - Refactored with SRP.

SOLID FIX: Original check_pending_payments() had 5+ responsibilities.
Now split into focused classes:

1. PendingPaymentsFetcher - fetches pending payments from DB
2. SubscriptionActivator - handles subscription activation logic
3. PaymentNotificationFormatter - formats notification messages
4. PaymentNotificationSender - sends notifications to users
5. PaymentStatusChecker - orchestrates the flow

Each class has a single responsibility and can be tested independently.
"""

import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Protocol
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)


# =============================================================================
# INTERFACES (DIP)
# =============================================================================

class IPaymentAPI(Protocol):
    """Interface for payment API operations."""

    async def check_payment_status(self, external_id: str) -> Dict[str, Any]:
        """Check payment status from external provider."""
        ...


class IDatabase(Protocol):
    """Interface for database operations."""

    async def fetch(self, query: str, *args) -> List[Dict[str, Any]]:
        ...

    async def fetchrow(self, query: str, *args) -> Optional[Dict[str, Any]]:
        ...

    async def execute(self, query: str, *args) -> str:
        ...


class INotificationSender(Protocol):
    """Interface for sending notifications."""

    async def send_message(self, chat_id: int, text: str, parse_mode: str = 'HTML') -> None:
        ...


# =============================================================================
# 1. PENDING PAYMENTS FETCHER (SRP: Only fetches pending payments)
# =============================================================================

class PendingPaymentsFetcher:
    """
    Fetches pending payments from database.

    SRP: Single responsibility - database queries for pending payments.
    """

    FETCH_QUERY = """
        SELECT
            p.*,
            u.telegram_id,
            u.lang,
            s.name_ru,
            s.name_en,
            s.duration_days
        FROM payments p
        JOIN users u ON p.user_id = u.id
        JOIN subscriptions s ON p.subscription_id = s.id
        WHERE p.status = 'pending'
            AND p.payment_provider = $1
            AND p.created_at > NOW() - INTERVAL '24 hours'
    """

    def __init__(self, db: IDatabase):
        self._db = db

    async def fetch_pending(self, provider: str = 'selfwork') -> List[Dict[str, Any]]:
        """
        Fetch pending payments for the given provider.

        Args:
            provider: Payment provider name

        Returns:
            List of pending payment records
        """
        try:
            payments = await self._db.fetch(self.FETCH_QUERY, provider)
            logger.info(f"Found {len(payments)} pending {provider} payments")
            return payments
        except Exception as e:
            logger.error(f"Error fetching pending payments: {e}")
            return []


# =============================================================================
# 2. PAYMENT STATUS UPDATER (SRP: Only updates payment status)
# =============================================================================

class PaymentStatusUpdater:
    """
    Updates payment status in database.

    SRP: Single responsibility - payment status updates.
    """

    def __init__(self, db: IDatabase):
        self._db = db

    async def mark_completed(self, payment_id: int) -> bool:
        """
        Mark payment as completed.

        Args:
            payment_id: Payment ID to update

        Returns:
            True if updated successfully
        """
        try:
            await self._db.execute("""
                UPDATE payments
                SET status = 'completed', paid_at = NOW()
                WHERE id = $1
            """, payment_id)
            logger.info(f"Payment {payment_id} marked as completed")
            return True
        except Exception as e:
            logger.error(f"Error marking payment {payment_id} as completed: {e}")
            return False

    async def mark_failed(self, payment_id: int, reason: str = '') -> bool:
        """
        Mark payment as failed.

        Args:
            payment_id: Payment ID to update
            reason: Failure reason

        Returns:
            True if updated successfully
        """
        try:
            await self._db.execute("""
                UPDATE payments
                SET status = 'failed', error_message = $2
                WHERE id = $1
            """, payment_id, reason)
            logger.info(f"Payment {payment_id} marked as failed: {reason}")
            return True
        except Exception as e:
            logger.error(f"Error marking payment {payment_id} as failed: {e}")
            return False


# =============================================================================
# 3. SUBSCRIPTION ACTIVATOR (SRP: Only handles subscription activation)
# =============================================================================

class SubscriptionActivator:
    """
    Activates or extends user subscriptions.

    SRP: Single responsibility - subscription lifecycle management.
    """

    def __init__(self, db: IDatabase):
        self._db = db

    async def activate(
        self,
        user_id: int,
        subscription_id: int,
        duration_days: int
    ) -> datetime:
        """
        Activate subscription for user.

        If user already has this subscription, extends it.
        Otherwise, creates a new subscription.

        Args:
            user_id: User ID
            subscription_id: Subscription ID to activate
            duration_days: Duration in days

        Returns:
            Subscription end date
        """
        subscription_start = datetime.now()
        subscription_end = subscription_start + timedelta(days=duration_days)

        # Check for existing active subscription
        existing = await self._db.fetchrow("""
            SELECT * FROM user_subscriptions
            WHERE user_id = $1 AND subscription_id = $2 AND is_active = true
        """, user_id, subscription_id)

        if existing:
            # Extend existing subscription
            subscription_end = await self._extend_subscription(
                existing, duration_days, subscription_start
            )
        else:
            # Create new subscription
            await self._create_subscription(
                user_id, subscription_id, subscription_start, subscription_end
            )

        return subscription_end

    async def _extend_subscription(
        self,
        existing: Dict[str, Any],
        duration_days: int,
        start_from: datetime
    ) -> datetime:
        """Extend an existing subscription."""
        current_end = existing['end_date']

        # If subscription is still active, extend from current end
        if current_end > start_from:
            subscription_end = current_end + timedelta(days=duration_days)
        else:
            subscription_end = start_from + timedelta(days=duration_days)

        await self._db.execute("""
            UPDATE user_subscriptions
            SET end_date = $1, updated_at = NOW()
            WHERE id = $2
        """, subscription_end, existing['id'])

        logger.info(f"Extended subscription {existing['id']} to {subscription_end}")
        return subscription_end

    async def _create_subscription(
        self,
        user_id: int,
        subscription_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> None:
        """Create a new subscription."""
        await self._db.execute("""
            INSERT INTO user_subscriptions (
                user_id, subscription_id, start_date, end_date, is_active
            ) VALUES ($1, $2, $3, $4, true)
        """, user_id, subscription_id, start_date, end_date)

        logger.info(f"Created subscription for user {user_id}, ends {end_date}")


# =============================================================================
# 4. NOTIFICATION FORMATTER (SRP: Only formats messages)
# =============================================================================

class PaymentNotificationFormatter:
    """
    Formats payment notification messages.

    SRP: Single responsibility - message formatting.
    """

    def format_success(
        self,
        subscription_name: str,
        amount: float,
        end_date: datetime,
        lang: str = 'ru'
    ) -> str:
        """
        Format successful payment notification.

        Args:
            subscription_name: Name of the subscription
            amount: Payment amount
            end_date: Subscription end date
            lang: User language

        Returns:
            Formatted notification text
        """
        if lang == 'ru':
            return self._format_success_ru(subscription_name, amount, end_date)
        return self._format_success_en(subscription_name, amount, end_date)

    def _format_success_ru(
        self,
        subscription_name: str,
        amount: float,
        end_date: datetime
    ) -> str:
        return f"""
<b>Оплата успешна!</b>

Подписка: {subscription_name}
Сумма: {amount:.2f} руб
Активна до: {end_date.strftime('%d.%m.%Y')}

Спасибо за покупку! Ваша подписка активирована.
""".strip()

    def _format_success_en(
        self,
        subscription_name: str,
        amount: float,
        end_date: datetime
    ) -> str:
        return f"""
<b>Payment Successful!</b>

Subscription: {subscription_name}
Amount: {amount:.2f} RUB
Active until: {end_date.strftime('%Y-%m-%d')}

Thank you for your purchase! Your subscription is now active.
""".strip()


# =============================================================================
# 5. NOTIFICATION SENDER (SRP: Only sends notifications)
# =============================================================================

class PaymentNotificationSender:
    """
    Sends payment notifications to users.

    SRP: Single responsibility - notification delivery.
    """

    def __init__(self, bot: INotificationSender):
        self._bot = bot

    async def send(self, telegram_id: int, text: str) -> bool:
        """
        Send notification to user.

        Args:
            telegram_id: User's Telegram ID
            text: Notification text

        Returns:
            True if sent successfully
        """
        try:
            await self._bot.send_message(
                chat_id=telegram_id,
                text=text,
                parse_mode='HTML'
            )
            logger.info(f"Notification sent to user {telegram_id}")
            return True
        except Exception as e:
            logger.error(f"Error sending notification to {telegram_id}: {e}")
            return False


# =============================================================================
# 6. PAYMENT STATUS CHECKER (SRP: Orchestrates the flow)
# =============================================================================

class PaymentStatusChecker:
    """
    Orchestrates payment status checking.

    SRP: Single responsibility - coordinating the payment verification workflow.
    Uses dependency injection for all components.
    """

    def __init__(
        self,
        fetcher: PendingPaymentsFetcher,
        payment_api: IPaymentAPI,
        status_updater: PaymentStatusUpdater,
        activator: SubscriptionActivator,
        formatter: PaymentNotificationFormatter,
        notifier: PaymentNotificationSender
    ):
        self._fetcher = fetcher
        self._payment_api = payment_api
        self._status_updater = status_updater
        self._activator = activator
        self._formatter = formatter
        self._notifier = notifier

    async def check_all_pending(self, provider: str = 'selfwork') -> int:
        """
        Check all pending payments and process completed ones.

        Args:
            provider: Payment provider to check

        Returns:
            Number of payments processed successfully
        """
        payments = await self._fetcher.fetch_pending(provider)
        processed_count = 0

        for payment in payments:
            try:
                if await self._process_payment(payment):
                    processed_count += 1
            except Exception as e:
                logger.error(f"Error processing payment {payment.get('id')}: {e}")

        logger.info(f"Processed {processed_count}/{len(payments)} payments")
        return processed_count

    async def _process_payment(self, payment: Dict[str, Any]) -> bool:
        """
        Process a single payment.

        Args:
            payment: Payment record

        Returns:
            True if payment was processed (completed or failed)
        """
        external_id = payment.get('external_payment_id')
        if not external_id:
            return False

        # Check status via API
        result = await self._payment_api.check_payment_status(external_id)

        if not result.get('success'):
            return False

        status = result.get('status')

        if status == 'succeeded':
            return await self._handle_success(payment)
        elif status == 'failed':
            await self._status_updater.mark_failed(payment['id'], 'Payment failed')
            return True

        return False

    async def _handle_success(self, payment: Dict[str, Any]) -> bool:
        """Handle successful payment."""
        # Update payment status
        await self._status_updater.mark_completed(payment['id'])

        # Activate subscription
        end_date = await self._activator.activate(
            user_id=payment['user_id'],
            subscription_id=payment['subscription_id'],
            duration_days=payment['duration_days']
        )

        # Send notification
        lang = payment.get('lang', 'ru')
        subscription_name = payment['name_ru'] if lang == 'ru' else payment['name_en']
        amount = payment.get('amount_rub', 0)

        notification_text = self._formatter.format_success(
            subscription_name=subscription_name,
            amount=amount,
            end_date=end_date,
            lang=lang
        )

        await self._notifier.send(payment['telegram_id'], notification_text)
        return True


# =============================================================================
# FACTORY FUNCTION (Creates pre-wired checker)
# =============================================================================

async def create_payment_status_checker(
    db,
    payment_api,
    bot
) -> PaymentStatusChecker:
    """
    Factory function to create a fully configured PaymentStatusChecker.

    Args:
        db: Database connection
        payment_api: Payment API service (e.g., selfwork_service)
        bot: Telegram bot instance

    Returns:
        Configured PaymentStatusChecker instance
    """
    fetcher = PendingPaymentsFetcher(db)
    status_updater = PaymentStatusUpdater(db)
    activator = SubscriptionActivator(db)
    formatter = PaymentNotificationFormatter()
    notifier = PaymentNotificationSender(bot)

    return PaymentStatusChecker(
        fetcher=fetcher,
        payment_api=payment_api,
        status_updater=status_updater,
        activator=activator,
        formatter=formatter,
        notifier=notifier
    )


# =============================================================================
# BACKWARD COMPATIBLE RUNNER
# =============================================================================

async def check_pending_payments():
    """
    Backward-compatible function that uses the refactored components.

    Maintains the same API as the original check_pending_payments().
    """
    from database_init import get_database
    from src.services.selfwork_payment_service import selfwork_service
    from aiogram import Bot
    from config import config

    db = await get_database()
    bot = Bot(token=config.BOT_TOKEN)

    try:
        checker = await create_payment_status_checker(db, selfwork_service, bot)
        await checker.check_all_pending()
    finally:
        await db.close()
        await bot.session.close()


async def run_checker():
    """
    Run payment status checker in a loop.

    Checks every 30 seconds.
    """
    import asyncio

    while True:
        try:
            await check_pending_payments()
        except Exception as e:
            logger.error(f"Checker error: {e}")

        await asyncio.sleep(30)


if __name__ == "__main__":
    import asyncio
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_checker())
