# =============================================================================
# REFACTORING STATUS (Issue #14 - File too long: 1641 lines)
# =============================================================================
# PARTIALLY REFACTORED: 11 modules extracted to *_refactored.py files
# REMAINING WORK:
#   1. [DONE] Replace local safe_edit_message() with utils.safe_edit_message
#   2. Extract payment method handlers to separate module
#   3. Extract promocode handlers to separate module
#   4. Move utility functions to src/utils/
# IMPORTED REFACTORED MODULES:
#   - subscription_handlers_refactored.py
#   - screenshot_handler_refactored.py
#   - subscription_selected_refactored.py (and 8 more)
# =============================================================================
#
# РЕКОМЕНДАЦИИ ПО ПРОИЗВОДИТЕЛЬНОСТИ:
# 1. Используйте asyncio.gather() для параллельных операций
# 2. Кэшируйте часто используемые данные
# 3. Избегайте блокирующих операций в асинхронном коде
# 4. Используйте connection pooling для БД
# 5. Оптимизируйте запросы к БД с помощью индексов
from enhanced_error_handler import handle_errors

# Задачи по рефакторингу перенесены в BACKLOG.md (см. ARCH-001, DRY-001-007)
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, PhotoSize, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.exceptions import TelegramBadRequest
from datetime import datetime
import time
import asyncio
import logging
from callback_utils import safe_answer_callback, safe_edit_message_text, safe_edit_message_reply_markup
from callback_decorator import safe_callback_with_auto_answer
from database_postgresql_pgbouncer import get_database
from src.utils.formatters import format_limit
from utils import safe_edit_message  # DRY FIX: Use shared implementation instead of duplicate
from bot_settings import REFERRAL_DISCOUNT_PERCENT

# Импорт универсальных функций для рефакторинга
from src.handlers.subscription_handlers_refactored import (
    show_subscription_payment_selection,
    format_subscription_text,
    handle_back_to_subscription_list
)
from src.handlers.screenshot_handler_refactored import screenshot_received_refactored
from src.handlers.cancel_promocode_refactored import cancel_promocode_refactored
from src.handlers.apply_promocode_eng_refactored import apply_promocode_and_redirect_to_eng_payment_refactored
from src.handlers.show_payment_details_promocode_refactored import show_updated_payment_details_with_promocode_refactored
from src.handlers.extend_subscription_refactored import extend_subscription_refactored
from src.handlers.renew_subscription_refactored import renew_subscription_refactored
from src.handlers.handle_eng_payment_method_refactored import handle_eng_payment_method_refactored
from src.handlers.confirm_downgrade_refactored import confirm_downgrade_subscription_refactored

logger = logging.getLogger(__name__)

# Импорт системы мониторинга
from integrated_monitoring_simple import (
    log_user_action,
    log_database_operation,
    log_payment,
    log_performance,
    handle_error as monitoring_handle_error
)

from database_postgresql_pgbouncer import Database
from logger import get_logger
from enhanced_rate_limiter import enhanced_rate_limit
from config import config

# CryptoBot service for yearly subscriptions
try:
    from src.services.cryptobot_service import cryptobot_service
    CRYPTOBOT_AVAILABLE = True
except ImportError:
    CRYPTOBOT_AVAILABLE = False

# YooMoney service for yearly subscriptions (cards)
try:
    from src.services.yoomoney_service import yoomoney_service
    YOOMONEY_AVAILABLE = True
except ImportError:
    YOOMONEY_AVAILABLE = False

import uuid
from forms import PaymentForm
from texts import Texts, get_text, format_text
from input_validation import InputValidator
from src.keyboards.inline_keyboards import (
    subscriptions_keyboard,
    payment_keyboard,
    main_menu_keyboard,
    subscription_options_keyboard,
    subscriptions_list_keyboard,
    subscription_payment_keyboard,
    payment_details_keyboard,
    payment_details_keyboard,
    smart_subscription_options_keyboard,
    smart_subscriptions_list_keyboard
)
from chat_history_manager import track_chat_history
# from security_fixes import SecurityFixer  # Временно отключено
from secure_handlers import SecureHandlers

router = Router()
logger = get_logger("subscription_handlers")

# DRY FIX: safe_edit_message is now imported from utils.py (was duplicate code here)

# Note: Debug handler removed - was interfering with specific yearly handlers


@router.callback_query(F.data == "main_subscriptions")
@enhanced_rate_limit("callback")
async def subscriptions_menu(callback: CallbackQuery):
    """Handle subscriptions button from main menu"""
    # RACE CONDITION FIX #6: Removed background task pattern - await critical operations

    # Define data loading function inline
    async def load_subscription_data():
        """Тяжелые операции с БД в фоне"""
        try:
            db = await get_database()
            user_info = await db.get_user_subscription_info(callback.from_user.id, force_refresh=True)
            
            if not user_info:
                await callback.message.edit_text("❌ Пользователь не найден!")
                return
            
            # Get user data from subscription info
            user = user_info.get('user', {})
            
            if user_info and user_info.get('is_active'):
                # User has active subscription
                subscription = user_info.get('subscription')

                # Проверяем что subscription - это dict, а не строка
                if not isinstance(subscription, dict):
                    logger.error(f"Invalid subscription type: {type(subscription)}, value: {subscription}")
                    await callback.message.edit_text("❌ Ошибка подписки!")
                    return

                # Debugging: log subscription keys
                logger.debug(f"Subscription keys: {subscription.keys() if subscription else 'None'}")
                logger.debug(f"Subscription content: {subscription}")

                # Safe access to subscription name
                subscription_name = subscription.get('name_ru' if user['lang'] == 'ru' else 'name_en', 'Unknown Subscription')

                # Check if it's a Free subscription (ID = 1)
                if subscription.get('id') == 1:
                    # For Free subscription, show upgrade options only
                    # Get available upgrades (Pro, Premium, UNLIMITED)
                    available_actions = await db.get_available_subscription_actions(1, user['lang'])  # Level 1 for Free
                    logger.info(f"🆓 FREE subscription menu for user {user.get('telegram_id')}")
                    logger.info(f"  📋 Available actions count: {len(available_actions)}")
                    for i, action in enumerate(available_actions):
                        logger.info(f"    Action {i+1}: {action.get('action')} - {action.get('subscription', {}).get('name_ru', 'N/A')} (level={action.get('level')})")

                    # Реферальная скидка для FREE подписки (из настроек)
                    logger.info(f"🔍 [DEBUG] User data for referral check: referred_by_user_id={user.get('referred_by_user_id')}, used_referral_discount={user.get('used_referral_discount', False)}")
                    logger.info(f"🔍 [DEBUG] User keys: {list(user.keys())}")
                    if user.get('referred_by_user_id') and not user.get('used_referral_discount', False):
                        referral_discount = REFERRAL_DISCOUNT_PERCENT / 100  # 30% = 0.30
                        for action in available_actions:
                            action['discount'] = action.get('discount', 0.0) + referral_discount
                        logger.info(f"🎁 [REFERRAL] Applied {REFERRAL_DISCOUNT_PERCENT}% discount to FREE subscription upgrades for user {user.get('telegram_id')}")

                    if user['lang'] == 'ru':
                        text = f"""
📋 Ваша текущая подписка: {subscription_name}

Выберите план для улучшения:
                        """.strip()
                    else:
                        text = f"""
📋 Your current subscription: {subscription_name}

Choose a plan to upgrade:
                        """.strip()

                    # Use smart options keyboard for Free subscription (no extend button, only upgrades)
                    from src.keyboards.inline_keyboards import smart_subscription_options_keyboard
                    keyboard = smart_subscription_options_keyboard(user['lang'], available_actions, subscription)
                else:
                    # For paid subscriptions, show smart options
                    # Get current subscription level
                    current_level = db.get_subscription_level(subscription)

                    # Get available upgrade actions from database (includes correct discount logic)
                    available_upgrades = await db.get_available_subscription_actions(current_level, user['lang'])

                    if user['lang'] == 'ru':
                        text = f"""
<tg-emoji emoji-id="5328150786046175119">💎</tg-emoji> У вас активная подписка: {subscription_name}

Выберите действие:
                        """.strip()
                    else:
                        text = f"""
💎 You have an active subscription: {subscription_name}

Choose an action:
                        """.strip()

                    # Use smart subscription options keyboard with upgrades
                    from src.keyboards.inline_keyboards import smart_subscription_options_keyboard
                    keyboard = smart_subscription_options_keyboard(user['lang'], available_upgrades, subscription)

                await safe_edit_message(
                    callback.message,
                    text,
                    keyboard
                )
            else:
                # No active subscription - show subscription list with filtering
                subscriptions = await db.get_subscriptions()
                # Get available actions for filtering
                available_actions = await db.get_available_subscription_actions(1, user['lang'])  # Level 1 for no subscription
                # Pass available_actions directly to keyboard function
                keyboard = smart_subscriptions_list_keyboard(subscriptions, user['lang'], None, available_actions, db)
                await safe_edit_message(
                    callback.message,
                    get_text(Texts.SUBSCRIPTIONS_MENU, user['lang']),
                    keyboard
                )
        except Exception as e:
            import traceback
            logger.error(f"Error in subscription menu: {e}")
            logger.error(f"Error type: {type(e).__name__}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            await callback.message.edit_text("❌ Ошибка загрузки подписок!")

    # RACE CONDITION FIX #6: Await data loading instead of fire-and-forget
    await load_subscription_data()


async def show_downgrade_message(callback: CallbackQuery, user: dict, subscription: dict, current_name: str, new_name: str, state: FSMContext):
    """Show downgrade subscription message"""
    try:
        db = await get_database()
        # Get current subscription expiry date
        user_info = await db.get_user_subscription_info(callback.from_user.id)
        current_expiry = datetime.fromisoformat(user_info.get('expiry_date'))

        # Конвертируем в московское время
        import pytz
        msk_tz = pytz.timezone('Europe/Moscow')
        if current_expiry.tzinfo is not None:
            current_expiry_msk = current_expiry.astimezone(msk_tz)
        else:
            # Считаем что дата в UTC
            utc_tz = pytz.UTC
            current_expiry_utc = utc_tz.localize(current_expiry)
            current_expiry_msk = current_expiry_utc.astimezone(msk_tz)

        # Format expiry date в московском времени
        expiry_date = current_expiry_msk.strftime("%d.%m.%Y")
        
        logger.debug(f"Showing downgrade message for subscription {subscription['id']}")
        logger.debug(f"Current name: {current_name}, New name: {new_name}")
        logger.debug(f"Expiry date: {expiry_date}")
        
        # Create downgrade message
        if user['lang'] == 'ru':
            message_text = f"""🔔 Вы выбрали подписку {new_name}.

Ваша текущая подписка {current_name} активна до {expiry_date}.

Новая подписка {new_name} начнёт действовать с {expiry_date} и будет активирована автоматически."""
        else:
            message_text = f"""🔔 You selected {new_name} subscription.

Your current {current_name} subscription is active until {expiry_date}.

The new {new_name} subscription will start from {expiry_date} and will be activated automatically."""
        
        # Create keyboard with confirm downgrade button
        from src.keyboards.inline_keyboards import downgrade_confirmation_keyboard
        
        keyboard = subscription_payment_keyboard(user['lang'])
        
        logger.debug(f"Created keyboard for subscription {subscription['id']}")
        logger.debug(f"Keyboard: {keyboard}")
        
        await safe_edit_message(
            callback.message,
            message_text,
            keyboard
        )
        
        # Store subscription in FSM for planned activation
        await state.update_data(
            subscription_id=subscription['id'],
            is_downgrade=True,
            current_expiry=expiry_date
        )
        
        await state.set_state(PaymentForm.confirm_downgrade)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"Error in show_downgrade_message: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при показе сообщения о понижении!" if user['lang'] == 'ru' else "❌ Error showing downgrade message!")


@router.callback_query(F.data.startswith("subscription_"))
@enhanced_rate_limit("callback")
async def subscription_selected(callback: CallbackQuery, state: FSMContext, **kwargs):
    """Handle subscription selection"""
    from input_validation import InputValidator

    start_time = time.time()
    logger.debug(f"Subscription selected: {callback.data}")

    try:
        # SECURITY FIX #5: Safe callback parsing
        parts = InputValidator.parse_callback_safe(callback.data, 2, ['str', 'int'])
        if not parts:
            await safe_answer_callback(callback, "❌ Invalid subscription callback!")
            return

        subscription_id = int(parts[1])
        logger.debug(f"Parsed subscription_id: {subscription_id}")

        db = await get_database()
        
        user_info = await db.get_user_subscription_info(callback.from_user.id)
        logger.debug(f"User data retrieved for user {callback.from_user.id}")
        
        if not user_info:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return
        
        user = user_info.get('user', {})
        
        subscription = await db.get_subscription(subscription_id)
        logger.debug(f"Subscription data retrieved for subscription {subscription_id}")
        
        if not subscription:
            await safe_answer_callback(callback, "❌ Подписка не найдена!")
            return
        
        # Check if user can change to this subscription using new logic
        can_change, message, discount_info = await db.can_change_subscription(
            callback.from_user.id, subscription_id, user['lang']
        )
        
        if not can_change:
            await safe_answer_callback(callback, message)
            return
        
        # Store subscription and discount info in FSM for immediate activation
        await state.update_data(
            subscription_id=subscription_id,
            has_discount=discount_info.get('has_discount', False),
            discount_percent=discount_info.get('discount_percent', 0) if discount_info.get('has_discount', False) else 0
        )
        
        # Get subscription info text with stars price
        name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
        description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'
        
        # Get stars price
        price_xtr = subscription.get('price_xtr', 0)

        # Если цена в звездах равна 0 - автоматически активируем подписку
        if price_xtr == 0:
            logger.info(f"Free subscription {subscription_id} for user {callback.from_user.id} - activating automatically")

            # Активируем подписку
            success = await db.assign_subscription(callback.from_user.id, subscription_id)

            if success:
                # Принудительно инвалидируем кэш пользователя СРАЗУ
                try:
                    from unified_cache_system import cache_service
                    await cache_service.invalidate_user_data(callback.from_user.id)
                    logger.info(f"✅ Cache invalidated for user {callback.from_user.id} after free subscription activation")
                except Exception as e:
                    logger.error(f"❌ Failed to invalidate cache: {e}")

                # Показываем успешное сообщение
                beats_display = format_limit(subscription['beats_limit'])
                loops_display = format_limit(subscription['loops_limit'])
                success_text = (
                    f"✅ Подписка {subscription[name_key]} успешно активирована!\n\n"
                    f"📝 {beats_display} битов / {loops_display} лупов\n\n"
                    f"Поздравляем! 🎉"
                    if user['lang'] == 'ru' else
                    f"✅ Subscription {subscription[name_key]} successfully activated!\n\n"
                    f"📝 {beats_display} beats / {loops_display} loops\n\n"
                    f"Congratulations! 🎉"
                )

                from src.keyboards.inline_keyboards import main_menu_button_only
                await safe_edit_message(
                    callback.message,
                    success_text,
                    main_menu_button_only(user['lang'])
                )

                # Логируем активацию
                await log_user_action(
                    callback.from_user.id,
                    "free_subscription_activated",
                    f"Бесплатная подписка {subscription_id} активирована",
                    extra_data={"subscription_id": subscription_id}
                )

                await state.clear()
                await safe_answer_callback(callback)
                return
            else:
                await safe_answer_callback(
                    callback,
                    "❌ Ошибка активации подписки!" if user['lang'] == 'ru' else "❌ Error activating subscription!"
                )
                return

        # Apply discount if available
        if discount_info.get('has_discount', False):
            # Show discounted price
            discounted_price = discount_info.get('discounted_price', 0)
            discount_percent = discount_info.get('discount_percent', discount_info.get('discount', 0))

            # Calculate discounted stars price
            discounted_stars_price = int(price_xtr * (100 - discount_percent) / 100)

            # Calculate discounted RUB price
            price_ru = subscription.get('price_ru', 0)
            try:
                price_ru = float(price_ru) if price_ru else 0
            except (ValueError, TypeError):
                price_ru = 0
            discounted_rub = round(price_ru * (100 - discount_percent) / 100, 2)

            # Если цена со скидкой равна 0 - автоматически активируем подписку
            if discounted_stars_price == 0:
                logger.info(f"Free subscription with 100% discount {subscription_id} for user {callback.from_user.id} - activating automatically")

                # Активируем подписку
                success = await db.assign_subscription(callback.from_user.id, subscription_id)

                if success:
                    # Принудительно инвалидируем кэш пользователя СРАЗУ
                    try:
                        from unified_cache_system import cache_service
                        await cache_service.invalidate_user_data(callback.from_user.id)
                        logger.info(f"✅ Cache invalidated for user {callback.from_user.id} after free subscription with discount activation")
                    except Exception as e:
                        logger.error(f"❌ Failed to invalidate cache: {e}")

                    # Показываем успешное сообщение
                    beats_display = format_limit(subscription['beats_limit'])
                    loops_display = format_limit(subscription['loops_limit'])
                    success_text = (
                        f"✅ Подписка {subscription[name_key]} успешно активирована!\n\n"
                        f"🎉 Применена скидка {discount_percent}%\n\n"
                        f"📝 {beats_display} битов / {loops_display} лупов\n\n"
                        f"Поздравляем! 🎉"
                        if user['lang'] == 'ru' else
                        f"✅ Subscription {subscription[name_key]} successfully activated!\n\n"
                        f"🎉 {discount_percent}% discount applied\n\n"
                        f"📝 {beats_display} beats / {loops_display} loops\n\n"
                        f"Congratulations! 🎉"
                    )

                    from src.keyboards.inline_keyboards import main_menu_button_only
                    await safe_edit_message(
                        callback.message,
                        success_text,
                        main_menu_button_only(user['lang'])
                    )

                    # Логируем активацию
                    await log_user_action(
                        callback.from_user.id,
                        "free_subscription_with_discount_activated",
                        f"Бесплатная подписка {subscription_id} со скидкой {discount_percent}% активирована",
                        extra_data={"subscription_id": subscription_id, "discount_percent": discount_percent}
                    )

                    await state.clear()
                    await safe_answer_callback(callback)
                    return
                else:
                    await safe_answer_callback(
                        callback,
                        "❌ Ошибка активации подписки!" if user['lang'] == 'ru' else "❌ Error activating subscription!"
                    )
                    return

            if user['lang'] == 'ru':
                beats_display = format_limit(subscription['beats_limit'])
                loops_display = format_limit(subscription['loops_limit'])
                description_text = subscription.get(description_key, '') or ''

                # Для UNLIMITED (ID=4) не показываем доп. возможности
                if subscription_id == 4:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {discounted_stars_price} XTR (скидка {discount_percent}% от {price_xtr} XTR)
💰 {discounted_rub} ₽ (скидка {discount_percent}% от {price_ru} ₽)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
                    """.strip()
                else:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {discounted_stars_price} XTR (скидка {discount_percent}% от {price_xtr} XTR)
💰 {discounted_rub} ₽ (скидка {discount_percent}% от {price_ru} ₽)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
                    """.strip()
            else:
                # Calculate discounted USD price for English users
                price_usd = subscription.get('price', subscription.get('price_en', 0))
                if isinstance(price_usd, str):
                    price_usd = float(price_usd.replace('$', ''))
                else:
                    price_usd = float(price_usd)
                discounted_usd = round(price_usd * (100 - discount_percent) / 100, 2)

                beats_display = format_limit(subscription['beats_limit'])
                loops_display = format_limit(subscription['loops_limit'])
                description_text_en = subscription.get(description_key, '') or ''

                # Для UNLIMITED (ID=4) не показываем доп. возможности
                if subscription_id == 4:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {discounted_stars_price} XTR ({discount_percent}% off from {price_xtr} XTR)
💰 ${discounted_usd} ({discount_percent}% off from ${price_usd})

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text_en}
                    """.strip()
                else:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {discounted_stars_price} XTR ({discount_percent}% off from {price_xtr} XTR)
💰 ${discounted_usd} ({discount_percent}% off from ${price_usd})

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text_en}
                    """.strip()
        else:
            # Regular subscription info
            if user['lang'] == 'ru':
                beats_display = format_limit(subscription['beats_limit'])
                loops_display = format_limit(subscription['loops_limit'])

                # Get RUB price
                price_ru = subscription.get('price_ru', 0)
                try:
                    price_ru = float(price_ru) if price_ru else 0
                except (ValueError, TypeError):
                    price_ru = 0

                # Для UNLIMITED (ID=4) не показываем доп. возможности
                description_text = subscription[description_key].replace('\n', '\n') if subscription.get(description_key) else ''
                if subscription_id == 4:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {price_xtr} XTR
💰 {price_ru} ₽

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
                    """.strip()
                else:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {price_xtr} XTR
💰 {price_ru} ₽

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}
                    """.strip()
            else:
                # English users - show price in USD and Stars
                price_usd = subscription.get('price_en', '0')
                beats_display = format_limit(subscription['beats_limit'])
                loops_display = format_limit(subscription['loops_limit'])
                description_text_en = subscription.get(description_key, '') or ''

                # Для UNLIMITED (ID=4) не показываем доп. возможности
                if subscription_id == 4:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {price_xtr} XTR
💰 ${price_usd}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text_en}
                    """.strip()
                else:
                    subscription_text = f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {subscription[name_key]}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {price_xtr} XTR
💰 ${price_usd}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text_en}
                    """.strip()

        # Use subscription payment keyboard for all users to show payment method selection
        from src.keyboards.inline_keyboards import subscription_payment_keyboard
        keyboard = subscription_payment_keyboard(user['lang'])
        await state.set_state(PaymentForm.payment_method)
        
        await safe_edit_message(
            callback.message,
            subscription_text,
            keyboard
        )
        
        await safe_answer_callback(callback)
        
        # Логируем действие пользователя и производительность
        duration = time.time() - start_time
        await log_user_action(
            callback.from_user.id,
            "subscription_selected",
            f"Пользователь выбрал подписку {subscription_id} (chat_id: {callback.message.chat.id}, duration: {duration:.2f}s)",
            extra_data={"subscription_id": subscription_id}
        )
        await log_performance("subscription_selected", duration)
        
    except Exception as e:
        await monitoring_handle_error(e, {
            'handler': 'subscription_selected',
            'user_id': callback.from_user.id,
            'chat_id': callback.message.chat.id,
            'subscription_id': subscription_id if 'subscription_id' in locals() else None
        })
        logger.error(f"Error in subscription_selected: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при обработке выбора подписки!")


@router.callback_query(F.data.startswith("confirm_downgrade_"))
async def confirm_downgrade_subscription(callback: CallbackQuery, state: FSMContext):
    """Handle downgrade subscription confirmation - REFACTORED - FINAL FUNCTION!"""
    await confirm_downgrade_subscription_refactored(
        callback=callback,
        state=state,
        get_database=get_database,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        payment_keyboard=payment_keyboard,
        PaymentForm=PaymentForm
    )


@router.callback_query(F.data == "confirm_payment")
async def confirm_payment(callback: CallbackQuery, state: FSMContext):
    """Handle payment confirmation - ask for screenshot directly"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    # Block if there is already a pending payment
    if await db.user_has_pending_payment(user['id']):
        await safe_answer_callback(callback, 
            "⏳ У вас уже есть заявка на оплату в обработке. Дождитесь проверки администратором." if user['lang'] == 'ru' else
            "⏳ You already have a payment request under review. Please wait for admin verification.",
            show_alert=True
        )
        return
    
    from src.keyboards.inline_keyboards import payment_screenshot_keyboard
    
    # Ask for screenshot directly
    await safe_edit_message(
        callback.message,
        "Send a screenshot to confirm your payment",
        payment_screenshot_keyboard(user['lang'])
    )
    
    await state.set_state(PaymentForm.screenshot)
    await safe_answer_callback(callback)


# Removed duplicate handler - this was causing conflicts


@router.message((F.photo | F.document), PaymentForm.screenshot)
async def screenshot_received(message: Message, state: FSMContext):
    """Handle payment screenshot - REFACTORED"""
    await screenshot_received_refactored(
        message=message,
        state=state,
        get_database=get_database,
        get_text=get_text,
        Texts=Texts,
        SCREENSHOTS_GROUP_ID=config.SCREENSHOTS_GROUP
    )


@router.callback_query(F.data == "back_to_subscription")
async def back_to_subscription(callback: CallbackQuery, state: FSMContext):
    """Return from payment method selection to subscriptions list - REFACTORED"""
    db = await get_database()

    # Используем универсальную функцию
    await handle_back_to_subscription_list(
        callback=callback,
        state=state,
        db=db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        get_text=get_text,
        Texts=Texts,
        logger=logger,
        keyboard_variant="smart"
    )


@router.callback_query(F.data == "back_to_subscriptions")
async def back_to_subscriptions(callback: CallbackQuery, state: FSMContext):
    """Return to initial subscription menu - REFACTORED"""
    try:
        db = await get_database()

        # Используем универсальную функцию
        await handle_back_to_subscription_list(
            callback=callback,
            state=state,
            db=db,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            get_text=get_text,
            Texts=Texts,
            logger=logger,
            keyboard_variant="smart"  # Используем smart keyboard как в оригинале
        )
    except Exception as e:
        import traceback
        logger.error(f"Error in back_to_subscriptions: {e}")
        logger.error(f"Error type: {type(e).__name__}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        await callback.message.edit_text("❌ Ошибка загрузки подписок!")


@router.message(PaymentForm.screenshot)
async def invalid_screenshot(message: Message):
    """Handle invalid screenshot format"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(message.from_user.id)
    if not user_info:
        await message.answer("❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    await message.answer(
        "❌ Пожалуйста, отправьте изображение!" if user['lang'] == 'ru' 
        else "❌ Please send an image!"
    )


# Subscription extension handlers
@router.callback_query(F.data == "extend_subscription")
async def extend_subscription(callback: CallbackQuery, state: FSMContext):
    """Handle subscription extension - start payment flow - REFACTORED"""
    from src.keyboards.inline_keyboards import subscription_payment_keyboard

    await extend_subscription_refactored(
        callback=callback,
        state=state,
        get_database=get_database,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit,
        get_text=get_text,
        Texts=Texts,
        smart_subscriptions_list_keyboard=smart_subscriptions_list_keyboard,
        subscription_payment_keyboard=subscription_payment_keyboard,
        PaymentForm=PaymentForm
    )


@router.callback_query(F.data == "switch_subscription")
async def switch_subscription(callback: CallbackQuery):
    """Handle subscription switch"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    # Get current subscription ID
    current_subscription_id = user_info.get('subscription', {}).get('id') if user_info else None
    
    # Get available actions for this user
    available_actions = await db.get_available_subscription_actions(callback.from_user.id, user['lang'])
    
    # Show smart subscriptions list with only available options
    subscriptions = await db.get_subscriptions()
    
    keyboard = smart_subscriptions_list_keyboard(subscriptions, user['lang'], current_subscription_id, available_actions)
    await safe_edit_message(
        callback.message,
        get_text(Texts.SUBSCRIPTIONS_MENU, user['lang']),
        keyboard
    )
    
    await safe_answer_callback(callback)


# Import show_main_menu function
async def show_main_menu(message, lang: str):
    """Import show_main_menu from registration_handlers"""
    from src.handlers.registration_handlers import show_main_menu as show_main
    return await show_main(message, lang)


# Back button handlers for subscriptions - removed duplicate handler


@router.callback_query(F.data == "back_to_subscription_options")
async def back_to_subscription_options(callback: CallbackQuery, state: FSMContext):
    """Go back to subscription options - REFACTORED"""
    db = await get_database()

    # Используем универсальную функцию с keyboard_variant="with_extend"
    await handle_back_to_subscription_list(
        callback=callback,
        state=state,
        db=db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        get_text=get_text,
        Texts=Texts,
        logger=logger,
        keyboard_variant="with_extend"  # Используем keyboard с extend button
    )


# PROMOCODES HANDLERS
@router.callback_query(F.data == "enter_promocode")
async def enter_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle promocode entry"""
    from utils import safe_send_message

    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})

    # Set state for promocode input
    await state.set_state(PaymentForm.enter_promocode)

    from src.keyboards.inline_keyboards import back_button, main_menu_button
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [back_button(user['lang'])],
        [main_menu_button(user['lang'])]
    ])

    await safe_send_message(
        callback,
        "🎟 Введите промокод:" if user['lang'] == 'ru'
        else "🎟 Enter promocode:",
        reply_markup=keyboard,
        bot=callback.bot
    )
    try:
        await safe_answer_callback(callback)
    except Exception as e:
        logger.debug(f"Ignoring exception: {e}")  # Ignore callback answer errors


@router.message(PaymentForm.enter_promocode)
async def handle_promocode_input(message: Message, state: FSMContext):
    """Handle promocode input with enhanced security validation"""
    logger.info(f"Promocode handler called for user {message.from_user.id} with message: '{message.text}'")
    # Проверяем rate limiting для промокодов
    from enhanced_rate_limiter import check_enhanced_rate_limit
    allowed, error_message, remaining, info = check_enhanced_rate_limit(
        message.from_user.id,
        "promocode_input"
    )
    
    if not allowed:
        await message.answer(f"⚠️ {error_message}")
        return
    
    # Усиленная валидация промокода
    from security_validator import secure_validate_promocode, secure_sanitize_input

    if not message.text:
        await message.answer("❌ Промокод не может быть пустым")
        return

    # Validate promocode format using InputValidator
    validated_promocode = InputValidator.validate_promocode(message.text)

    # Санитизируем ввод
    sanitized_promocode = secure_sanitize_input(message.text, max_length=20)

    # Валидируем промокод с усиленными проверками
    is_valid, error_message = secure_validate_promocode(sanitized_promocode)

    if not is_valid:
        # Логируем попытку ввода недопустимого промокода
        from security_validator import SecurityValidator
        SecurityValidator.log_security_event(
            "INVALID_PROMOCODE_ATTEMPT",
            message.from_user.id,
            f"Attempted promocode: {message.text[:20]}, Error: {error_message}"
        )

        await message.answer(f"❌ {error_message}")
        return

    promocode = sanitized_promocode.upper().strip()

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

    # Check if this is a wheel promocode (from roulette)
    async with db.pool.acquire() as conn:
        wheel_promo = await conn.fetchrow("""
            SELECT id, discount_percent, user_id, expires_at
            FROM wheel_promocodes
            WHERE promo_code = $1
        """, promocode)

        if wheel_promo:
            # Validate wheel promocode
            if wheel_promo['user_id'] is not None:
                await message.answer(
                    "❌ Этот промокод уже использован" if user['lang'] == 'ru'
                    else "❌ This promocode has already been used"
                )
                return

            from datetime import datetime
            if wheel_promo['expires_at'] < datetime.now():
                await message.answer(
                    "❌ Срок действия промокода истек" if user['lang'] == 'ru'
                    else "❌ This promocode has expired"
                )
                return

            # Mark as used
            await conn.execute("""
                UPDATE wheel_promocodes
                SET user_id = $1, used_at = NOW()
                WHERE id = $2
            """, message.from_user.id, wheel_promo['id'])

            # Get subscription details
            subscription = await db.get_subscription(subscription_id)
            if not subscription:
                await message.answer(
                    "❌ Ошибка: подписка не найдена" if user['lang'] == 'ru'
                    else "❌ Error: subscription not found"
                )
                return

            # Calculate discount
            discount_percent = wheel_promo['discount_percent']
            existing_discount = data.get('discount_percent', 0)
            total_discount = min(discount_percent + existing_discount, 50)

            price_key = 'price_ru' if user['lang'] == 'ru' else 'price_en'
            original_price = subscription[price_key]

            from utils import format_price
            original_price_num = float(original_price) if hasattr(original_price, 'as_tuple') else float(str(original_price).replace(',', ''))
            discounted_price_num = original_price_num * (100 - total_discount) / 100
            discounted_price = format_price(discounted_price_num, user['lang'])

            # Store in state
            await state.update_data(
                promocode=promocode,
                discount=total_discount,
                promocode_discount=discount_percent,
                original_price=original_price,
                discounted_price=discounted_price,
                is_wheel_promocode=True
            )

            # Show success message
            from src.keyboards.inline_keyboards import promocode_applied_keyboard
            from utils import format_limit

            display_original_price = format_price(original_price, user['lang'])
            beats_display = format_limit(subscription['beats_limit'])
            loops_display = format_limit(subscription['loops_limit'])
            description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'
            description_text = subscription.get(description_key, '') or ''

            if user['lang'] == 'ru':
                discount_text = f"🎟 Скидка из рулетки: {discount_percent}%"
                text = f"""
✅ Промокод из рулетки применен!

<tg-emoji emoji-id="5449867144147776540">💎</tg-emoji> Подписка: {subscription.get('name_ru', 'Unknown')}
💰 Цена: ~~{display_original_price}~~ → {discounted_price}
{discount_text}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}

Выберите действие:
                """.strip()
            else:
                discount_text = f"🎟 Wheel discount: {discount_percent}%"
                text = f"""
✅ Wheel promocode applied!

<tg-emoji emoji-id="5449867144147776540">💎</tg-emoji> Subscription: {subscription.get('name_en', 'Unknown')}
💰 Price: ~~{display_original_price}~~ → {discounted_price}
{discount_text}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}

Choose an action:
                """.strip()

            keyboard = promocode_applied_keyboard(user['lang'], total_discount, original_price, discounted_price)

            try:
                await message.delete()
            except:
                pass

            await message.answer(text, reply_markup=keyboard)
            await state.set_state(PaymentForm.payment_method)
            return

    
    # Check if user is a partner trying to use a partner promocode (BEFORE lang check!)
    logger.info(f"🔍 DEBUG [RU PATH]: Checking promocode '{promocode}' for user_id={user.get('id')}, telegram_id={user.get('telegram_id')}, role={user.get('role')}")

    # Проверяем партнёра по role ИЛИ по partner_payment_split
    from utils import is_user_partner
    user_is_partner = is_user_partner(user)
    if user_is_partner:
        logger.info(f"🔍 DEBUG [RU PATH]: User IS A PARTNER, checking if '{promocode}' is a partner promocode")
        # Check if this is a partner promocode
        async with db.pool.acquire() as conn:
            is_partner_promocode = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM partner_promocodes WHERE UPPER(code) = $1)",
                promocode.upper()
            )

        logger.info(f"🔍 DEBUG [RU PATH]: is_partner_promocode result: {is_partner_promocode}, type: {type(is_partner_promocode)}")

        if is_partner_promocode:
            logger.info(f"🔍 DEBUG [RU PATH]: BLOCKING partner from using partner promocode")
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

            await message.answer(
                "❌ Партнеры не могут использовать партнерские промокоды.\n\n"
                "Партнерские промокоды доступны только для обычных пользователей."
                if user['lang'] == 'ru' else
                "❌ Partners cannot use partner promocodes.\n\n"
                "Partner promocodes are only available for regular users.",
                reply_markup=keyboard.as_markup()
            )
            return

    # For English users, redirect back to eng_payment_methods after promocode
    if user['lang'] != 'ru':
        # Apply promocode and redirect to eng payment methods
        await apply_promocode_and_redirect_to_eng_payment(message, state, promocode, subscription_id)
        return

    # Use new comprehensive validation method
    is_valid, error_message = await db.is_promocode_valid(promocode, user['id'], subscription_id)
    
    if not is_valid:
        await message.answer(
            f"❌ {error_message}" if user['lang'] == 'ru'
            else f"❌ {error_message}"
        )
        return
    
    # Get promocode data for price calculation
    promocode_data = await db.get_promocode(promocode)
    if not promocode_data:
        await message.answer(
            "❌ Ошибка получения данных промокода" if user['lang'] == 'ru'
            else "❌ Error getting promocode data"
        )
        return
    
    # Get subscription details
    subscription = await db.get_subscription(subscription_id)
    if not subscription:
        await message.answer(
            "❌ Ошибка: подписка не найдена" if user['lang'] == 'ru'
            else "❌ Error: subscription not found"
        )
        return
    
    # Calculate cumulative discount
    promocode_discount = promocode_data['discount_percent']

    # Check for existing discounts (renewal or upgrade)
    existing_discount = data.get('discount_percent', 0)  # From upgrade/renewal

    # Combine discounts additively
    total_discount = promocode_discount + existing_discount

    # Cap at reasonable maximum (e.g., 50%)
    if total_discount > 50:
        total_discount = 50

    price_key = 'price_ru' if user['lang'] == 'ru' else 'price_en'
    original_price = subscription[price_key]

    # Convert decimal to number and calculate discount
    from utils import format_price

    # Get numeric value from price
    if hasattr(original_price, 'as_tuple'):  # Check if it's a Decimal
        original_price_num = float(original_price)
    else:
        # Try to extract numeric value from string
        import re
        price_str = str(original_price)
        price_match = re.search(r'\d+(?:\.\d+)?', price_str)
        if price_match:
            original_price_num = float(price_match.group())
        else:
            original_price_num = 0

    # Calculate discounted price with total discount
    discounted_price_num = original_price_num * (100 - total_discount) / 100
    
    # Format discounted price
    discounted_price = format_price(discounted_price_num, user['lang'])
    
    # Store promocode data in state
    await state.update_data(
        promocode=promocode,
        promocode_id=promocode_data['id'],
        discount=total_discount,  # Store total discount
        promocode_discount=promocode_discount,  # Store promocode discount separately
        original_price=original_price,
        discounted_price=discounted_price
    )

    # Show promocode applied message with new keyboard
    from src.keyboards.inline_keyboards import promocode_applied_keyboard

    # Format original price for display
    display_original_price = format_price(original_price, user['lang'])

    # Prepare discount text
    if existing_discount > 0:
        # Show combined discount
        if user['lang'] == 'ru':
            discount_text = f"🎟 Скидка: {total_discount}% (базовая {existing_discount}% + промокод {promocode_discount}%)"
        else:
            discount_text = f"🎟 Discount: {total_discount}% (base {existing_discount}% + promocode {promocode_discount}%)"
    else:
        # Show only promocode discount
        if user['lang'] == 'ru':
            discount_text = f"🎟 Скидка: {promocode_discount}%"
        else:
            discount_text = f"🎟 Discount: {promocode_discount}%"

    # Format limits with infinity symbol
    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])

    # Get description
    description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'

    description_text = subscription.get(description_key, '') or ''
    if user['lang'] == 'ru':
        text = f"""
✅ Промокод применен!

<tg-emoji emoji-id="5449867144147776540">💎</tg-emoji> Подписка: {subscription.get('name_ru', 'Unknown')}
💰 Цена: ~~{display_original_price}~~ → {discounted_price}
{discount_text}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description_text}

Выберите действие:
        """.strip()
    else:
        text = f"""
✅ Promocode applied!

<tg-emoji emoji-id="5449867144147776540">💎</tg-emoji> Subscription: {subscription.get('name_en', 'Unknown')}
💰 Price: ~~{display_original_price}~~ → {discounted_price}
{discount_text}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description_text}

Choose an action:
        """.strip()
    
    keyboard = promocode_applied_keyboard(user['lang'], total_discount, original_price, discounted_price)
    
    # Delete previous message and show new one
    try:
        await message.delete()
    except Exception as e:
        logger.debug(f"Ignoring exception: {e}")
    
    await message.answer(text, reply_markup=keyboard)
    await state.set_state(PaymentForm.payment_method)


@router.callback_query(F.data == "back_to_subscription_payment")
async def back_to_subscription_payment(callback: CallbackQuery, state: FSMContext):
    """Go back to payment method selection with proper language support - REFACTORED"""
    db = await get_database()

    # Используем универсальную функцию вместо дублирующегося кода
    await show_subscription_payment_selection(
        callback=callback,
        state=state,
        db=db,
        PaymentForm=PaymentForm,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit
    )


@router.callback_query(F.data == "back_to_payment_method")
async def back_to_payment_method(callback: CallbackQuery, state: FSMContext):
    """Go back to payment method selection - REFACTORED"""
    db = await get_database()

    # Используем универсальную функцию вместо дублирующегося кода
    await show_subscription_payment_selection(
        callback=callback,
        state=state,
        db=db,
        PaymentForm=PaymentForm,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit
    )


@router.callback_query(F.data == "back_to_subscription_selection")
async def back_to_subscription_selection(callback: CallbackQuery, state: FSMContext):
    """Go back to payment method selection - REFACTORED"""
    db = await get_database()

    # Используем универсальную функцию вместо дублирующегося кода
    await show_subscription_payment_selection(
        callback=callback,
        state=state,
        db=db,
        PaymentForm=PaymentForm,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit
    )


@router.callback_query(F.data == "back_to_subscription_list")
async def back_to_subscription_list(callback: CallbackQuery, state: FSMContext):
    """Go back to subscription list selection - REFACTORED"""
    db = await get_database()

    # Используем универсальную функцию с keyboard_variant="list"
    await handle_back_to_subscription_list(
        callback=callback,
        state=state,
        db=db,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        get_text=get_text,
        Texts=Texts,
        logger=logger,
        keyboard_variant="list"  # Используем list keyboard вариант
    )

    # Восстанавливаем состояние как в оригинале
    await state.set_state(PaymentForm.subscription_selection)


@router.callback_query(F.data == "cancel_promocode")
async def cancel_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle promocode cancellation - REFACTORED"""
    from src.keyboards.inline_keyboards import payment_details_keyboard

    await cancel_promocode_refactored(
        callback=callback,
        state=state,
        get_database=get_database,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit,
        payment_details_keyboard=payment_details_keyboard
    )


@router.callback_query(F.data == "proceed_with_promocode")
async def proceed_with_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle proceeding with applied promocode"""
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
    
    # Proceed directly to payment details with promocode applied
    await state.set_state(PaymentForm.payment_method)
    
    # Call the payment details handler directly
    from src.handlers.subscription_handlers import confirm_payment
    await confirm_payment(callback, state)


@router.callback_query(F.data == "promocode_info")
async def show_promocode_info(callback: CallbackQuery, state: FSMContext):
    """Show promocode information"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    # Get current state data
    data = await state.get_data()
    promocode = data.get('promocode')
    discount = data.get('discount')
    original_price = data.get('original_price')
    discounted_price = data.get('discounted_price')
    
    if not all([promocode, discount, original_price, discounted_price]):
        await safe_answer_callback(callback, "❌ Ошибка: данные промокода не найдены!" if user['lang'] == 'ru' else "❌ Error: promocode data not found!")
        return
    
    if user['lang'] == 'ru':
        text = f"""
🎟 Информация о промокоде:

Код: {promocode}
Скидка: {discount}%
Цена: ~~{original_price}~~ → {discounted_price}
        """.strip()
    else:
        text = f"""
🎟 Promocode Information:

Code: {promocode}
Discount: {discount}%
Price: ~~{original_price}~~ → {discounted_price}
        """.strip()
    
    await safe_answer_callback(callback, text, show_alert=True)


# Duplicate back_to_payment_method handler removed - using the correct one above
# This handler was showing all payment requisites instead of payment method selection


@router.callback_query(F.data.startswith("renew_subscription_"))
async def renew_subscription(callback: CallbackQuery, state: FSMContext):
    """Handle subscription renewal - REFACTORED"""
    from input_validation import InputValidator

    # SECURITY FIX #5: Safe callback parsing
    parts = InputValidator.parse_callback_safe(callback.data, 3, ['str', 'str', 'int'])
    if not parts:
        await safe_answer_callback(callback, "❌ Invalid renew callback!")
        return

    subscription_id = int(parts[-1])

    from src.keyboards.inline_keyboards import payment_details_keyboard, subscription_payment_keyboard
    from utils import format_price

    await renew_subscription_refactored(
        callback=callback,
        state=state,
        subscription_id=subscription_id,
        get_database=get_database,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_price=format_price,
        payment_details_keyboard=payment_details_keyboard,
        subscription_payment_keyboard=subscription_payment_keyboard
    )


@router.callback_query(F.data == "eng_payment_methods")
async def eng_payment_methods(callback: CallbackQuery, state: FSMContext):
    """Handle English payment methods selection"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ User not found!")
        return
    
    user = user_info.get('user', {})
    
    # Get subscription data from state
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    
    if not subscription_id:
        await safe_answer_callback(callback, "❌ Subscription not selected!")
        return
    
    # Get full subscription info
    full_subscription = await db.get_subscription(subscription_id)
    if not full_subscription:
        await safe_answer_callback(callback, "❌ Subscription not found!")
        return
    
    # Check for discount from subscription selection
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)
    has_promocode = bool(data.get('promocode'))

    # Calculate prices with discount if applicable
    price_usd = full_subscription.get('price', full_subscription.get('price_en', 0))
    if isinstance(price_usd, str):
        price_usd = float(price_usd.replace('$', ''))
    else:
        price_usd = float(price_usd)

    # Show subscription info with payment methods
    if has_discount and discount_percent > 0:
        discounted_usd = round(price_usd * (100 - discount_percent) / 100, 2)
        subscription_text = f"""
<tg-emoji emoji-id="5330452484789904596">💎</tg-emoji> {full_subscription.get('name_en', 'Unknown')}
💰 Price: ${discounted_usd} ({discount_percent}% off from ${price_usd})
<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {full_subscription.get('description_en', '')}

<b>Choose your payment method:</b>
        """.strip()
    elif has_promocode:
        discount = data.get('discount', 0)
        discounted_price = data.get('discounted_price', price_usd)
        subscription_text = f"""
<tg-emoji emoji-id="5330452484789904596">💎</tg-emoji> {full_subscription.get('name_en', 'Unknown')}
💰 Price: ${full_subscription['price_en']}
🎟 Promo code: {data.get('promocode')} ({discount}% off)
💰 Final Price: ${discounted_price}
<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {full_subscription.get('description_en', '')}

<b>Choose your payment method:</b>
        """.strip()
    else:
        subscription_text = f"""
<tg-emoji emoji-id="5330452484789904596">💎</tg-emoji> {full_subscription.get('name_en', 'Unknown')}
💰 Price: ${price_usd}
<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> {full_subscription.get('description_en', '')}

<b>Choose your payment method:</b>
        """.strip()
    
    from src.keyboards.inline_keyboards import eng_payment_methods_keyboard, eng_payment_methods_keyboard_with_promo
    keyboard = eng_payment_methods_keyboard_with_promo(user['lang']) if has_promocode else eng_payment_methods_keyboard(user['lang'])
    
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )
    
    await safe_answer_callback(callback)


@router.callback_query(F.data == "eng_apple_pay")
async def eng_apple_pay(callback: CallbackQuery, state: FSMContext):
    """Handle Apple Pay payment method"""
    await handle_eng_payment_method(callback, state, "apple_pay")


@router.callback_query(F.data == "eng_cashapp")
async def eng_cashapp(callback: CallbackQuery, state: FSMContext):
    """Handle CashApp payment method"""
    await handle_eng_payment_method(callback, state, "cashapp")


@router.callback_query(F.data == "eng_stripe")
async def eng_stripe(callback: CallbackQuery, state: FSMContext):
    """Handle Stripe payment method"""
    await handle_eng_payment_method(callback, state, "stripe")


@router.callback_query(F.data == "eng_paypal")
async def eng_paypal(callback: CallbackQuery, state: FSMContext):
    """Handle PayPal payment method"""
    await handle_eng_payment_method(callback, state, "paypal")


async def apply_promocode_and_redirect_to_eng_payment(message: Message, state: FSMContext, promocode: str, subscription_id: int):
    """Apply promocode and redirect English users to payment methods - REFACTORED"""
    await apply_promocode_and_redirect_to_eng_payment_refactored(
        message=message,
        state=state,
        promocode=promocode,
        subscription_id=subscription_id,
        get_database=get_database,
        show_updated_payment_details_with_promocode=show_updated_payment_details_with_promocode
    )


async def show_updated_payment_details_with_promocode(message: Message, state: FSMContext, subscription: dict, promocode_data: dict, discounted_price: float, promocode: str):
    """Show updated payment details with promocode applied for English users - REFACTORED"""
    from src.keyboards.inline_keyboards import eng_payment_details_keyboard

    await show_updated_payment_details_with_promocode_refactored(
        message=message,
        state=state,
        subscription=subscription,
        promocode_data=promocode_data,
        discounted_price=discounted_price,
        promocode=promocode,
        get_database=get_database,
        format_limit=format_limit,
        eng_payment_details_keyboard=eng_payment_details_keyboard
    )


async def eng_payment_methods_redirect(message: Message, state: FSMContext, subscription: dict):
    """Redirect to English payment methods menu"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(message.from_user.id)
    if not user_info:
        return
    
    user = user_info.get('user', {})
    data = await state.get_data()
    
    # Check if promocode is applied
    has_promocode = bool(data.get('promocode'))
    discount = data.get('discount', 0)
    discounted_price = data.get('discounted_price', subscription['price_en'])
    
    # Show subscription info with payment methods
    if has_promocode:
        subscription_text = f"""
💎 {subscription.get('name_en', 'Unknown')}
💰 Price: ${subscription['price_en']}
🎟 Promo code: {data.get('promocode')} ({discount}% off)
💰 Final Price: ${discounted_price}
📝 {subscription.get('description_en', '')}

<b>Choose your payment method:</b>
        """.strip()
    else:
        subscription_text = f"""
💎 {subscription.get('name_en', 'Unknown')}
💰 Price: ${subscription['price_en']}
📝 {subscription.get('description_en', '')}

<b>Choose your payment method:</b>
        """.strip()
    
    from src.keyboards.inline_keyboards import eng_payment_methods_keyboard, eng_payment_methods_keyboard_with_promo
    keyboard = eng_payment_methods_keyboard_with_promo(user['lang']) if has_promocode else eng_payment_methods_keyboard(user['lang'])
    
    await message.answer(
        subscription_text,
        reply_markup=keyboard
    )


async def handle_eng_payment_method(callback: CallbackQuery, state: FSMContext, method: str):
    """Handle individual English payment method - REFACTORED"""
    from src.keyboards.inline_keyboards import eng_payment_details_keyboard

    await handle_eng_payment_method_refactored(
        callback=callback,
        state=state,
        method=method,
        get_database=get_database,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        eng_payment_details_keyboard=eng_payment_details_keyboard
    )


# Duplicate handler removed - using cancel_promocode_ru/en instead


# Duplicate handlers removed - using the ones defined earlier


# Duplicate handler removed - using back_to_payment_method instead


@router.callback_query(F.data == "eng_confirm_payment")
async def eng_confirm_payment(callback: CallbackQuery, state: FSMContext):
    """Handle English payment confirmation"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ User not found!")
        return
    
    user = user_info.get('user', {})
    
    # Block if there is already a pending payment
    if await db.user_has_pending_payment(user['id']):
        await safe_answer_callback(callback, 
            "⏳ You already have a payment request under review. Please wait for admin verification.",
            show_alert=True
        )
        return
    
    # Show screenshot request message
    await safe_edit_message(
        callback.message,
        "📸 Please send a screenshot of your payment to confirm your subscription.",
        None
    )
    
    await state.set_state(PaymentForm.screenshot)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "confirm_payment_confirmed")
async def confirm_payment_confirmed(callback: CallbackQuery, state: FSMContext):
    """Handle payment confirmation after showing requisites"""
    db = await get_database()
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    user = user_info.get('user', {})
    
    # Block if there is already a pending payment
    if await db.user_has_pending_payment(user['id']):
        await safe_answer_callback(callback, 
            "⏳ У вас уже есть заявка на оплату в обработке. Дождитесь проверки администратором." if user['lang'] == 'ru' else
            "⏳ You already have a payment request under review. Please wait for admin verification.",
            show_alert=True
        )
        return
    
    from src.keyboards.inline_keyboards import payment_screenshot_keyboard
    
    await safe_edit_message(
        callback.message,
        get_text(Texts.PAYMENT_SCREENSHOT_REQUEST, user['lang']),
        payment_screenshot_keyboard(user['lang'])
    )

    await state.set_state(PaymentForm.screenshot)
    await safe_answer_callback(callback)


# =============================================================================
# YEARLY SUBSCRIPTION HANDLERS (365 days)
# =============================================================================

def yearly_subscriptions_keyboard(subscriptions: list, lang: str) -> InlineKeyboardMarkup:
    """Create keyboard with yearly subscription options."""
    buttons = []

    # USD prices mapping
    usd_prices = {2: 150, 3: 300, 4: 450}  # PRO, PREMIUM, UNLIMITED

    for sub in subscriptions:
        name = sub.get('name_ru') if lang == 'ru' else sub.get('name_en', sub.get('name_ru'))
        price_yearly = sub.get('price_yearly')
        sub_id = sub.get('id')

        if price_yearly:
            if lang == 'ru':
                price_text = f"{int(price_yearly):,}".replace(',', '.') + " ₽"
            else:
                usd_price = usd_prices.get(sub_id, int(price_yearly / 90))
                price_text = f"${usd_price}"

            year_text = "год" if lang == 'ru' else "year"
            button_text = f"{name} — {price_text}/{year_text}"
            buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"yearly_sub_{sub_id}"
                )
            ])

    back_text = "⬅️ Назад" if lang == 'ru' else "⬅️ Back"
    buttons.append([
        InlineKeyboardButton(
            text=back_text,
            callback_data="back_to_subscriptions"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def yearly_subscription_detail_keyboard(subscription: dict, cost_info: dict, lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Create keyboard for yearly subscription purchase confirmation."""
    buttons = []
    sub_id = subscription['id']

    # CryptoBot payment button (for all users)
    if cost_info.get('cost_rub', 0) > 0:
        crypto_text = "₿ CryptoBot (USDT)"
        buttons.append([
            InlineKeyboardButton(
                text=crypto_text,
                callback_data=f"yearly_pay_crypto_{sub_id}"
            )
        ])

    if lang == 'ru':
        # Russian users: YooMoney
        if YOOMONEY_AVAILABLE and getattr(config, 'YOOMONEY_ENABLED', False) and cost_info.get('cost_rub', 0) > 0:
            buttons.append([
                InlineKeyboardButton(
                    text="💳 ЮMoney (Карта)",
                    callback_data=f"yearly_pay_yoomoney_{sub_id}"
                )
            ])
    else:
        # English users: One button leading to payment method selection
        if cost_info.get('cost_rub', 0) > 0:
            buttons.append([
                InlineKeyboardButton(
                    text="💳 PayPal, CashApp, Stripe, Apple Pay",
                    callback_data=f"yearly_eng_methods_{sub_id}"
                )
            ])

    # Stars payment button
    if cost_info.get('cost_xtr', 0) > 0:
        stars_text = f"⭐ Оплатить {cost_info['cost_xtr']} Stars" if lang == 'ru' else f"⭐ Pay {cost_info['cost_xtr']} Stars"
        buttons.append([
            InlineKeyboardButton(
                text=stars_text,
                callback_data=f"yearly_pay_xtr_{sub_id}"
            )
        ])

    # Promocode button
    if has_promocode:
        promo_text = "🎟 Промокод применён ✓" if lang == 'ru' else "🎟 Promocode applied ✓"
        buttons.append([
            InlineKeyboardButton(
                text=promo_text,
                callback_data=f"yearly_cancel_promo_{sub_id}"
            )
        ])
    else:
        promo_text = "🎟 Ввести промокод" if lang == 'ru' else "🎟 Enter promocode"
        buttons.append([
            InlineKeyboardButton(
                text=promo_text,
                callback_data=f"yearly_enter_promo_{sub_id}"
            )
        ])

    back_text = "⬅️ Назад" if lang == 'ru' else "⬅️ Back"
    buttons.append([
        InlineKeyboardButton(
            text=back_text,
            callback_data="yearly_subscriptions"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "yearly_subscriptions")
@enhanced_rate_limit("callback")
async def show_yearly_subscriptions(callback: CallbackQuery):
    """Show available yearly subscriptions."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')

    try:
        subscriptions = await db.get_yearly_subscriptions()

        if not subscriptions:
            if lang == 'ru':
                text = "📅 <b>Годовые подписки</b>\n\n❌ Годовые подписки пока не доступны."
            else:
                text = "📅 <b>Yearly Subscriptions</b>\n\n❌ Yearly subscriptions are not available yet."

            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(
                    text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                    callback_data="back_to_subscriptions"
                )
            ]])
        else:
            if lang == 'ru':
                text = (
                    '<tg-emoji emoji-id="5449867144147776540">📅</tg-emoji> <b>Годовая подписка</b>\n\n'
                    "💡 Выгоднее месячной подписки!"
                )
            else:
                text = (
                    "📅 <b>Yearly Subscription</b>\n\n"
                    "💡 Better value than monthly!"
                )

            keyboard = yearly_subscriptions_keyboard(subscriptions, lang)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error showing yearly subscriptions: {e}")
        await safe_answer_callback(callback, "Error loading yearly subscriptions")

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_sub_"))
@enhanced_rate_limit("callback")
async def show_yearly_subscription_detail(callback: CallbackQuery, state: FSMContext):
    """Show yearly subscription details with price calculation."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')

    try:
        sub_id = int(callback.data.split("_")[-1])

        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription = dict(subscription)

        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        # Check for applied promocode in state
        state_data = await state.get_data()
        yearly_promocode = state_data.get('yearly_promocode')
        yearly_promo_discount = state_data.get('yearly_promo_discount', 0)
        has_promocode = bool(yearly_promocode)

        # Apply promocode discount if exists
        original_cost_rub = cost_info['cost_rub']
        if has_promocode and yearly_promo_discount > 0:
            cost_info['cost_rub'] = original_cost_rub * (1 - yearly_promo_discount / 100)
            if cost_info.get('cost_xtr'):
                cost_info['cost_xtr'] = int(cost_info['cost_xtr'] * (1 - yearly_promo_discount / 100))

        # Store subscription_id in state for promocode handler
        await state.update_data(yearly_sub_id=sub_id)

        name = subscription.get('name_ru') if lang == 'ru' else subscription.get('name_en', subscription.get('name_ru'))
        description = subscription.get('description_ru') if lang == 'ru' else subscription.get('description_en', subscription.get('description_ru'))

        # Format limits
        beats_limit = subscription.get('beats_limit', 0)
        loops_limit = subscription.get('loops_limit', 0)
        beats_display = '♾️' if beats_limit >= 999999 else str(beats_limit)
        loops_display = '♾️' if loops_limit >= 999999 else str(loops_limit)

        if lang == 'ru':
            text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Годовая подписка: {name}\n\n'
            text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
            text += f'💰 {cost_info["cost_rub"]:.0f} ₽\n\n'
            text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:\n'
            text += f'• Биты: {beats_display}\n'
            text += f'• Лупы: {loops_display}\n\n'
            text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:\n\n'
            text += f'{description}'

            if cost_info.get('discount_rub', 0) > 0:
                text += f'\n\n<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Скидка за остаток подписки: -{cost_info["discount_rub"]:.0f} ₽'

            if has_promocode:
                text += f"\n🎟 Промокод <b>{yearly_promocode}</b>: -{yearly_promo_discount}%"
        else:
            text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: {name}\n\n'
            text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
            text += f'💰 ${max(1, int(cost_info["cost_rub"] / 90))} USD\n\n'
            text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:\n'
            text += f'• Beats: {beats_display}\n'
            text += f'• Loops: {loops_display}\n\n'
            text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:\n\n'
            text += f'{description}'

            if has_promocode:
                text += f"\n\n🎟 Promocode <b>{yearly_promocode}</b>: -{yearly_promo_discount}%"

        keyboard = yearly_subscription_detail_keyboard(subscription, cost_info, lang, has_promocode)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error showing yearly subscription detail: {e}")
        await safe_answer_callback(callback, "Error loading subscription")

    await safe_answer_callback(callback)


# =============================================================================
# YEARLY SUBSCRIPTION PROMOCODE HANDLERS
# =============================================================================

@router.callback_query(F.data.startswith("yearly_enter_promo_"))
@enhanced_rate_limit("callback")
async def yearly_enter_promocode(callback: CallbackQuery, state: FSMContext):
    """Handle yearly subscription promocode entry."""
    logging.warning(f"[YEARLY_PROMO] yearly_enter_promocode called, setting state to enter_yearly_promocode")
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')
    sub_id = int(callback.data.split("_")[-1])

    # Store subscription ID in state
    await state.update_data(yearly_sub_id=sub_id)
    await state.set_state(PaymentForm.enter_yearly_promocode)

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
            callback_data=f"yearly_sub_{sub_id}"
        )]
    ])

    await safe_edit_message(
        callback.message,
        "🎟 Введите промокод для годовой подписки:" if lang == 'ru'
        else "🎟 Enter promocode for yearly subscription:",
        reply_markup=keyboard
    )
    await safe_answer_callback(callback)


@router.message(PaymentForm.enter_yearly_promocode)
async def handle_yearly_promocode_input(message: Message, state: FSMContext):
    """Handle yearly subscription promocode input."""
    logging.warning(f"[YEARLY_PROMO] handle_yearly_promocode_input called with message: {message.text}")
    db = await get_database()
    user = await db.get_user(message.from_user.id)

    if not user:
        await message.answer("❌ User not found")
        return

    lang = user.get('lang', 'ru')
    state_data = await state.get_data()
    sub_id = state_data.get('yearly_sub_id')

    if not sub_id:
        await message.answer(
            "❌ Ошибка: подписка не выбрана" if lang == 'ru'
            else "❌ Error: subscription not selected"
        )
        await state.clear()
        return

    if not message.text:
        await message.answer(
            "❌ Промокод не может быть пустым" if lang == 'ru'
            else "❌ Promocode cannot be empty"
        )
        return

    promocode = message.text.strip().upper()

    # Validate promocode
    is_valid, error_message = await db.is_promocode_valid(promocode, user['id'], sub_id)

    if not is_valid:
        await message.answer(f"❌ {error_message}")
        return

    # Get promocode data
    promocode_data = await db.get_promocode(promocode)
    if not promocode_data:
        await message.answer(
            "❌ Ошибка получения данных промокода" if lang == 'ru'
            else "❌ Error getting promocode data"
        )
        return

    # Store promocode in state
    await state.update_data(
        yearly_promocode=promocode,
        yearly_promo_discount=promocode_data['discount_percent'],
        yearly_promo_id=promocode_data['id']
    )
    await state.set_state(None)

    # Get subscription for keyboard
    subscription = await db.fetchrow(
        "SELECT * FROM subscriptions WHERE id = $1",
        sub_id
    )
    subscription = dict(subscription)

    # Calculate new cost with promocode
    cost_info = await db.calculate_yearly_upgrade_cost(
        message.from_user.id,
        sub_id
    )

    original_cost = cost_info['cost_rub']
    discounted_cost = original_cost * (1 - promocode_data['discount_percent'] / 100)
    cost_info['cost_rub'] = discounted_cost

    if cost_info.get('cost_xtr'):
        cost_info['cost_xtr'] = int(cost_info['cost_xtr'] * (1 - promocode_data['discount_percent'] / 100))

    name = subscription.get('name_ru') if lang == 'ru' else subscription.get('name_en', subscription.get('name_ru'))

    if lang == 'ru':
        text = f"✅ <b>Промокод применён!</b>\n\n"
        text += f"📅 Годовая подписка: <b>{name}</b>\n"
        text += f"🎟 Промокод: <b>{promocode}</b> (-{promocode_data['discount_percent']}%)\n\n"
        text += f"💰 Было: <s>{original_cost:.0f} ₽</s>\n"
        text += f"💵 Стало: <b>{discounted_cost:.0f} ₽</b>"
    else:
        text = f"✅ <b>Promocode applied!</b>\n\n"
        text += f"📅 Yearly subscription: <b>{name}</b>\n"
        text += f"🎟 Promocode: <b>{promocode}</b> (-{promocode_data['discount_percent']}%)\n\n"
        text += f"💰 Was: <s>${max(1, int(original_cost / 90))} USD</s>\n"
        text += f"💵 Now: <b>${max(1, int(discounted_cost / 90))} USD</b>"

    keyboard = yearly_subscription_detail_keyboard(subscription, cost_info, lang, has_promocode=True)

    # DEBUG: Log keyboard buttons
    logging.warning(f"[PROMO_KEYBOARD] Created keyboard with buttons:")
    for row in keyboard.inline_keyboard:
        for btn in row:
            logging.warning(f"[PROMO_KEYBOARD]   - {btn.text}: callback_data={btn.callback_data}")

    # Delete user's promocode message to keep chat clean
    try:
        await message.delete()
    except Exception:
        pass

    await message.answer(text, reply_markup=keyboard, parse_mode='HTML')


@router.callback_query(F.data.startswith("yearly_cancel_promo_"))
@enhanced_rate_limit("callback")
async def yearly_cancel_promocode(callback: CallbackQuery, state: FSMContext):
    """Cancel applied yearly subscription promocode."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')
    sub_id = int(callback.data.split("_")[-1])

    # Clear promocode from state
    await state.update_data(
        yearly_promocode=None,
        yearly_promo_discount=0,
        yearly_promo_id=None
    )

    # Get subscription info
    subscription = await db.fetchrow(
        "SELECT * FROM subscriptions WHERE id = $1",
        sub_id
    )
    subscription = dict(subscription)

    cost_info = await db.calculate_yearly_upgrade_cost(
        callback.from_user.id,
        sub_id
    )

    name = subscription.get('name_ru') if lang == 'ru' else subscription.get('name_en', subscription.get('name_ru'))
    description = subscription.get('description_ru') if lang == 'ru' else subscription.get('description_en', subscription.get('description_ru'))

    # Format limits
    beats_limit = subscription.get('beats_limit', 0)
    loops_limit = subscription.get('loops_limit', 0)
    beats_display = '♾️' if beats_limit >= 999999 else str(beats_limit)
    loops_display = '♾️' if loops_limit >= 999999 else str(loops_limit)

    if lang == 'ru':
        text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Годовая подписка: {name}\n\n'
        text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
        text += f'💰 {cost_info["cost_rub"]:.0f} ₽\n\n'
        text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:\n'
        text += f'• Биты: {beats_display}\n'
        text += f'• Лупы: {loops_display}\n\n'
        text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:\n\n'
        text += f'{description}'

        if cost_info.get('discount_rub', 0) > 0:
            text += f'\n\n<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Скидка за остаток подписки: -{cost_info["discount_rub"]:.0f} ₽'

        text += "\n\n❌ Промокод отменён"
    else:
        text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: {name}\n\n'
        text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
        text += f'💰 ${max(1, int(cost_info["cost_rub"] / 90))} USD\n\n'
        text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:\n'
        text += f'• Beats: {beats_display}\n'
        text += f'• Loops: {loops_display}\n\n'
        text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:\n\n'
        text += f'{description}'
        text += "\n\n❌ Promocode cancelled"

    keyboard = yearly_subscription_detail_keyboard(subscription, cost_info, lang, has_promocode=False)

    await safe_edit_message(callback.message, text, reply_markup=keyboard)
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_pay_crypto_"))
@enhanced_rate_limit("callback")
async def yearly_pay_crypto(callback: CallbackQuery, state: FSMContext):
    """Handle yearly subscription CryptoBot payment."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')

    try:
        sub_id = int(callback.data.split("_")[-1])

        # Get subscription info
        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription = dict(subscription)

        # Calculate cost with discount
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        final_price = cost_info['cost_rub']

        # Apply promocode discount if exists
        state_data = await state.get_data()
        yearly_promocode = state_data.get('yearly_promocode')
        yearly_promo_discount = state_data.get('yearly_promo_discount', 0)
        yearly_promo_id = state_data.get('yearly_promo_id')

        if yearly_promocode and yearly_promo_discount > 0:
            final_price = final_price * (1 - yearly_promo_discount / 100)

        if final_price <= 0:
            await safe_answer_callback(callback, "Неверная цена" if lang == 'ru' else "Invalid price")
            return

        # Convert RUB to USDT (approximate rate)
        usdt_amount = round(final_price / 100, 2)
        if usdt_amount < 0.01:
            usdt_amount = 0.01

        # Create CryptoBot invoice
        subscription_name = subscription.get('name_ru', '') or subscription.get('name', '')
        result = await cryptobot_service.create_invoice(
            amount=usdt_amount,
            asset='USDT',
            description=f"Годовая подписка: {subscription_name} (365 дней)",
            user_id=callback.from_user.id,
            subscription_id=sub_id
        )

        if not result:
            logger.error(f"CryptoBot invoice creation failed for yearly subscription")
            await safe_answer_callback(callback, "Ошибка создания счёта" if lang == 'ru' else "Error creating invoice")
            return

        pay_url = result.get('pay_url')
        invoice_id = result.get('invoice_id')

        # Generate order_id with yearly marker
        order_id = f"cb_yearly_{callback.from_user.id}_{sub_id}_{invoice_id}"

        # Build metadata with promocode info
        import json
        metadata = {
            "invoice_id": str(invoice_id),
            "usdt_amount": usdt_amount,
            "is_yearly": True,
            "duration_days": 365,
            "discount_rub": cost_info.get("discount_rub", 0)
        }
        if yearly_promocode:
            metadata["promocode"] = yearly_promocode
            metadata["promocode_discount"] = yearly_promo_discount
            metadata["promocode_id"] = yearly_promo_id

        # Save payment to database with yearly metadata
        await db.execute("""
            INSERT INTO payments (
                user_id, subscription_id, external_payment_id,
                amount_rub, status, payment_method, method, created_at,
                metadata
            ) VALUES ($1, $2, $3, $4, 'pending', 'cryptobot', 'cryptobot', $5, $6::jsonb)
        """, user['id'], sub_id, order_id, final_price, datetime.now(), json.dumps(metadata))

        # Show payment link
        if lang == 'ru':
            message_text = (
                f"💰 <b>Счёт на годовую подписку создан!</b>\n\n"
                f"📦 Подписка: <b>{subscription_name}</b>\n"
                f"⏱ Срок: <b>365 дней</b>\n"
                f"💵 Сумма: <b>${usdt_amount} USDT</b>\n"
                f"(≈ {final_price:.0f} ₽)\n"
            )
            if cost_info.get('discount_rub', 0) > 0:
                message_text += f'<tg-emoji emoji-id="5328150786046175119">🎁</tg-emoji> Скидка за остаток: -{cost_info["discount_rub"]:.0f} ₽\n'
            if yearly_promocode:
                message_text += f"🎟 Промокод {yearly_promocode}: -{yearly_promo_discount}%\n"
            message_text += (
                f"\nНажмите кнопку ниже для оплаты через @CryptoBot\n\n"
                f"⚡ <i>Оплата подтвердится автоматически</i>"
            )
        else:
            message_text = (
                f"💰 <b>Yearly Subscription Invoice Created!</b>\n\n"
                f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription_name}</b>\n'
                f"⏱ Duration: <b>365 days</b>\n"
                f"💵 Amount: <b>${usdt_amount} USDT</b>\n"
            )
            if yearly_promocode:
                message_text += f"🎟 Promocode {yearly_promocode}: -{yearly_promo_discount}%\n"
            message_text += (
                f"\nClick the button below to pay via @CryptoBot\n\n"
                f"⚡ <i>Payment will be confirmed automatically</i>"
            )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить" if lang == 'ru' else "💳 Pay", url=pay_url)],
            [InlineKeyboardButton(text="⬅️ Назад" if lang == 'ru' else "⬅️ Back", callback_data=f"yearly_sub_{sub_id}")]
        ])

        await safe_edit_message(callback.message, message_text, reply_markup=keyboard)

        logger.info(f"CryptoBot yearly invoice created: {invoice_id} for user {callback.from_user.id}, sub {sub_id}")

    except Exception as e:
        logger.error(f"Error processing yearly crypto payment: {e}", exc_info=True)
        await safe_answer_callback(callback, "Payment error")

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_pay_yoomoney_"))
@enhanced_rate_limit("callback")
async def yearly_pay_yoomoney(callback: CallbackQuery, state: FSMContext):
    """Handle yearly subscription YooMoney (card) payment."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')

    try:
        sub_id = int(callback.data.split("_")[-1])

        # Get subscription info
        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription = dict(subscription)

        # Calculate cost with discount
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        final_price = cost_info['cost_rub']

        # Apply promocode discount if exists
        state_data = await state.get_data()
        yearly_promocode = state_data.get('yearly_promocode')
        yearly_promo_discount = state_data.get('yearly_promo_discount', 0)
        yearly_promo_id = state_data.get('yearly_promo_id')

        if yearly_promocode and yearly_promo_discount > 0:
            final_price = final_price * (1 - yearly_promo_discount / 100)

        if final_price <= 0:
            await safe_answer_callback(callback, "Неверная цена" if lang == 'ru' else "Invalid price")
            return

        # Generate unique label for YooMoney (order_id)
        label = f"ym_yearly_{callback.from_user.id}_{sub_id}_{uuid.uuid4().hex[:8]}"

        # Create payment via YooMoney
        subscription_name = subscription.get('name_ru', '') or subscription.get('name', '')
        result = yoomoney_service.create_payment_url(
            amount=final_price,
            label=label,
            payment_type="AC",  # AC = банковская карта
            targets=f"Годовая подписка: {subscription_name} (365 дней)"
        )

        if not result or not result.get('success'):
            logger.error(f"YooMoney payment creation failed for yearly subscription: {result}")
            await safe_answer_callback(callback, "Ошибка создания счёта" if lang == 'ru' else "Error creating invoice")
            return

        pay_url = result.get('pay_url')

        # Build metadata with promocode info
        import json
        metadata = {
            "is_yearly": True,
            "duration_days": 365,
            "discount_rub": cost_info.get("discount_rub", 0)
        }
        if yearly_promocode:
            metadata["promocode"] = yearly_promocode
            metadata["promocode_discount"] = yearly_promo_discount
            metadata["promocode_id"] = yearly_promo_id

        # Save payment to database with yearly metadata
        await db.execute("""
            INSERT INTO payments (
                user_id, subscription_id, external_payment_id,
                amount_rub, status, payment_method, method, created_at,
                metadata
            ) VALUES ($1, $2, $3, $4, 'pending', 'yoomoney', 'yoomoney', $5, $6::jsonb)
        """, user['id'], sub_id, label, final_price, datetime.now(), json.dumps(metadata))

        # Show payment link
        if lang == 'ru':
            message_text = (
                f"💳 <b>Счёт на годовую подписку создан!</b>\n\n"
                f"📦 Подписка: <b>{subscription_name}</b>\n"
                f"⏱ Срок: <b>365 дней</b>\n"
                f"💵 Сумма: <b>{final_price:.0f} ₽</b>\n"
            )
            if cost_info.get('discount_rub', 0) > 0:
                message_text += f'<tg-emoji emoji-id="5328150786046175119">🎁</tg-emoji> Скидка за остаток: -{cost_info["discount_rub"]:.0f} ₽\n'
            if yearly_promocode:
                message_text += f"🎟 Промокод {yearly_promocode}: -{yearly_promo_discount}%\n"
            message_text += (
                f"\nНажмите кнопку ниже для оплаты через ЮMoney\n\n"
                f"⚡ <i>Оплата подтвердится автоматически</i>"
            )
        else:
            message_text = (
                f"💳 <b>Yearly Subscription Invoice Created!</b>\n\n"
                f'<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> Subscription: <b>{subscription_name}</b>\n'
                f"⏱ Duration: <b>365 days</b>\n"
                f"💵 Amount: <b>{final_price:.0f} RUB</b>\n"
            )
            if yearly_promocode:
                message_text += f"🎟 Promocode {yearly_promocode}: -{yearly_promo_discount}%\n"
            message_text += (
                f"\nClick the button below to pay via YooMoney\n\n"
                f"⚡ <i>Payment will be confirmed automatically</i>"
            )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить" if lang == 'ru' else "💳 Pay", url=pay_url)],
            [InlineKeyboardButton(text="⬅️ Назад" if lang == 'ru' else "⬅️ Back", callback_data=f"yearly_sub_{sub_id}")]
        ])

        await safe_edit_message(callback.message, message_text, reply_markup=keyboard)

        logger.info(f"YooMoney yearly invoice created: {label} for user {callback.from_user.id}, sub {sub_id}")

    except Exception as e:
        logger.error(f"Error processing yearly YooMoney payment: {e}", exc_info=True)
        await safe_answer_callback(callback, "Payment error")

    await safe_answer_callback(callback)


# ============================================
# YEARLY ENGLISH PAYMENT HANDLERS
# ============================================

async def _handle_yearly_eng_payment(callback: CallbackQuery, method: str, state: FSMContext):
    """Common handler for yearly English payment methods."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    try:
        sub_id = int(callback.data.split("_")[-1])

        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription = dict(subscription)

        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        # Apply promocode discount if exists
        state_data = await state.get_data()
        yearly_promocode = state_data.get('yearly_promocode')
        yearly_promo_discount = state_data.get('yearly_promo_discount', 0)

        final_price_rub = cost_info['cost_rub']
        if yearly_promocode and yearly_promo_discount > 0:
            final_price_rub = final_price_rub * (1 - yearly_promo_discount / 100)

        # Calculate USD price based on discounted RUB price (~90 RUB per USD)
        usd_price = max(1, int(final_price_rub / 90))

        subscription_name = subscription.get('name_en', '') or subscription.get('name_ru', '')

        # Get payment requisites
        requisites = await db.get_eng_requisites()
        if not requisites:
            requisites = {}

        # Promocode line for messages
        promo_line = f"\n🎟 Promocode {yearly_promocode}: -{yearly_promo_discount}%" if yearly_promocode else ""

        # Format payment text based on method
        if method == "paypal":
            method_info = requisites.get('paypal_email', 'Not configured')
            message_text = f"""📧 <b>PayPal Payment Details:</b>

<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: <b>{subscription_name}</b>
⏱ Duration: <b>365 days</b>

📧 Send to:
<pre>{method_info}</pre>

💰 Amount: <b>${usd_price} USD</b>{promo_line}

<tg-emoji emoji-id="5330366108702615375">💡</tg-emoji> Tap on email to copy
<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> Click 'I've Paid' after payment"""

        elif method == "cashapp":
            method_info = requisites.get('cashapp_username', 'Not configured')
            message_text = f"""💵 <b>CashApp Payment Details:</b>

<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: <b>{subscription_name}</b>
⏱ Duration: <b>365 days</b>

👤 Send to:
<pre>{method_info}</pre>

💰 Amount: <b>${usd_price} USD</b>{promo_line}

<tg-emoji emoji-id="5330366108702615375">💡</tg-emoji> Tap on username to copy
<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> Click 'I've Paid' after payment"""

        elif method == "stripe":
            method_info = requisites.get('stripe_link', 'Not configured')
            message_text = f"""🔗 <b>Stripe Payment Details:</b>

<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: <b>{subscription_name}</b>
⏱ Duration: <b>365 days</b>

🔗 Payment Link:
<pre>{method_info}</pre>

💰 Amount: <b>${usd_price} USD</b>{promo_line}

<tg-emoji emoji-id="5330366108702615375">💡</tg-emoji> Tap on link to copy
<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> Click 'I've Paid' after payment"""

        elif method == "apple_pay":
            method_info = requisites.get('apple_pay_info', 'Not configured')
            message_text = f"""🍎 <b>Apple Pay Payment Details:</b>

<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: <b>{subscription_name}</b>
⏱ Duration: <b>365 days</b>

<pre>{method_info}</pre>

💰 Amount: <b>${usd_price} USD</b>{promo_line}

<tg-emoji emoji-id="5330366108702615375">💡</tg-emoji> Tap to copy
<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> Click 'I've Paid' after payment"""

        else:
            message_text = f"Payment method not supported"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ I've Paid", callback_data=f"yearly_eng_confirm_{method}_{sub_id}")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data=f"yearly_sub_{sub_id}")]
        ])

        await safe_edit_message(callback.message, message_text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error processing yearly {method} payment: {e}", exc_info=True)
        await safe_answer_callback(callback, "Payment error")

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_eng_methods_"))
@enhanced_rate_limit("callback")
async def yearly_eng_methods(callback: CallbackQuery):
    """Show English payment methods selection for yearly subscription."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    try:
        sub_id = int(callback.data.split("_")[-1])

        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        # Get USD price
        usd_prices = {2: 150, 3: 300, 4: 450}
        usd_price = usd_prices.get(sub_id, int(cost_info['cost_rub'] / 90))

        subscription_name = subscription.get('name_en', '') or subscription.get('name_ru', '')

        message_text = f"""💳 <b>Select Payment Method</b>

<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: <b>{subscription_name}</b>
⏱ Duration: <b>365 days</b>
💰 Amount: <b>${usd_price} USD</b>

Choose your preferred payment method:"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 PayPal", callback_data=f"yearly_eng_paypal_{sub_id}")],
            [InlineKeyboardButton(text="💵 CashApp", callback_data=f"yearly_eng_cashapp_{sub_id}")],
            [InlineKeyboardButton(text="🔗 Stripe", callback_data=f"yearly_eng_stripe_{sub_id}")],
            [InlineKeyboardButton(text="🍎 Apple Pay", callback_data=f"yearly_eng_apple_pay_{sub_id}")],
            [InlineKeyboardButton(text="⬅️ Back", callback_data=f"yearly_sub_{sub_id}")]
        ])

        await safe_edit_message(callback.message, message_text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error showing yearly eng methods: {e}", exc_info=True)
        await safe_answer_callback(callback, "Error")

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_eng_paypal_"))
@enhanced_rate_limit("callback")
async def yearly_eng_paypal(callback: CallbackQuery, state: FSMContext):
    """Handle yearly PayPal payment."""
    await _handle_yearly_eng_payment(callback, "paypal", state)


@router.callback_query(F.data.startswith("yearly_eng_cashapp_"))
@enhanced_rate_limit("callback")
async def yearly_eng_cashapp(callback: CallbackQuery, state: FSMContext):
    """Handle yearly CashApp payment."""
    await _handle_yearly_eng_payment(callback, "cashapp", state)


@router.callback_query(F.data.startswith("yearly_eng_stripe_"))
@enhanced_rate_limit("callback")
async def yearly_eng_stripe(callback: CallbackQuery, state: FSMContext):
    """Handle yearly Stripe payment."""
    await _handle_yearly_eng_payment(callback, "stripe", state)


@router.callback_query(F.data.startswith("yearly_eng_apple_pay_"))
@enhanced_rate_limit("callback")
async def yearly_eng_apple_pay(callback: CallbackQuery, state: FSMContext):
    """Handle yearly Apple Pay payment."""
    await _handle_yearly_eng_payment(callback, "apple_pay", state)


@router.callback_query(F.data.startswith("yearly_eng_confirm_"))
@enhanced_rate_limit("callback")
async def yearly_eng_confirm_payment(callback: CallbackQuery):
    """Handle yearly English payment confirmation (screenshot required)."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    try:
        # Parse callback: yearly_eng_confirm_{method}_{sub_id}
        parts = callback.data.replace("yearly_eng_confirm_", "").rsplit("_", 1)
        method = parts[0]
        sub_id = int(parts[1])

        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription_name = subscription.get('name_en', '') or subscription.get('name_ru', '')

        message_text = f"""📸 <b>Please send payment screenshot</b>

To confirm your yearly <b>{subscription_name}</b> subscription payment, please send a screenshot of your {method.replace('_', ' ').title()} payment.

Our admin will verify and activate your subscription within 24 hours.

⏱ Duration: <b>365 days</b>"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Back", callback_data=f"yearly_sub_{sub_id}")]
        ])

        await safe_edit_message(callback.message, message_text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error processing yearly eng confirm: {e}", exc_info=True)
        await safe_answer_callback(callback, "Error")

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_pay_rub_"))
@enhanced_rate_limit("callback")
async def yearly_pay_rub(callback: CallbackQuery):
    """Handle yearly subscription RUB payment."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    lang = user.get('lang', 'ru') if user else 'ru'

    try:
        sub_id = int(callback.data.split("_")[-1])

        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        if lang == 'ru':
            text = (
                f"💳 <b>Оплата годовой подписки</b>\n\n"
                f"Сумма: {cost_info['cost_rub']:.0f} ₽\n\n"
                f"Для оплаты свяжитесь с администратором.\n"
                f"После оплаты подписка будет активирована."
            )
        else:
            text = (
                f"💳 <b>Yearly Subscription Payment</b>\n\n"
                f"Amount: {cost_info['cost_rub']:.0f} RUB\n\n"
                f"Contact administrator for payment.\n"
                f"Subscription will be activated after payment."
            )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data=f"yearly_sub_{sub_id}"
            )
        ]])

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error processing yearly payment: {e}")
        await safe_answer_callback(callback, "Payment error")

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_pay_xtr_"))
@enhanced_rate_limit("callback")
async def yearly_pay_xtr(callback: CallbackQuery, state: FSMContext):
    """Handle yearly subscription Stars payment - create invoice."""
    from aiogram.types import LabeledPrice

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')

    try:
        sub_id = int(callback.data.split("_")[-1])

        # Get subscription info
        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription = dict(subscription)

        # Calculate price with remaining days discount
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        # Price already includes discount for remaining subscription days
        price_xtr = cost_info.get('cost_xtr', 0)

        if not price_xtr or price_xtr <= 0:
            error_msg = "❌ Цена в звёздах не установлена!" if lang == 'ru' else "❌ Stars price not set!"
            await safe_answer_callback(callback, error_msg)
            return

        # Check for promocode discount from state
        state_data = await state.get_data()
        yearly_promo_discount = state_data.get('yearly_promo_discount', 0)
        yearly_promocode = state_data.get('yearly_promocode', '')
        yearly_promo_id = state_data.get('yearly_promo_id')

        # Apply promocode discount on top of remaining days discount
        original_price_xtr = price_xtr
        if yearly_promo_discount > 0:
            price_xtr = int(price_xtr * (1 - yearly_promo_discount / 100))
            if price_xtr < 1:
                price_xtr = 1  # Minimum 1 star
            logger.info(f"Yearly Stars promocode applied: {yearly_promocode} ({yearly_promo_discount}%), {original_price_xtr} -> {price_xtr} XTR")

        # Create invoice
        name = subscription.get('name_ru') if lang == 'ru' else subscription.get('name_en', subscription.get('name_ru'))

        if lang == 'ru':
            title = f"Годовая подписка {name}"
            if yearly_promo_discount > 0:
                description = f"Оплата годовой подписки {name} (365 дней) звёздами Telegram\n🎟 Промокод: {yearly_promocode} (-{yearly_promo_discount}%)"
            else:
                description = f"Оплата годовой подписки {name} (365 дней) звёздами Telegram"
        else:
            title = f"Yearly {name} Subscription"
            if yearly_promo_discount > 0:
                description = f"Payment for yearly {name} subscription (365 days) with Telegram Stars\n🎟 Promocode: {yearly_promocode} (-{yearly_promo_discount}%)"
            else:
                description = f"Payment for yearly {name} subscription (365 days) with Telegram Stars"

        # Build payload with promocode info if applied
        if yearly_promo_id:
            payload = f"stars_yearly_{sub_id}_{user['id']}_promo_{yearly_promo_id}"
        else:
            payload = f"stars_yearly_{sub_id}_{user['id']}"

        # Send invoice
        invoice = await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=title,
            description=description,
            payload=payload,
            provider_token="",  # Empty for Telegram Stars
            currency="XTR",
            prices=[LabeledPrice(label="Yearly Subscription", amount=price_xtr)],
            start_parameter=f"stars_yearly_{sub_id}",
            is_flexible=False
        )

        # Store invoice message ID for deletion on back
        await state.update_data(yearly_invoice_message_id=invoice.message_id)

        # Show confirmation message with back button that will delete invoice
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data=f"yearly_back_from_invoice_{sub_id}"
            )
        ]])

        confirm_text = "💳 Инвойс создан! Оплатите его в Telegram." if lang == 'ru' else "💳 Invoice created! Please pay it in Telegram."
        await safe_edit_message(callback.message, confirm_text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error creating yearly Stars invoice: {e}")
        error_text = str(e).lower()
        if "payment request" in error_text or "already" in error_text:
            msg = "❌ У вас уже есть незавершённый платёж." if lang == 'ru' else "❌ You have a pending payment."
        else:
            msg = "❌ Ошибка создания инвойса!" if lang == 'ru' else "❌ Error creating invoice!"
        await safe_answer_callback(callback, msg)

    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("yearly_back_from_invoice_"))
@enhanced_rate_limit("callback")
async def yearly_back_from_invoice(callback: CallbackQuery, state: FSMContext):
    """Handle back from yearly invoice - delete invoice and return to subscription detail."""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "User not found")
        return

    lang = user.get('lang', 'ru')

    # Get stored invoice message ID
    data = await state.get_data()
    invoice_message_id = data.get('yearly_invoice_message_id')

    # Delete invoice message if exists
    if invoice_message_id:
        try:
            await callback.bot.delete_message(
                chat_id=callback.from_user.id,
                message_id=invoice_message_id
            )
        except Exception as e:
            logger.debug(f"Could not delete invoice message: {e}")

        # Clear from state
        await state.update_data(yearly_invoice_message_id=None)

    # Extract subscription ID
    sub_id = int(callback.data.split("_")[-1])

    try:
        # Get subscription info
        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await safe_answer_callback(callback, "Subscription not found")
            return

        subscription = dict(subscription)

        # Calculate upgrade cost
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await safe_answer_callback(callback, cost_info.get('message', 'Error'))
            return

        name = subscription.get('name_ru') if lang == 'ru' else subscription.get('name_en', subscription.get('name_ru'))
        description = subscription.get('description_ru') if lang == 'ru' else subscription.get('description_en', subscription.get('description_ru'))

        # Format limits
        beats_limit = subscription.get('beats_limit', 0)
        loops_limit = subscription.get('loops_limit', 0)
        beats_display = '♾️' if beats_limit >= 999999 else str(beats_limit)
        loops_display = '♾️' if loops_limit >= 999999 else str(loops_limit)

        if lang == 'ru':
            text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Годовая подписка: {name}\n\n'
            text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
            text += f'💰 {cost_info["cost_rub"]:.0f} ₽\n\n'
            text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:\n'
            text += f'• Биты: {beats_display}\n'
            text += f'• Лупы: {loops_display}\n\n'
            text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:\n\n'
            text += f'{description}'

            if cost_info.get('discount_rub', 0) > 0:
                text += f'\n\n<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Скидка за остаток подписки: -{cost_info["discount_rub"]:.0f} ₽'
        else:
            text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: {name}\n\n'
            text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
            text += f'💰 ${max(1, int(cost_info["cost_rub"] / 90))} USD\n\n'
            text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:\n'
            text += f'• Beats: {beats_display}\n'
            text += f'• Loops: {loops_display}\n\n'
            text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:\n\n'
            text += f'{description}'

            if cost_info.get('discount_rub', 0) > 0:
                text += f'\n\n<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Discount for remaining days: -{cost_info["discount_rub"]:.0f} RUB'

        keyboard = yearly_subscription_detail_keyboard(subscription, cost_info, lang)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error returning to yearly subscription detail: {e}")
        await safe_answer_callback(callback, "Error")

    await safe_answer_callback(callback)