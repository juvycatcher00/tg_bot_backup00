#!/usr/bin/env python3
"""
Card Payment Handlers - обработка оплаты через Selfwork.ru
"""

import logging
from typing import Optional
from datetime import datetime, timedelta
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database_init import get_database
# SECURITY FIX: Import rate limiter for payment handlers
from src.middleware.rate_limiter import rate_limit
from src.keyboards.inline_keyboards import (
    card_payment_keyboard,
    card_payment_link_keyboard,
    subscription_payment_keyboard,
    main_menu_button_only
)
from texts import CardPaymentMessages, Buttons
from src.services.selfwork_payment_service import selfwork_service
from config import config
from utils import safe_edit_message  # DRY FIX: Import from canonical location

logger = logging.getLogger(__name__)
router = Router()


class CardPaymentStates(StatesGroup):
    """FSM states for card payment"""
    waiting_for_promocode = State()
    payment_in_progress = State()


@router.callback_query(F.data == "pay_with_card")
async def show_card_payment_options(callback: CallbackQuery, state: FSMContext):
    """Handler for pay_with_card button - show card payment options"""
    try:
        await callback.answer()

        # Get user data
        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        if not user:
            await callback.message.answer("❌ Ошибка: пользователь не найден")
            return

        lang = user.get('lang', 'ru')

        # Get subscription data from state
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')

        if not subscription_id:
            await safe_edit_message(callback.message, 
                "❌ Ошибка: подписка не выбрана",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        # Get subscription details
        subscription = await db.get_subscription(subscription_id)

        if not subscription:
            await safe_edit_message(callback.message, 
                "❌ Ошибка: подписка не найдена",
                reply_markup=subscription_payment_keyboard(lang)
            )
            return

        # Calculate price
        price = subscription.get('price_ru', 0)

        # Convert price to float to avoid Decimal type issues
        try:
            price = float(price) if price else 0.0
        except (ValueError, TypeError):
            price = 0.0

        # Check for discount from state (e.g. referral or renewal discount)
        has_discount = state_data.get('has_discount', False)
        discount_percent_from_state = state_data.get('discount_percent', 0)

        # Calculate final_price
        if has_discount and discount_percent_from_state > 0:
            # Apply discount from state
            final_price = price * (1 - discount_percent_from_state / 100)
        else:
            # Use final_price from state or fallback to full price
            final_price = state_data.get('final_price', price)
            # Ensure final_price is also float
            try:
                final_price = float(final_price) if final_price else 0.0
            except (ValueError, TypeError):
                final_price = 0.0

        promocode = state_data.get('promocode')

        # Round prices to 2 decimal places
        price = round(price, 2)
        final_price = round(final_price, 2)

        # Format discount info
        discount_info = ""
        if promocode and final_price < price:
            discount_percent = int((1 - final_price / price) * 100)
            discount_info = f"🎟️ <b>Промокод:</b> {promocode} (-{discount_percent}%)\n"
        elif has_discount and discount_percent_from_state > 0 and final_price < price:
            # Show referral/renewal discount
            discount_info = f"🎉 <b>Скидка:</b> {discount_percent_from_state}%\n"

        # Show payment info
        message_text = CardPaymentMessages.CARD_PAYMENT_INFO[lang].format(
            subscription_name=subscription.get('name', ''),
            price=price,
            discount_info=discount_info,
            final_price=final_price
        )

        # Use safe_edit_message to preserve photo if present
        await safe_edit_message(
            callback.message,
            message_text,
            reply_markup=card_payment_keyboard(lang, has_promocode=bool(promocode)),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in show_card_payment_options: {e}", exc_info=True)
        await callback.message.answer("❌ Произошла ошибка. Попробуйте позже.")


@router.callback_query(F.data == "enter_promocode_card")
async def enter_promocode_for_card(callback: CallbackQuery, state: FSMContext):
    """Handler for entering promocode for card payment
    SECURITY FIX: Added state cleanup on errors to prevent stuck states.
    """
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.answer("❌ User not found!", show_alert=True)
            await state.clear()  # SECURITY FIX: Clear state on error
            return
        lang = user.get('lang', 'ru')

        # Save message ID to edit it later with photo preserved
        await state.update_data(payment_message_id=callback.message.message_id)

        await safe_edit_message(callback.message,
            "🎟️ Введите промокод:" if lang == 'ru' else "🎟️ Enter promocode:",
            parse_mode='HTML'
        )

        await state.set_state(CardPaymentStates.waiting_for_promocode)

    except Exception as e:
        logger.error(f"Error in enter_promocode_for_card: {e}", exc_info=True)
        await state.clear()  # SECURITY FIX: Clear state on error


@router.message(CardPaymentStates.waiting_for_promocode)
async def process_promocode_for_card(message: Message, state: FSMContext):
    """Process promocode for card payment"""
    try:
        db = await get_database()
        user = await db.get_user(message.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await message.answer("❌ User not found!")
            return
        lang = user.get('lang', 'ru')

        promocode = message.text.strip().upper()

        # Check if user is a partner trying to use a partner promocode
        logger.info(f"🔍 DEBUG [CARD PATH]: Checking promocode '{promocode}' for user_id={user.get('id')}, telegram_id={user.get('telegram_id')}, role={user.get('role')}")

        # Проверяем партнёра по role ИЛИ по partner_payment_split
        from utils import is_user_partner
        user_is_partner = is_user_partner(user)
        if user_is_partner:
            logger.info(f"🔍 DEBUG [CARD PATH]: User IS A PARTNER, checking if '{promocode}' is a partner promocode")
            # Check if this is a partner promocode
            async with db.pool.acquire() as conn:
                is_partner_promocode = await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM partner_promocodes WHERE UPPER(code) = $1)",
                    promocode.upper()
                )

            logger.info(f"🔍 DEBUG [CARD PATH]: is_partner_promocode result: {is_partner_promocode}, type: {type(is_partner_promocode)}")

            if is_partner_promocode:
                logger.info(f"🔍 DEBUG [CARD PATH]: BLOCKING partner from using partner promocode")
                # Partners cannot use partner promocodes (their own or others')
                # Delete the promocode message to keep chat clean
                try:
                    await message.delete()
                except Exception as e:
                    logger.warning(f"Could not delete partner promocode message: {e}")

                # Show error message with OK button
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

                error_message = (
                    "❌ Партнеры не могут использовать партнерские промокоды.\n\n"
                    "Партнерские промокоды доступны только для обычных пользователей."
                    if lang == 'ru' else
                    "❌ Partners cannot use partner promocodes.\n\n"
                    "Partner promocodes are only available for regular users."
                )

                ok_button = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(
                        text="ОК" if lang == 'ru' else "OK",
                        callback_data="partner_promocode_error_ok"
                    )]
                ])

                await message.answer(
                    error_message,
                    reply_markup=ok_button,
                    parse_mode='HTML'
                )
                # Don't clear state - keep it for when user clicks OK
                return

        # Check promocode
        promo_data = await db.get_promocode(promocode)

        if not promo_data or not promo_data.get('is_active'):
            # Delete user's invalid promocode message
            try:
                await message.delete()
            except Exception:
                # BARE EXCEPT FIX #8: Message may already be deleted
                pass

            # Show error and return to payment screen
            state_data = await state.get_data()
            subscription_id = state_data.get('subscription_id')

            if not subscription_id:
                await message.answer("❌ Ошибка: подписка не найдена")
                await state.clear()
                return

            subscription = await db.get_subscription(subscription_id)
            price = subscription.get('price_ru', 0)
            price = round(float(price), 2)

            # Check if extension
            is_extension = state_data.get('is_extension', False)
            if is_extension:
                RENEWAL_DISCOUNT_PERCENT = 10
                final_price = price * (1 - RENEWAL_DISCOUNT_PERCENT / 100)
                final_price = round(final_price, 2)
                discount_info = f"🎁 <b>Скидка за продление:</b> {RENEWAL_DISCOUNT_PERCENT}%\n"
            else:
                final_price = price
                discount_info = ""

            error_message = (
                "❌ Промокод недействителен или истек\n\n"
                if lang == 'ru' else
                "❌ Promocode is invalid or expired\n\n"
            )

            message_text = error_message + CardPaymentMessages.CARD_PAYMENT_INFO[lang].format(
                subscription_name=subscription.get('name', ''),
                price=price,
                discount_info=discount_info,
                final_price=final_price
            )

            # Try to edit the original message with photo
            payment_message_id = state_data.get('payment_message_id')
            if payment_message_id:
                try:
                    await callback.bot.edit_message_caption(
                        chat_id=callback.message.chat.id,
                        message_id=payment_message_id,
                        caption=message_text,
                        reply_markup=card_payment_keyboard(lang, has_promocode=False),
                        parse_mode='HTML'
                    )
                except Exception as e:
                    # If editing caption fails, try editing as text or send new message
                    try:
                        await callback.bot.edit_message_text(
                            chat_id=callback.message.chat.id,
                            message_id=payment_message_id,
                            text=message_text,
                            reply_markup=card_payment_keyboard(lang, has_promocode=False),
                            parse_mode='HTML'
                        )
                    except Exception:
                        # BARE EXCEPT FIX #8: Edit failed, send new message
                        await message.answer(
                            message_text,
                            reply_markup=card_payment_keyboard(lang, has_promocode=False),
                            parse_mode='HTML'
                        )
            else:
                await message.answer(
                    message_text,
                    reply_markup=card_payment_keyboard(lang, has_promocode=False),
                    parse_mode='HTML'
                )
            # Don't clear state - user can try again
            await state.set_state(None)
            return

        # Apply discount
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        subscription = await db.get_subscription(subscription_id)

        price = float(subscription.get('price_ru', 0))

        # Check if this is a renewal/extension (has 10% discount)
        is_extension = state_data.get('is_extension', False)
        RENEWAL_DISCOUNT_PERCENT = 10
        promo_discount_percent = promo_data.get('discount_percent', 0)

        # Calculate COMBINED discount: renewal + promocode
        if is_extension:
            total_discount_percent = RENEWAL_DISCOUNT_PERCENT + promo_discount_percent
        else:
            total_discount_percent = promo_discount_percent

        final_price = float(price) * (1 - total_discount_percent / 100)

        # Round final_price to 2 decimal places
        final_price = round(float(final_price), 2)

        # If this is a partner promocode - save partner binding
        if promo_data.get('partner_id'):
            try:
                partner_id = promo_data['partner_id']
                payment_split = promo_data.get('payment_split', 20)

                # Save to users table
                await db.update_user(
                    message.from_user.id,
                    referred_by_partner_id=partner_id,
                    partner_payment_split=payment_split
                )
                logger.info(f"✅ Partner binding saved: partner_id={partner_id}, split={payment_split}%")
            except Exception as e:
                # Don't fail if partner binding fails - continue with promocode application
                logger.warning(f"⚠️ Could not save partner binding (continuing anyway): {e}")

        # Save to state
        await state.update_data(
            promocode=promocode,
            final_price=final_price,
            has_discount=True,
            discount_percent=total_discount_percent,  # Суммарная скидка
            promo_discount_percent=promo_discount_percent  # Только промокод
        )

        # Round price for display
        price = round(float(price), 2)

        # Show updated payment info
        if is_extension:
            discount_info = f"🎁 <b>Скидка за продление:</b> {RENEWAL_DISCOUNT_PERCENT}%\n🎟️ <b>Промокод:</b> {promocode} (-{promo_discount_percent}%)\n💫 <b>Итого:</b> {total_discount_percent}%\n"
        else:
            discount_info = f"🎟️ <b>Промокод:</b> {promocode} (-{promo_discount_percent}%)\n"

        message_text = CardPaymentMessages.CARD_PAYMENT_INFO[lang].format(
            subscription_name=subscription.get('name', ''),
            price=price,
            discount_info=discount_info,
            final_price=final_price
        )

        # Delete user's promocode message
        try:
            await message.delete()
        except Exception:
            # BARE EXCEPT FIX #8: Message may already be deleted
            pass

        # Get payment message ID from state
        payment_message_id = state_data.get('payment_message_id')

        # Edit the original payment message (handles both photo and text messages)
        if payment_message_id:
            try:
                bot = message.bot
                chat_id = message.chat.id

                # Try to edit as caption first (for messages with photos)
                # If that fails, try to edit as text (for messages without photos)
                try:
                    await bot.edit_message_caption(
                        chat_id=chat_id,
                        message_id=payment_message_id,
                        caption=message_text,
                        reply_markup=card_payment_keyboard(lang, has_promocode=True),
                        parse_mode='HTML'
                    )
                except Exception as caption_error:
                    # If caption edit fails (message has no photo), try text edit
                    logger.debug(f"Caption edit failed, trying text edit: {caption_error}")
                    await bot.edit_message_text(
                        chat_id=chat_id,
                        message_id=payment_message_id,
                        text=message_text,
                        reply_markup=card_payment_keyboard(lang, has_promocode=True),
                        parse_mode='HTML'
                    )
            except Exception as e:
                # Fallback: send new message if editing fails
                logger.warning(f"Could not edit original message: {e}")
                await message.answer(
                    message_text,
                    reply_markup=card_payment_keyboard(lang, has_promocode=True),
                    parse_mode='HTML'
                )
        else:
            # Fallback: send new message
            await message.answer(
                message_text,
                reply_markup=card_payment_keyboard(lang, has_promocode=True),
                parse_mode='HTML'
            )

        await state.set_state(None)

    except Exception as e:
        logger.error(f"Error in process_promocode_for_card: {e}", exc_info=True)
        await state.clear()


@router.callback_query(F.data == "cancel_promocode_card")
async def cancel_promocode_for_card(callback: CallbackQuery, state: FSMContext):
    """Cancel promocode for card payment"""
    try:
        await callback.answer()

        # Remove promocode from state
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        is_extension = state_data.get('is_extension', False)

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.answer("❌ User not found!", show_alert=True)
            return
        lang = user.get('lang', 'ru')

        subscription = await db.get_subscription(subscription_id)
        price = subscription.get('price_ru', 0)

        # Round price to 2 decimal places
        price = round(float(price), 2)

        # If this is renewal, keep 10% discount
        if is_extension:
            RENEWAL_DISCOUNT_PERCENT = 10
            final_price = price * (1 - RENEWAL_DISCOUNT_PERCENT / 100)
            final_price = round(final_price, 2)

            await state.update_data(
                promocode=None,
                final_price=final_price,
                has_discount=True,
                discount_percent=RENEWAL_DISCOUNT_PERCENT,
                promo_discount_percent=0
            )

            discount_info = f"🎁 <b>Скидка за продление:</b> {RENEWAL_DISCOUNT_PERCENT}%\n"
        else:
            # No renewal - reset to full price
            await state.update_data(
                promocode=None,
                final_price=price,
                has_discount=False,
                discount_percent=0,
                promo_discount_percent=0
            )

            discount_info = ""

        # Show payment info
        message_text = CardPaymentMessages.CARD_PAYMENT_INFO[lang].format(
            subscription_name=subscription.get('name', ''),
            price=price,
            discount_info=discount_info,
            final_price=final_price if is_extension else price
        )

        await safe_edit_message(callback.message, 
            message_text,
            reply_markup=card_payment_keyboard(lang, has_promocode=False),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in cancel_promocode_for_card: {e}", exc_info=True)


@rate_limit(limit=95, window=60)  # SECURITY FIX: Limit payment actions to 95 per minute
@router.callback_query(F.data == "confirm_card_payment")
async def create_card_payment(callback: CallbackQuery, state: FSMContext):
    """Create payment through Selfwork.ru
    SECURITY FIX: Added rate limiting to prevent payment spam.
    """
    try:
        await callback.answer()

        # Show processing message
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        # NULL CHECK FIX #9: Prevent AttributeError when user is None
        if not user:
            await callback.answer("❌ User not found!", show_alert=True)
            return
        lang = user.get('lang', 'ru')

        await safe_edit_message(callback.message, 
            CardPaymentMessages.PAYMENT_PROCESSING[lang],
            parse_mode='HTML'
        )

        # Get payment data
        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')
        promocode = state_data.get('promocode')

        subscription = await db.get_subscription(subscription_id)

        # Get base price
        price = subscription.get('price_ru', 0)

        # Convert to float to avoid Decimal issues
        try:
            price = float(price) if price else 0.0
        except (ValueError, TypeError):
            price = 0.0

        # Check for discount from state (referral or renewal discount)
        has_discount = state_data.get('has_discount', False)
        discount_percent = state_data.get('discount_percent', 0)

        # Calculate final_price with discount
        if has_discount and discount_percent > 0:
            final_price = price * (1 - discount_percent / 100)
        else:
            # Try to get from state, otherwise use full price
            final_price = state_data.get('final_price', price)
            try:
                final_price = float(final_price) if final_price else price
            except (ValueError, TypeError):
                final_price = price

        # Round to 2 decimal places
        final_price = round(final_price, 2)

        # Create payment via API
        payment_result = await selfwork_service.create_payment(
            amount=final_price,
            subscription_id=subscription_id,
            user_id=user['id'],
            description=f"Подписка {subscription.get('name', '')}"
        )

        if not payment_result.get('success'):
            await safe_edit_message(callback.message, 
                CardPaymentMessages.PAYMENT_ERROR[lang],
                reply_markup=card_payment_keyboard(lang, has_promocode=bool(promocode)),
                parse_mode='HTML'
            )
            return

        # Save payment to database
        payment_url = payment_result.get('payment_url')
        order_id = payment_result.get('order_id')
        expires_at = datetime.now() + timedelta(minutes=30)

        payment_id = await db.create_selfwork_payment(
            user_id=user['id'],
            subscription_id=subscription_id,
            amount_rub=final_price,
            external_payment_id=order_id,
            payment_url=payment_url,
            promocode=promocode,
            expires_at=expires_at
        )

        # Save payment_id to state for status checks
        await state.update_data(
            payment_id=payment_id,
            order_id=order_id
        )

        # Send payment link
        await safe_edit_message(callback.message, 
            CardPaymentMessages.PAYMENT_LINK_SENT[lang],
            reply_markup=card_payment_link_keyboard(lang, payment_url),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error in create_card_payment: {e}", exc_info=True)
        await safe_edit_message(callback.message, 
            CardPaymentMessages.PAYMENT_ERROR[user.get('lang', 'ru')],
            parse_mode='HTML'
        )


@router.callback_query(F.data == "check_payment_status")
async def check_payment_status(callback: CallbackQuery, state: FSMContext):
    """Check payment status"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        lang = user.get('lang', 'ru')

        # Show checking message
        await safe_edit_message(callback.message, 
            CardPaymentMessages.CHECKING_PAYMENT_STATUS[lang],
            parse_mode='HTML'
        )

        # Get order_id from state
        state_data = await state.get_data()
        order_id = state_data.get('order_id')

        if not order_id:
            await safe_edit_message(callback.message, 
                "❌ Платеж не найден",
                parse_mode='HTML'
            )
            return

        # Check status via API
        status_result = await selfwork_service.check_payment_status(order_id)

        if status_result.get('status') == 'succeeded':
            # Payment successful - will be handled by webhook
            # Get subscription expiry date
            user_data = await db.fetchrow(
                "SELECT subscription_expiry FROM users WHERE telegram_id = $1",
                callback.from_user.id
            )

            if user_data and user_data['subscription_expiry']:
                expires_at_str = user_data['subscription_expiry'].strftime('%d.%m.%Y')
            else:
                expires_at_str = 'неизвестно'

            await safe_edit_message(callback.message,
                CardPaymentMessages.PAYMENT_SUCCESS_NOTIFICATION[lang].format(
                    subscription_name=state_data.get('subscription_name', ''),
                    expires_at=expires_at_str,
                    amount=state_data.get('final_price', 0)
                ),
                parse_mode='HTML',
                reply_markup=main_menu_button_only(lang)
            )
            await state.clear()

        elif status_result.get('status') == 'failed':
            await safe_edit_message(callback.message, 
                CardPaymentMessages.PAYMENT_FAILED_NOTIFICATION[lang],
                parse_mode='HTML'
            )
            await state.clear()

        else:
            # Still pending
            await safe_edit_message(callback.message, 
                CardPaymentMessages.PAYMENT_PENDING[lang],
                reply_markup=card_payment_link_keyboard(
                    lang,
                    state_data.get('payment_url', '')
                ),
                parse_mode='HTML'
            )

    except Exception as e:
        logger.error(f"Error in check_payment_status: {e}", exc_info=True)
        await callback.message.answer("❌ Ошибка проверки статуса")


@router.callback_query(F.data == "back_to_payment_method")
async def back_to_payment_method_selection(callback: CallbackQuery, state: FSMContext):
    """Go back to payment method selection"""
    try:
        await callback.answer()

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        lang = user.get('lang', 'ru')

        await safe_edit_message(callback.message,
            "Выберите способ оплаты:" if lang == 'ru' else "Choose payment method:",
            reply_markup=subscription_payment_keyboard(lang)
        )

    except Exception as e:
        logger.error(f"Error in back_to_payment_method_selection: {e}", exc_info=True)


@router.callback_query(F.data == "partner_promocode_error_ok")
async def handle_partner_promocode_error_ok(callback: CallbackQuery, state: FSMContext):
    """Handle OK button click after partner promocode error"""
    try:
        await callback.answer()

        # Delete the error message
        try:
            await callback.message.delete()
        except Exception:
            # BARE EXCEPT FIX #8: Message may already be deleted
            pass

        # Get user and state data
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        lang = user.get('lang', 'ru')

        state_data = await state.get_data()
        subscription_id = state_data.get('subscription_id')

        if not subscription_id:
            await callback.message.answer("❌ Ошибка: подписка не найдена")
            return

        subscription = await db.get_subscription(subscription_id)
        price = subscription.get('price_ru', 0)
        price = round(float(price), 2)

        # Check if extension
        is_extension = state_data.get('is_extension', False)
        if is_extension:
            RENEWAL_DISCOUNT_PERCENT = 10
            final_price = price * (1 - RENEWAL_DISCOUNT_PERCENT / 100)
            final_price = round(final_price, 2)
            discount_info = f"🎁 <b>Скидка за продление:</b> {RENEWAL_DISCOUNT_PERCENT}%\n"
        else:
            final_price = price
            discount_info = ""

        # Show payment screen again
        message_text = CardPaymentMessages.CARD_PAYMENT_INFO[lang].format(
            subscription_name=subscription.get('name', ''),
            price=price,
            discount_info=discount_info,
            final_price=final_price
        )

        await callback.message.answer(
            message_text,
            reply_markup=card_payment_keyboard(lang, has_promocode=False),
            parse_mode='HTML'
        )

        # Reset FSM state
        await state.set_state(None)

    except Exception as e:
        logger.error(f"Error in handle_partner_promocode_error_ok: {e}", exc_info=True)


def register_handlers(dp):
    """Register card payment handlers"""
    dp.include_router(router)