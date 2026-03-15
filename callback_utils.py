"""
Утилиты для безопасной работы с callback queries

NOTE: For new code, consider using error_handling.py module which provides:
- handler_error_wrapper decorator for consistent error handling
- ErrorHandler class for centralized error management
- Safe functions with proper logging and user feedback
"""

from typing import Optional, Union
from aiogram.types import CallbackQuery, Message
from aiogram.exceptions import TelegramBadRequest
from logger import get_logger

# Re-export from centralized error handling for gradual migration
from error_handling import (
    handler_error_wrapper,
    callback_error_wrapper,
    message_error_wrapper,
    ErrorHandler,
    safe_background_task
)

logger = get_logger("callback_utils")


async def safe_answer_callback(
    callback: CallbackQuery,
    text: Optional[str] = None,
    show_alert: bool = False,
    url: Optional[str] = None,
    cache_time: int = 0
) -> bool:
    """
    Безопасный ответ на callback query с обработкой устаревших запросов
    
    Args:
        callback: CallbackQuery объект
        text: Текст ответа
        show_alert: Показать как alert
        url: URL для перенаправления
        cache_time: Время кэширования ответа
    
    Returns:
        bool: True если ответ успешен, False если callback устарел
    """
    try:
        await callback.answer(
            text=text,
            show_alert=show_alert,
            url=url,
            cache_time=cache_time
        )
        return True
    except TelegramBadRequest as e:
        if "query is too old" in str(e).lower() or "response timeout expired" in str(e).lower():
            logger.warning(f"⚠️ Callback query устарел (ID: {callback.id}): {e}")
            return False
        else:
            logger.error(f"❌ Ошибка ответа на callback query: {e}")
            return False
    except Exception as e:
        logger.error(f"❌ Неожиданная ошибка при ответе на callback: {e}")
        return False


async def safe_edit_message_text(
    callback: CallbackQuery,
    text: str,
    parse_mode: Optional[str] = None,
    reply_markup: Optional[Union[dict, object]] = None,
    disable_web_page_preview: bool = None
) -> bool:
    """
    Безопасное редактирование текста сообщения с обработкой ошибок
    
    Args:
        callback: CallbackQuery объект
        text: Новый текст сообщения
        parse_mode: Режим парсинга
        reply_markup: Разметка клавиатуры
        disable_web_page_preview: Отключить предпросмотр ссылок
    
    Returns:
        bool: True если редактирование успешно, False если ошибка
    """
    try:
        # Default to HTML if not specified
        if parse_mode is None:
            parse_mode = 'HTML'

        # Check if message has photo (caption) or text
        if callback.message.photo:
            # Edit caption for photo messages
            await callback.message.edit_caption(
                caption=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup
            )
        else:
            # Edit text for regular messages
            await callback.message.edit_text(
                text=text,
                parse_mode=parse_mode,
                reply_markup=reply_markup,
                disable_web_page_preview=disable_web_page_preview
            )
        return True
    except TelegramBadRequest as e:
        if "message is not modified" in str(e).lower():
            logger.debug(f"📝 Сообщение не изменилось (ID: {callback.message.message_id})")
            return True
        elif "message to edit not found" in str(e).lower():
            logger.warning(f"⚠️ Сообщение для редактирования не найдено (ID: {callback.message.message_id})")
            return False
        else:
            logger.error(f"❌ Ошибка редактирования сообщения: {e}")
            return False
    except Exception as e:
        logger.error(f"❌ Неожиданная ошибка при редактировании сообщения: {e}")
        return False


async def safe_edit_message_reply_markup(
    callback: CallbackQuery,
    reply_markup: Optional[Union[dict, object]] = None
) -> bool:
    """
    Безопасное редактирование разметки сообщения
    
    Args:
        callback: CallbackQuery объект
        reply_markup: Новая разметка клавиатуры
    
    Returns:
        bool: True если редактирование успешно, False если ошибка
    """
    try:
        await callback.message.edit_reply_markup(reply_markup=reply_markup)
        return True
    except TelegramBadRequest as e:
        if "message is not modified" in str(e).lower():
            logger.debug(f"📝 Разметка сообщения не изменилась (ID: {callback.message.message_id})")
            return True
        elif "message to edit not found" in str(e).lower():
            logger.warning(f"⚠️ Сообщение для редактирования не найдено (ID: {callback.message.message_id})")
            return False
        else:
            logger.error(f"❌ Ошибка редактирования разметки: {e}")
            return False
    except Exception as e:
        logger.error(f"❌ Неожиданная ошибка при редактировании разметки: {e}")
        return False


async def safe_delete_message(
    callback: CallbackQuery
) -> bool:
    """
    Безопасное удаление сообщения
    
    Args:
        callback: CallbackQuery объект
    
    Returns:
        bool: True если удаление успешно, False если ошибка
    """
    try:
        await callback.message.delete()
        return True
    except TelegramBadRequest as e:
        if "message to delete not found" in str(e).lower():
            logger.warning(f"⚠️ Сообщение для удаления не найдено (ID: {callback.message.message_id})")
            return False
        else:
            logger.error(f"❌ Ошибка удаления сообщения: {e}")
            return False
    except Exception as e:
        logger.error(f"❌ Неожиданная ошибка при удалении сообщения: {e}")
        return False


def is_callback_old(callback: CallbackQuery, max_age_seconds: int = 300) -> bool:
    """
    Проверяет, является ли callback query устаревшим

    Args:
        callback: CallbackQuery объект
        max_age_seconds: Максимальный возраст в секундах (по умолчанию 300 = 5 минут)

    Returns:
        bool: True если callback устарел, False если актуален
    """
    if not callback.message or not callback.message.date:
        return True
    
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    message_age = (now - callback.message.date).total_seconds()
    
    return message_age > max_age_seconds


async def handle_old_callback(callback: CallbackQuery, fallback_text: str = "⏰ Запрос устарел, попробуйте снова") -> bool:
    """
    Обрабатывает устаревший callback query

    Args:
        callback: CallbackQuery объект
        fallback_text: Текст для показа пользователю

    Returns:
        bool: True если обработка успешна, False если ошибка
    """
    if is_callback_old(callback):
        logger.warning(f"⚠️ Обработка устаревшего callback query (ID: {callback.id})")

        # Пытаемся ответить на callback
        await safe_answer_callback(callback, text=fallback_text, show_alert=True)

        # Пытаемся отредактировать сообщение
        await safe_edit_message_text(
            callback,
            text=fallback_text,
            reply_markup=None
        )

        return True

    return False


async def safe_edit_message(
    message: Message,
    text: str,
    reply_markup: Optional[Union[dict, object]] = None,
    parse_mode: Optional[str] = 'HTML'
) -> bool:
    """
    Safely edit message with error handling for various message types.

    Handles text messages, caption messages (photos), and invoice messages
    (which cannot be edited - will delete and send new).

    Args:
        message: Message object to edit
        text: New text/caption
        reply_markup: Optional keyboard markup
        parse_mode: Parse mode (HTML, Markdown, etc.)

    Returns:
        bool: True if edit succeeded, False otherwise
    """
    try:
        # Check if message has text or caption to edit
        if message.text:
            await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
        elif message.caption:
            await message.edit_caption(caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
        else:
            # Message has neither text nor caption (invoice/special message)
            # Delete old message and send new one
            try:
                await message.delete()
            except Exception as delete_error:
                logger.debug(f"Could not delete message: {delete_error}")

            await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)
        return True

    except TelegramBadRequest as e:
        error_str = str(e).lower()
        if "message is not modified" in error_str:
            return True
        elif "there is no text in the message to edit" in error_str or "message can't be edited" in error_str:
            # Fallback: delete and send new message
            try:
                await message.delete()
            except Exception:
                pass
            await message.answer(text, reply_markup=reply_markup, parse_mode=parse_mode)
            return True
        else:
            logger.error(f"Error editing message: {e}")
            return False
    except Exception as e:
        logger.error(f"Unexpected error editing message: {e}")
        return False



