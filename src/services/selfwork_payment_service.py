#!/usr/bin/env python3
"""
Сервис для работы с API Selfwork.ru (Самозанятые.рф)
Обеспечивает создание платежей, проверку статуса и отмену
"""

import aiohttp
import asyncio
import hashlib
import hmac
import json
import logging
import uuid
from typing import Dict, Optional
from datetime import datetime
from urllib.parse import quote
from config import config
from src.utils.retry import RetryConfig, with_retry, HTTP_RETRYABLE_EXCEPTIONS

logger = logging.getLogger(__name__)


class SelfworkPaymentService:
    """Сервис для интеграции с API Selfwork.ru"""

    def __init__(self):
        self.api_key = config.SELFWORK_API_KEY
        self.merchant_id = config.SELFWORK_MERCHANT_ID
        self.base_url = config.SELFWORK_API_URL
        self.return_url = config.SELFWORK_RETURN_URL
        self.webhook_url = config.SELFWORK_WEBHOOK_URL
        self.timeout = aiohttp.ClientTimeout(total=30)

    def _generate_signature(self, order_id: str, amount: float, item_name: str, item_quantity: str = "1") -> str:
        """
        Генерация подписи для запроса по документации Selfwork.ru
        Правильная формула (из примера на Habr):
        SHA256(order_id + amount + info[0][name] + info[0][quantity] + info[0][amount] + API_KEY)

        Args:
            order_id: ID заказа
            amount: Сумма платежа (в копейках)
            item_name: Название товара/услуги
            item_quantity: Количество товара (по умолчанию "1")

        Returns:
            str: HEX представление подписи
        """
        # ВАЖНО: формула включает все параметры товара!
        # order_id + amount + info[0][name] + info[0][quantity] + info[0][amount] + api_key
        signature_string = f"{order_id}{amount}{item_name}{item_quantity}{amount}{self.api_key}"

        # Генерируем SHA256
        signature = hashlib.sha256(signature_string.encode()).hexdigest()

        logger.debug(f"Generated signature for: order_id={order_id}, amount={amount}, item={item_name}, qty={item_quantity}")
        return signature

    def _build_query_string(self, data: dict) -> str:
        """
        Построение query string из словаря параметров.

        НЕ кодирует URL, т.к. Telegram автоматически закодирует его
        при создании InlineKeyboardButton с url параметром.

        Args:
            data: Словарь с параметрами

        Returns:
            str: Незакодированный query string
        """
        # Просто склеиваем параметры без URL-кодирования
        # Telegram сам закодирует URL при создании inline кнопки
        parts = []
        for key, value in data.items():
            parts.append(f"{key}={value}")
        return '&'.join(parts)

    async def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict] = None,
        use_auth: bool = True
    ) -> Dict:
        """
        Базовый метод для HTTP запросов к API с retry логикой.

        RELIABILITY FIX: Added retry logic for transient network errors.

        Args:
            method: HTTP метод (GET, POST, DELETE)
            endpoint: API endpoint
            data: Данные для отправки
            use_auth: Использовать ли аутентификацию (HTTP Basic Auth)

        Returns:
            Dict: Ответ от API
        """
        url = f"{self.base_url}{endpoint}"

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }

        # Подготавливаем HTTP Basic Auth согласно документации
        auth = None
        if use_auth:
            auth = aiohttp.BasicAuth(
                login=str(self.merchant_id),
                password=self.api_key
            )

        # Retry configuration for external API calls
        retry_config = RetryConfig(max_attempts=3, base_delay=1.0, max_delay=10.0)

        async def do_request() -> Dict:
            """Inner function that performs the actual request."""
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                if method == 'GET':
                    async with session.get(url, headers=headers, auth=auth) as response:
                        return await self._process_response(response, endpoint)
                elif method == 'POST':
                    payload = json.dumps(data, ensure_ascii=False) if data else None
                    async with session.post(url, headers=headers, data=payload, auth=auth) as response:
                        return await self._process_response(response, endpoint)
                elif method == 'DELETE':
                    async with session.delete(url, headers=headers, auth=auth) as response:
                        return await self._process_response(response, endpoint)
                else:
                    return {'success': False, 'error': 'Invalid HTTP method'}

        # Execute with retry logic
        last_error = None
        for attempt in range(retry_config.max_attempts):
            try:
                return await do_request()

            except HTTP_RETRYABLE_EXCEPTIONS as e:
                last_error = e
                if attempt < retry_config.max_attempts - 1:
                    delay = retry_config.calculate_delay(attempt)
                    logger.warning(
                        f"Selfwork API request failed (attempt {attempt + 1}/{retry_config.max_attempts}): "
                        f"{type(e).__name__}: {e}. Retrying in {delay:.2f}s..."
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error(f"Selfwork API request failed after {retry_config.max_attempts} attempts: {e}")

            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON response: {e}", exc_info=True)
                return {
                    'success': False,
                    'error': 'invalid_response',
                    'message': 'Некорректный ответ от API'
                }

            except Exception as e:
                logger.error(f"Unexpected error: {e}", exc_info=True)
                return {
                    'success': False,
                    'error': 'internal_error',
                    'message': 'Внутренняя ошибка'
                }

        # All retries exhausted
        return {
            'success': False,
            'error': 'network_error',
            'message': f'Ошибка сети после {retry_config.max_attempts} попыток: {last_error}'
        }

    async def _process_response(self, response: aiohttp.ClientResponse, endpoint: str) -> Dict:
        """Process HTTP response and return result dict."""
        response_data = await response.json()

        # Check for 5xx errors - these should trigger retry
        if response.status >= 500:
            raise aiohttp.ClientResponseError(
                response.request_info,
                response.history,
                status=response.status,
                message=f"Server error: {response.status}"
            )

        # Check for 4xx errors - don't retry these
        if response.status >= 400:
            logger.error(
                f"API error: {response.status}, "
                f"endpoint: {endpoint}, "
                f"response: {response_data}"
            )
            return {
                'success': False,
                'error': response_data.get('error', 'Unknown error'),
                'message': response_data.get('message', 'API request failed')
            }

        # Success
        if 'success' not in response_data:
            response_data['success'] = True

        return response_data

    async def create_payment(
        self,
        amount: float,
        subscription_id: int,
        user_id: int,
        description: str,
        order_id: Optional[str] = None
    ) -> Dict:
        """
        Создание платежа через API Selfwork.ru (Smart Payment)

        Args:
            amount: Сумма в рублях
            subscription_id: ID подписки
            user_id: ID пользователя в нашей БД
            description: Описание платежа
            order_id: Уникальный ID заказа (генерируется автоматически)

        Returns:
            {
                'success': bool,
                'payment_url': str,
                'order_id': str,
                'amount': float
            }
        """
        # Генерируем уникальный ID заказа если не передан
        if not order_id:
            order_id = f"order_{user_id}_{subscription_id}_{uuid.uuid4().hex[:8]}"

        # Сумма в копейках (API требует целое число копеек)
        amount_kopecks = int(amount * 100)

        # Генерируем подпись ПЕРЕД созданием payment_data
        signature = self._generate_signature(order_id, amount_kopecks, description)

        # Подготовка данных для запроса (application/x-www-form-urlencoded)
        # Формат согласно документации Selfwork: info[0][name], info[0][quantity], info[0][amount]
        # ВАЖНО: callback_url НЕ передается в запросе - он настроен в личном кабинете!
        payment_data = {
            'order_id': order_id,
            'amount': str(amount_kopecks),  # В копейках, строка
            'info[0][name]': description,  # Название товара/услуги
            'info[0][quantity]': '1',
            'info[0][amount]': str(amount_kopecks),
            'signature': signature
        }

        logger.info(
            f"Creating payment: amount={amount} RUB ({amount_kopecks} копеек), "
            f"user_id={user_id}, subscription_id={subscription_id}, "
            f"order_id={order_id}"
        )

        # Отправляем запрос на создание платежа
        url = f"{self.base_url}/merchant/v1/init"

        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                # Пробуем с автоматическими редиректами, чтобы получить финальный URL
                # ВАЖНО: Согласно документации /merchant/v1/init НЕ требует аутентификации!
                # Но требует заголовки Origin и Referer
                headers = {
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'Origin': 'https://juvycatcher.ru/',
                    'Referer': 'juvycatcher.ru'
                }
                async with session.post(
                    url,
                    data=payment_data,
                    headers=headers,
                    allow_redirects=True  # Следуем редиректам для получения финального URL
                ) as response:
                    response_text = await response.text()

                    # Логируем финальный URL после всех редиректов
                    final_url = str(response.url)

                    logger.info(
                        f"Selfwork API response: status={response.status}, "
                        f"final_url={final_url}, "
                        f"redirect_history={'->'.join([str(h.url) for h in response.history])}"
                    )

                    logger.debug(
                        f"Response headers: {dict(response.headers)}, "
                        f"body_preview={response_text[:200]}"
                    )

                    # Если есть история редиректов, используем финальный URL
                    if response.history:
                        # Был редирект - финальный URL и есть ссылка на оплату
                        payment_url = final_url

                        logger.info(
                            f"Payment created successfully (redirect): order_id={order_id}, "
                            f"redirects={len(response.history)}, "
                            f"payment_url={payment_url}"
                        )

                        return {
                            'success': True,
                            'payment_url': payment_url,
                            'order_id': order_id,
                            'amount': amount
                        }

                    # Если редиректа не было, но статус 302
                    if response.status == 302:
                        payment_url = response.headers.get('Location')

                        if not payment_url:
                            logger.error("302 redirect received but no Location header")
                            return {
                                'success': False,
                                'error': 'no_payment_url',
                                'message': 'API не вернул ссылку на оплату'
                            }

                        logger.info(
                            f"Payment created successfully (302): order_id={order_id}, "
                            f"payment_url={payment_url}"
                        )

                        return {
                            'success': True,
                            'payment_url': payment_url,
                            'order_id': order_id,
                            'amount': amount
                        }

                    # Если 200, то Smart Payment возвращает HTML страницу
                    # Используем промежуточную страницу для POST редиректа
                    elif response.status == 200:
                        # Проверяем, это HTML страница оплаты
                        if 'text/html' in response.headers.get('Content-Type', ''):
                            # Строим ссылку на промежуточную страницу, которая отправит POST форму
                            # Используем HTTPS через Nginx
                            # Согласно документации: передаем только обязательные параметры
                            # ВАЖНО: URL-кодируем параметры, особенно name (может содержать кириллицу)
                            redirect_base = "https://juvycatcher.ru/pay/selfwork/init"
                            payment_url = (
                                f"{redirect_base}?"
                                f"order_id={quote(payment_data['order_id'])}&"
                                f"amount={payment_data['amount']}&"
                                f"name={quote(payment_data['info[0][name]'])}&"
                                f"quantity={payment_data['info[0][quantity]']}&"
                                f"signature={payment_data['signature']}"
                            )

                            logger.info(
                                f"Payment created successfully (200 HTML via redirect): order_id={order_id}, "
                                f"payment_url={payment_url}"
                            )

                            return {
                                'success': True,
                                'payment_url': payment_url,
                                'order_id': order_id,
                                'amount': amount
                            }

                        # Пробуем JSON
                        try:
                            data = await response.json()
                            payment_url = data.get('payment_url') or data.get('url') or data.get('redirect_url')

                            if payment_url:
                                logger.info(
                                    f"Payment created successfully (200 JSON): order_id={order_id}, "
                                    f"payment_url={payment_url}"
                                )
                                return {
                                    'success': True,
                                    'payment_url': payment_url,
                                    'order_id': order_id,
                                    'amount': amount
                                }
                            else:
                                logger.error(f"200 OK but no payment_url in JSON: {data}")
                                return {
                                    'success': False,
                                    'error': 'no_payment_url',
                                    'message': 'API не вернул ссылку на оплату'
                                }
                        except Exception as e:
                            # CRITICAL: Payment API response parsing failed
                            logger.error(
                                f"200 OK but unexpected response format: {response_text[:200]}, "
                                f"Exception: {e}",
                                exc_info=True
                            )
                            return {
                                'success': False,
                                'error': 'invalid_response',
                                'message': 'Некорректный ответ от API'
                            }

                    else:
                        logger.error(
                            f"Failed to create payment: status={response.status}, "
                            f"response={response_text[:500]}"
                        )
                        return {
                            'success': False,
                            'error': 'payment_creation_failed',
                            'message': f'API вернул ошибку: {response.status}'
                        }

        except Exception as e:
            logger.error(f"Error creating payment: {e}", exc_info=True)
            return {
                'success': False,
                'error': 'internal_error',
                'message': str(e)
            }

    async def check_payment_status(self, order_id: str) -> Dict:
        """
        Проверка статуса платежа

        Args:
            order_id: ID заказа

        Returns:
            {
                'success': bool,
                'status': str,  # pending, succeeded, failed, cancelled
                'order_id': str,
                'amount': float,
                'paid_at': str (optional)
            }
        """
        logger.info(f"Checking payment status: order_id={order_id}")

        result = await self._make_request(
            'GET',
            f'/merchant/v1/status?order_id={order_id}'
        )

        if result.get('success'):
            logger.info(
                f"Payment status: order_id={order_id}, "
                f"status={result.get('status')}"
            )

        return result

    async def cancel_payment(self, order_id: str) -> bool:
        """
        Отмена платежа

        Args:
            order_id: ID заказа

        Returns:
            bool: True если отмена успешна
        """
        logger.info(f"Cancelling payment: order_id={order_id}")

        result = await self._make_request(
            'POST',
            f'/merchant/v1/cancel',
            {'order_id': order_id}
        )

        success = result.get('success', False)
        if success:
            logger.info(f"Payment cancelled: order_id={order_id}")
        else:
            logger.error(f"Failed to cancel payment: {result.get('error')}")

        return success

    async def get_payment_link(self, order_id: str) -> Optional[str]:
        """
        Получение ссылки на оплату

        Args:
            order_id: ID заказа

        Returns:
            str: URL для оплаты или None
        """
        result = await self.check_payment_status(order_id)

        if result.get('success'):
            return result.get('payment_url')

        return None

    def verify_webhook_signature(self, payload: Dict, signature: str) -> bool:
        """
        Проверка подписи webhook уведомления

        Согласно официальной документации Selfwork:
        SHA256(order_id + amount + api_key)

        Args:
            payload: Данные webhook
            signature: Подпись из заголовка

        Returns:
            bool: True если подпись валидна
        """
        # Создаем строку для проверки подписи
        order_id = payload.get('order_id', '')
        amount = payload.get('amount', 0)

        # ВАЖНО: Согласно документации - только order_id + amount + api_key
        # БЕЗ status!
        signature_string = f"{order_id}{amount}{self.api_key}"
        expected_signature = hashlib.sha256(signature_string.encode()).hexdigest()

        is_valid = hmac.compare_digest(expected_signature, signature)

        if not is_valid:
            # SECURITY: Mask signatures in logs to prevent information leakage
            exp_masked = f"{expected_signature[:8]}...{expected_signature[-4:]}"
            sig_masked = f"{signature[:8]}...{signature[-4:]}" if len(signature) > 12 else "***"
            logger.warning(
                f"Invalid webhook signature! "
                f"Expected: {exp_masked}, Got: {sig_masked}"
            )
            logger.debug(f"Signature calculation: SHA256(order_id + amount + API_KEY)")

        return is_valid


# Глобальный экземпляр сервиса
selfwork_service = SelfworkPaymentService()
