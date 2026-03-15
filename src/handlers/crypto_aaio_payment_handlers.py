#!/usr/bin/env python3
"""
CryptoBot and Aaio Payment Handlers
Обработка оплаты через CryptoBot (@CryptoBot) и Aaio (карты/СБП)
"""

import logging
import uuid
from typing import Optional
from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database_init import get_database
from src.keyboards.inline_keyboards import (
    subscription_payment_keyboard,
    main_menu_button_only
)
from texts import CryptoPaymentMessages, CardPaymentMessages, Buttons
from src.services.cryptobot_service import cryptobot_service
from src.services.aaio_service import aaio_service
from src.services.photo_cache_service import photo_cache
from config import config
from utils import safe_edit_message  # DRY FIX: Import from canonical location

logger = logging.getLogger(__name__)
router = Router()


class CryptoPaymentStates(StatesGroup):
    """FSM states for crypto payment"""
    waiting_for_promocode = State()


# ========== KEYBOARDS ==========

def crypto_payment_info_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for crypto payment info with promocode support"""
    buttons = []

    # Pay button
    buttons.append([InlineKeyboardButton(
        text="₿ Создать счёт" if lang == 'ru' else "₿ Create Invoice",
        callback_data="create_crypto_invoice"
    )])

    # Promocode button
    if has_promocode:
        buttons.append([InlineKeyboardButton(
            text=Buttons.CANCEL_PROMOCODE[lang],
            callback_data="cancel_crypto_promocode"
        )])
    else:
        buttons.append([InlineKeyboardButton(
            text=Buttons.ENTER_PROMOCODE[lang],
            callback_data="enter_crypto_promocode"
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


def crypto_invoice_keyboard(lang: str, pay_url: str) -> InlineKeyboardMarkup:
    """Keyboard with crypto payment link"""
    buttons = [
        [InlineKeyboardButton(
            text=CryptoPaymentMessages.PAY_CRYPTO_BUTTON[lang],
            url=pay_url
        )],
        [InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="pay_with_crypto"
        )],
        [InlineKeyboardButton(
            text=Buttons.MAIN_MENU[lang],
            callback_data="main_menu"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def aaio_payment_info_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for Aaio payment info with promocode support"""
    buttons = []

    # Pay button
    buttons.append([InlineKeyboardButton(
        text="💳 Создать счёт" if lang == 'ru' else "💳 Create Invoice",
        callback_data="create_aaio_invoice"
    )])

    # Promocode button
    if has_promocode:
        buttons.append([InlineKeyboardButton(
            text=Buttons.CANCEL_PROMOCODE[lang],
            callback_data="cancel_aaio_promocode"
        )])
    else:
        buttons.append([InlineKeyboardButton(
            text=Buttons.ENTER_PROMOCODE[lang],
            callback_data="enter_aaio_promocode"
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


def aaio_invoice_keyboard(lang: str, pay_url: str) -> InlineKeyboardMarkup:
    """Keyboard with Aaio payment link"""
    buttons = [
        [InlineKeyboardButton(
            text="💳 Перейти к оплате" if lang == 'ru' else "💳 Proceed to Payment",
            url=pay_url
        )],
        [InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="pay_with_aaio"
        )],
        [InlineKeyboardButton(
            text=Buttons.MAIN_MENU[lang],
            callback_data="main_menu"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ========== CRYPTOCLOUD HANDLERS ==========

@router.callback_query(F.data == "pay_with_crypto")
async def show_crypto_payment_info(callback: CallbackQuery, state: FSMContext):
    """Show crypto payment info with promocode option"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        if not user:
            await callback.message.answer("User not found")
            return

        lang = user.get('lang', 'ru')

        # Check if CryptoBot is enabled
        if not config.CRYPTOBOT_ENABLED or not cryptobot_service.is_configured:
            await safe_edit_message(callback.message,
                CryptoPaymentMessages.CRYPTO_PAYMENT_ERROR[lang],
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

        # Check for crypto promocode
        crypto_promocode = state_data.get('crypto_promocode')
        crypto_discount = state_data.get('crypto_discount', 0)

        # Calculate final price
        if crypto_promocode and crypto_discount > 0:
            final_price = price * (1 - crypto_discount / 100)
            discount_info = f"🎟️ <b>Промокод:</b> {crypto_promocode} (-{crypto_discount}%)\n" if lang == 'ru' else f"🎟️ <b>Promocode:</b> {crypto_promocode} (-{crypto_discount}%)\n"
        elif has_discount and discount_percent > 0:
            final_price = price * (1 - discount_percent / 100)
            discount_info = f"🎉 <b>Скидка:</b> {discount_percent}%\n" if lang == 'ru' else f"🎉 <b>Discount:</b> {discount_percent}%\n"
        else:
            final_price = price
            discount_info = ""

        final_price = round(final_price, 2)

        # Save final price to state
        await state.update_data(crypto_final_price=final_price)

        # Show payment info
        if lang == 'ru':
            message_text = (
                f"₿ <b>Оплата криптовалютой</b>\n\n"
                f"Подписка: <b>{subscription.get('name', '')}</b>\n"
                f"Стоимость: <b>{price} ₽</b>\n"
                f"{discount_info}"
                f"<b>Итого: {final_price} ₽</b>\n\n"
                f"Доступные валюты: BTC, ETH, USDT, LTC и другие.\n"
                f"После создания счёта вы получите ссылку для оплаты."
            )
        else:
            message_text = (
                f"₿ <b>Crypto Payment</b>\n\n"
                f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription.get("name", "")}</b>\n'
                f"Price: <b>{price} ₽</b>\n"
                f"{discount_info}"
                f"<b>Total: {final_price} ₽</b>\n\n"
                f"Available currencies: BTC, ETH, USDT, LTC and others.\n"
                f"After creating the invoice you will receive a payment link."
            )

        await safe_edit_message(callback.message,
            message_text,
            reply_markup=crypto_payment_info_keyboard(lang, has_promocode=bool(crypto_promocode)),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in show_crypto_payment_info: {e}", exc_info=True)
        await callback.message.answer("Error occurred. Please try again.")


@router.callback_query(F.data == "enter_crypto_promocode")
async def enter_crypto_promocode(callback: CallbackQuery, state: FSMContext):
    """Handler for entering promocode for crypto payment"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        await state.set_state(CryptoPaymentStates.waiting_for_promocode)

        await safe_edit_message(callback.message,
            "🎟️ Введите промокод:" if lang == 'ru' else "🎟️ Enter promocode:",
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in enter_crypto_promocode: {e}", exc_info=True)


@router.message(CryptoPaymentStates.waiting_for_promocode)
async def process_crypto_promocode(message: Message, state: FSMContext):
    """Process entered promocode for crypto payment"""
    try:
        db = await get_database()
        user = await db.get_user(message.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await message.answer("❌ User not found!")
            await state.set_state(None)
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
            crypto_promocode=promocode_text,
            crypto_discount=discount,
            crypto_promocode_id=promocode.get('id')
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
            await state.update_data(crypto_final_price=final_price)

            if lang == 'ru':
                text = (
                    f"✅ Промокод применен! Скидка: {discount}%\n\n"
                    f"₿ <b>Оплата криптовалютой</b>\n\n"
                    f"Подписка: <b>{subscription.get('name', '')}</b>\n"
                    f"Стоимость: <b>{price} ₽</b>\n"
                    f"🎟️ <b>Промокод:</b> {promocode_text} (-{discount}%)\n"
                    f"<b>Итого: {final_price} ₽</b>\n\n"
                    f"Доступные валюты: BTC, ETH, USDT, LTC и другие."
                )
            else:
                text = (
                    f"✅ Promocode applied! Discount: {discount}%\n\n"
                    f"₿ <b>Crypto Payment</b>\n\n"
                    f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription.get("name", "")}</b>\n'
                    f"Price: <b>{price} ₽</b>\n"
                    f"🎟️ <b>Promocode:</b> {promocode_text} (-{discount}%)\n"
                    f"<b>Total: {final_price} ₽</b>\n\n"
                    f"Available currencies: BTC, ETH, USDT, LTC and others."
                )

            # Send message with photo
            await photo_cache.send_photo(
                message=message,
                file_path=photo_cache.MAIN_MENU_PHOTO,
                caption=text,
                reply_markup=crypto_payment_info_keyboard(lang, has_promocode=True),
                parse_mode='HTML'
            )

    except Exception as e:
        logger.error(f"Error in process_crypto_promocode: {e}", exc_info=True)
        await state.set_state(None)


@router.callback_query(F.data == "cancel_crypto_promocode")
async def cancel_crypto_promocode(callback: CallbackQuery, state: FSMContext):
    """Cancel applied crypto promocode"""
    try:
        await callback.answer()

        await state.update_data(
            crypto_promocode=None,
            crypto_discount=0,
            crypto_promocode_id=None
        )

        # Re-show payment info
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        subscription = await db.get_subscription(subscription_id)

        if subscription:
            price = float(subscription.get('price_ru', 0) or 0)
            await state.update_data(crypto_final_price=price)

            if lang == 'ru':
                text = (
                    f"₿ <b>Оплата криптовалютой</b>\n\n"
                    f"Подписка: <b>{subscription.get('name', '')}</b>\n"
                    f"<b>Итого: {price} ₽</b>\n\n"
                    f"Доступные валюты: BTC, ETH, USDT, LTC и другие."
                )
            else:
                text = (
                    f"₿ <b>Crypto Payment</b>\n\n"
                    f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription.get("name", "")}</b>\n'
                    f"<b>Total: {price} ₽</b>\n\n"
                    f"Available currencies: BTC, ETH, USDT, LTC and others."
                )

            await safe_edit_message(callback.message,
                text,
                reply_markup=crypto_payment_info_keyboard(lang, has_promocode=False),
                parse_mode='HTML'
            )

    except Exception as e:
        logger.error(f"Error in cancel_crypto_promocode: {e}", exc_info=True)


@router.callback_query(F.data == "create_crypto_invoice")
async def create_crypto_invoice(callback: CallbackQuery, state: FSMContext):
    """Create CryptoCloud invoice"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        # Show processing message
        await safe_edit_message(callback.message,
            CryptoPaymentMessages.CREATING_CRYPTO_INVOICE[lang],
            parse_mode='HTML'
        )

        # Get data from state
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        final_price = state_data.get('crypto_final_price')
        crypto_promocode = state_data.get('crypto_promocode')

        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await safe_edit_message(callback.message,
                CryptoPaymentMessages.CRYPTO_PAYMENT_ERROR[lang],
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        if not final_price:
            final_price = float(subscription.get('price_ru', 0) or 0)

        # Convert RUB to USDT (approximate rate, CryptoBot uses USDT)
        # For simplicity, use a fixed rate or fetch from API
        usdt_amount = round(final_price / 100, 2)  # Approximate RUB to USDT

        # Minimum amount for testing
        if usdt_amount < 0.01:
            usdt_amount = 0.01

        # Create invoice via CryptoBot API
        subscription_name = subscription.get('name_ru', '') or subscription.get('name', '')
        result = await cryptobot_service.create_invoice(
            amount=usdt_amount,
            asset='USDT',
            description=f"Подписка: {subscription_name}",
            user_id=callback.from_user.id,
            subscription_id=subscription_id
        )

        if not result:
            logger.error(f"CryptoBot invoice creation failed")
            await safe_edit_message(callback.message,
                CryptoPaymentMessages.CRYPTO_PAYMENT_ERROR[lang],
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        pay_url = result.get('pay_url')
        invoice_id = result.get('invoice_id')

        # Generate order_id for database
        order_id = f"cb_{callback.from_user.id}_{subscription_id}_{invoice_id}"

        # Save payment to database
        await db.execute("""
            INSERT INTO payments (
                user_id, subscription_id, external_payment_id,
                amount_rub, status, payment_method, method, created_at,
                promocode, metadata
            ) VALUES ($1, $2, $3, $4, 'pending', 'cryptobot', 'cryptobot', $5, $6, $7::jsonb)
        """, user['id'], subscription_id, order_id, final_price, datetime.now(),
            crypto_promocode or None,
            f'{{"invoice_id": "{invoice_id}", "usdt_amount": {usdt_amount}, "promocode": "{crypto_promocode or ""}"}}')

        # Mark promocode as used if applied
        if crypto_promocode:
            promocode_id = state_data.get('crypto_promocode_id')
            if promocode_id:
                await db.mark_promocode_used(user['id'], promocode_id)

        # Save order_id to state
        await state.update_data(order_id=order_id, crypto_invoice_id=invoice_id)

        # Show payment link with check button
        if lang == 'ru':
            message_text = (
                f"💰 <b>Счёт создан!</b>\n\n"
                f"📦 Подписка: <b>{subscription_name}</b>\n"
                f"💵 Сумма: <b>${usdt_amount} USDT</b>\n"
                f"(≈ {final_price} ₽)\n\n"
                f"Нажмите кнопку ниже для оплаты через @CryptoBot\n\n"
                f"⚡ <i>Оплата подтвердится автоматически</i>"
            )
        else:
            message_text = (
                f"💰 <b>Invoice Created!</b>\n\n"
                f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription_name}</b>\n'
                f"💵 Amount: <b>${usdt_amount} USDT</b>\n"
                f"(≈ {final_price} ₽)\n\n"
                f"Click the button below to pay via @CryptoBot\n\n"
                f"⚡ <i>Payment will be confirmed automatically</i>"
            )

        # Create keyboard with pay button (payment confirmed automatically)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить" if lang == 'ru' else "💳 Pay", url=pay_url)],
            [InlineKeyboardButton(text=Buttons.BACK[lang], callback_data="pay_with_crypto")],
            [InlineKeyboardButton(text=Buttons.MAIN_MENU[lang], callback_data="main_menu")]
        ])

        await safe_edit_message(callback.message,
            message_text,
            reply_markup=keyboard,
            parse_mode='HTML'
        )

        logger.info(f"CryptoBot invoice created: {invoice_id} for user {callback.from_user.id}")

    except Exception as e:
        logger.error(f"Error in create_crypto_invoice: {e}", exc_info=True)
        await callback.message.answer("Error occurred. Please try again.")


@router.callback_query(F.data.startswith("check_crypto_"))
async def check_crypto_payment(callback: CallbackQuery, state: FSMContext):
    """Check CryptoBot payment status"""
    try:
        # SAFE PARSING: Validate callback data format
        try:
            invoice_id = int(callback.data.replace("check_crypto_", ""))
        except (ValueError, TypeError):
            logger.warning(f"Invalid callback data format: {callback.data[:50]}")
            await callback.answer("❌ Invalid request", show_alert=True)
            return

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.answer("❌ User not found!", show_alert=True)
            return
        lang = user.get('lang', 'ru')

        # Check payment status
        is_paid = await cryptobot_service.is_invoice_paid(invoice_id)

        if is_paid:
            # RACE CONDITION FIX: Use atomic processing with SELECT FOR UPDATE
            async with db.pool.acquire() as conn:
                async with conn.transaction():
                    # Lock payment row to prevent duplicate processing
                    payment = await conn.fetchrow("""
                        SELECT id, subscription_id, status FROM payments
                        WHERE external_payment_id LIKE $1
                        FOR UPDATE
                    """, f"%_{invoice_id}")

                    if not payment:
                        # Try getting subscription_id from state as fallback
                        state_data = await state.get_data()
                        subscription_id = state_data.get('subscription_id')
                    elif payment['status'] == 'completed':
                        # Already processed (race condition prevented)
                        logger.warning(f"Payment for invoice {invoice_id} already completed (race prevented)")
                        await callback.answer("✅ Оплата уже подтверждена!" if lang == 'ru' else "✅ Payment already confirmed!", show_alert=True)
                        return
                    else:
                        subscription_id = payment['subscription_id']

                    # Atomically update payment status
                    await conn.execute("""
                        UPDATE payments SET status = 'completed', paid_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
                        WHERE external_payment_id LIKE $1 AND status = 'pending'
                    """, f"%_{invoice_id}")

                    # Activate or extend subscription
                    if subscription_id:
                        subscription = await db.get_subscription(subscription_id)
                        duration_days = subscription.get('duration_days', 30) if subscription else 30

                        # Check if user has same active subscription - extend it
                        current_expiry = user.get('subscription_expiry')
                        current_sub_id = user.get('subscription_id')

                        if current_sub_id == subscription_id and current_expiry and current_expiry > datetime.now():
                            # Extend from current expiry date
                            new_expiry = current_expiry + timedelta(days=duration_days)

                            # Atomically update users table
                            await conn.execute("""
                                UPDATE users SET subscription_expiry = $1, updated_at = CURRENT_TIMESTAMP
                                WHERE telegram_id = $2
                            """, new_expiry, user['telegram_id'])

                            # Atomically update user_subscriptions table
                            await conn.execute("""
                                UPDATE user_subscriptions SET expires_at = $1, updated_at = CURRENT_TIMESTAMP
                                WHERE user_id = $2 AND subscription_id = $3
                            """, new_expiry, user['id'], subscription_id)

                            logger.info(f"Subscription {subscription_id} EXTENDED for user {user['telegram_id']} until {new_expiry}")
                        else:
                            # New subscription - assign from current date (uses its own transaction)
                            pass  # Will call assign_subscription after transaction

            # Handle new subscription outside transaction (assign_subscription has its own)
            if subscription_id and not (current_sub_id == subscription_id and current_expiry and current_expiry > datetime.now()):
                await db.assign_subscription(
                    user['telegram_id'],
                    subscription_id
                )
                logger.info(f"Subscription {subscription_id} activated for user {user['telegram_id']}")

            # Invalidate cache after successful processing
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(user['telegram_id'])
                logger.info(f"Cache invalidated for user {user['telegram_id']}")
            except Exception as e:
                logger.warning(f"Failed to invalidate cache: {e}")

            await callback.answer("✅ Оплата подтверждена!" if lang == 'ru' else "✅ Payment confirmed!", show_alert=True)

            # Show success message
            if lang == 'ru':
                text = (
                    "✅ <b>Оплата получена!</b>\n\n"
                    "🎵 Ваша подписка активирована!\n"
                    "Используйте меню для доступа к контенту."
                )
            else:
                text = (
                    "✅ <b>Payment received!</b>\n\n"
                    "🎵 Your subscription is activated!\n"
                    "Use the menu to access content."
                )

            await safe_edit_message(callback.message,
                text,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text=Buttons.MAIN_MENU[lang], callback_data="main_menu")]
                ]),
                parse_mode='HTML'
            )

            logger.info(f"CryptoBot payment confirmed: {invoice_id} for user {callback.from_user.id}")

        else:
            await callback.answer(
                "⏳ Платёж ещё не подтверждён. Попробуйте позже." if lang == 'ru' else "⏳ Payment not confirmed yet. Try again later.",
                show_alert=True
            )

    except Exception as e:
        logger.error(f"Error in check_crypto_payment: {e}", exc_info=True)
        await callback.answer("Error checking payment", show_alert=True)


# ========== AAIO HANDLERS ==========

@router.callback_query(F.data == "pay_with_aaio")
async def show_aaio_payment_info(callback: CallbackQuery, state: FSMContext):
    """Show Aaio payment info with promocode option"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        if not user:
            await callback.message.answer("User not found")
            return

        lang = user.get('lang', 'ru')

        # Check if Aaio is enabled
        if not config.AAIO_ENABLED or not aaio_service.is_configured:
            await safe_edit_message(callback.message,
                CardPaymentMessages.PAYMENT_ERROR[lang],
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        # Get subscription data from state
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')

        if not subscription_id:
            await safe_edit_message(callback.message,
                "Подписка не выбрана",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await safe_edit_message(callback.message,
                "Подписка не найдена",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        # Calculate price
        price = float(subscription.get('price_ru', 0) or 0)

        # Check for existing discount
        has_discount = state_data.get('has_discount', False)
        discount_percent = state_data.get('discount_percent', 0)

        # Check for aaio promocode
        aaio_promocode = state_data.get('aaio_promocode')
        aaio_discount = state_data.get('aaio_discount', 0)

        # Calculate final price
        if aaio_promocode and aaio_discount > 0:
            final_price = price * (1 - aaio_discount / 100)
            discount_info = f"🎟️ <b>Промокод:</b> {aaio_promocode} (-{aaio_discount}%)\n"
        elif has_discount and discount_percent > 0:
            final_price = price * (1 - discount_percent / 100)
            discount_info = f"🎉 <b>Скидка:</b> {discount_percent}%\n"
        else:
            final_price = price
            discount_info = ""

        final_price = round(final_price, 2)

        # Save final price to state
        await state.update_data(aaio_final_price=final_price)

        # Show payment info
        message_text = (
            f"💳 <b>Оплата картой / СБП</b>\n\n"
            f"Подписка: <b>{subscription.get('name', '')}</b>\n"
            f"Стоимость: <b>{price} ₽</b>\n"
            f"{discount_info}"
            f"<b>Итого: {final_price} ₽</b>\n\n"
            f"Доступные методы: Карты РФ, СБП, SberPay и другие."
        )

        await safe_edit_message(callback.message,
            message_text,
            reply_markup=aaio_payment_info_keyboard(lang, has_promocode=bool(aaio_promocode)),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in show_aaio_payment_info: {e}", exc_info=True)
        await callback.message.answer("Ошибка. Попробуйте позже.")


@router.callback_query(F.data == "enter_aaio_promocode")
async def enter_aaio_promocode(callback: CallbackQuery, state: FSMContext):
    """Handler for entering promocode for Aaio payment"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        # Use same state as crypto for simplicity
        await state.set_state(CryptoPaymentStates.waiting_for_promocode)
        await state.update_data(promocode_for='aaio')

        await safe_edit_message(callback.message,
            "🎟️ Введите промокод:",
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in enter_aaio_promocode: {e}", exc_info=True)


@router.callback_query(F.data == "cancel_aaio_promocode")
async def cancel_aaio_promocode(callback: CallbackQuery, state: FSMContext):
    """Cancel applied Aaio promocode"""
    try:
        await callback.answer()

        await state.update_data(
            aaio_promocode=None,
            aaio_discount=0,
            aaio_promocode_id=None
        )

        # Re-show payment info
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        subscription = await db.get_subscription(subscription_id)

        if subscription:
            price = float(subscription.get('price_ru', 0) or 0)
            await state.update_data(aaio_final_price=price)

            text = (
                f"💳 <b>Оплата картой / СБП</b>\n\n"
                f"Подписка: <b>{subscription.get('name', '')}</b>\n"
                f"<b>Итого: {price} ₽</b>\n\n"
                f"Доступные методы: Карты РФ, СБП, SberPay и другие."
            )

            await safe_edit_message(callback.message,
                text,
                reply_markup=aaio_payment_info_keyboard(lang, has_promocode=False),
                parse_mode='HTML'
            )

    except Exception as e:
        logger.error(f"Error in cancel_aaio_promocode: {e}", exc_info=True)


@router.callback_query(F.data == "create_aaio_invoice")
async def create_aaio_invoice(callback: CallbackQuery, state: FSMContext):
    """Create Aaio payment"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        # Show processing message
        await safe_edit_message(callback.message,
            CardPaymentMessages.PAYMENT_PROCESSING[lang],
            parse_mode='HTML'
        )

        # Get data from state
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        final_price = state_data.get('aaio_final_price')
        aaio_promocode = state_data.get('aaio_promocode')

        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await safe_edit_message(callback.message,
                CardPaymentMessages.PAYMENT_ERROR[lang],
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        if not final_price:
            final_price = float(subscription.get('price_ru', 0) or 0)

        # Generate unique order_id
        order_id = f"aaio_{callback.from_user.id}_{subscription_id}_{uuid.uuid4().hex[:8]}"

        # Create payment via Aaio API
        result = await aaio_service.create_payment(
            amount=final_price,
            order_id=order_id,
            currency="RUB",
            desc=f"Подписка: {subscription.get('name', '')}",
            lang="ru",
            us_params={
                "us_user_id": str(user['id']),
                "us_subscription_id": str(subscription_id),
                "us_telegram_id": str(callback.from_user.id)
            }
        )

        if not result or not result.get('success'):
            logger.error(f"Aaio payment creation failed: {result}")
            await safe_edit_message(callback.message,
                CardPaymentMessages.PAYMENT_ERROR[lang],
                reply_markup=subscription_payment_keyboard(lang),
                parse_mode='HTML'
            )
            return

        pay_url = result.get('pay_url')

        # Save payment to database
        await db.execute("""
            INSERT INTO payments (
                user_id, subscription_id, external_payment_id,
                amount_rub, status, payment_method, method, created_at,
                promocode, metadata
            ) VALUES ($1, $2, $3, $4, 'pending', 'aaio', 'aaio', $5, $6, $7::jsonb)
        """, user['id'], subscription_id, order_id, final_price, datetime.now(),
            aaio_promocode or None,
            f'{{"promocode": "{aaio_promocode or ""}"}}')

        # Mark promocode as used if applied
        if aaio_promocode:
            promocode_id = state_data.get('aaio_promocode_id')
            if promocode_id:
                await db.mark_promocode_used(user['id'], promocode_id)

        # Save order_id to state
        await state.update_data(order_id=order_id)

        # Show payment link
        text = (
            f"💳 <b>Счёт создан!</b>\n\n"
            f"Подписка: <b>{subscription.get('name', '')}</b>\n"
            f"Сумма: <b>{final_price} ₽</b>\n\n"
            f"Нажмите кнопку ниже чтобы перейти к оплате."
        )

        await safe_edit_message(callback.message,
            text,
            reply_markup=aaio_invoice_keyboard(lang, pay_url),
            parse_mode='HTML'
        )

        logger.info(f"Aaio payment created: {order_id} for user {callback.from_user.id}")

    except Exception as e:
        logger.error(f"Error in create_aaio_invoice: {e}", exc_info=True)
        await callback.message.answer("Ошибка. Попробуйте позже.")
