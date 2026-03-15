"""
Subscription Selection Handlers.

SRP: Only handles subscription selection logic.
"""

import logging
from typing import Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang
from src.core.dependencies import get_db
from texts import Texts, get_text, format_text
from forms import PaymentForm
from src.keyboards.inline_keyboards import (
    subscription_payment_keyboard,
    smart_subscription_options_keyboard
)

logger = logging.getLogger(__name__)
router = Router(name="subscription_selection")


@router.callback_query(F.data.startswith("sub_"))
async def subscription_selected(callback: CallbackQuery, state: FSMContext, **data):
    """
    Handle subscription selection.

    Displays subscription details and payment options.
    """
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(callback.from_user.id)

    if not user:
        await callback.answer("User not found")
        return

    lang = get_user_lang(user)

    try:
        # SECURITY FIX #5: Safe callback parsing
        # Format: sub_123 -> ['sub', '123']
        from input_validation import InputValidator
        parts = InputValidator.parse_callback_safe(callback.data, 2, ['str', 'int'])
        if not parts:
            await callback.answer("❌ Invalid subscription format!")
            return

        subscription_id = int(parts[1])

        # Get subscription details
        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await callback.answer(get_text(Texts.SUBSCRIPTION_NOT_FOUND, lang))
            return

        # Get user's current subscription info
        sub_info = await db.get_user_subscription_info(callback.from_user.id)
        current_sub_id = user.get('subscription_id')
        is_active = sub_info.get('is_active', False) if sub_info else False

        # Check if this is upgrade, downgrade, or same
        current_level = await db.get_user_subscription_level(user['id'])
        new_level = db.get_subscription_level(subscription)

        # Store in state for payment flow
        await state.update_data(
            subscription_id=subscription_id,
            subscription=subscription,
            is_upgrade=new_level > current_level,
            is_downgrade=new_level < current_level,
            is_extension=subscription_id == current_sub_id and is_active
        )
        await state.set_state(PaymentForm.selecting_payment)

        # Format subscription text
        text = await format_subscription_details(subscription, lang, is_active, current_sub_id)

        # Build keyboard with appropriate options
        keyboard = await smart_subscription_options_keyboard(
            subscription=subscription,
            user_subscription_id=current_sub_id,
            is_active=is_active,
            lang=lang
        )

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except ValueError as e:
        logger.error(f"Invalid subscription ID: {callback.data}")
        await callback.answer("Invalid subscription")
    except Exception as e:
        logger.error(f"Error in subscription_selected: {e}")
        await callback.answer("Error loading subscription")

    await callback.answer()


async def format_subscription_details(
    subscription: Dict[str, Any],
    lang: str,
    is_active: bool,
    current_sub_id: int
) -> str:
    """
    Format subscription details for display.

    Args:
        subscription: Subscription data
        lang: User's language
        is_active: Whether user has active subscription
        current_sub_id: User's current subscription ID

    Returns:
        Formatted text
    """
    name = subscription.get(f'name_{lang}', subscription.get('name_ru', 'Unknown'))
    description = subscription.get(f'description_{lang}', subscription.get('description_ru', ''))
    price = subscription.get(f'price_{lang}', subscription.get('price_ru', '0'))
    beats_limit = subscription.get('beats_limit', 0)
    loops_limit = subscription.get('loops_limit', 0)

    # Build text
    lines = [
        f"<b>{name}</b>",
        "",
        description,
        "",
        f"💰 <b>{get_text(Texts.PRICE, lang)}:</b> {price}",
    ]

    if beats_limit > 0:
        lines.append(f"🎵 <b>Beats:</b> {beats_limit}/day")
    if loops_limit > 0:
        lines.append(f"🔄 <b>Loops:</b> {loops_limit}/day")

    # Add status indicator
    if subscription['id'] == current_sub_id:
        if is_active:
            lines.insert(1, f"✅ {get_text(Texts.CURRENT_SUBSCRIPTION, lang)}")
        else:
            lines.insert(1, f"⚠️ {get_text(Texts.SUBSCRIPTION_EXPIRED, lang)}")

    return "\n".join(lines)


@router.callback_query(F.data == "back_to_subscription_selection")
async def back_to_subscription_selection(callback: CallbackQuery, state: FSMContext, **data):
    """Navigate back to subscription selection."""
    state_data = await state.get_data()
    subscription_id = state_data.get('subscription_id')

    if subscription_id:
        # Simulate callback to show subscription again
        callback.data = f"sub_{subscription_id}"
        await subscription_selected(callback, state, **data)
    else:
        # Fallback to subscriptions list
        from src.handlers.subscription.menu import subscriptions_menu
        await subscriptions_menu(callback, **data)
