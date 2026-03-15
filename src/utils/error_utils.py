"""
Unified Error Handling Utilities.

INCONSISTENCY FIX: This module provides a single, consistent interface for error handling
across all handlers. It consolidates patterns from:
- error_handling.py (handler_error_wrapper)
- callback_decorator.py (safe_callback_with_auto_answer)
- enhanced_error_handler.py (EnhancedErrorHandler)

Usage:
    from src.utils.error_utils import handle_handler_error, HandlerErrorContext

    # Option 1: Decorator (recommended for most handlers)
    @with_error_handling(context="payment processing")
    async def my_handler(callback: CallbackQuery):
        ...

    # Option 2: Context manager (for complex flows)
    async with handler_error_context(callback, "payment processing"):
        ...

    # Option 3: Manual handling (for custom flows)
    try:
        ...
    except Exception as e:
        await handle_handler_error(e, callback, context="payment processing")
"""

import functools
import logging
from typing import Callable, Any, Optional, Union
from dataclasses import dataclass
from aiogram.types import Message, CallbackQuery
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

logger = logging.getLogger(__name__)


# Common benign Telegram errors that should be logged at debug level
BENIGN_ERROR_PATTERNS = [
    "message is not modified",
    "message to edit not found",
    "query is too old",
    "message can't be edited",
    "message can't be deleted",
    "bot was blocked by the user",
    "user is deactivated",
    "chat not found",
    "BUTTON_DATA_INVALID",
    "have no rights to send a message",
]


@dataclass
class HandlerErrorContext:
    """Context information for error handling."""
    handler_name: str
    context: str
    user_id: Optional[int] = None
    chat_id: Optional[int] = None
    callback_data: Optional[str] = None


def is_benign_error(error: Exception) -> bool:
    """Check if error is benign and should be logged at debug level."""
    error_str = str(error).lower()
    return any(pattern.lower() in error_str for pattern in BENIGN_ERROR_PATTERNS)


def get_user_error_message(error: Exception, lang: str = 'ru') -> str:
    """Get user-friendly error message based on error type."""
    if isinstance(error, TelegramForbiddenError):
        return ""  # Don't notify - user blocked the bot

    if isinstance(error, TelegramBadRequest):
        if is_benign_error(error):
            return ""  # Don't notify for benign errors
        return "❌ Ошибка Telegram. Попробуйте снова." if lang == 'ru' else "❌ Telegram error. Please try again."

    if isinstance(error, (ValueError, TypeError)):
        return "❌ Неверные данные." if lang == 'ru' else "❌ Invalid data."

    if isinstance(error, TimeoutError):
        return "❌ Превышено время ожидания." if lang == 'ru' else "❌ Request timed out."

    # Generic error
    return "❌ Произошла ошибка. Попробуйте снова." if lang == 'ru' else "❌ An error occurred. Please try again."


async def notify_user_error(
    event: Union[Message, CallbackQuery],
    error: Exception,
    lang: str = 'ru'
) -> bool:
    """Notify user about error if appropriate."""
    message = get_user_error_message(error, lang)
    if not message:
        return False

    try:
        if isinstance(event, CallbackQuery):
            await event.answer(message, show_alert=True)
        elif isinstance(event, Message):
            await event.answer(message)
        return True
    except Exception as e:
        logger.debug(f"Could not notify user about error: {e}")
        return False


async def handle_handler_error(
    error: Exception,
    event: Union[Message, CallbackQuery, None],
    context: str = "handler",
    notify_user: bool = True,
    lang: str = 'ru',
    reraise: bool = False
) -> None:
    """
    Unified error handler for all handler errors.

    Args:
        error: The exception that occurred
        event: Telegram event (Message or CallbackQuery)
        context: Description of what was being done
        notify_user: Whether to notify user about the error
        lang: User language for error messages
        reraise: Whether to re-raise the exception after handling
    """
    # Determine log level based on error type
    if is_benign_error(error):
        logger.debug(f"Benign error in {context}: {error}")
    elif isinstance(error, (ValueError, TypeError, KeyError, IndexError)):
        logger.warning(f"Validation error in {context}: {error}")
    elif isinstance(error, TelegramBadRequest):
        logger.warning(f"Telegram error in {context}: {error}")
    else:
        logger.error(f"Error in {context}: {error}", exc_info=True)

    # Notify user if appropriate
    if notify_user and event:
        await notify_user_error(event, error, lang)

    if reraise:
        raise error


def with_error_handling(
    context: str = None,
    notify_user: bool = True,
    auto_answer: bool = True,
    reraise: bool = False
):
    """
    Unified decorator for consistent error handling in handlers.

    Args:
        context: Description of what the handler does (for error messages)
        notify_user: Whether to notify user about errors
        auto_answer: For callbacks, automatically answer after success
        reraise: Whether to re-raise the exception after handling

    Usage:
        @with_error_handling(context="processing payment")
        async def payment_handler(callback: CallbackQuery):
            ...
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

            handler_context = context or func.__name__

            try:
                result = await func(*args, **kwargs)

                # Auto-answer callback if not already answered
                if auto_answer and isinstance(event, CallbackQuery):
                    try:
                        await event.answer()
                    except TelegramBadRequest:
                        pass  # Already answered

                return result

            except TelegramBadRequest as e:
                if is_benign_error(e):
                    logger.debug(f"Benign error in {handler_context}: {e}")
                    return None

                await handle_handler_error(
                    e, event,
                    context=handler_context,
                    notify_user=notify_user,
                    reraise=reraise
                )
                return None

            except TelegramForbiddenError as e:
                # User blocked the bot - don't notify
                logger.debug(f"User blocked bot in {handler_context}: {e}")
                return None

            except (ValueError, TypeError, KeyError, IndexError) as e:
                await handle_handler_error(
                    e, event,
                    context=handler_context,
                    notify_user=notify_user,
                    reraise=reraise
                )
                return None

            except Exception as e:
                await handle_handler_error(
                    e, event,
                    context=handler_context,
                    notify_user=notify_user,
                    reraise=reraise
                )
                return None

        return wrapper
    return decorator


class HandlerErrorContextManager:
    """Context manager for error handling in complex handler flows."""

    def __init__(
        self,
        event: Union[Message, CallbackQuery, None],
        context: str,
        notify_user: bool = True,
        lang: str = 'ru'
    ):
        self.event = event
        self.context = context
        self.notify_user = notify_user
        self.lang = lang

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_val is not None:
            await handle_handler_error(
                exc_val,
                self.event,
                context=self.context,
                notify_user=self.notify_user,
                lang=self.lang,
                reraise=False
            )
            return True  # Suppress the exception
        return False


def handler_error_context(
    event: Union[Message, CallbackQuery, None],
    context: str,
    notify_user: bool = True,
    lang: str = 'ru'
) -> HandlerErrorContextManager:
    """
    Create an error handling context manager.

    Usage:
        async with handler_error_context(callback, "processing payment"):
            await do_something()
            await do_something_else()
    """
    return HandlerErrorContextManager(event, context, notify_user, lang)


# Backward compatibility aliases
callback_error_handler = with_error_handling
message_error_handler = with_error_handling
