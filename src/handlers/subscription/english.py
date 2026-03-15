"""
English Payment Methods Handlers.

SRP: Only handles English payment methods (PayPal, Stripe, CashApp, Apple Pay).
"""

import logging
from typing import Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang
from src.core.dependencies import get_db
from texts import Texts, get_text
from forms import PaymentForm

logger = logging.getLogger(__name__)
router = Router(name="subscription_english")


@router.callback_query(F.data == "eng_payment_methods")
async def eng_payment_methods(callback: CallbackQuery, state: FSMContext, **data):
    """Show English payment methods."""
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(callback.from_user.id)

    state_data = await state.get_data()
    subscription_id = state_data.get('subscription_id')

    if not subscription_id:
        await callback.answer("Session expired")
        return

    try:
        subscription = await db.get_subscription(subscription_id)
        requisites = await db.get_eng_requisites()

        text = format_eng_payment_text(subscription, state_data)
        keyboard = build_eng_payment_keyboard(requisites)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error showing eng payment methods: {e}")
        await callback.answer("Error loading payment methods")

    await callback.answer()


@router.callback_query(F.data == "eng_paypal")
async def eng_paypal(callback: CallbackQuery, state: FSMContext, **data):
    """Handle PayPal payment selection."""
    await handle_eng_payment_method(callback, state, "paypal", **data)


@router.callback_query(F.data == "eng_stripe")
async def eng_stripe(callback: CallbackQuery, state: FSMContext, **data):
    """Handle Stripe payment selection."""
    await handle_eng_payment_method(callback, state, "stripe", **data)


@router.callback_query(F.data == "eng_cashapp")
async def eng_cashapp(callback: CallbackQuery, state: FSMContext, **data):
    """Handle CashApp payment selection."""
    await handle_eng_payment_method(callback, state, "cashapp", **data)


@router.callback_query(F.data == "eng_apple_pay")
async def eng_apple_pay(callback: CallbackQuery, state: FSMContext, **data):
    """Handle Apple Pay payment selection."""
    await handle_eng_payment_method(callback, state, "apple_pay", **data)


async def handle_eng_payment_method(
    callback: CallbackQuery,
    state: FSMContext,
    method: str,
    **data
):
    """
    Handle English payment method selection.

    Args:
        callback: Callback query
        state: FSM context
        method: Payment method (paypal, stripe, cashapp, apple_pay)
    """
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(callback.from_user.id)

    state_data = await state.get_data()
    subscription_id = state_data.get('subscription_id')

    if not subscription_id:
        await callback.answer("Session expired")
        return

    try:
        subscription = await db.get_subscription(subscription_id)
        requisites = await db.get_eng_requisites()

        # Get method-specific info
        method_info = get_method_info(requisites, method)

        text = format_eng_method_instructions(subscription, method, method_info, state_data)

        await state.update_data(payment_method=method)
        await state.set_state(PaymentForm.waiting_confirmation)

        await safe_edit_message(callback.message, text)

    except Exception as e:
        logger.error(f"Error handling {method} payment: {e}")
        await callback.answer("Error processing payment")

    await callback.answer()


def format_eng_payment_text(subscription: Dict[str, Any], state_data: Dict[str, Any]) -> str:
    """Format English payment options text."""
    name = subscription.get('name_en', subscription.get('name_ru'))
    price = subscription.get('price_en', subscription.get('price_ru'))
    description = subscription.get('description_en', subscription.get('description_ru', ''))

    # Apply discount if present
    if state_data.get('discounted_price'):
        price = f"${state_data['discounted_price']:.2f}"

    lines = [
        f'<tg-emoji emoji-id="5330452484789904596">💎</tg-emoji> {name}',
        f"💰 Price: {price}",
        f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {description}',
        "",
        "<b>Choose your payment method:</b>",
    ]

    return "\n".join(lines)


def build_eng_payment_keyboard(requisites: Dict[str, Any]):
    """Build English payment methods keyboard."""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

    buttons = []

    if requisites.get('paypal_email'):
        buttons.append([InlineKeyboardButton(text="💙 PayPal", callback_data="eng_paypal")])

    if requisites.get('stripe_link'):
        buttons.append([InlineKeyboardButton(text="💜 Stripe", callback_data="eng_stripe")])

    if requisites.get('cashapp_username'):
        buttons.append([InlineKeyboardButton(text="💚 CashApp", callback_data="eng_cashapp")])

    if requisites.get('apple_pay_info'):
        buttons.append([InlineKeyboardButton(text="🍎 Apple Pay", callback_data="eng_apple_pay")])

    buttons.append([InlineKeyboardButton(text="⬅️ Back", callback_data="back_to_subscription_selection")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_method_info(requisites: Dict[str, Any], method: str) -> str:
    """Get method-specific requisites info."""
    if method == "paypal":
        return requisites.get('paypal_email', '')
    elif method == "stripe":
        return requisites.get('stripe_link', '')
    elif method == "cashapp":
        return requisites.get('cashapp_username', '')
    elif method == "apple_pay":
        return requisites.get('apple_pay_info', '')
    return ''


def format_eng_method_instructions(
    subscription: Dict[str, Any],
    method: str,
    method_info: str,
    state_data: Dict[str, Any]
) -> str:
    """Format payment method instructions."""
    name = subscription.get('name_en', subscription.get('name_ru'))
    price = subscription.get('price_en', subscription.get('price_ru'))

    if state_data.get('discounted_price'):
        price = f"${state_data['discounted_price']:.2f}"

    method_names = {
        "paypal": "PayPal",
        "stripe": "Stripe",
        "cashapp": "CashApp",
        "apple_pay": "Apple Pay"
    }

    lines = [
        f"<b>💳 {method_names.get(method, method)} Payment</b>",
        "",
        f'<tg-emoji emoji-id="5330452484789904596">📦</tg-emoji> {name}',
        f"💰 Amount: {price}",
        "",
        f"<b>Payment details:</b>",
        f"<code>{method_info}</code>",
        "",
        '<tg-emoji emoji-id="5330366108702615375">💡</tg-emoji> Tap to copy',
        '<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> After payment, send screenshot or confirmation to complete.',
    ]

    return "\n".join(lines)
