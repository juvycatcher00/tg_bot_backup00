"""
Subscription Service - Централизованная логика работы с подписками
Устраняет дублирование кода управления подписками
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from database_init import get_database
from unified_cache_system import UnifiedCacheSystem
from src.services.user_service import get_user_service

logger = logging.getLogger(__name__)


class SubscriptionService:
    """Сервис для работы с подписками"""

    def __init__(self):
        self.cache = UnifiedCacheSystem()
        self.user_service = get_user_service()
        self._db = None

    async def get_db(self):
        """Получение экземпляра базы данных"""
        if not self._db:
            self._db = await get_database()
        return self._db

    async def get_available_subscriptions(self, language: str = 'ru') -> List[Dict[str, Any]]:
        """
        Получение доступных подписок

        Args:
            language: Язык пользователя

        Returns:
            Список доступных подписок
        """
        cache_key = f"subscriptions:list:{language}"

        # Проверяем кэш
        if self.cache:
            cached = await self.cache.get("subscriptions", cache_key)
            if cached:
                logger.debug(f"Subscriptions list loaded from cache for {language}")
                return cached

        # Загружаем из БД
        db = await self.get_db()
        subscriptions = await db.get_all_subscriptions()

        # Форматируем для нужного языка
        result = []
        for sub in subscriptions:
            if sub.get('is_active', True):
                formatted = {
                    'id': sub['id'],
                    'name': sub.get(f'name_{language}', sub.get('name', '')),
                    'description': sub.get(f'description_{language}', sub.get('description', '')),
                    'price': sub.get('price', 0),
                    'price_stars': sub.get('price_xtr', 0),
                    'bits_limit': sub.get('beats_limit', 0),
                    'loops_limit': sub.get('loops_limit', 0),
                    'duration_days': sub.get('duration_days', 30)
                }
                result.append(formatted)

        if self.cache:
            # Сохраняем в кэш на 10 минут
            await self.cache.set("subscriptions", result, 600)

        return result

    async def get_subscription_by_id(self, subscription_id: int) -> Optional[Dict[str, Any]]:
        """
        Получение подписки по ID

        Args:
            subscription_id: ID подписки

        Returns:
            Информация о подписке
        """
        cache_key = f"subscription:{subscription_id}"

        # Проверяем кэш
        if self.cache:
            cached = await self.cache.get("subscriptions", cache_key)
            if cached:
                return cached

        # Загружаем из БД
        db = await self.get_db()
        subscription = await db.get_subscription(subscription_id)

        if subscription:
            result = dict(subscription)
            if self.cache:
                await self.cache.set("subscriptions", result, 600, subscription_id)
            return result

        return None

    async def purchase_subscription(
        self,
        telegram_id: int,
        subscription_id: int,
        payment_method: str = 'manual',
        promocode: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Покупка подписки

        Args:
            telegram_id: ID пользователя
            subscription_id: ID подписки
            payment_method: Метод оплаты
            promocode: Промокод (если есть)

        Returns:
            Результат операции
        """
        db = await self.get_db()

        # Получаем информацию о подписке
        subscription = await self.get_subscription_by_id(subscription_id)
        if not subscription:
            return {'success': False, 'error': 'subscription_not_found'}

        # Проверяем промокод
        discount = 0
        if promocode:
            promo_result = await self.validate_promocode(promocode, subscription_id)
            if promo_result['valid']:
                discount = promo_result['discount']
                await self.use_promocode(promocode, telegram_id)

        # Рассчитываем конечную цену
        final_price = subscription['price'] * (1 - discount / 100)

        # Создаем запись о подписке пользователя
        expires_at = datetime.now() + timedelta(days=subscription['duration_days'])

        try:
            # Обновляем подписку пользователя
            await db.update_user_subscription(
                telegram_id,
                subscription_id,
                expires_at
            )

            # Инвалидируем кэш
            await self.user_service.invalidate_user_cache(telegram_id)

            return {
                'success': True,
                'subscription_id': subscription_id,
                'expires_at': expires_at.isoformat(),
                'final_price': final_price,
                'discount': discount
            }

        except Exception as e:
            logger.error(f"Error purchasing subscription: {e}")
            return {'success': False, 'error': str(e)}

    async def extend_subscription(self, telegram_id: int, days: int = 30) -> Dict[str, Any]:
        """
        Продление текущей подписки

        Args:
            telegram_id: ID пользователя
            days: На сколько дней продлить

        Returns:
            Результат операции
        """
        user_sub = await self.user_service.get_user_subscription(telegram_id)
        if not user_sub:
            return {'success': False, 'error': 'no_subscription'}

        db = await self.get_db()

        # Рассчитываем новую дату истечения
        current_expires = user_sub.get('expires_at')
        if current_expires:
            if isinstance(current_expires, str):
                current_expires = datetime.fromisoformat(current_expires)
        else:
            current_expires = datetime.now()

        new_expires = current_expires + timedelta(days=days)

        try:
            await db.extend_user_subscription(telegram_id, new_expires)
            await self.user_service.invalidate_user_cache(telegram_id)

            return {
                'success': True,
                'new_expires_at': new_expires.isoformat(),
                'extended_days': days
            }

        except Exception as e:
            logger.error(f"Error extending subscription: {e}")
            return {'success': False, 'error': str(e)}

    async def cancel_subscription(self, telegram_id: int) -> Dict[str, Any]:
        """
        Отмена подписки

        Args:
            telegram_id: ID пользователя

        Returns:
            Результат операции
        """
        db = await self.get_db()

        try:
            await db.cancel_user_subscription(telegram_id)
            await self.user_service.invalidate_user_cache(telegram_id)

            return {'success': True}

        except Exception as e:
            logger.error(f"Error cancelling subscription: {e}")
            return {'success': False, 'error': str(e)}

    async def validate_promocode(
        self,
        code: str,
        subscription_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Валидация промокода

        Args:
            code: Промокод
            subscription_id: ID подписки (для проверки применимости)

        Returns:
            Результат валидации
        """
        db = await self.get_db()
        promo = await db.get_promocode(code)

        if not promo:
            return {'valid': False, 'error': 'invalid_code'}

        # Проверяем активность
        if not promo.get('is_active'):
            return {'valid': False, 'error': 'inactive_code'}

        # Проверяем количество использований
        if promo.get('max_uses'):
            if promo.get('uses_count', 0) >= promo['max_uses']:
                return {'valid': False, 'error': 'code_exhausted'}

        # Проверяем даты
        now = datetime.now()
        valid_from = promo.get('valid_from')
        valid_until = promo.get('valid_until')

        if valid_from and now < valid_from:
            return {'valid': False, 'error': 'code_not_yet_valid'}

        if valid_until and now > valid_until:
            return {'valid': False, 'error': 'code_expired'}

        # Проверяем применимость к подписке
        if subscription_id and promo.get('subscription_id'):
            if promo['subscription_id'] != subscription_id:
                return {'valid': False, 'error': 'code_not_applicable'}

        return {
            'valid': True,
            'discount': promo.get('discount_percent', 0),
            'discount_amount': promo.get('discount_amount', 0)
        }

    async def use_promocode(self, code: str, telegram_id: int) -> bool:
        """
        Использование промокода

        Args:
            code: Промокод
            telegram_id: ID пользователя

        Returns:
            True если успешно
        """
        db = await self.get_db()
        return await db.increment_promocode_uses(code, telegram_id)

    async def check_expiring_subscriptions(self, days_before: int = 3) -> List[int]:
        """
        Проверка истекающих подписок

        Args:
            days_before: За сколько дней предупреждать

        Returns:
            Список ID пользователей с истекающими подписками
        """
        db = await self.get_db()
        expiry_date = datetime.now() + timedelta(days=days_before)

        users = await db.get_expiring_subscriptions(expiry_date)
        return [user['telegram_id'] for user in users]

    async def auto_renew_subscription(self, telegram_id: int) -> Dict[str, Any]:
        """
        Автопродление подписки

        Args:
            telegram_id: ID пользователя

        Returns:
            Результат операции
        """
        user_sub = await self.user_service.get_user_subscription(telegram_id)
        if not user_sub or not user_sub.get('auto_renew'):
            return {'success': False, 'error': 'auto_renew_disabled'}

        # Продлеваем на стандартный период
        return await self.extend_subscription(telegram_id, days=30)


# Глобальный экземпляр сервиса
_subscription_service: Optional[SubscriptionService] = None


def get_subscription_service() -> SubscriptionService:
    """Получение экземпляра SubscriptionService"""
    global _subscription_service
    if not _subscription_service:
        _subscription_service = SubscriptionService()
    return _subscription_service