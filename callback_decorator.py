"""
Декоратор для автоматической обработки callback queries

UNIFIED ERROR HANDLING: Uses src/utils/error_utils.py for consistent error handling.
"""

import functools
from typing import Callable, Any
from aiogram.types import CallbackQuery
from callback_utils import safe_answer_callback, handle_old_callback, is_callback_old
from logger import get_logger
from src.utils.error_utils import is_benign_error, handle_handler_error

logger = get_logger("callback_decorator")


def safe_callback(
    handle_old: bool = True,
    fallback_text: str = "⏰ Запрос устарел, попробуйте снова"
):
    """
    Декоратор для безопасной обработки callback queries

    Args:
        handle_old: Обрабатывать ли устаревшие callback queries (не используется, оставлено для совместимости)
        fallback_text: Текст для устаревших callback queries (не используется, оставлено для совместимости)
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(callback: CallbackQuery, *args, **kwargs) -> Any:
            try:
                result = await func(callback, *args, **kwargs)
                return result
            except Exception as e:
                # UNIFIED ERROR HANDLING: Use consistent error handling
                if is_benign_error(e):
                    logger.debug(f"Benign error in {func.__name__}: {e}")
                    return None

                await handle_handler_error(
                    e, callback,
                    context=func.__name__,
                    notify_user=True,
                    reraise=True
                )

        return wrapper
    return decorator


def auto_answer_callback(
    text: str = None,
    show_alert: bool = False,
    url: str = None,
    cache_time: int = 0
):
    """
    Декоратор для автоматического ответа на callback query
    
    Args:
        text: Текст ответа
        show_alert: Показать как alert
        url: URL для перенаправления
        cache_time: Время кэширования ответа
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(callback: CallbackQuery, *args, **kwargs) -> Any:
            # Выполняем оригинальную функцию
            result = await func(callback, *args, **kwargs)
            
            # Автоматически отвечаем на callback
            await safe_answer_callback(
                callback,
                text=text,
                show_alert=show_alert,
                url=url,
                cache_time=cache_time
            )
            
            return result
        
        return wrapper
    return decorator


def safe_callback_with_auto_answer(
    text: str = None,
    show_alert: bool = False,
    url: str = None,
    cache_time: int = 0,
    handle_old: bool = True,
    fallback_text: str = "⏰ Запрос устарел, попробуйте снова"
):
    """
    Комбинированный декоратор для безопасной обработки с автоматическим ответом

    Args:
        text: Текст ответа
        show_alert: Показать как alert
        url: URL для перенаправления
        cache_time: Время кэширования ответа
        handle_old: Обрабатывать ли устаревшие callback queries (не используется, оставлено для совместимости)
        fallback_text: Текст для устаревших callback queries (не используется, оставлено для совместимости)
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(callback: CallbackQuery, *args, **kwargs) -> Any:
            try:
                result = await func(callback, *args, **kwargs)

                # Автоматически отвечаем на callback
                await safe_answer_callback(
                    callback,
                    text=text,
                    show_alert=show_alert,
                    url=url,
                    cache_time=cache_time
                )

                return result
            except Exception as e:
                # UNIFIED ERROR HANDLING: Use consistent error handling
                if is_benign_error(e):
                    logger.debug(f"Benign error in {func.__name__}: {e}")
                    return None

                await handle_handler_error(
                    e, callback,
                    context=func.__name__,
                    notify_user=True,
                    reraise=True
                )

        return wrapper
    return decorator



