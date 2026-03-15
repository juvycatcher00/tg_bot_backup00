"""
CryptoBot (Crypto Pay) Service
Интеграция с @CryptoBot для приема криптовалютных платежей
Docs: https://help.crypt.bot/crypto-pay-api
"""

import logging
import asyncio
from typing import Optional, Dict, Any, Callable
from datetime import datetime, timedelta
from aiocryptopay import AioCryptoPay, Networks
from aiocryptopay.models.invoice import Invoice

from config import config
# ERROR HANDLING FIX #16: Import standardized service error handler
from error_handling import service_error_handler
# CIRCUIT BREAKER FIX #20: Import circuit breaker for external API protection
from src.core.circuit_breaker import CircuitBreaker, CircuitOpenError, PAYMENT_CIRCUIT_CONFIG

logger = logging.getLogger(__name__)

# Callback для обработки оплаченных инвойсов
_payment_callback: Optional[Callable] = None


class CryptoBotService:
    """Сервис для работы с CryptoBot (Crypto Pay API)"""

    def __init__(self):
        self.crypto: Optional[AioCryptoPay] = None
        self.is_configured = False
        # CIRCUIT BREAKER FIX #20: Initialize circuit breaker for API calls
        self._circuit_breaker = CircuitBreaker(
            name="cryptobot_api",
            **PAYMENT_CIRCUIT_CONFIG
        )
        self._initialize()

    def _initialize(self):
        """Инициализация клиента CryptoBot"""
        if not config.CRYPTOBOT_ENABLED:
            logger.info("CryptoBot is disabled in config")
            return

        if not config.CRYPTOBOT_API_TOKEN:
            logger.warning("CryptoBot API token is not configured")
            return

        try:
            network = Networks.MAIN_NET if config.CRYPTOBOT_NETWORK == 'MAIN_NET' else Networks.TEST_NET
            self.crypto = AioCryptoPay(
                token=config.CRYPTOBOT_API_TOKEN,
                network=network
            )
            self.is_configured = True
            logger.info(f"CryptoBot initialized successfully (network: {config.CRYPTOBOT_NETWORK})")
        except Exception as e:
            logger.error(f"Failed to initialize CryptoBot: {e}")
            self.is_configured = False

    # ERROR HANDLING FIX #16: Apply standardized error handler
    @service_error_handler(default_return=None, service_name="CryptoBotService")
    async def create_invoice(
        self,
        amount: float,
        asset: str = 'USDT',
        description: str = '',
        user_id: Optional[int] = None,
        subscription_id: Optional[int] = None,
        expires_in: int = 3600  # 1 hour
    ) -> Optional[Dict[str, Any]]:
        """
        Создает инвойс для оплаты

        Args:
            amount: Сумма в выбранной криптовалюте
            asset: Криптовалюта (USDT, TON, BTC, ETH, etc.)
            description: Описание платежа
            user_id: ID пользователя Telegram
            subscription_id: ID подписки
            expires_in: Время жизни инвойса в секундах

        Returns:
            Dict с данными инвойса или None при ошибке
        """
        if not self.is_configured or not self.crypto:
            logger.error("CryptoBot is not configured")
            return None

        # Формируем payload для идентификации платежа
        payload = f"{user_id}:{subscription_id}" if user_id and subscription_id else ""

        invoice = await self.crypto.create_invoice(
            asset=asset,
            amount=amount,
            description=description,
            expires_in=expires_in,
            payload=payload
        )

        logger.info(f"Invoice created: {invoice.invoice_id} for user {user_id}, amount: {amount} {asset}")

        return {
            'invoice_id': invoice.invoice_id,
            'amount': str(invoice.amount),
            'asset': invoice.asset,
            'status': invoice.status,
            'pay_url': invoice.bot_invoice_url,
            'mini_app_invoice_url': invoice.mini_app_invoice_url,
            'created_at': str(invoice.created_at),
            'expiration_date': str(invoice.expiration_date) if invoice.expiration_date else None,
            'payload': payload
        }

    @service_error_handler(default_return=None, service_name="CryptoBotService")
    async def check_invoice(self, invoice_id: int) -> Optional[Dict[str, Any]]:
        """
        Проверяет статус инвойса

        Args:
            invoice_id: ID инвойса

        Returns:
            Dict со статусом или None при ошибке
        """
        if not self.is_configured or not self.crypto:
            logger.error("CryptoBot is not configured")
            return None

        # CIRCUIT BREAKER FIX #20: Protect external API call
        if not self._circuit_breaker.can_execute():
            logger.warning(f"Circuit breaker OPEN for CryptoBot API, skipping check for invoice {invoice_id}")
            self._circuit_breaker.record_blocked()
            return None

        try:
            invoices = await self.crypto.get_invoices(invoice_ids=[invoice_id])
            self._circuit_breaker.record_success()

            if not invoices:
                logger.warning(f"Invoice {invoice_id} not found")
                return None

            invoice = invoices[0]

            return {
                'invoice_id': invoice.invoice_id,
                'status': invoice.status,  # active, paid, expired
                'amount': str(invoice.amount),
                'asset': invoice.asset,
                'paid_at': str(invoice.paid_at) if invoice.paid_at else None,
                'payload': invoice.payload
            }
        except Exception as e:
            self._circuit_breaker.record_failure(e)
            raise

    async def is_invoice_paid(self, invoice_id: int) -> bool:
        """
        Проверяет, оплачен ли инвойс

        Args:
            invoice_id: ID инвойса

        Returns:
            True если оплачен, False иначе
        """
        result = await self.check_invoice(invoice_id)
        return result is not None and result.get('status') == 'paid'

    @service_error_handler(default_return=None, service_name="CryptoBotService")
    async def get_balance(self) -> Optional[Dict[str, float]]:
        """
        Получает баланс аккаунта

        Returns:
            Dict с балансами по валютам
        """
        if not self.is_configured or not self.crypto:
            return None

        balances = await self.crypto.get_balance()
        return {b.currency_code: float(b.available) for b in balances}

    @service_error_handler(default_return=None, service_name="CryptoBotService")
    async def get_exchange_rates(self) -> Optional[Dict[str, float]]:
        """
        Получает курсы обмена

        Returns:
            Dict с курсами валют к USD
        """
        if not self.is_configured or not self.crypto:
            return None

        rates = await self.crypto.get_exchange_rates()
        return {r.source: float(r.rate) for r in rates if r.target == 'USD'}

    async def close(self):
        """Закрывает соединение"""
        if self.crypto:
            await self.crypto.close()
            logger.info("CryptoBot connection closed")

    async def start_payment_polling(self, bot, check_interval: int = 10):
        """
        Запускает фоновую проверку платежей

        Args:
            bot: Экземпляр aiogram Bot для отправки уведомлений
            check_interval: Интервал проверки в секундах
        """
        self._bot = bot
        self._polling_active = True
        logger.info(f"CryptoBot payment polling started (interval: {check_interval}s)")

        while self._polling_active:
            try:
                await self._check_pending_payments()
            except Exception as e:
                logger.error(f"Error in payment polling: {e}")

            await asyncio.sleep(check_interval)

    def stop_payment_polling(self):
        """Останавливает фоновую проверку"""
        self._polling_active = False
        logger.info("CryptoBot payment polling stopped")

    async def _check_pending_payments(self):
        """Проверяет все pending платежи CryptoBot"""
        try:
            from database_postgresql_pgbouncer import get_database

            db = await get_database()

            # N+1 FIX #8: Fetch all needed data in single query with JOINs
            pending_payments = await db.fetch("""
                SELECT
                    p.id, p.user_id, p.subscription_id, p.external_payment_id, p.metadata,
                    u.telegram_id, u.subscription_id as current_sub_id, u.subscription_expiry,
                    s.duration_days, s.name_ru, s.name_en
                FROM payments p
                JOIN users u ON p.user_id = u.id
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.payment_method = 'cryptobot'
                  AND p.status = 'pending'
                  AND p.created_at > NOW() - INTERVAL '2 hours'
            """)

            for payment in pending_payments:
                try:
                    # Извлекаем invoice_id из external_payment_id (формат: cb_telegram_id_sub_id_invoice_id)
                    external_id = payment['external_payment_id']
                    if not external_id or '_' not in external_id:
                        continue

                    invoice_id = int(external_id.split('_')[-1])

                    # Проверяем статус в CryptoBot
                    is_paid = await self.is_invoice_paid(invoice_id)

                    if is_paid:
                        await self._process_paid_invoice(db, payment, invoice_id)

                except Exception as e:
                    logger.error(f"Error checking payment {payment['id']}: {e}")

        except Exception as e:
            logger.error(f"Error in _check_pending_payments: {e}")

    async def _process_paid_invoice(self, db, payment, invoice_id: int):
        """
        Обрабатывает оплаченный инвойс.

        RACE CONDITION FIX: Использует транзакцию с SELECT FOR UPDATE
        для предотвращения двойной активации подписки.
        """
        payment_id = payment['id']
        telegram_id = payment['telegram_id']

        try:
            # RACE CONDITION FIX: Атомарная обработка платежа
            async with db.pool.acquire() as conn:
                async with conn.transaction():
                    # Блокируем платёж для атомарной обработки
                    locked_payment = await conn.fetchrow("""
                        SELECT p.id, p.status, p.user_id, p.subscription_id, p.metadata,
                               u.subscription_id as current_sub_id,
                               u.subscription_expiry,
                               s.duration_days, s.name_ru, s.name_en
                        FROM payments p
                        JOIN users u ON p.user_id = u.id
                        JOIN subscriptions s ON p.subscription_id = s.id
                        WHERE p.id = $1
                        FOR UPDATE OF p
                    """, payment_id)

                    if not locked_payment:
                        logger.error(f"Payment {payment_id} not found during atomic processing")
                        return

                    # Проверяем, не обработан ли уже платёж
                    if locked_payment['status'] == 'completed':
                        logger.warning(f"Payment {payment_id} already completed (race condition prevented)")
                        return

                    user_id = locked_payment['user_id']
                    subscription_id = locked_payment['subscription_id']

                    # Check if this is a yearly subscription from metadata
                    metadata = locked_payment.get('metadata') or {}
                    if isinstance(metadata, str):
                        import json
                        try:
                            metadata = json.loads(metadata)
                        except:
                            metadata = {}

                    is_yearly = metadata.get('is_yearly', False)
                    if is_yearly:
                        duration_days = 365
                        logger.info(f"Processing yearly subscription payment {payment_id}")
                    else:
                        duration_days = locked_payment.get('duration_days') or 30

                    # Проверяем, нужно ли продлить или активировать
                    current_expiry = locked_payment.get('subscription_expiry')
                    current_sub_id = locked_payment.get('current_sub_id')

                    if current_sub_id == subscription_id and current_expiry and current_expiry > datetime.now():
                        # Продление
                        new_expiry = current_expiry + timedelta(days=duration_days)
                    else:
                        # Новая подписка
                        new_expiry = datetime.now() + timedelta(days=duration_days)

                    # Атомарно обновляем users
                    await conn.execute("""
                        UPDATE users SET subscription_id = $1, subscription_expiry = $2, updated_at = CURRENT_TIMESTAMP
                        WHERE id = $3
                    """, subscription_id, new_expiry, user_id)

                    # Атомарно обновляем user_subscriptions
                    await conn.execute("""
                        INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used)
                        VALUES ($1, $2, $3, 0, 0)
                        ON CONFLICT (user_id, subscription_id)
                        DO UPDATE SET expires_at = $3, updated_at = CURRENT_TIMESTAMP
                    """, user_id, subscription_id, new_expiry)

                    # Атомарно обновляем статус платежа
                    await conn.execute("""
                        UPDATE payments SET status = 'completed', paid_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                        WHERE id = $1
                    """, payment_id)

                    sub_name = locked_payment.get('name_ru') or locked_payment.get('name_en', 'Подписка')

            # Инвалидируем кэш после успешной транзакции
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(telegram_id)
            except Exception as e:
                logger.warning(f"Failed to invalidate cache: {e}")

            logger.info(f"✅ Auto-confirmed payment {payment_id}: user {telegram_id}, subscription {subscription_id}, expires {new_expiry}, yearly={is_yearly}")

            # Отправляем уведомление пользователю
            if hasattr(self, '_bot') and self._bot:
                try:
                    if is_yearly:
                        message = (
                            f"✅ <b>Оплата подтверждена!</b>\n\n"
                            f"🎵 Годовая подписка <b>{sub_name}</b> активирована!\n"
                            f"⏱ Срок: <b>365 дней</b>\n"
                            f"📅 Действует до: {new_expiry.strftime('%d.%m.%Y %H:%M')}\n\n"
                            f"Используйте /start для доступа к меню."
                        )
                    else:
                        message = (
                            f"✅ <b>Оплата подтверждена!</b>\n\n"
                            f"🎵 Подписка <b>{sub_name}</b> активирована!\n"
                            f"📅 Действует до: {new_expiry.strftime('%d.%m.%Y %H:%M')}\n\n"
                            f"Используйте /start для доступа к меню."
                        )
                    await self._bot.send_message(telegram_id, message, parse_mode='HTML')
                except Exception as e:
                    logger.warning(f"Failed to send notification to user {telegram_id}: {e}")

        except Exception as e:
            logger.error(f"Error processing paid invoice {invoice_id}: {e}")


# Глобальный экземпляр сервиса
cryptobot_service = CryptoBotService()
