"""
User Service - Централизованная логика работы с пользователями
Устраняет дублирование кода проверки подписок и профиля пользователя
"""

import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime, timedelta
from aiogram.types import Message, CallbackQuery
from database_init import get_database
from unified_cache_system import UnifiedCacheSystem

logger = logging.getLogger(__name__)


class UserService:
    """Сервис для работы с пользователями"""

    def __init__(self):
        self.cache = UnifiedCacheSystem()
        self._db = None

    async def get_db(self):
        """Получение экземпляра базы данных"""
        if not self._db:
            self._db = await get_database()
        return self._db

    async def get_user_profile(self, telegram_id: int, use_cache: bool = True) -> Optional[Dict[str, Any]]:
        """
        Получение профиля пользователя с кэшированием

        Args:
            telegram_id: ID пользователя в Telegram
            use_cache: Использовать кэш

        Returns:
            Информация о пользователе или None
        """
        cache_key = f"user:profile:{telegram_id}"

        # Проверяем кэш
        if use_cache and self.cache:
            cached = await self.cache.get("users", cache_key)
            if cached:
                logger.debug(f"User profile {telegram_id} loaded from cache")
                return cached

        # Загружаем из БД
        db = await self.get_db()
        user_info = await db.get_user(telegram_id)

        if user_info and self.cache:
            # Сохраняем в кэш на 5 минут
            await self.cache.set("users", dict(user_info), 300, telegram_id)

        return dict(user_info) if user_info else None

    async def get_user_subscription(self, telegram_id: int, use_cache: bool = True) -> Optional[Dict[str, Any]]:
        """
        Получение информации о подписке пользователя

        Args:
            telegram_id: ID пользователя в Telegram
            use_cache: Использовать кэш

        Returns:
            Информация о подписке или None
        """
        cache_key = f"user:subscription:{telegram_id}"

        # Проверяем кэш
        if use_cache and self.cache:
            cached = await self.cache.get("subscriptions", cache_key)
            if cached:
                logger.debug(f"User subscription {telegram_id} loaded from cache")
                return cached

        # Загружаем из БД
        db = await self.get_db()
        subscription_info = await db.get_user_subscription_info(telegram_id)

        if subscription_info:
            result = dict(subscription_info)

            # Добавляем расчетные поля
            result['is_active'] = self._is_subscription_active(result)
            result['days_left'] = self._calculate_days_left(result)
            result['requires_renewal'] = self._requires_renewal(result)

            if self.cache:
                # Сохраняем в кэш на 2 минуты
                await self.cache.set("subscriptions", result, 120, telegram_id)

            return result

        return None

    def _is_subscription_active(self, subscription: Dict[str, Any]) -> bool:
        """Проверка активности подписки"""
        if not subscription:
            return False

        # Постоянные подписки (ID = 1)
        if subscription.get('subscription_id') == 1:
            return True

        # Проверка даты истечения
        expires_at = subscription.get('expires_at')
        if expires_at:
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at)
            return expires_at > datetime.now()

        return False

    def _calculate_days_left(self, subscription: Dict[str, Any]) -> int:
        """Расчет оставшихся дней подписки"""
        if not subscription or subscription.get('subscription_id') == 1:
            return -1  # Постоянная подписка

        expires_at = subscription.get('expires_at')
        if expires_at:
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at)
            delta = expires_at - datetime.now()
            return max(0, delta.days)

        return 0

    def _requires_renewal(self, subscription: Dict[str, Any]) -> bool:
        """Проверка необходимости продления подписки"""
        days_left = self._calculate_days_left(subscription)
        return 0 <= days_left <= 3  # Напоминаем за 3 дня

    async def check_user_limits(self, telegram_id: int, limit_type: str = 'bits') -> Tuple[int, int]:
        """
        Проверка лимитов пользователя

        Args:
            telegram_id: ID пользователя
            limit_type: Тип лимита ('bits' или 'loops')

        Returns:
            Кортеж (использовано, лимит)
        """
        subscription = await self.get_user_subscription(telegram_id)
        if not subscription:
            return (0, 0)

        if limit_type == 'bits':
            used = subscription.get('bits_used', 0)
            limit = subscription.get('bits_limit', 0)
        else:
            used = subscription.get('loops_used', 0)
            limit = subscription.get('loops_limit', 0)

        return (used, limit)

    async def update_user_limits(self, telegram_id: int, limit_type: str, increment: int = 1) -> bool:
        """
        Обновление использованных лимитов

        Args:
            telegram_id: ID пользователя
            limit_type: Тип лимита ('bits' или 'loops')
            increment: На сколько увеличить

        Returns:
            True если успешно
        """
        db = await self.get_db()

        # Инвалидируем кэш
        if self.cache:
            await self.cache.invalidate_pattern(f"user:subscription:{telegram_id}")

        if limit_type == 'bits':
            return await db.increment_user_bits_used(telegram_id, increment)
        else:
            return await db.increment_user_loops_used(telegram_id, increment)

    async def has_ar_access(self, telegram_id: int) -> bool:
        """
        Проверка доступа к A&R функциям

        Args:
            telegram_id: ID пользователя

        Returns:
            True если есть доступ
        """
        subscription = await self.get_user_subscription(telegram_id)
        if not subscription:
            return False

        # A&R доступ = subscription_id == 3 или специальное разрешение
        return subscription.get('subscription_id') == 3 or subscription.get('ar_access', False)

    async def get_user_language(self, telegram_id: int) -> str:
        """
        Получение языка пользователя

        Args:
            telegram_id: ID пользователя

        Returns:
            Код языка ('ru' или 'en')
        """
        profile = await self.get_user_profile(telegram_id)
        return profile.get('language_code', 'ru') if profile else 'ru'

    async def register_or_update_user(self, event: Any) -> Dict[str, Any]:
        """
        Регистрация или обновление пользователя

        Args:
            event: Message или CallbackQuery от aiogram

        Returns:
            Информация о пользователе
        """
        user = event.from_user if hasattr(event, 'from_user') else event

        db = await self.get_db()

        # Проверяем существование пользователя
        existing_user = await db.get_user(user.id)

        if existing_user:
            # Обновляем информацию
            await db.update_user(
                user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
                language_code=user.language_code or 'ru'
            )
        else:
            # Создаем нового пользователя
            await db.add_user(
                user.id,
                username=user.username,
                first_name=user.first_name,
                last_name=user.last_name,
                language_code=user.language_code or 'ru'
            )

        # Инвалидируем кэш
        if self.cache:
            await self.cache.invalidate_pattern(f"user:*:{user.id}")

        return await self.get_user_profile(user.id, use_cache=False)

    async def invalidate_user_cache(self, telegram_id: int):
        """
        Инвалидация кэша пользователя

        Args:
            telegram_id: ID пользователя
        """
        if self.cache:
            await self.cache.invalidate_pattern(f"user:*:{telegram_id}")
            logger.debug(f"User cache invalidated for {telegram_id}")


# Глобальный экземпляр сервиса
_user_service: Optional[UserService] = None


def get_user_service() -> UserService:
    """Получение экземпляра UserService"""
    global _user_service
    if not _user_service:
        _user_service = UserService()
    return _user_service