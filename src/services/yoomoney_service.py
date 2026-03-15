"""
YooMoney Payment Service
Интеграция с платежной системой YooMoney (бывш. Яндекс.Деньги)
Docs: https://yoomoney.ru/docs/payment-buttons/using-api/forms
"""

import hashlib
import hmac
import logging
from typing import Optional, Dict, Any
from urllib.parse import urlencode
from config import config

logger = logging.getLogger(__name__)


class YooMoneyService:
    """Сервис для работы с YooMoney QuickPay"""

    QUICKPAY_URL = "https://yoomoney.ru/quickpay/confirm"

    def __init__(self):
        self.wallet_number = config.YOOMONEY_WALLET
        self.notification_secret = config.YOOMONEY_NOTIFICATION_SECRET
        self.success_url = config.YOOMONEY_SUCCESS_URL
        self.enabled = config.YOOMONEY_ENABLED

    @property
    def is_configured(self) -> bool:
        """Проверка что сервис настроен"""
        return bool(self.wallet_number and self.notification_secret)

    def create_payment_url(
        self,
        amount: float,
        label: str,
        payment_type: str = "AC",
        targets: Optional[str] = None,
        comment: Optional[str] = None,
        success_url: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Создать URL для оплаты через YooMoney QuickPay

        Args:
            amount: Сумма платежа в рублях
            label: Уникальный идентификатор платежа (до 64 символов)
            payment_type: Способ оплаты:
                - "PC" - кошелёк YooMoney
                - "AC" - банковская карта
            targets: Описание платежа (необязательно)
            comment: Комментарий к переводу (необязательно)
            success_url: URL для редиректа после оплаты (необязательно)

        Returns:
            Dict с URL оплаты или None при ошибке
        """
        if not self.is_configured:
            logger.error("YooMoney не настроен")
            return None

        try:
            # Формируем параметры для QuickPay формы
            params = {
                "receiver": self.wallet_number,
                "quickpay-form": "button",
                "paymentType": payment_type,
                "sum": f"{amount:.2f}",
                "label": label[:64]  # Максимум 64 символа
            }

            if targets:
                params["targets"] = targets[:210]  # Максимум 210 символов

            if comment:
                params["comment"] = comment[:200]  # Максимум 200 символов

            # URL для редиректа после успешной оплаты
            redirect_url = success_url or self.success_url
            if redirect_url:
                params["successURL"] = redirect_url

            # Формируем GET URL (можно использовать и POST)
            pay_url = f"{self.QUICKPAY_URL}?{urlencode(params)}"

            logger.info(f"✅ YooMoney payment URL created: label={label}, amount={amount}")

            return {
                "success": True,
                "pay_url": pay_url,
                "label": label,
                "amount": amount,
                "payment_type": payment_type
            }

        except Exception as e:
            logger.error(f"❌ YooMoney create payment error: {e}")
            return {"success": False, "error": str(e)}

    def verify_notification(
        self,
        notification_type: str,
        operation_id: str,
        amount: str,
        currency: str,
        datetime_str: str,
        sender: str,
        codepro: str,
        label: str,
        received_sha1_hash: str
    ) -> bool:
        """
        Проверка подписи HTTP-уведомления от YooMoney

        Формат строки для хеша:
        notification_type&operation_id&amount&currency&datetime&sender&codepro&notification_secret&label

        Args:
            notification_type: Тип уведомления (p2p-incoming или card-incoming)
            operation_id: ID операции в истории кошелька
            amount: Сумма, зачисленная на счёт
            currency: Код валюты (643 - рубли)
            datetime_str: Дата и время операции
            sender: Номер кошелька отправителя (пусто для карт)
            codepro: Всегда "false"
            label: Метка платежа
            received_sha1_hash: Полученный хеш для проверки

        Returns:
            True если подпись верна, False иначе
        """
        if not self.notification_secret:
            logger.error("notification_secret не настроен")
            return False

        try:
            # Формируем строку для проверки
            # notification_type&operation_id&amount&currency&datetime&sender&codepro&notification_secret&label
            hash_string = "&".join([
                notification_type,
                operation_id,
                amount,
                currency,
                datetime_str,
                sender,
                codepro,
                self.notification_secret,
                label
            ])

            # Вычисляем SHA-1 хеш
            calculated_hash = hashlib.sha1(hash_string.encode('utf-8')).hexdigest()

            # SECURITY FIX: Use constant-time comparison to prevent timing attacks
            is_valid = hmac.compare_digest(calculated_hash.lower(), received_sha1_hash.lower())

            if is_valid:
                logger.info(f"✅ YooMoney notification verified: operation_id={operation_id}")
            else:
                # SECURITY: Mask hashes in logs to prevent information leakage
                calc_masked = f"{calculated_hash[:6]}...{calculated_hash[-4:]}"
                recv_masked = f"{received_sha1_hash[:6]}...{received_sha1_hash[-4:]}" if len(received_sha1_hash) > 10 else "***"
                logger.warning(
                    f"❌ YooMoney notification verification failed: "
                    f"calculated={calc_masked}, received={recv_masked}"
                )

            return is_valid

        except Exception as e:
            logger.error(f"❌ YooMoney verification error: {e}")
            return False

    def parse_notification(self, form_data: Dict[str, str]) -> Dict[str, Any]:
        """
        Парсинг данных из HTTP-уведомления YooMoney

        Args:
            form_data: Данные формы из POST запроса

        Returns:
            Dict с распарсенными данными
        """
        return {
            "notification_type": form_data.get("notification_type", ""),
            "operation_id": form_data.get("operation_id", ""),
            "amount": form_data.get("amount", ""),
            "withdraw_amount": form_data.get("withdraw_amount", ""),
            "currency": form_data.get("currency", ""),
            "datetime": form_data.get("datetime", ""),
            "sender": form_data.get("sender", ""),
            "codepro": form_data.get("codepro", "false"),
            "label": form_data.get("label", ""),
            "sha1_hash": form_data.get("sha1_hash", ""),
            "unaccepted": form_data.get("unaccepted", "false")
        }


# Глобальный экземпляр сервиса
yoomoney_service = YooMoneyService()
