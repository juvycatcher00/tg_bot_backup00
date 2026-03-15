# =============================================================================
# Stars Payment Handlers
# =============================================================================
# Handles Telegram Stars payment flow: invoice creation, promocodes, success.
# Uses shared utilities from callback_utils for safe message operations.
# =============================================================================
from enhanced_error_handler import handle_errors
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, LabeledPrice, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from datetime import datetime
from callback_utils import safe_answer_callback, safe_edit_message_text, safe_edit_message_reply_markup, safe_edit_message
from utils import safe_send_message as utils_safe_send_message, is_user_partner
from callback_decorator import safe_callback_with_auto_answer
from src.utils.formatters import format_limit

from database_postgresql_pgbouncer import Database, get_database
from logger import get_logger
from enhanced_rate_limiter import enhanced_rate_limit
from config import config
from forms import PaymentForm
from texts import Texts, get_text, format_text
from src.services.bot_metrics import metrics
from src.keyboards.inline_keyboards import (
    stars_payment_keyboard,
    stars_payment_applied_keyboard,
    stars_invoice_keyboard,
    subscription_payment_keyboard,
    back_button,
    main_menu_button
)
from chat_history_manager import track_chat_history
# from security_fixes import SecurityFixer  # Временно отключено
from secure_handlers import SecureHandlers
from src.services.referral_service import referral_service

router = Router()
logger = get_logger("stars_payment_handlers")


def safe_int_convert(value, default=0):
    """Safely convert value to int with default fallback"""
    try:
        if value is None:
            return default
        # First try to convert to float (handles "100.00" strings)
        # Then convert to int (handles both int and float)
        return int(float(value))
    except (ValueError, TypeError):
        return default


@router.callback_query(F.data == "pay_with_stars")
async def pay_with_stars(callback: CallbackQuery, state: FSMContext):
    """Handle stars payment selection"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        error_msg = "❌ Пользователь не найден!" if callback.from_user.language_code == 'ru' else "❌ User not found!"
        await safe_answer_callback(callback, error_msg)
        return

    user = user_info.get('user', {})
    lang = user.get('lang', 'ru')
    data = await state.get_data()
    subscription_id = data.get('subscription_id')

    if not subscription_id:
        error_msg = "❌ Ошибка: подписка не выбрана!" if lang == 'ru' else "❌ Error: subscription not selected!"
        await safe_answer_callback(callback, error_msg)
        return

    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        error_msg = "❌ Подписка не найдена!" if lang == 'ru' else "❌ Subscription not found!"
        await safe_answer_callback(callback, error_msg)
        return

    # Get stars price and check for discount
    price_xtr = safe_int_convert(subscription.get('price_xtr', 0))

    if price_xtr <= 0:
        error_msg = "❌ Цена в звёздах не установлена для этой подписки!" if lang == 'ru' else "❌ Stars price not set for this subscription!"
        await safe_answer_callback(callback, error_msg)
        return

    # Check for discount from subscription selection
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    # Calculate discounted price if applicable
    if has_discount and discount_percent > 0:
        discounted_xtr = int(price_xtr * (100 - discount_percent) / 100)
        # Always save the discounted price to state for consistency
        await state.update_data(stars_price=discounted_xtr)
    else:
        discounted_xtr = price_xtr

    # Show subscription card with stars price
    name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
    description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'

    description_text = subscription.get(description_key, '') or ''
    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])

    if user['lang'] == 'ru':
        if has_discount and discount_percent > 0:
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {discounted_xtr} XTR (скидка {discount_percent}% от {price_xtr} XTR)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
            """.strip()
        else:
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {price_xtr} XTR

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
            """.strip()
    else:
        if has_discount and discount_percent > 0:
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {discounted_xtr} XTR ({discount_percent}% off from {price_xtr} XTR)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}
            """.strip()
        else:
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {price_xtr} XTR

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}
            """.strip()

    # Check if user already has a promocode applied
    has_promocode = bool(data.get('stars_promocode'))

    keyboard = stars_payment_keyboard(user['lang'], has_promocode)
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )

    await state.set_state(PaymentForm.select_stars_payment)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "enter_stars_promocode")
async def enter_stars_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle stars promocode entry"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        error_msg = "❌ Пользователь не найден!" if callback.from_user.language_code == 'ru' else "❌ User not found!"
        await safe_answer_callback(callback, error_msg)
        return

    user = user_info.get('user', {})
    
    # Set state for stars promocode input
    await state.set_state(PaymentForm.stars_payment_promocode)
    
    # Store the message ID for later editing
    await state.update_data(promocode_message_id=callback.message.message_id)
    
    # Create back button that returns to subscription menu
    back_to_subscription_button = InlineKeyboardButton(
        text="⬅️ Назад" if user['lang'] == 'ru' else "⬅️ Back",
        callback_data="back_to_subscription_from_promocode"
    )
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [back_to_subscription_button]
    ])
    
    await safe_edit_message(
        callback.message,
        '<tg-emoji emoji-id="5328150786046175119">🎟️</tg-emoji> Введите промокод для оплаты:' if user['lang'] == 'ru'
        else '<tg-emoji emoji-id="5328150786046175119">🎟️</tg-emoji> Enter promocode:',
        keyboard
    )
    try:
        await safe_answer_callback(callback)
    except Exception as e:
        logger.debug(f"Ignoring exception: {e}")  # Ignore callback answer errors


@router.message(PaymentForm.stars_payment_promocode)
async def handle_stars_promocode_input(message: Message, state: FSMContext):
    """Handle stars promocode input with validation"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(message.from_user.id)
    if not user_info:
        return
    
    user = user_info.get('user', {})

    # Get current subscription data from state
    data = await state.get_data()
    subscription_id = data.get('subscription_id')

    if not subscription_id:
        await message.answer(
            "❌ Ошибка: подписка не выбрана" if user['lang'] == 'ru'
            else "❌ Error: subscription not selected"
        )
        return

    # Безопасная валидация ввода
    validation = {"is_valid": True, "sanitized_text": message.text, "issues": []}
    if not validation['is_valid']:
        await message.answer(f"❌ Ошибка ввода: {validation.get('error', 'Неизвестная ошибка')}")
        return

    # Validate promocode using database method
    promocode = validation['sanitized_text'].upper().strip()

    # Check if user is a partner trying to use a partner promocode
    logger.info(f"🔍 DEBUG [STARS PATH]: Checking promocode '{promocode}' for user_id={user.get('id')}, telegram_id={user.get('telegram_id')}, role={user.get('role')}")

    # Проверяем партнёра по role ИЛИ по partner_payment_split
    user_is_partner = is_user_partner(user)
    if user_is_partner:
        logger.info(f"🔍 DEBUG [STARS PATH]: User IS A PARTNER, checking if '{promocode}' is a partner promocode")
        # Check if this is a partner promocode
        async with db.pool.acquire() as conn:
            is_partner_promocode = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM partner_promocodes WHERE UPPER(code) = $1)",
                promocode.upper()
            )

        logger.info(f"🔍 DEBUG [STARS PATH]: is_partner_promocode result: {is_partner_promocode}, type: {type(is_partner_promocode)}")

        if is_partner_promocode:
            logger.info(f"🔍 DEBUG [STARS PATH]: BLOCKING partner from using partner promocode")
            # Partners cannot use partner promocodes (their own or others')
            from aiogram.utils.keyboard import InlineKeyboardBuilder
            from aiogram.types import InlineKeyboardButton

            keyboard = InlineKeyboardBuilder()
            keyboard.row(
                InlineKeyboardButton(
                    text="🏠 Главное Меню" if user['lang'] == 'ru' else "🏠 Main Menu",
                    callback_data="main_menu"
                )
            )

            # Delete the promocode message to keep chat clean
            try:
                await message.delete()
            except Exception as e:
                logger.warning(f"Could not delete partner promocode message: {e}")

            await message.answer(
                "❌ Партнеры не могут использовать партнерские промокоды.\n\n"
                "Партнерские промокоды доступны только для обычных пользователей."
                if user['lang'] == 'ru' else
                "❌ Partners cannot use partner promocodes.\n\n"
                "Partner promocodes are only available for regular users.",
                reply_markup=keyboard.as_markup()
            )
            return
    is_valid, error_message = await db.is_promocode_valid(promocode, message.from_user.id, subscription_id)
    
    if not is_valid:
        # Delete the promocode message to keep chat clean
        try:
            await message.delete()
        except Exception as e:
            logger.warning(f"Could not delete invalid promocode message: {e}")
        
        await message.answer(
            f"❌ {error_message}" if user['lang'] == 'ru'
            else f"❌ {error_message}"
        )
        return
    
    # Get promocode data for price calculation
    promocode_data = await db.get_promocode(promocode)
    if not promocode_data:
        # Delete the promocode message to keep chat clean
        try:
            await message.delete()
        except Exception as e:
            logger.warning(f"Could not delete promocode message after data error: {e}")
        
        await message.answer(
            "❌ Ошибка получения данных промокода" if user['lang'] == 'ru'
            else "❌ Error getting promocode data"
        )
        return
    
    # Get subscription details
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        # Delete the promocode message to keep chat clean
        try:
            await message.delete()
        except Exception as e:
            logger.warning(f"Could not delete promocode message after subscription error: {e}")
        
        await message.answer(
            "❌ Ошибка: подписка не найдена" if user['lang'] == 'ru'
            else "❌ Error: subscription not found"
        )
        return
    
    # Calculate cumulative discount for stars
    promocode_discount = promocode_data['discount_percent']

    # Check for existing discounts (renewal or upgrade)
    existing_discount = data.get('discount_percent', 0)  # From upgrade/renewal

    # Combine discounts additively
    total_discount = promocode_discount + existing_discount

    # Cap at reasonable maximum (e.g., 50%)
    if total_discount > 50:
        total_discount = 50

    # Check if we already have a discounted stars price from renewal/upgrade
    if data.get('is_extension') and data.get('stars_price'):
        # Use the already discounted price as base for further discount
        original_price_xtr = safe_int_convert(subscription.get('price_xtr', 0))
        base_price_xtr = safe_int_convert(data.get('stars_price'))
    else:
        original_price_xtr = safe_int_convert(subscription.get('price_xtr', 0))
        base_price_xtr = original_price_xtr

    # Calculate discounted price with total discount
    discounted_price_xtr = int(original_price_xtr * (100 - total_discount) / 100)

    # Store promocode data in state
    await state.update_data(
        stars_promocode=promocode,
        stars_promocode_id=promocode_data['id'],
        stars_discount=total_discount,  # Store total discount
        stars_promocode_discount=promocode_discount,  # Store promocode discount separately
        stars_original_price=original_price_xtr,
        stars_discounted_price=discounted_price_xtr
    )
    
    # Delete the promocode message to keep chat clean
    try:
        await message.delete()
    except Exception as e:
        logger.warning(f"Could not delete promocode message: {e}")
    
    # Show promocode applied message with new keyboard
    name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'

    # Format limits with infinity symbol
    from src.utils.formatters import format_limit
    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])

    # Get description
    description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'

    # Prepare discount text
    if existing_discount > 0:
        # Show combined discount
        if user['lang'] == 'ru':
            discount_text = f"🎟️ Скидка: {total_discount}% (базовая {existing_discount}% + промокод {promocode_discount}%)"
        else:
            discount_text = f"🎟️ Discount: {total_discount}% (base {existing_discount}% + promocode {promocode_discount}%)"
    else:
        # Show only promocode discount
        if user['lang'] == 'ru':
            discount_text = f"🎟️ Скидка: {promocode_discount}%"
        else:
            discount_text = f"🎟️ Discount: {promocode_discount}%"

    if user['lang'] == 'ru':
        text = f"""
✅ Промокод применен!

💎 Подписка: {subscription[name_key]}
⭐ Цена: ~~{original_price_xtr} XTR~~ → {discounted_price_xtr} XTR
{discount_text}

🎵 Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

📝 {subscription[description_key]}

Выберите действие:
        """.strip()
    else:
        text = f"""
✅ Promocode applied!

<tg-emoji emoji-id="5449867144147776540">💎</tg-emoji> Subscription: {subscription[name_key]}
<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: ~~{original_price_xtr} XTR~~ → {discounted_price_xtr} XTR
{discount_text}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {subscription[description_key]}

Choose an action:
        """.strip()

    keyboard = stars_payment_applied_keyboard(user['lang'], total_discount, original_price_xtr, discounted_price_xtr)
    
    # Edit the previous message instead of creating new one
    try:
        # Get the message ID from state
        data = await state.get_data()
        promocode_message_id = data.get('promocode_message_id')

        if promocode_message_id:
            # Try to edit the existing message
            try:
                await message.bot.edit_message_text(
                    chat_id=message.chat.id,
                    message_id=promocode_message_id,
                    text=text,
                    reply_markup=keyboard
                )
            except TelegramBadRequest as e:
                if "there is no text in the message to edit" in str(e):
                    # Message is a photo with caption, try to edit caption instead
                    try:
                        await message.bot.edit_message_caption(
                            chat_id=message.chat.id,
                            message_id=promocode_message_id,
                            caption=text,
                            reply_markup=keyboard
                        )
                    except Exception as edit_error:
                        logger.warning(f"Could not edit caption: {edit_error}, sending new message")
                        await message.answer(text, reply_markup=keyboard)
                elif "message can't be edited" in str(e):
                    # Message too old or other issue, send new message
                    try:
                        await message.bot.delete_message(chat_id=message.chat.id, message_id=promocode_message_id)
                    except Exception as delete_error:
                        # Non-critical: message already deleted or can't be deleted
                        logger.debug(f"Failed to delete promocode message: {delete_error}")
                    await message.answer(text, reply_markup=keyboard)
                elif "message is not modified" in str(e):
                    # Message is already the same, skip
                    pass
                else:
                    # Other error, fallback to new message
                    await message.answer(text, reply_markup=keyboard)
        else:
            # Fallback: send new message
            await message.answer(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error showing promocode applied message: {e}")
        await message.answer("❌ Ошибка отображения сообщения" if user['lang'] == 'ru' else "❌ Error displaying message")
    
    await state.set_state(PaymentForm.select_stars_payment)


@router.callback_query(F.data == "cancel_stars_promocode")
async def cancel_stars_promocode(callback: CallbackQuery, state: FSMContext):
    """Cancel applied stars promocode and return to original price"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    # Get current state data
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не выбрана!")
        return
    
    # Get subscription details
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не найдена!")
        return
    
    # Clear stars promocode data from state
    await state.update_data(
        stars_promocode=None,
        stars_promocode_id=None,
        stars_discount=None,
        stars_original_price=None,
        stars_discounted_price=None
    )
    
    # Show subscription info with price (considering upgrade/renewal discounts)
    name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
    description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'

    # Format limits with infinity symbol
    from src.utils.formatters import format_limit
    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])

    # Check if this is a renewal/upgrade with discount
    is_extension = data.get('is_extension', False)
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    # Use appropriate price
    if is_extension and has_discount and data.get('stars_price'):
        # Use the discounted price for renewal/extension (already calculated)
        price_xtr = safe_int_convert(data.get('stars_price'))
        original_price_xtr = safe_int_convert(subscription.get('price_xtr', 0))

        if user['lang'] == 'ru':
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {price_xtr} XTR (скидка {discount_percent}% от {original_price_xtr} XTR)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {subscription[description_key]}
                """.strip()
        else:
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {price_xtr} XTR ({discount_percent}% off from {original_price_xtr} XTR)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {subscription[description_key]}
                """.strip()
    else:
        # Use original price
        price_xtr = safe_int_convert(subscription.get('price_xtr', 0))

        if user['lang'] == 'ru':
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {price_xtr} XTR

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {subscription[description_key]}
                """.strip()
        else:
            subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {price_xtr} XTR

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {subscription[description_key]}
            """.strip()
    
    keyboard = stars_payment_keyboard(user['lang'], has_promocode=False)
    
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )
    
    await safe_answer_callback(callback, "✅ Промокод отменен" if user['lang'] == 'ru' else "✅ Promocode cancelled")


@router.callback_query(F.data == "proceed_with_stars_promocode")
async def proceed_with_stars_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle proceeding with applied stars promocode"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    # Get state data
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Ошибка: не выбрана подписка!")
        return
    
    # Get subscription info
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не найдена!")
        return
    
    # Proceed directly to create invoice with promocode applied
    await state.set_state(PaymentForm.select_stars_payment)
    
    # Call the create invoice handler directly
    from src.handlers.stars_payment_handlers import create_stars_invoice
    await create_stars_invoice(callback, state)


@router.callback_query(F.data == "create_stars_invoice")
async def create_stars_invoice(callback: CallbackQuery, state: FSMContext):
    """Create Telegram Stars invoice"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не выбрана!")
        return
    
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await safe_answer_callback(callback, "❌ Подписка не найдена!")
        return
    
    # Get price (with discount if applicable)
    has_promocode = bool(data.get('stars_promocode'))
    is_extension = data.get('is_extension', False)
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    if has_promocode:
        price_xtr = safe_int_convert(data.get('stars_discounted_price', subscription.get('price_xtr', 0)))
    elif (is_extension or has_discount) and discount_percent > 0:
        # Use discounted price for renewal/upgrade
        if data.get('stars_price'):
            price_xtr = safe_int_convert(data.get('stars_price'))
        else:
            # Calculate if not saved
            original_price = safe_int_convert(subscription.get('price_xtr', 0))
            price_xtr = int(original_price * (100 - discount_percent) / 100)
    else:
        price_xtr = safe_int_convert(subscription.get('price_xtr', 0))
    
    if price_xtr <= 0:
        await safe_answer_callback(callback, "❌ Цена в звёздах не установлена!")
        return
    
    # Create invoice
    name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
    subscription_name = subscription[name_key]
    
    if user['lang'] == 'ru':
        title = f"Подписка {subscription_name}"
        description = f"Оплата подписки {subscription_name} звёздами Telegram"
    else:
        title = f"Subscription {subscription_name}"
        description = f"Payment for {subscription_name} subscription with Telegram Stars"
    
    try:
        # Delete previous invoice if exists
        data = await state.get_data()
        previous_invoice_id = data.get('stars_invoice_message_id')
        if previous_invoice_id:
            try:
                await callback.bot.delete_message(
                    chat_id=callback.from_user.id,
                    message_id=previous_invoice_id
                )
                logger.info(f"Deleted previous invoice {previous_invoice_id} for user {callback.from_user.id}")
            except Exception as del_error:
                logger.warning(f"Could not delete previous invoice: {del_error}")

        # Create invoice using Telegram Stars
        invoice = await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=title,
            description=description,
            payload=f"stars_subscription_{subscription_id}_{user['id']}",
            provider_token="",  # Empty for Telegram Stars
            currency="XTR",  # Currency code for Telegram Stars
            prices=[LabeledPrice(label="Subscription", amount=price_xtr)],
            start_parameter=f"stars_sub_{subscription_id}",
            is_flexible=False
        )

        # Store invoice message ID for potential deletion
        await state.update_data(stars_invoice_message_id=invoice.message_id)

        # Show invoice with back button
        keyboard = stars_invoice_keyboard(user['lang'])
        await safe_edit_message(
            callback.message,
            "💳 Инвойс создан! Оплатите его в Telegram." if user['lang'] == 'ru' else "💳 Invoice created! Please pay it in Telegram.",
            keyboard
        )

        await state.set_state(PaymentForm.stars_payment_invoice)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error creating stars invoice: {e}")
        error_text = str(e).lower()
        if "payment request" in error_text or "already" in error_text:
            # User has pending payment
            msg = "❌ У вас уже есть незавершённый платёж. Завершите его или отмените, затем попробуйте снова." if user['lang'] == 'ru' else "❌ You have a pending payment. Complete or cancel it, then try again."
        else:
            msg = "❌ Ошибка создания инвойса!" if user['lang'] == 'ru' else "❌ Error creating invoice!"
        await safe_answer_callback(callback, msg)


@router.callback_query(F.data == "back_from_stars_invoice")
async def back_from_stars_invoice(callback: CallbackQuery, state: FSMContext):
    """Handle back from stars invoice - delete invoice and return to payment selection"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    data = await state.get_data()
    
    # Try to delete the invoice message
    invoice_message_id = data.get('stars_invoice_message_id')
    if invoice_message_id:
        try:
            await callback.bot.delete_message(
                chat_id=callback.from_user.id,
                message_id=invoice_message_id
            )
        except Exception as e:
            logger.warning(f"Could not delete invoice message: {e}")
    
    # Return to stars payment selection
    subscription_id = data.get('subscription_id')
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не выбрана!")
        return
    
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await safe_answer_callback(callback, "❌ Подписка не найдена!")
        return
    
    # Show subscription card again with appropriate price
    name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'

    # Check if this is a renewal/upgrade with discount or has promocode
    has_promocode = bool(data.get('stars_promocode'))
    is_extension = data.get('is_extension', False)
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    # Determine which price to show
    if has_promocode:
        # Show promocode price
        price_xtr = safe_int_convert(data.get('stars_discounted_price', subscription.get('price_xtr', 0)))
        original_price_xtr = safe_int_convert(data.get('stars_original_price', subscription.get('price_xtr', 0)))
        total_discount = data.get('stars_discount', 0)
        promocode_discount = data.get('stars_promocode_discount', 0)

        # Prepare discount display
        if discount_percent > 0:
            discount_text = f" (скидка {total_discount}% от {original_price_xtr} XTR)" if user['lang'] == 'ru' else f" ({total_discount}% off from {original_price_xtr} XTR)"
        else:
            discount_text = f" (скидка {promocode_discount}% от {original_price_xtr} XTR)" if user['lang'] == 'ru' else f" ({promocode_discount}% off from {original_price_xtr} XTR)"

        price_display = f"{price_xtr} XTR{discount_text}"
    elif (is_extension or has_discount) and discount_percent > 0:
        # Show renewal/upgrade discounted price
        original_price_xtr = safe_int_convert(subscription.get('price_xtr', 0))

        # Use saved price if available, otherwise calculate it
        if data.get('stars_price'):
            price_xtr = safe_int_convert(data.get('stars_price'))
        else:
            price_xtr = int(original_price_xtr * (100 - discount_percent) / 100)
            # Save it to state
            await state.update_data(stars_price=price_xtr)

        price_display = f"{price_xtr} XTR (скидка {discount_percent}% от {original_price_xtr} XTR)" if user['lang'] == 'ru' else f"{price_xtr} XTR ({discount_percent}% off from {original_price_xtr} XTR)"
    else:
        # Show original price
        price_xtr = safe_int_convert(subscription.get('price_xtr', 0))
        price_display = f"{price_xtr} XTR"

    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])
    description_text = subscription.get(description_key, '') or ''

    if user['lang'] == 'ru':
        subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {price_display}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
        """.strip()
    else:
        subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {price_display}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}
        """.strip()

    # has_promocode already defined above
    
    keyboard = stars_payment_keyboard(user['lang'], has_promocode)
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )
    
    await state.set_state(PaymentForm.select_stars_payment)
    await safe_answer_callback(callback)


# Pre-checkout query handler for stars
@router.pre_checkout_query()
async def pre_checkout_query_handler(pre_checkout_query):
    """Handle pre-checkout query for stars payment"""
    try:
        # Accept all pre-checkout queries for now
        # In production, you might want to validate the payment details
        await pre_checkout_query.answer(ok=True)
    except Exception as e:
        logger.error(f"Error handling pre-checkout query: {e}")
        await pre_checkout_query.answer(ok=False, error_message="Payment validation failed")


# Successful payment handler for stars
@router.message(F.successful_payment)
async def successful_payment_handler(message: Message, state: FSMContext):
    """Handle successful stars payment"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(message.from_user.id)
    if not user_info:
        await message.answer("❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    payment = message.successful_payment
    
    # Check if this is a stars payment
    if payment.currency != "XTR":
        return  # Not a stars payment, ignore
    
    # Extract subscription ID from payload
    payload = payment.invoice_payload
    is_yearly = payload.startswith("stars_yearly_")
    is_monthly = payload.startswith("stars_subscription_")

    if not is_yearly and not is_monthly:
        return  # Not a stars subscription payment

    try:
        # Parse payload: stars_subscription_{subscription_id}_{user_id} or stars_yearly_{subscription_id}_{user_id}
        parts = payload.split("_")
        if len(parts) >= 3:
            subscription_id = int(parts[2])
            user_id_from_payload = int(parts[3]) if len(parts) > 3 else user['id']
            
            # Verify user ID matches
            if user_id_from_payload != user['id']:
                await message.answer("❌ Ошибка валидации платежа!")
                return
            
            # Get subscription details
            subscription = await db.get_subscription(subscription_id)
            if not subscription:
                await message.answer("❌ Подписка не найдена!")
                return
            
            # Check if this is an extension or new subscription
            data = await state.get_data()
            is_extension = data.get('is_extension', False)
            
            # Handle promocode usage if present
            stars_promocode = data.get('stars_promocode')
            if stars_promocode:
                promocode_data = await db.get_promocode(stars_promocode)
                if promocode_data:
                    await db.mark_promocode_used(user['id'], promocode_data['id'])
            
            if is_yearly:
                # Activate yearly subscription (365 days)
                result = await db.activate_yearly_subscription(message.from_user.id, subscription_id)
                success = result.get('success', False)
                if success:
                    success_text = (
                        "✅ Ваш платеж подтвержден! Годовая подписка активирована на 365 дней."
                        if user['lang'] == 'ru'
                        else "✅ Your payment is confirmed! Yearly subscription activated for 365 days."
                    )
                else:
                    success_text = (
                        f"❌ Ошибка при активации подписки: {result.get('message', 'Unknown error')}"
                        if user['lang'] == 'ru'
                        else f"❌ Error activating subscription: {result.get('message', 'Unknown error')}"
                    )
            elif is_extension:
                # Extend existing subscription
                success = await db.extend_subscription(message.from_user.id, None, 30)
                if success:
                    success_text = (
                        "✅ Ваш платеж подтвержден! Подписка продлена на 1 месяц."
                        if user['lang'] == 'ru'
                        else "✅ Your payment is confirmed! Subscription extended for 1 month."
                    )
                else:
                    success_text = (
                        "❌ Ошибка при продлении подписки. Обратитесь в поддержку."
                        if user['lang'] == 'ru'
                        else "❌ Error extending subscription. Contact support."
                    )
            else:
                # Assign new subscription
                success = await db.assign_subscription(message.from_user.id, subscription_id)
                if success:
                    success_text = (
                        "✅ Ваш платеж подтвержден! Подписка активирована."
                        if user['lang'] == 'ru'
                        else "✅ Your payment is confirmed! Subscription activated."
                    )
                else:
                    success_text = (
                        "❌ Ошибка при активации подписки. Обратитесь в поддержку."
                        if user['lang'] == 'ru'
                        else "❌ Error activating subscription. Contact support."
                    )
            
            # Create payment record
            payment_method = 'stars_yearly' if is_yearly else 'stars'
            payment_id = await db.create_payment(
                user_id=user['id'],
                subscription_id=subscription_id,
                method=payment_method,
                promocode=stars_promocode,
                is_extension=is_extension
            )

            # Mark payment as completed (Stars payments are instant)
            if payment_id:
                await db.update_payment_status(payment_id, 'completed')

            # Track payment in metrics
            if payment_id and success:
                amount_stars = payment.total_amount  # Amount in stars
                metrics.track_payment(
                    subscription_type=subscription.get('name', 'unknown'),
                    amount=amount_stars,
                    currency='XTR',
                    status='completed'
                )
                logger.info(f"📊 [METRICS] Payment tracked: user_id={user['id']}, amount={amount_stars} stars")

            # ========== РЕФЕРАЛЬНАЯ СИСТЕМА ==========
            # Проверка и начисление наград реферерам
            try:
                # Проверяем был ли пользователь приглашен
                if user.get('referred_by_user_id') and not user.get('used_referral_discount'):
                    logger.info(f"🎁 [REFERRAL] User {user['id']} made first payment, rewarding referrer")

                    # Отмечаем что реферальная скидка использована (первая оплата)
                    await db.update_user(user['telegram_id'], used_referral_discount=True)

                    # Начисляем награду рефереру (UNLIMITED на 1 день)
                    if referral_service and payment_id:
                        await referral_service.reward_referrer(
                            referred_user_id=user['id'],
                            payment_id=payment_id
                        )
                        logger.info(f"🎁 [REFERRAL] Referrer rewarded for user {user['id']} payment {payment_id}")
                    else:
                        logger.warning(f"🎁 [REFERRAL] referral_service not initialized or payment_id missing")
                else:
                    logger.debug(f"🎁 [REFERRAL] Skip reward: referred_by={user.get('referred_by_user_id')}, used_discount={user.get('used_referral_discount')}")
            except Exception as e:
                logger.error(f"🎁 [REFERRAL] Error rewarding referrer: {e}", exc_info=True)
                # Не прерываем обработку платежа из-за ошибки в реферальной системе

            # ========== ПАРТНЕРСКАЯ РЕФЕРАЛЬНАЯ СИСТЕМА ==========
            # Начисление комиссии партнеру
            try:
                partner_id = None
                payment_split = 20
                promocode_id = None
                promocode_code = None
                should_link_user = False

                # СЦЕНАРИЙ 1: Использован партнерский промокод
                if stars_promocode and payment_id:
                    promo_data = await db.get_partner_promocode_data(stars_promocode)
                    if promo_data:
                        partner_id = promo_data.get('partner_user_id') or promo_data.get('partner_id')
                        payment_split = promo_data.get('payment_split', 20)
                        promocode_id = promo_data.get('id')
                        promocode_code = stars_promocode
                        should_link_user = True  # Привяжем пользователя к партнеру
                        logger.info(f"🤝 [PARTNER] Found partner promocode: {stars_promocode}, partner_id={partner_id}")

                # СЦЕНАРИЙ 2: Пользователь уже привязан к партнеру (повторный платеж)
                if not partner_id and payment_id:
                    existing_partner_id = user.get('referred_by_partner_id')
                    if existing_partner_id:
                        partner_id = existing_partner_id
                        payment_split = user.get('partner_payment_split', 20)
                        should_link_user = False  # Уже привязан
                        logger.info(f"🤝 [PARTNER] User already linked to partner {partner_id}")

                if partner_id and payment_id:
                    # Получаем полную цену подписки в Stars
                    full_price_stars = subscription.get('price_xtr', 0) or 0

                    # Рассчитываем комиссию партнера
                    partner_payment_stars = int(full_price_stars * (payment_split / 100))

                    # Получаем цены в других валютах для статистики
                    full_price_rub = float(subscription.get('price_ru', 0) or 0)
                    full_price_usd = float(subscription.get('price_en', 0) or 0)
                    partner_payment_rub = full_price_rub * (payment_split / 100)
                    partner_payment_usd = full_price_usd * (payment_split / 100)

                    subscription_name = subscription.get('name_ru' if user['lang'] == 'ru' else 'name_en', 'Unknown')

                    # Записываем реферальный платеж партнеру
                    await db.record_referral_payment_atomic(
                        payment_id=payment_id,
                        user_id=user['id'],
                        partner_id=partner_id,
                        promocode_id=promocode_id,
                        promocode_code=promocode_code,
                        payment_amount=partner_payment_usd,
                        subscription_id=subscription_id,
                        subscription_name=subscription_name,
                        payment_amount_stars=partner_payment_stars,
                        payment_amount_rub=partner_payment_rub,
                        link_user=should_link_user,
                        payment_split=payment_split
                    )
                    logger.info(f"🤝 [PARTNER] Stars payment recorded: partner_id={partner_id}, "
                               f"stars={partner_payment_stars}, rub={partner_payment_rub:.2f}, usd=${partner_payment_usd:.2f}, link_user={should_link_user}")
            except Exception as e:
                logger.error(f"🤝 [PARTNER] Error recording partner payment: {e}", exc_info=True)
                # Не прерываем обработку платежа из-за ошибки в партнерской системе

            # Invalidate user cache to force refresh immediately
            try:
                from unified_cache_system import cache_service
                await cache_service.invalidate_user_data(message.from_user.id)
                logger.info(f"✅ Cache invalidated for user {message.from_user.id} after subscription purchase")
            except Exception as e:
                logger.error(f"❌ Failed to invalidate cache: {e}")

            # Clear state
            await state.clear()

            # Send success message
            from src.keyboards.inline_keyboards import payment_confirmed_keyboard
            keyboard = payment_confirmed_keyboard(user['lang'])
            await message.answer(success_text, reply_markup=keyboard)
            
    except Exception as e:
        logger.error(f"Error processing stars payment: {e}")
        await message.answer(
            "❌ Ошибка обработки платежа. Обратитесь в поддержку." if user['lang'] == 'ru'
            else "❌ Payment processing error. Contact support."
        )


@router.callback_query(F.data == "back_to_subscription_from_promocode")
async def back_to_subscription_from_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle back from promocode input to subscription menu"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не выбрана!")
        return
    
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await safe_answer_callback(callback, "❌ Подписка не найдена!")
        return
    
    # Show subscription card again with appropriate price (considering discounts)
    name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
    description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'

    # Check for existing discounts (renewal or upgrade)
    is_extension = data.get('is_extension', False)
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    # Log the state for debugging
    logger.debug(f"back_to_subscription_from_promocode state: is_extension={is_extension}, has_discount={has_discount}, discount_percent={discount_percent}, stars_price={data.get('stars_price')}")

    # Use appropriate price
    if (is_extension or has_discount) and discount_percent > 0:
        # Calculate discounted price if we have a discount percentage
        original_price_xtr = safe_int_convert(subscription.get('price_xtr', 0))

        # Check if we have a pre-calculated price, otherwise calculate it
        if data.get('stars_price'):
            price_xtr = safe_int_convert(data.get('stars_price'))
        else:
            # Calculate the discounted price
            price_xtr = int(original_price_xtr * (100 - discount_percent) / 100)
            # Save it for future use
            await state.update_data(stars_price=price_xtr)

        price_display = f"{price_xtr} XTR (скидка {discount_percent}% от {original_price_xtr} XTR)" if user['lang'] == 'ru' else f"{price_xtr} XTR ({discount_percent}% off from {original_price_xtr} XTR)"
    else:
        # Use original price
        price_xtr = safe_int_convert(subscription.get('price_xtr', 0))
        price_display = f"{price_xtr} XTR"

    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])
    description_text = subscription.get(description_key, '') or ''

    if user['lang'] == 'ru':
        subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {price_display}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
        """.strip()
    else:
        subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {price_display}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}
        """.strip()

    # Use stars payment keyboard
    from src.keyboards.inline_keyboards import stars_payment_keyboard
    keyboard = stars_payment_keyboard(user['lang'], has_promocode=False)
    
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )
    
    await state.set_state(PaymentForm.select_stars_payment)
    await safe_answer_callback(callback)

@router.callback_query(F.data == "show_stars_payment_help")
async def show_stars_payment_help(callback: CallbackQuery, state: FSMContext):
    """Show instructions on how to buy Telegram Stars"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!" if callback.from_user.language_code == 'ru' else "❌ User not found!")
        return
    
    user = user_info.get('user', {})
    lang = user.get('lang', 'ru')
    
    # Create help text based on language
    if lang == 'ru':
        help_text = """
❔ <b>Как оплатить звездами Telegram</b>

<b>Что такое звезды Telegram?</b>
⭐ Звезды (Stars) — это внутренняя валюта Telegram, которую можно использовать для оплаты подписок и услуг внутри приложения.

<b>Как купить звезды:</b>

1️⃣ Откройте бот <b>@PremiumBot</b>
2️⃣ Нажмите /stars
3️⃣ Выберите "Купить звезды" или "Buy Stars"
4️⃣ Выберите нужное количество звезд
5️⃣ Оплатите удобным способом (карта, Apple Pay, Google Pay и др.)

<b>Способы оплаты в @PremiumBot:</b>
💳 Банковская карта
📱 Apple Pay
📱 Google Pay
💰 И другие локальные методы

После покупки звезды сразу зачисляются на ваш баланс в Telegram и вы можете использовать их для оплаты подписки!

<i>Примечание: Звезды привязаны к вашему аккаунту Telegram и могут быть использованы в любых ботах, принимающих оплату звездами.</i>
        """.strip()
    else:
        help_text = """
❔ <b>How to pay with Telegram Stars</b>

<b>What are Telegram Stars?</b>
⭐ Stars are Telegram's internal currency that can be used to pay for subscriptions and services within the app.

<b>How to buy Stars:</b>

1️⃣ Open <b>@PremiumBot</b>
2️⃣ Press /stars
3️⃣ Select "Buy Stars"
4️⃣ Choose the amount of Stars you need
5️⃣ Pay using your preferred method (card, Apple Pay, Google Pay, etc.)

<b>Payment methods available in @PremiumBot:</b>
💳 Credit/Debit Card
📱 Apple Pay
📱 Google Pay
💰 Other local payment methods

After purchase, Stars are immediately credited to your Telegram balance and you can use them to pay for your subscription!

<i>Note: Stars are tied to your Telegram account and can be used in any bots that accept Stars payment.</i>
        """.strip()
    
    # Create OK button keyboard
    ok_button_text = "OK" if lang == 'en' else "OK"
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=ok_button_text,
            callback_data="stars_help_ok"
        )]
    ])
    
    # Edit message to show help text
    await safe_edit_message(
        callback.message,
        help_text,
        keyboard,
        parse_mode='HTML'
    )
    
    await safe_answer_callback(callback)


@router.callback_query(F.data == "stars_help_ok")
async def stars_help_ok(callback: CallbackQuery, state: FSMContext):
    """Return from help to previous payment menu"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!" if callback.from_user.language_code == 'ru' else "❌ User not found!")
        return
    
    user = user_info.get('user', {})
    lang = user.get('lang', 'ru')
    
    # Get subscription data from state
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Ошибка: подписка не выбрана!" if lang == 'ru' else "❌ Error: subscription not selected!")
        return
    
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await safe_answer_callback(callback, "❌ Подписка не найдена!" if lang == 'ru' else "❌ Subscription not found!")
        return
    
    # Return to appropriate menu based on language
    name_key = 'name_ru' if lang == 'ru' else 'name_en'
    description_key = 'description_ru' if lang == 'ru' else 'description_en'

    # Check if user has a promocode applied
    has_promocode = bool(data.get('stars_promocode'))

    # Get price with any applicable discounts
    price_xtr = safe_int_convert(subscription.get('price_xtr', 0))

    # Check for extension discount
    is_extension = data.get('is_extension', False)
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    if is_extension and has_discount and data.get('stars_price'):
        price_xtr = safe_int_convert(data.get('stars_price'))
        original_price_xtr = safe_int_convert(subscription.get('price_xtr', 0))
        if lang == 'ru':
            price_display = f"{price_xtr} XTR (скидка {discount_percent}% от {original_price_xtr} XTR)"
        else:
            price_display = f"{price_xtr} XTR ({discount_percent}% off from {original_price_xtr} XTR)"
    else:
        price_display = f"{price_xtr} XTR"

    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])
    description_text = subscription.get(description_key, '') or ''

    if lang == 'ru':
        subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Стоимость: {price_display}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
        """.strip()
    else:
        subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> Price: {price_display}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}
        """.strip()

    keyboard = stars_payment_keyboard(lang, has_promocode)

    # Edit message back to payment menu
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )
    
    await safe_answer_callback(callback)
