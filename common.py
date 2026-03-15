"""
Common utilities and shared imports for user handlers.

CLEANUP: Removed 40+ unused imports that were legacy from old architecture.
"""
import logging
from typing import Any, Dict, Optional

from aiogram import Bot
from aiogram.types import Message, InlineKeyboardMarkup
from aiogram.exceptions import TelegramBadRequest

from callback_utils import safe_edit_message_text
from database_postgresql_pgbouncer import get_database
from texts import Texts, get_text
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

logger = logging.getLogger(__name__)


async def safe_delete_single_message(bot: Bot, chat_id: int, message_id: int) -> None:
    """Safely delete a single message, ignoring errors"""
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception as e:
        logger.debug(f"Could not delete message {message_id}: {e}")


async def safe_edit_message(
    message: Message,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: str = 'HTML'
) -> bool:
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


async def edit_or_send_main_menu(user: Dict[str, Any], message_id: int) -> None:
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
