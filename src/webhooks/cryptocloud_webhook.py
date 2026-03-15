#!/usr/bin/env python3
"""
CryptoCloud Webhook Handler
Обработка уведомлений о статусе криптоплатежей
Docs: https://docs.cryptocloud.plus/ru/api-reference-v2

DEDUPLICATION: Uses base_webhook_handler for common logic.
"""

import logging
from aiohttp import web
from aiogram import Bot

from src.services.cryptocloud_service import cryptocloud_service
from texts import CryptoPaymentMessages
from src.webhooks.webhook_security import rate_limit_webhook
from src.webhooks.base_webhook_handler import (
    setup_metrics,
    MetricsRecorder,
    BasePaymentProcessor,
    register_webhook,
    get_bot_from_request,
    WebhookResponse
)

logger = logging.getLogger(__name__)

# Setup metrics
_counter, _histogram, _available = setup_metrics('cryptocloud')
cryptocloud_metrics = MetricsRecorder(_counter, _histogram, _available)


class CryptoCloudPaymentProcessor(BasePaymentProcessor):
    """CryptoCloud-specific payment processor."""

    def get_order_id(self, payment_data: dict) -> str:
        return payment_data.get('order_id', '')

    def get_metadata(self, payment_data: dict) -> dict:
        return {
            'crypto_invoice_id': payment_data.get('invoice_id'),
            'crypto_currency': payment_data.get('currency'),
            'crypto_amount': payment_data.get('amount_crypto')
        }

    def get_messages_class(self) -> type:
        """Override for crypto-specific messages."""
        return CryptoPaymentMessages


# Global processor instance
cryptocloud_processor = CryptoCloudPaymentProcessor('cryptocloud', cryptocloud_metrics)


@rate_limit_webhook('cryptocloud')
async def cryptocloud_webhook_handler(request: web.Request) -> web.Response:
    """
    Основной обработчик webhook от CryptoCloud

    SECURITY FIX #4: Rate limiting added via decorator
    CryptoCloud отправляет JWT токен в параметре 'token'
    """
    try:
        # Получаем данные
        if request.content_type == 'application/json':
            payload = await request.json()
        else:
            payload = await request.post()

        logger.info("CryptoCloud webhook received")
        logger.debug(f"Payload keys: {list(payload.keys())}")

        # Извлекаем и верифицируем JWT токен
        token = payload.get('token')
        if not token:
            logger.warning("CryptoCloud webhook: no token provided")
            return WebhookResponse.missing_fields("token")

        # Верификация JWT
        decoded_data = cryptocloud_service.verify_webhook(token)
        if not decoded_data:
            logger.warning(f"CryptoCloud webhook: invalid token from {request.remote}")
            return WebhookResponse.unauthorized("Invalid token")

        logger.info(f"CryptoCloud webhook verified: {decoded_data}")

        # Получаем бота
        bot = get_bot_from_request(request)
        if not bot:
            return WebhookResponse.internal_error()

        # Обрабатываем статус
        status = decoded_data.get('status')
        order_id = decoded_data.get('order_id')

        if status == 'success':
            logger.info(f"CryptoCloud payment success: {order_id}")
            await cryptocloud_processor.handle_successful_payment(decoded_data, bot)

        elif status == 'fail':
            logger.info(f"CryptoCloud payment failed: {order_id}")
            await cryptocloud_processor.handle_failed_payment(decoded_data, bot)

        elif status == 'cancel':
            logger.info(f"CryptoCloud payment cancelled: {order_id}")
            await cryptocloud_processor.handle_cancelled_payment(decoded_data)

        else:
            logger.warning(f"CryptoCloud unknown status: {status}")

        return WebhookResponse.success()

    except Exception as e:
        logger.error(f"CryptoCloud webhook error: {e}", exc_info=True)
        return WebhookResponse.internal_error()


def register_cryptocloud_webhook(app: web.Application, bot: Bot = None) -> None:
    """Регистрация CryptoCloud webhook endpoint"""
    register_webhook(app, '/webhook/cryptocloud', cryptocloud_webhook_handler, bot, 'CryptoCloud')
