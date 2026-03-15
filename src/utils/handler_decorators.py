"""
Handler Decorators - Декораторы для устранения дублирования кода в обработчиках
"""

import functools
import logging
from typing import Callable, Optional, Dict, Any
from aiogram import types
from aiogram.fsm.context import FSMContext
from src.services.user_service import get_user_service
from src.services.subscription_service import get_subscription_service
from texts import get_text
from database_init import get_database

logger = logging.getLogger(__name__)


def check_subscription_required(func: Callable) -> Callable:
    """
    Декоратор для проверки наличия активной подписки

    Автоматически проверяет подписку пользователя перед выполнением обработчика.
    Если подписка неактивна, отправляет сообщение об этом.
    """
    @functools.wraps(func)
    async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
        user_service = get_user_service()

        # Получаем ID пользователя
        user_id = event.from_user.id

        # Проверяем подписку
        subscription = await user_service.get_user_subscription(user_id)

        if not subscription or not user_service._is_subscription_active(subscription):
            # Получаем язык пользователя
            lang = await user_service.get_user_language(user_id)

            # Отправляем сообщение об отсутствии подписки
            text = get_text('subscription_expired', lang)
            if isinstance(event, types.CallbackQuery):
                await event.answer(text, show_alert=True)
            else:
                await event.answer(text)
            return

        # Добавляем информацию о подписке в kwargs
        kwargs['subscription'] = subscription

        # Вызываем оригинальный обработчик
        return await func(event, state, *args, **kwargs)

    return wrapper


def check_limits(limit_type: str = 'bits', required: int = 1):
    """
    Декоратор для проверки лимитов пользователя

    Args:
        limit_type: Тип лимита ('bits' или 'loops')
        required: Требуемое количество
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
            user_service = get_user_service()
            user_id = event.from_user.id

            # Проверяем лимиты
            used, limit = await user_service.check_user_limits(user_id, limit_type)

            if limit - used < required:
                # Получаем язык пользователя
                lang = await user_service.get_user_language(user_id)

                # Отправляем сообщение о превышении лимита
                text = get_text(f'{limit_type}_limit_exceeded', lang)
                if isinstance(event, types.CallbackQuery):
                    await event.answer(text, show_alert=True)
                else:
                    await event.answer(text)
                return

            # Добавляем информацию о лимитах в kwargs
            kwargs['limits'] = {'used': used, 'limit': limit, 'type': limit_type}

            return await func(event, state, *args, **kwargs)

        return wrapper
    return decorator


def log_user_action(action: str):
    """
    Декоратор для логирования действий пользователя

    Args:
        action: Название действия для логирования
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
            user_id = event.from_user.id
            username = event.from_user.username

            # Логируем действие
            logger.info(f"User action: {action} | User: {user_id} (@{username})")

            try:
                # Выполняем обработчик
                result = await func(event, state, *args, **kwargs)

                # Логируем успех
                logger.info(f"Action completed: {action} | User: {user_id}")

                return result

            except Exception as e:
                # Логируем ошибку
                logger.error(f"Action failed: {action} | User: {user_id} | Error: {e}")
                raise

        return wrapper
    return decorator


def handle_errors(send_message: bool = True):
    """
    Декоратор для обработки ошибок в обработчиках

    Args:
        send_message: Отправлять ли сообщение пользователю об ошибке
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
            try:
                return await func(event, state, *args, **kwargs)

            except Exception as e:
                logger.error(f"Error in handler {func.__name__}: {e}", exc_info=True)

                if send_message:
                    user_service = get_user_service()
                    lang = await user_service.get_user_language(event.from_user.id)
                    error_text = get_text('error_occurred', lang)

                    if isinstance(event, types.CallbackQuery):
                        await event.answer(error_text, show_alert=True)
                    else:
                        await event.answer(error_text)

                # Не пробрасываем ошибку дальше, чтобы не крашить бота
                return None

        return wrapper
    return decorator


def auto_register_user(func: Callable) -> Callable:
    """
    Декоратор для автоматической регистрации пользователя

    Автоматически регистрирует или обновляет информацию о пользователе
    перед выполнением обработчика.
    """
    @functools.wraps(func)
    async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
        user_service = get_user_service()

        # Регистрируем или обновляем пользователя
        user_info = await user_service.register_or_update_user(event)

        # Добавляем информацию о пользователе в kwargs
        kwargs['user_info'] = user_info

        return await func(event, state, *args, **kwargs)

    return wrapper


def with_database(func: Callable) -> Callable:
    """
    Декоратор для автоматического получения соединения с БД

    Добавляет объект database в kwargs обработчика.
    """
    @functools.wraps(func)
    async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
        # Получаем соединение с БД
        db = await get_database()

        # Добавляем БД в kwargs
        kwargs['db'] = db

        return await func(event, state, *args, **kwargs)

    return wrapper


def check_ar_access(func: Callable) -> Callable:
    """
    Декоратор для проверки доступа к A&R функциям

    Проверяет, имеет ли пользователь доступ к A&R функционалу.
    """
    @functools.wraps(func)
    async def wrapper(event: types.Message | types.CallbackQuery, state: FSMContext, *args, **kwargs):
        user_service = get_user_service()
        user_id = event.from_user.id

        # Проверяем доступ
        has_access = await user_service.has_ar_access(user_id)

        if not has_access:
            lang = await user_service.get_user_language(user_id)
            text = get_text('ar_access_denied', lang)

            if isinstance(event, types.CallbackQuery):
                await event.answer(text, show_alert=True)
            else:
                await event.answer(text)
            return

        return await func(event, state, *args, **kwargs)

    return wrapper


def answer_callback(show_alert: bool = False):
    """
    Декоратор для автоматического ответа на callback query

    Args:
        show_alert: Показывать ли alert
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(event: types.CallbackQuery, state: FSMContext, *args, **kwargs):
            # Выполняем обработчик
            result = await func(event, state, *args, **kwargs)

            # Отвечаем на callback
            try:
                await event.answer(show_alert=show_alert)
            except Exception:
                # BARE EXCEPT FIX #8: Ignore if already answered
                pass

            return result

        return wrapper
    return decorator