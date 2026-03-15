"""
Promocode Handlers.

SRP: Only handles promocode entry and validation.
"""

import logging
from typing import Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang, calculate_discount
from src.core.dependencies import get_db
from texts import Texts, get_text
from forms import PaymentForm
from src.keyboards.inline_keyboards import subscription_payment_keyboard

logger = logging.getLogger(__name__)
router = Router(name="subscription_promocode")


@router.callback_query(F.data == "enter_promocode")
async def enter_promocode(callback: CallbackQuery, state: FSMContext, **data):
    """Show promocode entry prompt."""
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(callback.from_user.id)
    lang = get_user_lang(user)

    await state.set_state(PaymentForm.entering_promocode)

    text = get_text(Texts.ENTER_PROMOCODE, lang)
    await safe_edit_message(callback.message, text)
    await callback.answer()


@router.message(PaymentForm.entering_promocode)
async def handle_promocode_input(message: Message, state: FSMContext, **data):
    """
    Handle promocode input.

    Validates promocode and applies discount if valid.
    """
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(message.from_user.id)
    lang = get_user_lang(user)

    state_data = await state.get_data()
    subscription_id = state_data.get('subscription_id')

    if not subscription_id:
        await message.answer(get_text(Texts.SESSION_EXPIRED, lang))
        await state.clear()
        return

    promocode = message.text.strip().upper()

    try:
        # Validate promocode
        is_valid, result = await db.is_promocode_valid(promocode, user['id'], subscription_id)

        if not is_valid:
            await message.answer(
                get_text(Texts.INVALID_PROMOCODE, lang) + f"\n{result}",
                parse_mode='HTML'
            )
            return

        # Get subscription and calculate discount
        subscription = await db.get_subscription(subscription_id)
        original_price = float(subscription.get(f'price_{lang}', subscription.get('price_ru', '0')).replace(',', '.').replace(' ', '').replace('₽', '').replace('$', ''))

        discount_percent = result.get('discount_percent', 0)
        discounted_price, savings = calculate_discount(original_price, discount_percent)

        # Store in state
        await state.update_data(
            promocode=promocode,
            promocode_data=result,
            original_price=original_price,
            discounted_price=discounted_price,
            discount_percent=discount_percent
        )

        # Show success message with discount
        text = format_promocode_success(subscription, discount_percent, discounted_price, savings, lang)
        keyboard = subscription_payment_keyboard(lang, has_promocode=True)

        await message.answer(text, reply_markup=keyboard, parse_mode='HTML')

        await state.set_state(PaymentForm.selecting_payment)

    except Exception as e:
        logger.error(f"Error validating promocode: {e}")
        await message.answer(get_text(Texts.ERROR_OCCURRED, lang))


@router.callback_query(F.data == "cancel_promocode")
async def cancel_promocode(callback: CallbackQuery, state: FSMContext, **data):
    """Cancel promocode entry and return to subscription."""
    await state.update_data(promocode=None, promocode_data=None)
    await state.set_state(PaymentForm.selecting_payment)

    # Return to subscription selection
    from src.handlers.subscription.selection import subscription_selected
    state_data = await state.get_data()
    callback.data = f"sub_{state_data.get('subscription_id')}"
    await subscription_selected(callback, state, **data)


def format_promocode_success(
    subscription: Dict[str, Any],
    discount_percent: int,
    discounted_price: float,
    savings: float,
    lang: str
) -> str:
    """Format promocode success message."""
    name = subscription.get(f'name_{lang}', subscription.get('name_ru'))

    lines = [
        f"✅ <b>{get_text(Texts.PROMOCODE_APPLIED, lang)}</b>",
        "",
        f"📦 {name}",
        f"🏷 {get_text(Texts.DISCOUNT, lang)}: {discount_percent}%",
        f"💰 {get_text(Texts.NEW_PRICE, lang)}: {discounted_price:.0f} ₽",
        f"💵 {get_text(Texts.YOU_SAVE, lang)}: {savings:.0f} ₽",
    ]

    return "\n".join(lines)
