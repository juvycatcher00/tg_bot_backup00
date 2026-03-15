"""
Aaio Payment Service
Интеграция с платежным шлюзом Aaio для приема карт и СБП (РФ)
Docs: https://wiki.aaio.so/
"""

import aiohttp
import hashlib
import hmac
import logging
from typing import Optional, Dict, Any, List
from urllib.parse import urlencode
from config import config
# ERROR HANDLING FIX #16: Import standardized service error handler
from error_handling import service_error_handler

logger = logging.getLogger(__name__)


class AaioService:
    """Сервис для работы с Aaio API"""

    def __init__(self):
        self.api_key = config.AAIO_API_KEY
        self.merchant_id = config.AAIO_MERCHANT_ID
        self.secret_key_1 = config.AAIO_SECRET_KEY_1  # Для подписи заказа
        self.secret_key_2 = config.AAIO_SECRET_KEY_2  # Для проверки webhook
        self.api_url = config.AAIO_API_URL
        self.enabled = config.AAIO_ENABLED
        # RESOURCE CLEANUP FIX: Reuse HTTP session
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create a reusable HTTP session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30)
            )
        return self._session

    async def close(self):
        """Close HTTP session for cleanup."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None
            logger.info("Aaio HTTP session closed")

    @property
    def is_configured(self) -> bool:
        """Проверка что сервис настроен"""
        return bool(
            self.api_key and
            self.merchant_id and
            self.secret_key_1 and
            self.secret_key_2
        )

    def _get_headers(self) -> Dict[str, str]:
        """Получить заголовки для API запросов"""
        return {
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Api-Key": self.api_key
        }

    def _generate_sign(
        self,
        amount: float,
        currency: str,
        order_id: str
    ) -> str:
        """
        Генерация подписи для создания заказа

        Формат: SHA256(merchant_id:amount:currency:secret_key_1:order_id)
        """
        sign_string = f"{self.merchant_id}:{amount}:{currency}:{self.secret_key_1}:{order_id}"
        return hashlib.sha256(sign_string.encode()).hexdigest()

    def verify_webhook_sign(
        self,
        merchant_id: str,
        amount: str,
        currency: str,
        order_id: str,
        received_sign: str
    ) -> bool:
        """
        Проверка подписи webhook уведомления

        Формат: SHA256(merchant_id:amount:currency:secret_key_2:order_id)
        """
        sign_string = f"{merchant_id}:{amount}:{currency}:{self.secret_key_2}:{order_id}"
        expected_sign = hashlib.sha256(sign_string.encode()).hexdigest()
        # SECURITY FIX: Use constant-time comparison to prevent timing attacks
        return hmac.compare_digest(expected_sign, received_sign)

    # ERROR HANDLING FIX #16: Apply standardized error handler
    @service_error_handler(default_return=None, service_name="AaioService")
    async def get_payment_methods(self) -> Optional[Dict[str, Any]]:
        """
        Получить доступные методы оплаты

        Returns:
            Dict со списком методов или None при ошибке
        """
        if not self.is_configured:
            return None

        # RESOURCE CLEANUP FIX: Use reusable session
        session = await self._get_session()
        data = {"merchant_id": self.merchant_id}
        async with session.post(
            f"{self.api_url}/api/methods-pay",
            headers=self._get_headers(),
            data=urlencode(data)
        ) as response:
            result = await response.json()

            if result.get("type") == "success":
                return result.get("list", {})
            else:
                logger.error(f"❌ Aaio get methods error: {result}")
                return None

    @service_error_handler(default_return={"success": False, "error": "Service error"}, service_name="AaioService")
    async def create_payment(
        self,
        amount: float,
        order_id: str,
        currency: str = "RUB",
        method: Optional[str] = None,
        desc: Optional[str] = None,
        email: Optional[str] = None,
        lang: str = "ru",
        us_params: Optional[Dict[str, str]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Создать платеж и получить ссылку на оплату

        Args:
            amount: Сумма платежа
            order_id: ID заказа в нашей системе
            currency: Валюта (RUB, UAH, EUR, USD)
            method: Код метода оплаты (card, sbp и др.)
            desc: Описание заказа
            email: Email клиента
            lang: Язык интерфейса (ru, en)
            us_params: Пользовательские параметры (us_user_id, us_subscription_id и т.д.)

        Returns:
            Dict с URL оплаты или None при ошибке
        """
        if not self.is_configured:
            logger.error("Aaio не настроен")
            return None

        sign = self._generate_sign(amount, currency, order_id)

        payload = {
            "merchant_id": self.merchant_id,
            "amount": amount,
            "currency": currency,
            "order_id": order_id,
            "sign": sign,
            "lang": lang
        }

        if method:
            payload["method"] = method
        if desc:
            payload["desc"] = desc[:512]  # Max 512 символов
        if email:
            payload["email"] = email

        # Добавляем пользовательские параметры
        if us_params:
            for key, value in us_params.items():
                if key.startswith("us_"):
                    payload[key] = value

        # RESOURCE CLEANUP FIX: Use reusable session
        session = await self._get_session()
        async with session.post(
            f"{self.api_url}/merchant/get_pay_url",
            headers=self._get_headers(),
            data=urlencode(payload)
        ) as response:
            result = await response.json()

            if result.get("type") == "success":
                pay_url = result.get("url")
                logger.info(f"✅ Aaio payment created: {order_id}")
                return {
                    "success": True,
                    "pay_url": pay_url,
                    "order_id": order_id,
                    "amount": amount,
                    "currency": currency
                }
            else:
                logger.error(f"❌ Aaio create payment error: {result}")
                return {
                    "success": False,
                    "error": result.get("message", "Unknown error"),
                    "code": result.get("code")
                }

    @service_error_handler(default_return={"success": False, "error": "Service error"}, service_name="AaioService")
    async def get_payment_info(self, order_id: str) -> Optional[Dict[str, Any]]:
        """
        Получить информацию о платеже

        Args:
            order_id: ID заказа в нашей системе

        Returns:
            Dict с информацией о платеже
        """
        if not self.is_configured:
            return None

        payload = {
            "merchant_id": self.merchant_id,
            "order_id": order_id
        }

        # RESOURCE CLEANUP FIX: Use reusable session
        session = await self._get_session()
        async with session.post(
            f"{self.api_url}/api/info-pay",
            headers=self._get_headers(),
            data=urlencode(payload)
        ) as response:
            result = await response.json()

            if result.get("type") == "success":
                return {
                    "success": True,
                    "id": result.get("id"),
                    "order_id": result.get("order_id"),
                    "status": result.get("status"),  # success, in_process, expired, hold
                    "amount": result.get("amount"),
                    "currency": result.get("currency"),
                    "profit": result.get("profit"),
                    "commission": result.get("commission"),
                    "date": result.get("date"),
                    "complete_date": result.get("complete_date")
                }
            else:
                logger.error(f"❌ Aaio get info error: {result}")
                return {
                    "success": False,
                    "error": result.get("message")
                }

    @service_error_handler(default_return=None, service_name="AaioService")
    async def get_balance(self) -> Optional[Dict[str, Any]]:
        """
        Получить баланс аккаунта

        Returns:
            Dict с балансами в разных валютах
        """
        if not self.is_configured:
            return None

        # RESOURCE CLEANUP FIX: Use reusable session
        session = await self._get_session()
        async with session.post(
            f"{self.api_url}/api/balance",
            headers=self._get_headers()
        ) as response:
            result = await response.json()

            if result.get("type") == "success":
                return result.get("balance", {})
            else:
                logger.error(f"❌ Aaio get balance error: {result}")
                return None


# Глобальный экземпляр сервиса
aaio_service = AaioService()
