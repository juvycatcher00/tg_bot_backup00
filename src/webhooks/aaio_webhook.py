#!/usr/bin/env python3
"""
Aaio Webhook Handler
Обработка уведомлений о статусе платежей через Aaio (карты/СБП)
Docs: https://wiki.aaio.so/

DEDUPLICATION: Uses base_webhook_handler for common logic.
"""

import logging
from aiohttp import web
from aiogram import Bot

from src.services.aaio_service import aaio_service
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
_counter, _histogram, _available = setup_metrics('aaio')
aaio_metrics = MetricsRecorder(_counter, _histogram, _available)


class AaioPaymentProcessor(BasePaymentProcessor):
    """Aaio-specific payment processor."""

    def get_order_id(self, payment_data: dict) -> str:
        return payment_data.get('order_id', '')

    def get_metadata(self, payment_data: dict) -> dict:
        return {
            'aaio_id': payment_data.get('id'),
            'aaio_method': payment_data.get('method'),
            'profit': payment_data.get('profit'),
            'commission': payment_data.get('commission')
        }


# Global processor instance
aaio_processor = AaioPaymentProcessor('aaio', aaio_metrics)


@rate_limit_webhook('aaio')
async def aaio_webhook_handler(request: web.Request) -> web.Response:
    """
    Основной обработчик webhook от Aaio

    SECURITY FIX #4: Rate limiting added via decorator
    Aaio отправляет POST с form-urlencoded данными
    Формат подписи: SHA256(merchant_id:amount:currency:secret_key_2:order_id)
    """
    try:
        # Получаем данные (form-urlencoded)
        payload = await request.post()
        payload = dict(payload)

        logger.info("Aaio webhook received")
        logger.debug(f"Payload keys: {list(payload.keys())}")

        # Извлекаем данные для верификации
        merchant_id = payload.get('merchant_id', '')
        amount = payload.get('amount', '')
        currency = payload.get('currency', '')
        order_id = payload.get('order_id', '')
        sign = payload.get('sign', '')

        if not all([merchant_id, amount, currency, order_id, sign]):
            logger.warning("Aaio webhook: missing required fields")
            return WebhookResponse.missing_fields("merchant_id, amount, currency, order_id, sign")

        # Верификация подписи
        if not aaio_service.verify_webhook_sign(merchant_id, amount, currency, order_id, sign):
            logger.warning(f"Aaio webhook: invalid signature from {request.remote}")
            return WebhookResponse.unauthorized("Invalid signature")

        logger.info(f"Aaio webhook verified for order: {order_id}")

        # Получаем бота
        bot = get_bot_from_request(request)
        if not bot:
            return WebhookResponse.internal_error()

        # Обрабатываем статус
        status = payload.get('status', 'success')

        if status == 'success':
            logger.info(f"Aaio payment success: {order_id}")
            await aaio_processor.handle_successful_payment(payload, bot)

        elif status == 'expired':
            logger.info(f"Aaio payment expired: {order_id}")
            await aaio_processor.handle_cancelled_payment(payload)

        elif status == 'hold':
            logger.info(f"Aaio payment on hold: {order_id}")
            # Платеж заморожен - можно уведомить пользователя

        else:
            logger.warning(f"Aaio unknown status: {status}")

        return WebhookResponse.success()

    except Exception as e:
        logger.error(f"Aaio webhook error: {e}", exc_info=True)
        return WebhookResponse.internal_error()


def register_aaio_webhook(app: web.Application, bot: Bot = None) -> None:
    """Регистрация Aaio webhook endpoint"""
    register_webhook(app, '/webhook/aaio', aaio_webhook_handler, bot, 'Aaio')
