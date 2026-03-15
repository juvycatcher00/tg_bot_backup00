"""
Subscription Management Handlers.

SRP: Only handles subscription management operations (extend, renew, switch, downgrade).
"""

import logging
from typing import Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang, safe_answer_callback
from src.core.dependencies import get_db
from texts import Texts, get_text
from forms import PaymentForm
from src.keyboards.inline_keyboards import (
    smart_subscriptions_list_keyboard,
    subscription_payment_keyboard,
    payment_details_keyboard
)

logger = logging.getLogger(__name__)
router = Router(name="subscription_management")


@router.callback_query(F.data == "extend_subscription")
async def extend_subscription(callback: CallbackQuery, state: FSMContext, **data):
    """
    Handle subscription extension.

    Allows users to extend their current subscription with a discount.
    """
    from src.handlers.extend_subscription_refactored import extend_subscription_refactored
    from utils import format_limit

    db = data.get('db') or await get_db()

    await extend_subscription_refactored(
        callback=callback,
        state=state,
        get_database=lambda: db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit,
        get_text=get_text,
        Texts=Texts,
        smart_subscriptions_list_keyboard=smart_subscriptions_list_keyboard,
        subscription_payment_keyboard=subscription_payment_keyboard,
        PaymentForm=PaymentForm
    )


@router.callback_query(F.data.startswith("renew_subscription_"))
async def renew_subscription(callback: CallbackQuery, state: FSMContext, **data):
    """
    Handle subscription renewal for expired subscriptions.

    Parses subscription_id from callback data and initiates renewal flow.
    """
    from src.handlers.renew_subscription_refactored import renew_subscription_refactored
    from input_validation import InputValidator
    from utils import format_price

    db = data.get('db') or await get_db()

    # Safe callback parsing
    parts = InputValidator.parse_callback_safe(callback.data, 3, ['str', 'str', 'int'])
    if not parts:
        await safe_answer_callback(callback, "Invalid renew callback!")
        return

    subscription_id = int(parts[-1])

    await renew_subscription_refactored(
        callback=callback,
        state=state,
        subscription_id=subscription_id,
        get_database=lambda: db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_price=format_price,
        payment_details_keyboard=payment_details_keyboard,
        subscription_payment_keyboard=subscription_payment_keyboard
    )


@router.callback_query(F.data == "switch_subscription")
async def switch_subscription(callback: CallbackQuery, **data):
    """
    Handle subscription switch.

    Shows available subscriptions for upgrade/downgrade.
    """
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found!")
        return

    lang = get_user_lang(user)

    try:
        # Get user's subscription info
        user_info = await db.get_user_subscription_info(callback.from_user.id)
        current_subscription_id = user_info.get('subscription', {}).get('id') if user_info else None

        # Get available actions
        available_actions = await db.get_available_subscription_actions(callback.from_user.id, lang)

        # Get all subscriptions
        subscriptions = await db.get_subscriptions()

        # Build smart keyboard
        keyboard = smart_subscriptions_list_keyboard(
            subscriptions,
            lang,
            current_subscription_id,
            available_actions
        )

        await safe_edit_message(
            callback.message,
            get_text(Texts.SUBSCRIPTIONS_MENU, lang),
            keyboard
        )

    except Exception as e:
        logger.error(f"Error in switch_subscription: {e}")
        await safe_answer_callback(callback, "Error loading subscriptions")

    await callback.answer()


@router.callback_query(F.data.startswith("confirm_downgrade_"))
async def confirm_downgrade_subscription(callback: CallbackQuery, state: FSMContext, **data):
    """
    Handle downgrade subscription confirmation.

    Confirms user wants to downgrade to a lower tier subscription.
    """
    from src.handlers.confirm_downgrade_refactored import confirm_downgrade_subscription_refactored
    from src.keyboards.inline_keyboards import payment_keyboard

    db = data.get('db') or await get_db()

    await confirm_downgrade_subscription_refactored(
        callback=callback,
        state=state,
        get_database=lambda: db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        payment_keyboard=payment_keyboard,
        PaymentForm=PaymentForm
    )


@router.callback_query(F.data == "back_to_subscription_options")
async def back_to_subscription_options(callback: CallbackQuery, state: FSMContext, **data):
    """Navigate back to subscription options."""
    from src.handlers.subscription_handlers_refactored import handle_back_to_subscription_list

    db = data.get('db') or await get_db()

    await handle_back_to_subscription_list(
        callback=callback,
        state=state,
        db=db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        get_text=get_text,
        Texts=Texts,
        logger=logger,
        keyboard_variant="with_extend"
    )
