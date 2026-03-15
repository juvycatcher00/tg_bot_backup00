"""
Shared utilities for subscription handlers.

SRP: Only contains shared utilities, no business logic.
"""

import logging
from typing import Optional, Dict, Any

from aiogram.types import Message, InlineKeyboardMarkup
from aiogram.exceptions import TelegramBadRequest

from callback_utils import safe_edit_message_text

logger = logging.getLogger(__name__)


async def safe_edit_message(
    message: Message,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    parse_mode: str = 'HTML'
) -> bool:
    """
    Safely edit message with error handling.

    Handles common Telegram errors:
    - "message is not modified"
    - "message to edit not found"

    Args:
        message: Message to edit
        text: New text
        reply_markup: Optional keyboard
        parse_mode: Parse mode (default HTML)

    Returns:
        True if edit successful, False otherwise
    """
    try:
        await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
        return True
    except TelegramBadRequest as e:
        error_msg = str(e).lower()
        if "message is not modified" in error_msg:
            logger.debug("Message not modified (same content)")
            return True
        elif "message to edit not found" in error_msg:
            logger.warning("Message to edit not found")
            return False
        else:
            logger.error(f"Error editing message: {e}")
            return False
    except Exception as e:
        logger.error(f"Unexpected error editing message: {e}")
        return False


def get_user_lang(user: Optional[Dict[str, Any]], default: str = 'ru') -> str:
    """
    Get user's language preference.

    Args:
        user: User dict from database
        default: Default language

    Returns:
        Language code ('ru' or 'en')
    """
    if user is None:
        return default
    return user.get('lang', default)


def format_price(price: float, currency: str = 'RUB') -> str:
    """
    Format price for display.

    Args:
        price: Price value
        currency: Currency code

    Returns:
        Formatted price string
    """
    if currency == 'RUB':
        return f"{price:.0f} ₽"
    elif currency == 'USD':
        return f"${price:.2f}"
    elif currency == 'XTR':
        return f"{int(price)} ⭐"
    return f"{price:.2f} {currency}"


def calculate_discount(original_price: float, discount_percent: int) -> tuple:
    """
    Calculate discounted price.

    Args:
        original_price: Original price
        discount_percent: Discount percentage (0-100)

    Returns:
        (discounted_price, savings)
    """
    if discount_percent <= 0 or discount_percent >= 100:
        return original_price, 0.0

    discount = original_price * (discount_percent / 100)
    discounted_price = original_price - discount
    return round(discounted_price, 2), round(discount, 2)
