#!/usr/bin/env python3
"""
YooMoney Webhook Handler
Обработка HTTP-уведомлений о входящих платежах через YooMoney
Docs: https://yoomoney.ru/docs/payment-buttons/using-api/notifications

DEDUPLICATION: Uses base_webhook_handler for common logic.
"""

import logging
from aiohttp import web
from aiogram import Bot

from src.services.yoomoney_service import yoomoney_service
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
_counter, _histogram, _available = setup_metrics('yoomoney')
yoomoney_metrics = MetricsRecorder(_counter, _histogram, _available)


class YooMoneyPaymentProcessor(BasePaymentProcessor):
    """YooMoney-specific payment processor."""

    def get_order_id(self, payment_data: dict) -> str:
        # YooMoney uses 'label' as order_id
        return payment_data.get('label', '')

    def get_metadata(self, payment_data: dict) -> dict:
        return {
            'yoomoney_operation_id': payment_data.get('operation_id'),
            'yoomoney_amount': payment_data.get('amount'),
            'notification_type': payment_data.get('notification_type'),
            'sender': payment_data.get('sender', ''),
            'codepro': payment_data.get('codepro', 'false'),
            'currency': payment_data.get('currency', '643')
        }


# Global processor instance
yoomoney_processor = YooMoneyPaymentProcessor('yoomoney', yoomoney_metrics)


@rate_limit_webhook('yoomoney')
async def yoomoney_webhook_handler(request: web.Request) -> web.Response:
    """
    Основной обработчик HTTP-уведомлений от YooMoney

    SECURITY FIX #4: Rate limiting added via decorator
    YooMoney отправляет POST с form-urlencoded данными
    Формат подписи: SHA1(notification_type&operation_id&amount&currency&datetime&sender&codepro&notification_secret&label)

    Параметры уведомления:
    - notification_type: тип уведомления (p2p-incoming / card-incoming)
    - operation_id: ID операции в истории кошелька
    - amount: сумма, зачисленная на счёт
    - withdraw_amount: сумма списанная со счёта отправителя
    - currency: код валюты (643 = рубли)
    - datetime: дата и время операции
    - sender: номер кошелька отправителя (для p2p) или пустая строка (для карт)
    - codepro: всегда "false"
    - label: метка платежа (наш order_id)
    - sha1_hash: подпись для проверки подлинности
    - unaccepted: флаг что перевод защищен кодом протекции
    """
    try:
        # Получаем данные (form-urlencoded)
        payload = await request.post()
        payload = dict(payload)

        logger.info("YooMoney webhook received")
        logger.debug(f"Payload: {payload}")

        # Извлекаем данные для верификации
        notification_type = payload.get('notification_type', '')
        operation_id = payload.get('operation_id', '')
        amount = payload.get('amount', '')
        currency = payload.get('currency', '')
        datetime_str = payload.get('datetime', '')
        sender = payload.get('sender', '')
        codepro = payload.get('codepro', 'false')
        label = payload.get('label', '')
        sha1_hash = payload.get('sha1_hash', '')
        unaccepted = payload.get('unaccepted', 'false')

        # Проверяем обязательные поля
        if not all([notification_type, operation_id, amount, currency, datetime_str, sha1_hash]):
            logger.warning("YooMoney webhook: missing required fields")
            return WebhookResponse.missing_fields("notification_type, operation_id, amount, currency, datetime, sha1_hash")

        # Проверяем что платеж не защищен кодом протекции
        if unaccepted == 'true':
            logger.warning(f"YooMoney webhook: payment with code protection, label={label}")
            return WebhookResponse.success()  # Acknowledge but don't process

        # Верификация подписи
        if not yoomoney_service.verify_notification(
            notification_type=notification_type,
            operation_id=operation_id,
            amount=amount,
            currency=currency,
            datetime_str=datetime_str,
            sender=sender,
            codepro=codepro,
            label=label,
            received_sha1_hash=sha1_hash
        ):
            logger.warning(f"YooMoney webhook: invalid signature from {request.remote}")
            yoomoney_metrics.inc_status('invalid_signature')
            return WebhookResponse.unauthorized("Invalid signature")

        logger.info(f"YooMoney webhook verified for label: {label}")

        # Получаем бота
        bot = get_bot_from_request(request)
        if not bot:
            return WebhookResponse.internal_error()

        # Обрабатываем платеж (YooMoney отправляет уведомление только при успешном зачислении)
        await yoomoney_processor.handle_successful_payment(payload, bot)

        # YooMoney ожидает HTTP 200 для подтверждения получения
        return WebhookResponse.success()

    except Exception as e:
        logger.error(f"YooMoney webhook error: {e}", exc_info=True)
        yoomoney_metrics.inc_status('error')
        return WebhookResponse.internal_error()


def register_yoomoney_webhook(app: web.Application, bot: Bot = None) -> None:
    """Регистрация YooMoney webhook endpoint"""
    register_webhook(app, '/webhook/yoomoney', yoomoney_webhook_handler, bot, 'YooMoney')
