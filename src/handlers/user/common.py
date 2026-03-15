"""
Common utilities and shared imports for user handlers.
"""
from aiogram import Router, F, Bot
from aiogram.filters import StateFilter, Command
from aiogram.types import Message, CallbackQuery, Audio, Document, InputMediaAudio, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from datetime import timedelta
import asyncio
import time
import logging

from callback_utils import (
    safe_answer_callback,
    safe_edit_message_text,
    safe_edit_message_reply_markup,
    handler_error_wrapper,
    callback_error_wrapper,
    message_error_wrapper,
    ErrorHandler,
    safe_background_task
)
from callback_decorator import safe_callback_with_auto_answer
from database_postgresql_pgbouncer import get_database
from enhanced_rate_limiter import enhanced_rate_limit
from config import config
from forms import SendFileForm, SettingsForm, PaymentForm
from texts import Texts, Buttons, get_text, format_text
from input_validation import InputValidator
from src.keyboards.inline_keyboards import (
    send_type_keyboard,
    instruction_keyboard,
    artists_keyboard,
    producers_keyboard,
    artists_keyboard_paginated,
    producers_keyboard_paginated,
    file_sent_keyboard,
    settings_keyboard,
    language_keyboard,
    main_menu_keyboard,
    main_menu_button,
    back_button,
    back_to_artist_producer_selection_button
)
from src.keyboards.reply_keyboards import remove_keyboard
from chat_history_manager import track_chat_history, chat_manager
from utilities.rating import calculate_artist_rating, calculate_producer_rating, record_submission, get_rating_display
from session_manager import session_manager
from secure_handlers import SecureHandlers
from src.services.photo_cache_service import photo_cache
from src.utils import mp3_validator, quick_validate_mp3, FileValidationResult

logger = logging.getLogger(__name__)


async def get_user_from_middleware_or_db(telegram_id: int, data: dict = None) -> dict:
    """
    Получить данные пользователя из middleware data или из БД.
    Оптимизация: middleware уже загрузил данные, избегаем повторных запросов.

    Args:
        telegram_id: Telegram ID пользователя
        data: Словарь данных из middleware (опционально)

    Returns:
        dict с данными пользователя или None
    """
    # 1. Проверяем, есть ли данные от middleware
    if data and 'user' in data:
        user = data['user']
        # Проверяем, что это данные нужного пользователя
        if user and user.get('telegram_id') == telegram_id:
            logger.debug(f"✅ Using prefetched user data for {telegram_id}")
            return user

    # 2. Fallback: загружаем из БД
    logger.debug(f"📥 Fetching user {telegram_id} from database")
    db = await get_database()
    return await db.get_user(telegram_id)


async def safe_delete_single_message(bot: Bot, chat_id: int, message_id: int):
    """Safely delete a single message, ignoring errors"""
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception as e:
        logger.debug(f"Could not delete message {message_id}: {e}")


async def safe_edit_message(message, text: str, reply_markup=None, parse_mode='HTML'):
    """
    Safely edit a message, handling common Telegram errors.
    Automatically detects if message has photo and uses edit_caption instead of edit_text.
    Returns True if edit was successful, False otherwise.
    """
    try:
        # Check if message has photo - need to edit caption instead of text
        if message.photo:
            if reply_markup:
                await message.edit_caption(caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
            else:
                await message.edit_caption(caption=text, parse_mode=parse_mode)
        else:
            if reply_markup:
                await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
            else:
                await message.edit_text(text, parse_mode=parse_mode)
        return True
    except TelegramBadRequest as e:
        error_msg = str(e).lower()
        if "message is not modified" in error_msg:
            logger.debug(f"Message not modified (same content)")
            return True
        elif "message to edit not found" in error_msg:
            logger.warning(f"Message to edit not found")
            return False
        elif "message can't be edited" in error_msg:
            logger.warning(f"Message can't be edited")
            return False
        elif "there is no text in the message" in error_msg:
            # Fallback: try edit_caption if edit_text failed
            try:
                if reply_markup:
                    await message.edit_caption(caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
                else:
                    await message.edit_caption(caption=text, parse_mode=parse_mode)
                return True
            except Exception as caption_error:
                logger.error(f"Error editing caption as fallback: {caption_error}")
                return False
        else:
            logger.error(f"Error editing message: {e}")
            return False
    except Exception as e:
        logger.error(f"Unexpected error editing message: {e}")
        return False


async def edit_or_send_main_menu(user, message_id):
    """Edit existing message or send new main menu"""
    from src.keyboards.inline_keyboards import main_menu_keyboard

    db = await get_database()
    bot = Bot.get_current()

    menu_text = get_text(Texts.MAIN_MENU, user['lang'])
    keyboard = main_menu_keyboard(user['lang'])

    try:
        await bot.edit_message_text(
            text=menu_text,
            chat_id=user['telegram_id'],
            message_id=message_id,
            reply_markup=keyboard,
            parse_mode='HTML'
        )
    except TelegramBadRequest:
        await bot.send_message(
            chat_id=user['telegram_id'],
            text=menu_text,
            reply_markup=keyboard,
            parse_mode='HTML'
        )
