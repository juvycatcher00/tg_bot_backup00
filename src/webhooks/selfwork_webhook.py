#!/usr/bin/env python3
"""
Selfwork.ru Webhook Handler
Обработка уведомлений о статусе платежей

DEDUPLICATION: Uses base_webhook_handler for common logic.
Note: process_referral_payment is kept here as it's imported by other modules.
"""

import logging
import json
from typing import Any
from aiohttp import web
from aiogram import Bot

from src.services.selfwork_payment_service import selfwork_service
from config import config
from src.webhooks.webhook_security import rate_limit_webhook
from src.webhooks.base_webhook_handler import (
    setup_metrics,
    MetricsRecorder,
    BasePaymentProcessor,
    register_webhook as base_register_webhook,
    get_bot_from_request,
    WebhookResponse
)

logger = logging.getLogger(__name__)

# Setup metrics
_counter, _histogram, _available = setup_metrics('selfwork')
selfwork_metrics = MetricsRecorder(_counter, _histogram, _available)


class SelfworkPaymentProcessor(BasePaymentProcessor):
    """Selfwork-specific payment processor."""

    def get_order_id(self, payment_data: dict) -> str:
        return payment_data.get('order_id', '')

    def get_metadata(self, payment_data: dict) -> dict:
        return {
            'event': payment_data.get('event'),
            'status': payment_data.get('status')
        }


# Global processor instance
selfwork_processor = SelfworkPaymentProcessor('selfwork', selfwork_metrics)


# =============================================================================
# REFERRAL PROCESSING (kept here for backward compatibility - used by other modules)
# =============================================================================

async def process_referral_payment(db: Any, user_id: int, amount: float) -> None:
    """
    Обработка реферальной программы при успешном платеже

    Args:
        db: Экземпляр базы данных
        user_id: ID пользователя
        amount: Сумма платежа в рублях
    """
    try:
        # Проверяем, есть ли у пользователя реферер
        user = await db.fetchrow(
            "SELECT id, referred_by_user_id, referred_by_partner_id, partner_payment_split FROM users WHERE id = $1",
            user_id
        )

        if not user:
            return

        # Если есть реферер-пользователь
        if user['referred_by_user_id']:
            # Начисляем бонус рефереру (например, 10% от суммы)
            referral_bonus = amount * 0.1

            await db.execute("""
                INSERT INTO referral_rewards (
                    referrer_id, referred_id, payment_amount,
                    reward_amount, reward_type, status
                ) VALUES ($1, $2, $3, $4, 'cash', 'pending')
            """, user['referred_by_user_id'], user_id, amount, referral_bonus)

            logger.info(
                f"Referral reward created: referrer={user['referred_by_user_id']}, "
                f"amount={referral_bonus}"
            )

        # Если есть партнер-реферер
        if user['referred_by_partner_id']:
            # Получить процент сплита из настроек пользователя
            partner_payment_split = user.get('partner_payment_split', 20)

            # Рассчитать комиссию партнера (от цены СО СКИДКОЙ)
            partner_rub = amount * (partner_payment_split / 100)

            # Получаем данные платежа для полной записи
            payment = await db.fetchrow("""
                SELECT id, subscription_id, subscription_name
                FROM payments
                WHERE user_id = $1
                ORDER BY created_at DESC
                LIMIT 1
            """, user_id)

            if payment:
                # Вызвать record_referral_payment с правильными параметрами
                await db.record_referral_payment(
                    payment_id=payment['id'],
                    user_id=user['id'],
                    partner_id=user['referred_by_partner_id'],
                    promocode_id=None,
                    promocode_code=None,
                    payment_amount=0.00,  # USD = 0
                    subscription_id=payment['subscription_id'],
                    subscription_name=payment.get('subscription_name', f"Subscription {payment['subscription_id']}"),
                    payment_amount_stars=0,  # Stars = 0
                    payment_amount_rub=partner_rub
                )

                logger.info(
                    f"Partner commission created: partner={user['referred_by_partner_id']}, "
                    f"amount_rub={partner_rub}, split={partner_payment_split}%"
                )
            else:
                logger.warning(f"No payment found for user_id={user_id}")

    except Exception as e:
        logger.error(f"Error processing referral payment: {e}")


# =============================================================================
# WEBHOOK HANDLER
# =============================================================================

@rate_limit_webhook('selfwork')
async def selfwork_webhook_handler(request: web.Request) -> web.Response:
    """
    Основной обработчик webhook от Selfwork.ru

    SECURITY FIX #4: Rate limiting added via decorator

    Args:
        request: HTTP запрос от Selfwork.ru

    Returns:
        HTTP ответ
    """
    try:
        # Получаем тело запроса
        body = await request.text()

        # Парсим JSON
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON in webhook: {body}")
            return WebhookResponse.invalid_json()

        # Извлекаем подпись из тела запроса (не из заголовков!)
        signature = payload.get('signature', '')

        # Создаем копию payload без поля signature для проверки
        payload_without_sig = {k: v for k, v in payload.items() if k != 'signature'}

        # SECURITY FIX #3: Only log non-sensitive webhook metadata
        logger.info("===== SELFWORK WEBHOOK RECEIVED =====")
        logger.info(f"Event: {payload.get('event')}, Status: {payload.get('status')}, Order: {payload.get('order_id')}")

        # Валидация подписи
        if not selfwork_service.verify_webhook_signature(payload_without_sig, signature):
            logger.warning(f"Invalid webhook signature from {request.remote}")
            return WebhookResponse.unauthorized("Invalid signature")

        logger.info("Signature valid! Processing webhook...")

        # Получаем бота из app context
        bot = get_bot_from_request(request)
        if not bot:
            return WebhookResponse.internal_error()

        # Обрабатываем разные типы событий
        event_type = payload.get('event')
        status = payload.get('status')

        logger.info(f"Event type: {event_type}, Status: {status}")

        # Если нет event, но есть status - используем status
        if not event_type and status:
            logger.info(f"No 'event' field, using 'status' field instead: {status}")
            if status == 'succeeded':
                event_type = 'payment.succeeded'
            elif status == 'failed':
                event_type = 'payment.failed'
            elif status == 'cancelled':
                event_type = 'payment.cancelled'

        if event_type == 'payment.succeeded':
            logger.info(f"Processing successful payment for order {payload.get('order_id')}")
            await selfwork_processor.handle_successful_payment(payload, bot)

        elif event_type == 'payment.failed':
            logger.info(f"Processing failed payment for order {payload.get('order_id')}")
            await selfwork_processor.handle_failed_payment(payload, bot)

        elif event_type == 'payment.cancelled':
            logger.info(f"Processing cancelled payment for order {payload.get('order_id')}")
            await selfwork_processor.handle_cancelled_payment(payload)

        else:
            logger.warning(f"Unknown webhook event type: {event_type}, status: {status}")

        return WebhookResponse.success()

    except Exception as e:
        logger.error(f"Error processing webhook: {e}", exc_info=True)
        return WebhookResponse.internal_error()


# =============================================================================
# REGISTRATION AND SERVER
# =============================================================================

def register_webhook_handler(app: web.Application, bot: Bot = None) -> None:
    """
    Регистрация webhook endpoint в aiohttp приложении

    Args:
        app: aiohttp Application
        bot: Экземпляр бота (опционально)
    """
    base_register_webhook(app, config.WEBHOOK_PATH, selfwork_webhook_handler, bot, 'Selfwork')


# Alias for backward compatibility (imported in main.py)
register_webhook = register_webhook_handler


async def start_webhook_server(bot: Bot, host: str = '0.0.0.0', port: int = 8443) -> web.AppRunner:
    """
    Запуск webhook сервера

    Args:
        bot: Экземпляр бота
        host: Хост для прослушивания
        port: Порт для прослушивания

    Returns:
        web.AppRunner: Runner приложения
    """
    # Создаем приложение
    app = web.Application()

    # Регистрируем webhook
    register_webhook_handler(app, bot)

    # Создаем и запускаем runner
    runner = web.AppRunner(app)
    await runner.setup()

    # Создаем сайт
    site = web.TCPSite(runner, host=host, port=port)
    await site.start()

    logger.info(f"Webhook server started at http://{host}:{port}")

    return runner
