#!/usr/bin/env python3
"""
YooMoney Payment Handlers
Обработка оплаты через YooMoney (бывш. Яндекс.Деньги)
Docs: https://yoomoney.ru/docs/payment-buttons/using-api/forms
"""

import logging
import uuid
from typing import Optional
from datetime import datetime
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database_init import get_database
from src.keyboards.inline_keyboards import (
    subscription_payment_keyboard,
    main_menu_button_only
)
from texts import CardPaymentMessages, Buttons
from src.services.yoomoney_service import yoomoney_service
from src.services.photo_cache_service import photo_cache
from config import config
from utils import safe_edit_message  # DRY FIX: Import from canonical location

logger = logging.getLogger(__name__)
router = Router()


class YooMoneyPaymentStates(StatesGroup):
    """FSM states for YooMoney payment"""
    waiting_for_promocode = State()


# ========== KEYBOARDS ==========

def yoomoney_payment_info_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for YooMoney payment info with promocode support"""
    buttons = []

    # Pay button
    buttons.append([InlineKeyboardButton(
        text="💳 Создать счёт" if lang == 'ru' else "💳 Create Invoice",
        callback_data="create_yoomoney_invoice"
    )])

    # Promocode button
    if has_promocode:
        buttons.append([InlineKeyboardButton(
            text=Buttons.CANCEL_PROMOCODE[lang],
            callback_data="cancel_yoomoney_promocode"
        )])
    else:
        buttons.append([InlineKeyboardButton(
            text=Buttons.ENTER_PROMOCODE[lang],
            callback_data="enter_yoomoney_promocode"
        )])

    # Back button
    buttons.append([InlineKeyboardButton(
        text=Buttons.BACK[lang],
        callback_data="back_to_subscription_payment"
    )])

    # Main menu
    buttons.append([InlineKeyboardButton(
        text=Buttons.MAIN_MENU[lang],
        callback_data="main_menu"
    )])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def yoomoney_invoice_keyboard(lang: str, pay_url: str) -> InlineKeyboardMarkup:
    """Keyboard with YooMoney payment link"""
    buttons = [
        [InlineKeyboardButton(
            text="💳 Перейти к оплате" if lang == 'ru' else "💳 Proceed to Payment",
            url=pay_url
        )],
        [InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="pay_with_yoomoney"
        )],
        [InlineKeyboardButton(
            text=Buttons.MAIN_MENU[lang],
            callback_data="main_menu"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ========== YOOMONEY HANDLERS ==========

@router.callback_query(F.data == "pay_with_yoomoney")
async def show_yoomoney_payment_info(callback: CallbackQuery, state: FSMContext):
    """Show YooMoney payment info with promocode option"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        if not user:
            await callback.message.answer("User not found")
            return

        lang = user.get('lang', 'ru')

        # Check if YooMoney is enabled
        if not config.YOOMONEY_ENABLED or not yoomoney_service.is_configured:
            await safe_edit_message(callback.message,
                "❌ Оплата через ЮMoney временно недоступна" if lang == 'ru' else "❌ YooMoney payment is temporarily unavailable",
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        # Get subscription data from state
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')

        if not subscription_id:
            await safe_edit_message(callback.message,
                "Подписка не выбрана" if lang == 'ru' else "Subscription not selected",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await safe_edit_message(callback.message,
                "Подписка не найдена" if lang == 'ru' else "Subscription not found",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        # Calculate price
        price = float(subscription.get('price_ru', 0) or 0)

        # Check for existing discount
        has_discount = state_data.get('has_discount', False)
        discount_percent = state_data.get('discount_percent', 0)

        # Check for yoomoney promocode
        yoomoney_promocode = state_data.get('yoomoney_promocode')
        yoomoney_discount = state_data.get('yoomoney_discount', 0)

        # Calculate final price
        if yoomoney_promocode and yoomoney_discount > 0:
            final_price = price * (1 - yoomoney_discount / 100)
            discount_info = f"🎟️ <b>Промокод:</b> {yoomoney_promocode} (-{yoomoney_discount}%)\n" if lang == 'ru' else f"🎟️ <b>Promocode:</b> {yoomoney_promocode} (-{yoomoney_discount}%)\n"
        elif has_discount and discount_percent > 0:
            final_price = price * (1 - discount_percent / 100)
            discount_info = f"🎉 <b>Скидка:</b> {discount_percent}%\n" if lang == 'ru' else f"🎉 <b>Discount:</b> {discount_percent}%\n"
        else:
            final_price = price
            discount_info = ""

        final_price = round(final_price, 2)

        # Save final price to state
        await state.update_data(yoomoney_final_price=final_price)

        # Show payment info
        subscription_name = subscription.get('name_ru', '') if lang == 'ru' else subscription.get('name_en', '')
        if not subscription_name:
            subscription_name = subscription.get('name', '')

        if lang == 'ru':
            message_text = (
                f"💳 <b>Оплата через ЮMoney</b>\n\n"
                f"Подписка: <b>{subscription_name}</b>\n"
                f"Стоимость: <b>{price} ₽</b>\n"
                f"{discount_info}"
                f"<b>Итого: {final_price} ₽</b>\n\n"
                f"Способы оплаты: банковская карта, кошелёк ЮMoney.\n"
                f"После создания счёта вы будете перенаправлены на страницу оплаты."
            )
        else:
            message_text = (
                f"💳 <b>YooMoney Payment</b>\n\n"
                f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription_name}</b>\n'
                f"Price: <b>{price} ₽</b>\n"
                f"{discount_info}"
                f"<b>Total: {final_price} ₽</b>\n\n"
                f"Payment methods: bank card, YooMoney wallet.\n"
                f"After creating the invoice you will be redirected to the payment page."
            )

        await safe_edit_message(callback.message,
            message_text,
            reply_markup=yoomoney_payment_info_keyboard(lang, has_promocode=bool(yoomoney_promocode)),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in show_yoomoney_payment_info: {e}", exc_info=True)
        await callback.message.answer("Error occurred. Please try again.")


@router.callback_query(F.data == "enter_yoomoney_promocode")
async def enter_yoomoney_promocode(callback: CallbackQuery, state: FSMContext):
    """Handler for entering promocode for YooMoney payment"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.answer("❌ User not found!", show_alert=True)
            return
        lang = user.get('lang', 'ru')

        await state.set_state(YooMoneyPaymentStates.waiting_for_promocode)

        await safe_edit_message(callback.message,
            "🎟️ Введите промокод:" if lang == 'ru' else "🎟️ Enter promocode:",
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in enter_yoomoney_promocode: {e}", exc_info=True)


@router.message(YooMoneyPaymentStates.waiting_for_promocode)
async def process_yoomoney_promocode(message: Message, state: FSMContext):
    """Process entered promocode for YooMoney payment"""
    try:
        db = await get_database()
        user = await db.get_user(message.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        promocode_text = message.text.strip().upper()

        # Validate promocode
        promocode = await db.get_promocode(promocode_text)

        if not promocode:
            await message.answer(
                "❌ Промокод не найден" if lang == 'ru' else "❌ Promocode not found",
                parse_mode='HTML'
            )
            await state.set_state(None)
            return

        # Check if promocode is active
        if not promocode.get('is_active', False):
            await message.answer(
                "❌ Промокод неактивен" if lang == 'ru' else "❌ Promocode is inactive",
                parse_mode='HTML'
            )
            await state.set_state(None)
            return

        # Check usage limit
        if promocode.get('max_uses') and promocode.get('used_count', 0) >= promocode.get('max_uses'):
            await message.answer(
                "❌ Промокод исчерпан" if lang == 'ru' else "❌ Promocode limit reached",
                parse_mode='HTML'
            )
            await state.set_state(None)
            return

        # Apply promocode
        discount = promocode.get('discount_percent', 0)
        await state.update_data(
            yoomoney_promocode=promocode_text,
            yoomoney_discount=discount,
            yoomoney_promocode_id=promocode.get('id')
        )
        # Clear FSM state but keep data
        await state.set_state(None)

        # Delete user's promocode message
        try:
            await message.delete()
        except Exception:
            pass

        # Get subscription to show updated info
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        subscription = await db.get_subscription(subscription_id)

        if subscription:
            price = float(subscription.get('price_ru', 0) or 0)
            final_price = round(price * (1 - discount / 100), 2)
            await state.update_data(yoomoney_final_price=final_price)

            if lang == 'ru':
                text = (
                    f"✅ Промокод применен! Скидка: {discount}%\n\n"
                    f"💳 <b>Оплата через ЮMoney</b>\n\n"
                    f"Подписка: <b>{subscription.get('name', '')}</b>\n"
                    f"Стоимость: <b>{price} ₽</b>\n"
                    f"🎟️ <b>Промокод:</b> {promocode_text} (-{discount}%)\n"
                    f"<b>Итого: {final_price} ₽</b>\n\n"
                    f"Способы оплаты: банковская карта, кошелёк ЮMoney."
                )
            else:
                text = (
                    f"✅ Promocode applied! Discount: {discount}%\n\n"
                    f"💳 <b>YooMoney Payment</b>\n\n"
                    f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription.get("name", "")}</b>\n'
                    f"Price: <b>{price} ₽</b>\n"
                    f"🎟️ <b>Promocode:</b> {promocode_text} (-{discount}%)\n"
                    f"<b>Total: {final_price} ₽</b>\n\n"
                    f"Payment methods: bank card, YooMoney wallet."
                )

            await message.answer(
                text,
                reply_markup=yoomoney_payment_info_keyboard(lang, has_promocode=True),
                parse_mode='HTML'
            )

    except Exception as e:
        logger.error(f"Error in process_yoomoney_promocode: {e}", exc_info=True)
        await message.answer("Error occurred. Please try again.")
        await state.set_state(None)


@router.callback_query(F.data == "cancel_yoomoney_promocode")
async def cancel_yoomoney_promocode(callback: CallbackQuery, state: FSMContext):
    """Cancel applied promocode for YooMoney payment"""
    try:
        await callback.answer()

        # Clear promocode from state
        await state.update_data(
            yoomoney_promocode=None,
            yoomoney_discount=0,
            yoomoney_promocode_id=None
        )

        # Redirect back to payment info
        await show_yoomoney_payment_info(callback, state)

    except Exception as e:
        logger.error(f"Error in cancel_yoomoney_promocode: {e}", exc_info=True)


@router.callback_query(F.data == "create_yoomoney_invoice")
async def create_yoomoney_invoice(callback: CallbackQuery, state: FSMContext):
    """Create YooMoney payment invoice"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        if not user:
            await callback.message.answer("User not found")
            return

        lang = user.get('lang', 'ru')

        # Check if YooMoney is enabled
        if not config.YOOMONEY_ENABLED or not yoomoney_service.is_configured:
            await safe_edit_message(callback.message,
                "❌ Оплата через ЮMoney временно недоступна" if lang == 'ru' else "❌ YooMoney payment is temporarily unavailable",
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        # Get state data
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        final_price = state_data.get('yoomoney_final_price', 0)
        promocode_id = state_data.get('yoomoney_promocode_id')
        promocode_text = state_data.get('yoomoney_promocode')

        if not subscription_id:
            await safe_edit_message(callback.message,
                "Подписка не выбрана" if lang == 'ru' else "Subscription not selected",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await safe_edit_message(callback.message,
                "Подписка не найдена" if lang == 'ru' else "Subscription not found",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        # Generate unique order ID (label for YooMoney)
        order_id = f"yoo_{user['id']}_{subscription_id}_{uuid.uuid4().hex[:8]}"

        # Calculate amount if not already calculated
        if not final_price:
            final_price = float(subscription.get('price_ru', 0) or 0)

        # Create payment URL via YooMoney QuickPay
        payment_result = yoomoney_service.create_payment_url(
            amount=final_price,
            label=order_id,
            payment_type="AC",  # Bank card by default
            targets=f"Подписка {subscription.get('name', '')}",
            comment=f"Оплата подписки {subscription.get('name', '')} для пользователя {user['telegram_id']}"
        )

        if not payment_result or not payment_result.get('success'):
            error_msg = payment_result.get('error', 'Unknown error') if payment_result else 'Service unavailable'
            logger.error(f"YooMoney payment creation failed: {error_msg}")
            await safe_edit_message(callback.message,
                "❌ Ошибка создания платежа. Попробуйте позже." if lang == 'ru' else "❌ Payment creation error. Please try later.",
                reply_markup=yoomoney_payment_info_keyboard(lang),
                parse_mode='HTML'
            )
            return

        pay_url = payment_result.get('pay_url')

        # Save payment to database
        try:
            payment_id = await db.create_yoomoney_payment(
                user_id=user['id'],
                subscription_id=subscription_id,
                amount_rub=final_price,
                external_payment_id=order_id,
                payment_url=pay_url,
                promocode=promocode_text
            )

            # If promocode was used, mark it as used
            if promocode_id:
                await db.use_promocode(promocode_id, user['id'])

            logger.info(f"YooMoney payment created: order_id={order_id}, amount={final_price}, payment_id={payment_id}")

        except Exception as e:
            logger.error(f"Error saving payment to database: {e}")
            # Continue anyway - payment URL was created

        # Show invoice with payment button
        if lang == 'ru':
            text = (
                f"💳 <b>Счёт создан!</b>\n\n"
                f"Подписка: <b>{subscription.get('name', '')}</b>\n"
                f"Сумма: <b>{final_price} ₽</b>\n\n"
                f"Нажмите кнопку ниже для перехода к оплате.\n"
                f"После оплаты подписка будет активирована автоматически."
            )
        else:
            text = (
                f"💳 <b>Invoice Created!</b>\n\n"
                f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription.get("name", "")}</b>\n'
                f"Amount: <b>{final_price} ₽</b>\n\n"
                f"Click the button below to proceed to payment.\n"
                f"After payment, your subscription will be activated automatically."
            )

        await safe_edit_message(callback.message,
            text,
            reply_markup=yoomoney_invoice_keyboard(lang, pay_url),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in create_yoomoney_invoice: {e}", exc_info=True)
        await callback.message.answer("Error occurred. Please try again.")
