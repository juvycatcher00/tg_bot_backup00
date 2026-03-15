"""
Subscription Menu Handlers.

SRP: Only handles menu display and navigation.
"""

import logging
from typing import Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang
from src.core.dependencies import get_db
from texts import Texts, get_text
from src.keyboards.inline_keyboards import (
    subscriptions_keyboard,
    main_menu_keyboard,
    smart_subscriptions_list_keyboard
)

logger = logging.getLogger(__name__)
router = Router(name="subscription_menu")


@router.callback_query(F.data == "subscriptions")
async def subscriptions_menu(callback: CallbackQuery, user: Dict[str, Any] = None, **data):
    """
    Show subscriptions menu.

    Displays available subscriptions based on user's current status.
    """
    db = data.get('db') or await get_db()

    # Get user if not prefetched
    if user is None:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.answer("User not found")
        return

    lang = get_user_lang(user)

    try:
        # Get user's subscription info
        sub_info = await db.get_user_subscription_info(callback.from_user.id)

        # Get available subscriptions
        subscriptions = await db.get_subscriptions()

        # Build smart keyboard based on user state
        keyboard = await smart_subscriptions_list_keyboard(
            subscriptions=subscriptions,
            user_subscription_id=user.get('subscription_id'),
            lang=lang,
            is_active=sub_info.get('is_active', False) if sub_info else False
        )

        # Format menu text
        text = get_text(Texts.SUBSCRIPTIONS_MENU, lang)

        await safe_edit_message(
            callback.message,
            text,
            reply_markup=keyboard
        )

    except Exception as e:
        logger.error(f"Error showing subscriptions menu: {e}")
        await callback.answer("Error loading subscriptions")

    await callback.answer()


@router.callback_query(F.data == "back_to_main_menu")
async def back_to_main_menu(callback: CallbackQuery, state: FSMContext, user: Dict[str, Any] = None, **data):
    """Navigate back to main menu."""
    db = data.get('db') or await get_db()

    if user is None:
        user = await db.get_user(callback.from_user.id)

    lang = get_user_lang(user)

    await state.clear()

    text = get_text(Texts.MAIN_MENU, lang)
    keyboard = main_menu_keyboard(lang)

    await safe_edit_message(callback.message, text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "back_to_subscriptions")
async def back_to_subscriptions(callback: CallbackQuery, state: FSMContext, **data):
    """Navigate back to subscriptions list."""
    await state.clear()
    await subscriptions_menu(callback, **data)


async def show_main_menu(message: Message, lang: str = 'ru'):
    """
    Show main menu (utility function for other handlers).

    Args:
        message: Message to reply to
        lang: User's language
    """
    text = get_text(Texts.MAIN_MENU, lang)
    keyboard = main_menu_keyboard(lang)

    await message.answer(text, reply_markup=keyboard, parse_mode='HTML')
