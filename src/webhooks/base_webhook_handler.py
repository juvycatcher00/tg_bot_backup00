#!/usr/bin/env python3
"""
Base Webhook Handler Module

DEDUPLICATION FIX: Extracts common webhook handling logic
shared across payment providers (Aaio, CryptoCloud, YooMoney, Selfwork).

Common functionality:
- Metrics initialization
- Successful payment processing (with race condition protection)
- Failed payment processing
- Notification sending
- Webhook registration
- Dead Letter Queue integration for failed webhooks
"""

import time
import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Callable, Optional, Tuple, Type
from aiohttp import web
from aiogram import Bot

from database_init import get_database
from texts import CardPaymentMessages
from src.keyboards.inline_keyboards import main_menu_button_only
from src.utils.retry import retry_telegram_send, RetryConfig

logger = logging.getLogger(__name__)


# =============================================================================
# DEAD LETTER QUEUE INTEGRATION
# =============================================================================

async def add_to_dlq(
    provider: str,
    webhook_path: str,
    payload: dict,
    error: Exception,
    headers: Optional[dict] = None
) -> None:
    """
    Add a failed webhook to the Dead Letter Queue.

    DLQ FIX: Ensures failed webhooks are not lost and can be retried.
    """
    try:
        from src.webhooks.dead_letter_queue import webhook_dlq
        if webhook_dlq._initialized:
            await webhook_dlq.add_failed_webhook(
                provider=provider,
                webhook_path=webhook_path,
                payload=payload,
                error=error,
                headers=headers
            )
    except Exception as e:
        # DLQ failure should not break webhook handling
        logger.error(f"Failed to add to DLQ: {e}")


# =============================================================================
# STANDARDIZED ERROR RESPONSES
# =============================================================================

class WebhookResponse:
    """
    Standardized webhook response factory.

    All responses use consistent JSON format:
    - Success: {"status": "ok"}
    - Error: {"error": "<code>", "message": "<description>"}

    Error codes:
    - bad_request: Missing or invalid fields (400)
    - unauthorized: Invalid signature/token (401)
    - rate_limited: Too many requests (429)
    - internal_error: Server error (500)
    """

    @staticmethod
    def success() -> web.Response:
        """Return success response."""
        return web.json_response({'status': 'ok'})

    @staticmethod
    def bad_request(message: str = "Invalid request") -> web.Response:
        """Return 400 Bad Request."""
        return web.json_response(
            {'error': 'bad_request', 'message': message},
            status=400
        )

    @staticmethod
    def missing_fields(fields: str = None) -> web.Response:
        """Return 400 for missing required fields."""
        message = f"Missing required fields: {fields}" if fields else "Missing required fields"
        return web.json_response(
            {'error': 'bad_request', 'message': message},
            status=400
        )

    @staticmethod
    def invalid_json() -> web.Response:
        """Return 400 for invalid JSON payload."""
        return web.json_response(
            {'error': 'bad_request', 'message': 'Invalid JSON payload'},
            status=400
        )

    @staticmethod
    def unauthorized(message: str = "Invalid signature") -> web.Response:
        """Return 401 Unauthorized."""
        return web.json_response(
            {'error': 'unauthorized', 'message': message},
            status=401
        )

    @staticmethod
    def rate_limited(reason: str = "Too many requests") -> web.Response:
        """Return 429 Too Many Requests."""
        return web.json_response(
            {'error': 'rate_limited', 'message': reason},
            status=429
        )

    @staticmethod
    def internal_error() -> web.Response:
        """Return 500 Internal Server Error."""
        return web.json_response(
            {'error': 'internal_error', 'message': 'Internal server error'},
            status=500
        )


# =============================================================================
# METRICS SETUP (shared across all webhook handlers)
# =============================================================================

def setup_metrics(provider_name: str) -> Tuple[Any, Any, bool]:
    """
    Setup Prometheus metrics for a payment provider.

    Args:
        provider_name: Name of the provider (e.g., 'aaio', 'cryptocloud')

    Returns:
        (payments_counter, processing_histogram, metrics_available)
    """
    try:
        from prometheus_client import Counter, Histogram

        payments_counter = Counter(
            f'{provider_name}_payments_total',
            f'Total {provider_name} payments',
            ['status']
        )

        processing_histogram = Histogram(
            f'{provider_name}_processing_duration_seconds',
            f'Time spent processing {provider_name} payment'
        )

        return payments_counter, processing_histogram, True

    except ImportError:
        logger.warning(f"prometheus_client not available, {provider_name} metrics disabled")
        return None, None, False


class MetricsRecorder:
    """Helper class for recording metrics if available."""

    def __init__(self, counter: Any, histogram: Any, available: bool) -> None:
        self.counter = counter
        self.histogram = histogram
        self.available = available

    def inc_status(self, status: str) -> None:
        """Increment payment counter with status label."""
        if self.available and self.counter:
            self.counter.labels(status=status).inc()

    def observe_duration(self, duration: float) -> None:
        """Record processing duration."""
        if self.available and self.histogram:
            self.histogram.observe(duration)


# =============================================================================
# BASE PAYMENT PROCESSOR
# =============================================================================

class BasePaymentProcessor(ABC):
    """
    Base class for payment webhook processors.

    Subclasses must implement:
    - get_order_id(payment_data) -> str
    - get_metadata(payment_data) -> dict
    - get_messages_class() -> class with PAYMENT_SUCCESS_NOTIFICATION
    """

    def __init__(self, provider_name: str, metrics: MetricsRecorder):
        self.provider_name = provider_name
        self.metrics = metrics
        self.logger = logging.getLogger(f"webhook.{provider_name}")

    @abstractmethod
    def get_order_id(self, payment_data: dict) -> str:
        """Extract order_id from payment data."""
        pass

    @abstractmethod
    def get_metadata(self, payment_data: dict) -> dict:
        """Extract provider-specific metadata to store."""
        pass

    def get_messages_class(self) -> Type:
        """Get messages class for notifications. Override for crypto."""
        return CardPaymentMessages

    async def handle_successful_payment(self, payment_data: dict, bot: Bot) -> bool:
        """
        Handle successful payment with race condition protection.

        Uses SERIALIZABLE isolation with consistent lock ordering:
        1. users (via extend_subscription with FOR UPDATE)
        2. user_subscriptions
        3. payments

        Args:
            payment_data: Payment data from provider
            bot: Bot instance for notifications

        Returns:
            True if payment was processed, False otherwise
        """
        start_time = time.time()

        try:
            db = await get_database()
            order_id = self.get_order_id(payment_data)

            if not order_id:
                self.logger.error(f"{self.provider_name}: missing order_id")
                return False

            async with db.pool.acquire() as conn:
                async with conn.transaction():
                    # RACE CONDITION FIX: Lock payment row with FOR UPDATE
                    # This prevents duplicate processing even with concurrent webhooks
                    payment = await conn.fetchrow("""
                        SELECT
                            p.id,
                            p.user_id,
                            p.subscription_id,
                            p.status,
                            p.amount_rub,
                            p.metadata,
                            u.telegram_id,
                            u.lang,
                            s.name as subscription_name,
                            s.duration_days
                        FROM payments p
                        LEFT JOIN users u ON p.user_id = u.id
                        LEFT JOIN subscriptions s ON p.subscription_id = s.id
                        WHERE p.external_payment_id = $1
                        FOR UPDATE OF p
                    """, order_id)

                    if not payment:
                        self.logger.error(f"{self.provider_name} payment not found: {order_id}")
                        return False

                    # Check duplicate (now safe with FOR UPDATE lock)
                    if payment['status'] == 'completed':
                        self.logger.warning(f"Duplicate {self.provider_name} payment (race prevented): {order_id}")
                        self.metrics.inc_status('duplicate')
                        return False

                    # Check if this is a yearly subscription from metadata
                    payment_metadata = payment.get('metadata') or {}
                    if isinstance(payment_metadata, str):
                        try:
                            payment_metadata = json.loads(payment_metadata)
                        except:
                            payment_metadata = {}

                    is_yearly = payment_metadata.get('is_yearly', False)
                    if is_yearly:
                        duration_days = 365
                        self.logger.info(f"Processing yearly subscription payment: {order_id}")
                    else:
                        duration_days = payment.get('duration_days', 30)

                    # Lock users first via extend_subscription (consistent lock order)
                    await db.extend_subscription(
                        telegram_id=payment['telegram_id'],
                        subscription_id=payment['subscription_id'],
                        days=duration_days,
                        conn=conn
                    )

                    # Update payment status (after users lock)
                    metadata = self.get_metadata(payment_data)
                    await conn.execute("""
                        UPDATE payments
                        SET status = 'completed',
                            paid_at = $1,
                            metadata = metadata || $2::jsonb
                        WHERE external_payment_id = $3
                    """, datetime.now(), json.dumps(metadata), order_id)

                    # Get subscription expiry
                    user_info = await conn.fetchrow("""
                        SELECT subscription_expiry FROM users WHERE telegram_id = $1
                    """, payment['telegram_id'])

                    # Store for use after transaction
                    result_data = {
                        'user_id': payment['user_id'],
                        'telegram_id': payment['telegram_id'],
                        'lang': payment.get('lang', 'ru'),
                        'subscription_name': payment.get('subscription_name', ''),
                        'amount': payment['amount_rub'],
                        'expires_at': user_info['subscription_expiry'] if user_info else None
                    }

                    self.logger.info(f"{self.provider_name} payment {order_id} processed in transaction")

            # FIX: Invalidate cache and refresh materialized view after transaction commit
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(result_data["telegram_id"])
                self.logger.info(f"Cache invalidated for user {result_data['telegram_id']}")
            except Exception as e:
                self.logger.warning(f"Failed to invalidate cache: {e}")

            # FIX: Refresh materialized view (skipped when conn is passed to extend_subscription)
            try:
                await db.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view")
                self.logger.info("Materialized view refreshed")
            except Exception as e:
                self.logger.warning(f"Failed to refresh materialized view: {e}")

            # Process referral (outside transaction)
            await self._process_referral(db, result_data['user_id'], result_data['amount'])

            # Send notification (outside transaction)
            await self._send_success_notification(bot, result_data)

            # Record metrics
            processing_time = time.time() - start_time
            self.metrics.inc_status('success')
            self.metrics.observe_duration(processing_time)

            self.logger.info(f"{self.provider_name} payment processed: order_id={order_id}, time={processing_time:.3f}s")
            return True

        except Exception as e:
            self.logger.error(f"Error processing {self.provider_name} payment: {e}", exc_info=True)
            self.metrics.inc_status('error')

            # DLQ FIX: Add failed webhook to Dead Letter Queue for retry
            await add_to_dlq(
                provider=self.provider_name,
                webhook_path=f"/webhook/{self.provider_name}",
                payload=payment_data,
                error=e
            )

            return False

    async def handle_failed_payment(self, payment_data: dict, bot: Bot) -> bool:
        """
        Handle failed payment.

        Args:
            payment_data: Payment data from provider
            bot: Bot instance for notifications

        Returns:
            True if handled, False otherwise
        """
        try:
            db = await get_database()
            order_id = self.get_order_id(payment_data)

            if not order_id:
                self.logger.error(f"{self.provider_name}: missing order_id for failed payment")
                return False

            payment = await db.get_payment_by_external_id(order_id)
            if not payment:
                self.logger.error(f"{self.provider_name} payment not found: {order_id}")
                return False

            # Update status
            await db.update_payment_status_by_external_id(
                external_payment_id=order_id,
                status='failed',
                metadata=payment_data
            )

            # Send notification with retry logic
            telegram_id = payment['telegram_id']
            lang = payment.get('lang', 'ru')

            try:
                messages = self.get_messages_class()
                # RELIABILITY FIX: Use retry logic for Telegram API calls
                await retry_telegram_send(
                    bot.send_message,
                    chat_id=telegram_id,
                    text=messages.PAYMENT_FAILED_NOTIFICATION[lang],
                    parse_mode='HTML',
                    config=RetryConfig(max_attempts=3, base_delay=1.0, max_delay=10.0)
                )
            except Exception as e:
                self.logger.error(f"Error sending {self.provider_name} failure notification after retries: {e}")

            self.metrics.inc_status('failed')
            self.logger.info(f"{self.provider_name} payment failed: {order_id}")
            return True

        except Exception as e:
            self.logger.error(f"Error processing failed {self.provider_name} payment: {e}", exc_info=True)

            # DLQ FIX: Add to DLQ for retry
            await add_to_dlq(
                provider=self.provider_name,
                webhook_path=f"/webhook/{self.provider_name}",
                payload=payment_data,
                error=e
            )

            return False

    async def handle_cancelled_payment(self, payment_data: dict) -> bool:
        """Handle cancelled/expired payment."""
        try:
            db = await get_database()
            order_id = self.get_order_id(payment_data)

            if not order_id:
                return False

            await db.update_payment_status_by_external_id(
                external_payment_id=order_id,
                status='cancelled',
                metadata=payment_data
            )

            self.logger.info(f"{self.provider_name} payment cancelled: {order_id}")
            return True

        except Exception as e:
            self.logger.error(f"Error cancelling {self.provider_name} payment: {e}")
            return False

    async def _process_referral(self, db, user_id: int, amount: float):
        """Process referral payment."""
        try:
            from src.webhooks.selfwork_webhook import process_referral_payment
            await process_referral_payment(db, user_id, amount)
        except Exception as e:
            self.logger.warning(f"Referral processing error (non-critical): {e}")

    async def _send_success_notification(self, bot: Bot, data: dict):
        """Send success notification to user with retry logic."""
        try:
            expires_at = data['expires_at']
            expires_at_str = expires_at.strftime('%d.%m.%Y') if expires_at else 'unknown'

            messages = self.get_messages_class()
            success_message = messages.PAYMENT_SUCCESS_NOTIFICATION[data['lang']].format(
                subscription_name=data['subscription_name'],
                expires_at=expires_at_str,
                amount=data['amount']
            )

            # RELIABILITY FIX: Use retry logic for Telegram API calls
            await retry_telegram_send(
                bot.send_message,
                chat_id=data['telegram_id'],
                text=success_message,
                parse_mode='HTML',
                reply_markup=main_menu_button_only(data['lang']),
                config=RetryConfig(max_attempts=3, base_delay=1.0, max_delay=10.0)
            )

            self.logger.info(f"{self.provider_name} notification sent to user {data['telegram_id']}")

        except Exception as e:
            self.logger.error(f"Error sending {self.provider_name} notification after retries: {e}")


# =============================================================================
# WEBHOOK REGISTRATION HELPER
# =============================================================================

def register_webhook(
    app: web.Application,
    path: str,
    handler: Callable[[web.Request], web.Response],
    bot: Optional[Bot] = None,
    provider_name: str = ""
) -> None:
    """
    Register webhook endpoint in aiohttp application.

    Args:
        app: aiohttp Application
        path: Webhook URL path (e.g., '/webhook/aaio')
        handler: Async handler function
        bot: Bot instance (optional)
        provider_name: Provider name for logging
    """
    if bot:
        app['bot'] = bot

    app.router.add_post(path, handler)
    logger.info(f"{provider_name} webhook registered at {path}")


def get_bot_from_request(request: web.Request) -> Optional[Bot]:
    """Get bot instance from request app context."""
    bot = request.app.get('bot')
    if not bot:
        logger.error("Bot instance not found in app context")
    return bot
