#!/usr/bin/env python3
"""
Centralized error handling module for consistent error management across all handlers.

NOTE: For new code, prefer using src/utils/error_utils.py which provides a cleaner,
unified interface. This module is kept for backward compatibility.

Provides:
- Standardized error logging with full traceback
- Type-specific error handling (Telegram, validation, database errors)
- User-friendly localized error messages
- Decorator for automatic handler error wrapping
- Safe callback/message answer functions

Usage:
    # NEW (preferred):
    from src.utils.error_utils import with_error_handling, handle_handler_error

    @with_error_handling(context="payment processing")
    async def payment_handler(callback: CallbackQuery):
        ...

    # LEGACY (still supported):
    from error_handling import handler_error_wrapper, safe_answer_callback, ErrorHandler

    @handler_error_wrapper(context="обработки платежа")
    async def payment_handler(callback: CallbackQuery):
        ...
"""

import functools
import traceback
from typing import Any, Callable, Optional, Union
from aiogram.types import Message, CallbackQuery
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError
from logger import get_logger

logger = get_logger("error_handling")


# Error messages by language
ERROR_MESSAGES = {
    'ru': {
        'generic': "❌ Произошла ошибка. Попробуйте позже.",
        'telegram_sync': "❌ Ошибка синхронизации. Попробуйте снова.",
        'telegram_forbidden': "❌ Бот не может отправить сообщение.",
        'telegram_network': "❌ Проблемы с сетью. Попробуйте позже.",
        'validation': "❌ Некорректные данные.",
        'not_found': "❌ Данные не найдены.",
        'database': "❌ Ошибка базы данных. Попробуйте позже.",
        'permission': "❌ Недостаточно прав для этого действия.",
        'rate_limit': "❌ Слишком много запросов. Подождите.",
        'timeout': "❌ Время ожидания истекло. Попробуйте снова.",
        'message_not_modified': None,  # Silent - don't notify user
        'message_not_found': None,  # Silent - don't notify user
    },
    'en': {
        'generic': "❌ An error occurred. Please try again later.",
        'telegram_sync': "❌ Sync error. Please try again.",
        'telegram_forbidden': "❌ Bot cannot send message.",
        'telegram_network': "❌ Network issues. Please try again later.",
        'validation': "❌ Invalid data.",
        'not_found': "❌ Data not found.",
        'database': "❌ Database error. Please try again later.",
        'permission': "❌ Insufficient permissions.",
        'rate_limit': "❌ Too many requests. Please wait.",
        'timeout': "❌ Request timed out. Please try again.",
        'message_not_modified': None,
        'message_not_found': None,
    }
}


class ErrorHandler:
    """Centralized error handler with consistent logging and user feedback."""

    # Benign Telegram errors that don't need user notification
    BENIGN_ERRORS = [
        "message is not modified",
        "message to edit not found",
        "message to delete not found",
        "message can't be edited",
        "query is too old",
        "message_id_invalid"
    ]

    @classmethod
    def is_benign_error(cls, error: Exception) -> bool:
        """Check if error is benign (expected and doesn't need user notification)."""
        error_str = str(error).lower()
        return any(benign in error_str for benign in cls.BENIGN_ERRORS)

    @classmethod
    def get_error_type(cls, error: Exception) -> str:
        """Determine error type for appropriate message selection."""
        error_str = str(error).lower()

        if isinstance(error, TelegramBadRequest):
            if "message is not modified" in error_str:
                return 'message_not_modified'
            elif "not found" in error_str:
                return 'message_not_found'
            return 'telegram_sync'

        if isinstance(error, TelegramForbiddenError):
            return 'telegram_forbidden'

        if isinstance(error, TelegramNetworkError):
            return 'telegram_network'

        if isinstance(error, (ValueError, TypeError, KeyError, IndexError)):
            return 'validation'

        if isinstance(error, LookupError) or "not found" in error_str:
            return 'not_found'

        if isinstance(error, PermissionError) or "permission" in error_str:
            return 'permission'

        if isinstance(error, TimeoutError) or "timeout" in error_str:
            return 'timeout'

        # Database errors
        if "database" in error_str or "postgresql" in error_str or "asyncpg" in error_str:
            return 'database'

        return 'generic'

    @classmethod
    def get_user_message(cls, error: Exception, lang: str = 'ru', context: str = None) -> Optional[str]:
        """Get user-friendly error message based on error type and language."""
        error_type = cls.get_error_type(error)
        messages = ERROR_MESSAGES.get(lang, ERROR_MESSAGES['ru'])
        message = messages.get(error_type, messages['generic'])

        # If message is None, it's a silent error
        if message is None:
            return None

        # Add context if provided
        if context and message:
            if lang == 'ru':
                message = f"{message}\nПри: {context}"
            else:
                message = f"{message}\nDuring: {context}"

        return message

    @classmethod
    async def handle(
        cls,
        error: Exception,
        event: Union[Message, CallbackQuery],
        context: str = None,
        user_lang: str = 'ru',
        log_level: str = 'error',
        notify_user: bool = True
    ) -> bool:
        """
        Handle an error with proper logging and user notification.

        Args:
            error: The exception that occurred
            event: The Message or CallbackQuery that triggered the error
            context: Description of what operation failed (for logging)
            user_lang: User's language for error messages
            log_level: Logging level ('error', 'warning', 'debug')
            notify_user: Whether to send error message to user

        Returns:
            bool: True if error was handled successfully
        """
        user_id = event.from_user.id if event.from_user else 'unknown'
        error_type = type(error).__name__

        # Determine if this is a benign error
        is_benign = cls.is_benign_error(error)

        # Build log message
        log_context = f" in {context}" if context else ""
        log_message = f"Error{log_context} for user {user_id}: [{error_type}] {str(error)}"

        # Log with appropriate level
        if is_benign:
            logger.debug(log_message)
        elif log_level == 'error':
            logger.error(log_message, exc_info=True)
        elif log_level == 'warning':
            logger.warning(log_message)
        else:
            logger.debug(log_message)

        # Notify user if needed
        if notify_user and not is_benign:
            user_message = cls.get_user_message(error, user_lang, context)
            if user_message:
                await safe_answer(event, user_message)

        return True


async def safe_answer_callback(
    callback: CallbackQuery,
    text: str,
    show_alert: bool = False
) -> bool:
    """
    Safely answer a callback query, handling common Telegram errors.

    Args:
        callback: The callback query to answer
        text: Text to show in the notification
        show_alert: Whether to show as an alert popup

    Returns:
        bool: True if answered successfully, False otherwise
    """
    try:
        await callback.answer(text, show_alert=show_alert)
        return True
    except TelegramBadRequest as e:
        if "query is too old" in str(e).lower():
            logger.debug(f"Callback query too old for user {callback.from_user.id}")
            return False
        logger.warning(f"Failed to answer callback: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error answering callback: {e}")
        return False


async def safe_answer_message(
    message: Message,
    text: str,
    **kwargs
) -> Optional[Message]:
    """
    Safely send a message reply, handling common Telegram errors.

    Args:
        message: The message to reply to
        text: Text to send
        **kwargs: Additional arguments for message.answer()

    Returns:
        Message if sent successfully, None otherwise
    """
    try:
        return await message.answer(text, **kwargs)
    except TelegramForbiddenError:
        logger.warning(f"Cannot send message to user {message.from_user.id} - blocked")
        return None
    except TelegramBadRequest as e:
        logger.warning(f"Failed to send message: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error sending message: {e}")
        return None


async def safe_edit_message(
    message: Message,
    text: str,
    reply_markup=None,
    parse_mode: str = 'HTML'
) -> bool:
    """
    Safely edit a message, handling common Telegram errors.

    Args:
        message: The message to edit
        text: New text content
        reply_markup: Optional new keyboard
        parse_mode: Parse mode for the message

    Returns:
        bool: True if edited successfully
    """
    try:
        if message.photo:
            await message.edit_caption(
                caption=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
        else:
            await message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
        return True
    except TelegramBadRequest as e:
        error_str = str(e).lower()
        if "message is not modified" in error_str:
            return True  # Content unchanged - still success
        elif "message to edit not found" in error_str:
            logger.debug("Message to edit not found")
            return False
        elif "message can't be edited" in error_str:
            logger.debug("Message can't be edited")
            return False
        else:
            logger.warning(f"Failed to edit message: {e}")
            return False
    except Exception as e:
        logger.error(f"Unexpected error editing message: {e}")
        return False


async def safe_delete_message(message: Message) -> bool:
    """
    Safely delete a message, handling common Telegram errors.

    Args:
        message: The message to delete

    Returns:
        bool: True if deleted successfully
    """
    try:
        await message.delete()
        return True
    except TelegramBadRequest as e:
        if "message to delete not found" in str(e).lower():
            return True  # Already deleted
        logger.warning(f"Failed to delete message: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting message: {e}")
        return False


async def safe_answer(
    event: Union[Message, CallbackQuery],
    text: str,
    **kwargs
) -> bool:
    """
    Universal safe answer function for both Message and CallbackQuery.

    Args:
        event: Message or CallbackQuery to respond to
        text: Response text
        **kwargs: Additional arguments

    Returns:
        bool: True if answered successfully
    """
    if isinstance(event, CallbackQuery):
        show_alert = kwargs.pop('show_alert', False)
        return await safe_answer_callback(event, text, show_alert=show_alert)
    elif isinstance(event, Message):
        result = await safe_answer_message(event, text, **kwargs)
        return result is not None
    return False


def handler_error_wrapper(
    context: str = None,
    notify_user: bool = True,
    reraise: bool = False
):
    """
    Decorator for consistent error handling in handlers.

    Args:
        context: Description of what the handler does (for error messages)
        notify_user: Whether to notify user about errors
        reraise: Whether to re-raise the exception after handling

    Usage:
        @handler_error_wrapper(context="обработки платежа")
        async def payment_handler(callback: CallbackQuery):
            # your code here
            pass
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            # Find the event (Message or CallbackQuery) in args
            event = None
            for arg in args:
                if isinstance(arg, (Message, CallbackQuery)):
                    event = arg
                    break

            if event is None:
                # No event found, just call the function
                return await func(*args, **kwargs)

            try:
                return await func(*args, **kwargs)

            except TelegramBadRequest as e:
                # Handle Telegram errors specially
                if ErrorHandler.is_benign_error(e):
                    logger.debug(f"Benign Telegram error in {func.__name__}: {e}")
                    return None
                else:
                    await ErrorHandler.handle(
                        e, event,
                        context=context or func.__name__,
                        notify_user=notify_user,
                        log_level='warning'
                    )
                    if reraise:
                        raise
                    return None

            except (ValueError, TypeError, KeyError, IndexError) as e:
                # Validation errors - log as warning
                await ErrorHandler.handle(
                    e, event,
                    context=context or func.__name__,
                    notify_user=notify_user,
                    log_level='warning'
                )
                if reraise:
                    raise
                return None

            except Exception as e:
                # Generic errors - log as error with traceback
                await ErrorHandler.handle(
                    e, event,
                    context=context or func.__name__,
                    notify_user=notify_user,
                    log_level='error'
                )
                if reraise:
                    raise
                return None

        return wrapper
    return decorator


def callback_error_wrapper(context: str = None):
    """Shorthand decorator for CallbackQuery handlers."""
    return handler_error_wrapper(context=context, notify_user=True)


def message_error_wrapper(context: str = None):
    """Shorthand decorator for Message handlers."""
    return handler_error_wrapper(context=context, notify_user=True)


# =============================================================================
# ERROR HANDLING FIX #16: Consistent service-level error handling
# =============================================================================

def service_error_handler(
    default_return=None,
    log_level: str = 'error',
    reraise: bool = False,
    service_name: str = None
):
    """
    Decorator for consistent error handling in service methods.

    Provides standardized error handling for service layer methods that:
    - Don't have access to Telegram events
    - Need to return a default value on error
    - Should log errors consistently

    Args:
        default_return: Value to return on error (None, {}, [], False, etc.)
        log_level: Logging level ('error', 'warning', 'debug')
        reraise: Whether to re-raise the exception after logging
        service_name: Optional service name for logging context

    Usage:
        class PaymentService:
            @service_error_handler(default_return=None, service_name="PaymentService")
            async def process_payment(self, payment_id: int) -> Optional[dict]:
                # Method code - errors are logged and default_return is returned
                pass

            @service_error_handler(default_return=[], log_level='warning')
            async def get_payments(self, user_id: int) -> List[dict]:
                pass
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            context = f"{service_name}.{func.__name__}" if service_name else func.__name__
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                error_type = type(e).__name__
                log_message = f"❌ [{context}] {error_type}: {str(e)}"

                if log_level == 'error':
                    logger.error(log_message, exc_info=True)
                elif log_level == 'warning':
                    logger.warning(log_message)
                else:
                    logger.debug(log_message)

                if reraise:
                    raise
                return default_return

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            context = f"{service_name}.{func.__name__}" if service_name else func.__name__
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error_type = type(e).__name__
                log_message = f"❌ [{context}] {error_type}: {str(e)}"

                if log_level == 'error':
                    logger.error(log_message, exc_info=True)
                elif log_level == 'warning':
                    logger.warning(log_message)
                else:
                    logger.debug(log_message)

                if reraise:
                    raise
                return default_return

        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


class ServiceResult:
    """
    Standardized result wrapper for service methods.

    ERROR HANDLING FIX #16: Use this for methods that need to return
    both success/failure status and data/error message.

    Usage:
        @service_error_handler(default_return=ServiceResult.error("Service unavailable"))
        async def get_user(self, user_id: int) -> ServiceResult:
            user = await db.get_user(user_id)
            if user:
                return ServiceResult.success(user)
            return ServiceResult.error("User not found")
    """
    def __init__(self, success: bool, data: Any = None, error: str = None):
        self.success = success
        self.data = data
        self.error = error

    @classmethod
    def success(cls, data: Any = None) -> 'ServiceResult':
        return cls(success=True, data=data)

    @classmethod
    def error(cls, error: str, data: Any = None) -> 'ServiceResult':
        return cls(success=False, data=data, error=error)

    def __bool__(self):
        return self.success


# Convenience function for background tasks
async def safe_background_task(coro, task_name: str = "Background task"):
    """
    Wrapper for safe execution of background tasks.

    Usage:
        asyncio.create_task(safe_background_task(
            some_async_operation(),
            "Processing payment notification"
        ))
    """
    try:
        return await coro
    except Exception as e:
        logger.error(f"❌ {task_name} failed: {e}", exc_info=True)
        return None
