"""
CryptoCloud Payment Service
Интеграция с платежным шлюзом CryptoCloud для приема криптовалюты
Docs: https://docs.cryptocloud.plus/ru/api-reference-v2
"""

import aiohttp
import jwt
import logging
from typing import Optional, Dict, Any
from datetime import datetime
from config import config

logger = logging.getLogger(__name__)


class CryptoCloudService:
    """Сервис для работы с CryptoCloud API"""

    def __init__(self):
        self.api_key = config.CRYPTOCLOUD_API_KEY
        self.shop_id = config.CRYPTOCLOUD_SHOP_ID
        self.secret_key = config.CRYPTOCLOUD_SECRET_KEY
        self.api_url = config.CRYPTOCLOUD_API_URL
        self.enabled = config.CRYPTOCLOUD_ENABLED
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
            logger.info("CryptoCloud HTTP session closed")

    @property
    def is_configured(self) -> bool:
        """Проверка что сервис настроен"""
        return bool(self.api_key and self.shop_id and self.secret_key)

    def _get_headers(self) -> Dict[str, str]:
        """Получить заголовки для API запросов"""
        return {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": "application/json"
        }

    async def create_invoice(
        self,
        amount: float,
        order_id: str,
        currency: str = "RUB",
        email: Optional[str] = None,
        add_fields: Optional[Dict] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Создать счет на оплату криптовалютой

        Args:
            amount: Сумма платежа
            order_id: ID заказа в нашей системе
            currency: Валюта (RUB, USD, EUR и др.)
            email: Email клиента (опционально)
            add_fields: Дополнительные поля для передачи в webhook

        Returns:
            Dict с данными счета или None при ошибке
        """
        if not self.is_configured:
            logger.error("CryptoCloud не настроен")
            return None

        try:
            payload = {
                "amount": amount,
                "shop_id": self.shop_id,
                "currency": currency,
                "order_id": order_id
            }

            if email:
                payload["email"] = email

            if add_fields:
                payload["add_fields"] = add_fields

            # RESOURCE CLEANUP FIX: Use reusable session
            session = await self._get_session()
            async with session.post(
                f"{self.api_url}/invoice/create",
                headers=self._get_headers(),
                json=payload
            ) as response:
                data = await response.json()

                if response.status == 200 and data.get("status") == "success":
                    result = data.get("result", {})
                    logger.info(f"✅ CryptoCloud invoice created: {result.get('uuid')}")
                    return {
                        "success": True,
                        "invoice_id": result.get("uuid"),
                        "pay_url": result.get("link"),
                        "amount": amount,
                        "currency": currency,
                        "order_id": order_id
                    }
                else:
                    logger.error(f"❌ CryptoCloud create invoice error: {data}")
                    return {
                        "success": False,
                        "error": data.get("message", "Unknown error")
                    }

        except aiohttp.ClientError as e:
            logger.error(f"❌ CryptoCloud network error: {e}")
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.error(f"❌ CryptoCloud unexpected error: {e}")
            return {"success": False, "error": str(e)}

    async def get_invoice_info(self, uuids: list) -> Optional[Dict[str, Any]]:
        """
        Получить информацию о счетах

        Args:
            uuids: Список UUID счетов

        Returns:
            Dict с информацией о счетах
        """
        if not self.is_configured:
            return None

        try:
            # RESOURCE CLEANUP FIX: Use reusable session
            session = await self._get_session()
            async with session.post(
                f"{self.api_url}/invoice/merchant/info",
                headers=self._get_headers(),
                json={"uuids": uuids}
            ) as response:
                data = await response.json()

                if response.status == 200:
                    return data
                else:
                    logger.error(f"❌ CryptoCloud get info error: {data}")
                    return None

        except Exception as e:
            logger.error(f"❌ CryptoCloud get info error: {e}")
            return None

    async def cancel_invoice(self, uuid: str) -> bool:
        """
        Отменить счет

        Args:
            uuid: UUID счета

        Returns:
            True если успешно отменен
        """
        if not self.is_configured:
            return False

        try:
            # RESOURCE CLEANUP FIX: Use reusable session
            session = await self._get_session()
            async with session.post(
                f"{self.api_url}/invoice/merchant/canceled",
                headers=self._get_headers(),
                json={"uuid": uuid}
            ) as response:
                data = await response.json()

                if response.status == 200 and data.get("status") == "success":
                    logger.info(f"✅ CryptoCloud invoice cancelled: {uuid}")
                    return True
                else:
                    logger.error(f"❌ CryptoCloud cancel error: {data}")
                    return False

        except Exception as e:
            logger.error(f"❌ CryptoCloud cancel error: {e}")
            return False

    def verify_webhook(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Верифицировать JWT токен из webhook

        Args:
            token: JWT токен из параметра 'token' в webhook

        Returns:
            Декодированные данные токена или None если невалидный
        """
        if not self.secret_key:
            logger.error("CryptoCloud secret key not configured")
            return None

        try:
            decoded = jwt.decode(
                token,
                self.secret_key,
                algorithms=["HS256"]
            )
            logger.info(f"✅ CryptoCloud webhook verified")
            return decoded
        except jwt.ExpiredSignatureError:
            logger.warning("⚠️ CryptoCloud webhook token expired")
            return None
        except jwt.InvalidTokenError as e:
            # SECURITY: Don't log full error which may contain token data
            logger.error(f"❌ CryptoCloud webhook invalid token: {type(e).__name__}")
            return None


# Глобальный экземпляр сервиса
cryptocloud_service = CryptoCloudService()
