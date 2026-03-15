# РЕКОМЕНДАЦИИ ПО ПРОИЗВОДИТЕЛЬНОСТИ:
# 1. Используйте asyncio.gather() для параллельных операций
# 2. Кэшируйте часто используемые данные
# 3. Избегайте блокирующих операций в асинхронном коде
# 4. Используйте connection pooling для БД
# 5. Оптимизируйте запросы к БД с помощью индексов
import logging
from enhanced_error_handler import handle_errors

logger = logging.getLogger(__name__)

from aiogram import Router, F
from aiogram.filters import Command
from callback_utils import safe_answer_callback, safe_edit_message_text, safe_edit_message_reply_markup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import asyncio
from database_init import get_database
from input_validation import InputValidator, validate_input
from src.services.bot_metrics import metrics
from src.keyboards.inline_keyboards import (
    main_menu_keyboard, 
    language_keyboard,
    agreement_keyboard,
    continue_keyboard
)
from texts import get_text, Texts, format_text
from utils import safe_send_message, safe_edit_message
from forms import SendFileForm, SettingsForm, PaymentForm, AdminForm, RegistrationForm
from chat_history_manager import track_chat_history
from security_validator import SecurityValidator
# from security_fixes import SecurityFixer  # Временно отключено
from secure_handlers import SecureHandlers
from src.services.photo_cache_service import photo_cache
from src.services.menu_service import menu_service  # CIRCULAR DEPENDENCY FIX: Moved to top-level
import asyncio
from src.utils.referral_utils import decode_referral_code, validate_referral_code
from config import config

router = Router()


# ===== CHANNEL SUBSCRIPTION CHECK =====

def extract_channel_for_check(channel_entry: str) -> tuple:
    """
    Extract channel username/ID for API check from channel entry.

    Args:
        channel_entry: Can be "@username", "url|display_name|@check_channel", or "url|display_name"

    Returns:
        tuple: (channel_to_check, original_entry)
            - channel_to_check: The @username or ID to use for API check
            - original_entry: The original entry to return if not subscribed
    """
    if '|' in channel_entry:
        parts = channel_entry.split('|')
        # Check if there's a third part with @channel for checking
        if len(parts) >= 3 and parts[2].strip().startswith('@'):
            return parts[2].strip(), channel_entry
        # Otherwise use the display name if it starts with @
        elif len(parts) >= 2 and parts[1].strip().startswith('@'):
            return parts[1].strip(), channel_entry
        # Fallback - can't check this channel
        return None, channel_entry
    else:
        return channel_entry, channel_entry


async def check_channel_subscription(bot, user_id: int, channels: list = None) -> tuple:
    """
    Check if user is subscribed to all required channels.

    Args:
        bot: Bot instance
        user_id: Telegram user ID
        channels: List of channel entries. Each entry can be:
            - "@username" - regular channel
            - "url|@username" - custom URL, check @username
            - "url|Display Name|@username" - custom URL with display, check @username

    Returns:
        tuple: (is_subscribed: bool, missing_channels: list)
    """
    if channels is None:
        # Fallback to config for backward compatibility
        channels = [config.REQUIRED_CHANNEL] if config.REQUIRED_CHANNEL else []

    if not channels:
        return True, []

    missing_channels = []

    for channel_entry in channels:
        channel_to_check, original_entry = extract_channel_for_check(channel_entry)

        if channel_to_check is None:
            # Can't check this channel, skip it
            logger.warning(f"Cannot check channel subscription for entry: {channel_entry}")
            continue

        try:
            member = await bot.get_chat_member(
                chat_id=channel_to_check,
                user_id=user_id
            )
            # User is subscribed if they are creator, admin, or member
            if member.status not in ['creator', 'administrator', 'member']:
                missing_channels.append(original_entry)
        except Exception as e:
            logger.warning(f"Failed to check channel subscription for user {user_id} in {channel_to_check}: {e}")
            # If check fails, assume not subscribed
            missing_channels.append(original_entry)

    return len(missing_channels) == 0, missing_channels


async def channel_subscription_keyboard(lang: str = 'ru', channels: list = None) -> InlineKeyboardMarkup:
    """
    Create keyboard for channel subscription prompt.

    Args:
        lang: User language
        channels: List of channel entries. Each entry can be:
            - "@username" - regular channel
            - "https://t.me/...|Display Name" - custom URL with display name

    Returns:
        InlineKeyboardMarkup with subscribe buttons
    """
    if channels is None:
        channels = [config.REQUIRED_CHANNEL] if config.REQUIRED_CHANNEL else []

    buttons = []

    # Add subscribe button for each channel
    for channel in channels:
        # Check if it's a custom URL format: "url|display_name"
        if '|' in channel:
            parts = channel.split('|', 1)
            channel_url = parts[0].strip()
            display_name = parts[1].strip() if len(parts) > 1 else channel_url
        elif channel.startswith('http'):
            # Full URL without display name
            channel_url = channel
            display_name = channel
        else:
            # Regular @username format
            channel_name = channel.replace('@', '') if channel.startswith('@') else channel
            channel_url = f"https://t.me/{channel_name}"
            display_name = f"@{channel_name}" if not channel.startswith('-') else channel

        buttons.append([InlineKeyboardButton(
            text=f"📢 {display_name}",
            url=channel_url
        )])

    # Add check subscription button
    check_text = "✅ Проверить подписку" if lang == 'ru' else "✅ Check subscription"
    buttons.append([InlineKeyboardButton(text=check_text, callback_data="check_channel_subscription")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


# Helper function to show main menu (replaces direct handler call)
async def handle_main_menu_button(callback: CallbackQuery, state: FSMContext):
    """Navigate to main menu - helper function for internal use"""
    await state.clear()

    # menu_service imported at top level
    db = await get_database()
    user = await db.get_user(callback.from_user.id, force_refresh=True)
    lang = user.get('lang', 'ru') if user else 'ru'

    # Передаём user для избежания дублирующего запроса get_user
    menu_data = await menu_service.build_main_menu_data(callback.from_user.id, lang, force_refresh=True, user=user)

    if not menu_data:
        await callback.message.answer("❌ Ошибка загрузки меню. Попробуйте позже.")
        return

    sent_message = await photo_cache.send_or_edit_photo(
        callback_or_message=callback,
        file_path=photo_cache.MAIN_MENU_PHOTO,
        caption=menu_data['text'],
        reply_markup=menu_data['keyboard'],
        parse_mode='HTML',
        force_new=False  # Редактируем существующее сообщение
    )

    if not sent_message:
        await callback.bot.send_message(
            chat_id=callback.message.chat.id,
            text=menu_data['text'],
            reply_markup=menu_data['keyboard'],
            parse_mode='HTML'
        )

    await safe_answer_callback(callback)

# CIRCULAR DEPENDENCY FIX: Cache utilities moved to src/utils/cache_utils.py
# Re-export for backward compatibility (other modules import from here)
from src.utils.cache_utils import (
    clear_user_cache,
    invalidate_user_data,
    get_cached_user_data,
    _CacheAccessor
)


async def show_start_button(message: Message, state: FSMContext = None):
    """Show language selection immediately for new users"""
    # Skip the start button and go directly to language selection
    if state:
        await state.set_state(RegistrationForm.language)
    await show_language_selection(message)

async def show_language_selection(message: Message):
    """Show language selection for new users"""
    await message.answer(
        get_text(Texts.LANGUAGE_SELECTION, 'ru'),
        reply_markup=language_keyboard()
    )


async def show_agreement(message: Message, lang: str):
    """Show user agreement"""
    await message.answer(
        get_text(Texts.AGREEMENT, lang),
        reply_markup=agreement_keyboard(lang)
    )


async def show_nickname_request(message: Message, lang: str):
    """Show nickname request after agreement acceptance"""
    await message.answer(get_text(Texts.NICKNAME_REQUEST, lang))


# Handler for start registration button (deprecated - we now go directly to language selection)
# @router.callback_query(F.data == "start_registration")
# async def handle_start_registration(callback: CallbackQuery, state: FSMContext):
#     """Handle start registration button click"""
#     await safe_answer_callback(callback)
#     # Show language selection
#     await show_language_selection(callback.message)

# Handler for language selection during registration (ONLY for new users without agreement)
@router.callback_query(F.data.in_(["lang_ru", "lang_en"]), RegistrationForm.language)
async def handle_registration_language_selection(callback: CallbackQuery, state: FSMContext):
    """Handle language selection during registration (only for NEW users in registration state)"""
    await safe_answer_callback(callback)

    # New user registration - save language and show agreement
    lang = 'ru' if callback.data == 'lang_ru' else 'en'
    await state.update_data(lang=lang)
    await state.set_state(RegistrationForm.agreement)

    # Show agreement
    await show_agreement(callback.message, lang)


@router.callback_query(F.data == "accept_agreement")
async def handle_agreement_acceptance(callback: CallbackQuery, state: FSMContext):
    """Handle agreement acceptance - create user and go to main menu"""
    from bot_settings import REFERRAL_DISCOUNT_PERCENT, REFERRAL_DISCOUNT_DAYS

    await safe_answer_callback(callback)

    data = await state.get_data()
    lang = data.get('lang', 'ru')
    referral_code = data.get('referral_code')

    # Get Telegram username or use default
    telegram_username = callback.from_user.username or f"user_{callback.from_user.id}"
    telegram_id = callback.from_user.id

    # ========== ОБРАБОТКА РЕФЕРЕРА ==========
    referred_by_user_id = None
    db = await get_database()

    if referral_code:
        referrer_telegram_id = decode_referral_code(referral_code)
        if referrer_telegram_id:
            if referrer_telegram_id == telegram_id:
                logger.warning(f"🎁 [REFERRAL] New user {telegram_id} attempted to use their own referral code - ignored")
            else:
                referrer = await db.get_user(referrer_telegram_id)
                if referrer and 'id' in referrer:
                    referred_by_user_id = referrer['telegram_id']
                    logger.info(f"🎁 [REFERRAL] User {telegram_id} referred by telegram_id={referrer['telegram_id']}")
                else:
                    logger.warning(f"🎁 [REFERRAL] Referrer not found: telegram_id={referrer_telegram_id}")
        else:
            logger.warning(f"🎁 [REFERRAL] Failed to decode referral code: {referral_code}")

    # Create user in database with Telegram username as nickname
    user_id = await db.create_user_if_not_exists(
        telegram_id=telegram_id,
        username=callback.from_user.username or "",
        nickname=telegram_username,
        lang=lang,
        referred_by_user_id=referred_by_user_id
    )

    if not user_id:
        await callback.message.answer("❌ Ошибка создания пользователя!")
        await state.clear()
        return

    # Accept agreement
    await db.accept_agreement(user_id, lang)

    # Track new user registration in metrics
    metrics.track_new_user()
    logger.info(f"📊 [METRICS] New user registered: {telegram_id}")

    # Clear all caches to ensure fresh data is loaded
    await clear_user_cache(telegram_id)
    try:
        # Используем унифицированную систему кеширования
        await _CacheAccessor.invalidate_user_data(telegram_id)
    except Exception as e:
        logger.warning(f"Could not invalidate Redis cache: {e}")

    logger.debug(f"User {telegram_id} registered successfully")

    # Уведомление о реферальной скидке
    if referred_by_user_id:
        discount_message = (
            f"🎁 <b>Поздравляем!</b>\n\n"
            f"Вы были приглашены и получаете <b>скидку {REFERRAL_DISCOUNT_PERCENT}%</b> на первую подписку!\n\n"
            f"⏰ Скидка действует {REFERRAL_DISCOUNT_DAYS} дней."
            if lang == 'ru' else
            f"🎁 <b>Congratulations!</b>\n\n"
            f"You were invited and get a <b>{REFERRAL_DISCOUNT_PERCENT}% discount</b> on your first subscription!\n\n"
            f"⏰ Discount valid for {REFERRAL_DISCOUNT_DAYS} days."
        )
        await callback.message.answer(discount_message, parse_mode="HTML")

    # ===== CHECK CHANNEL SUBSCRIPTION =====
    # Check if subscription requirement is enabled in settings
    is_sub_required = await db.is_channel_subscription_required()

    if is_sub_required:
        # Get required channels from database
        required_channels = await db.get_required_channels()

        if required_channels:
            is_subscribed, missing_channels = await check_channel_subscription(
                callback.bot, telegram_id, required_channels
            )

            if not is_subscribed:
                # User not subscribed to all channels - show subscription prompt
                logger.info(f"User {telegram_id} not subscribed to channels: {missing_channels}, showing subscription prompt")

                if lang == 'ru':
                    text = (
                        "📢 <b>Перед началом работы</b>\n\n"
                        "Подпишитесь на каналы ниже, чтобы продолжить."
                    )
                else:
                    text = (
                        "📢 <b>Before you start</b>\n\n"
                        "Please subscribe to the channels below to continue."
                    )

                await callback.message.answer(
                    text,
                    reply_markup=await channel_subscription_keyboard(lang, missing_channels),
                    parse_mode="HTML"
                )

                # Set state to wait for subscription check
                await state.set_state(RegistrationForm.channel_subscription)
                await state.update_data(lang=lang, required_channels=required_channels)
                return

            # User is subscribed - show main menu
            logger.info(f"User {telegram_id} subscribed to all required channels")

    await show_main_menu(callback.message, lang, force_refresh=True, telegram_id=telegram_id)
    await state.clear()


@router.callback_query(F.data == "check_channel_subscription")
async def handle_check_channel_subscription(callback: CallbackQuery, state: FSMContext):
    """Handle check channel subscription button"""
    await safe_answer_callback(callback)

    telegram_id = callback.from_user.id
    data = await state.get_data()
    lang = data.get('lang', 'ru')

    # Get required channels from state or database
    db = await get_database()
    required_channels = data.get('required_channels') or await db.get_required_channels()

    # Check subscription
    is_subscribed, missing_channels = await check_channel_subscription(
        callback.bot, telegram_id, required_channels
    )

    if is_subscribed:
        # User subscribed - show success and main menu
        logger.info(f"User {telegram_id} confirmed subscription to all channels")

        if lang == 'ru':
            await callback.message.edit_text(
                "✅ <b>Спасибо за подписку!</b>\n\nДобро пожаловать!",
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                "✅ <b>Thanks for subscribing!</b>\n\nWelcome!",
                parse_mode="HTML"
            )

        # Short delay before showing main menu
        await asyncio.sleep(1)

        await show_main_menu(callback.message, lang, force_refresh=True, telegram_id=telegram_id)
        await state.clear()
    else:
        # User still not subscribed - show message with OK button
        logger.info(f"User {telegram_id} still not subscribed to channels: {missing_channels}")

        # Store missing channels for retry
        await state.update_data(required_channels=required_channels)

        ok_keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="OK", callback_data="back_to_subscription_prompt")]])
        if lang == "ru":
            await callback.message.edit_text(
                "❌ Вы не подписаны на все каналы.",
                reply_markup=ok_keyboard,
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                "❌ You are not subscribed to all channels.",
                reply_markup=ok_keyboard,
                parse_mode="HTML"
            )


@router.callback_query(F.data == "back_to_subscription_prompt")
async def handle_back_to_subscription_prompt(callback: CallbackQuery, state: FSMContext):
    """Handle OK button - go back to subscription prompt"""
    await safe_answer_callback(callback)
    data = await state.get_data()
    lang = data.get("lang", "ru")

    # Get required channels from state or database
    db = await get_database()
    required_channels = data.get('required_channels') or await db.get_required_channels()

    if lang == "ru":
        text = (
            "📢 <b>Перед началом работы</b>\n\n"
            "Подпишитесь на каналы ниже, чтобы продолжить."
        )
    else:
        text = (
            "📢 <b>Before you start</b>\n\n"
            "Please subscribe to the channels below to continue."
        )

    await callback.message.edit_text(
        text,
        reply_markup=await channel_subscription_keyboard(lang, required_channels),
        parse_mode="HTML"
    )

# DEPRECATED: Nickname input is no longer required - using Telegram username instead
# @router.message(RegistrationForm.waiting_nickname)
# async def handle_nickname_input(message: Message, state: FSMContext):
#     """Handle nickname input with enhanced security validation"""
#     # Проверяем rate limiting для регистрации
#     # from enhanced_rate_limiter import check_rate_limit, RateLimitType
#     allowed, error_message = await check_rate_limit(
#         message.from_user.id,
#         RateLimitType.REGISTRATION,
#         "nickname_input"
#     )
#
#     if not allowed:
#         await message.answer(f"⚠️ {error_message}")
#         return
#
#     # Input validation using InputValidator
#     validated_nickname = InputValidator.validate_nickname(message.text)
#
#     if not validated_nickname:
#         data = await state.get_data()
#         lang = data.get('lang', 'ru')
#         error_msg = "❌ Недопустимый никнейм. Используйте только буквы, цифры и символы _.-" if lang == 'ru' else "❌ Invalid nickname. Use only letters, numbers and _.- symbols"
#         await message.answer(error_msg)
#         return
#
#     # Additional validation with SecurityValidator for enhanced checks
#     validator = SecurityValidator()
#
#     # Санитизируем ввод
#     sanitized_nickname = validator.secure_sanitize(validated_nickname, max_length=50)
#
#     # Валидируем никнейм с усиленными проверками
#     is_valid, error_message = validator.validate_nickname(sanitized_nickname)
#
#     if not is_valid:
#         # Логируем попытку ввода недопустимого никнейма
#         from security_validator import SecurityValidator
#         SecurityValidator.log_security_event(
#             "INVALID_NICKNAME_ATTEMPT",
#             message.from_user.id,
#             f"Attempted nickname: {message.text[:100]}, Error: {error_message}"
#         )
#
#         await message.answer(f"❌ {error_message}")
#         return
#
#     nickname = sanitized_nickname
#
#     data = await state.get_data()
#     lang = data.get('lang', 'ru')
#
#     # Check if nickname is available
#     db = await get_database()
#     is_available = await db.is_nickname_available(nickname)
#
#     if not is_available:
#         # Nickname is taken, ask for another one
#         await message.answer(get_text(Texts.NICKNAME_TAKEN, lang))
#         return
#
#     # Nickname is available, store it and show success message
#     await state.update_data(nickname=nickname)
#
#     # Show success message with continue button
#     await message.answer(
#         get_text(Texts.NICKNAME_SAVED_SUCCESS, lang),
#         reply_markup=continue_keyboard(lang)
#     )
#
#     # Set state for continue button
#     await state.set_state(RegistrationForm.waiting_continue)


# DEPRECATED: Continue button is no longer needed - direct transition after agreement
# @router.callback_query(F.data == "continue_to_main")
# async def handle_continue_to_main(callback: CallbackQuery, state: FSMContext):
#     """Handle continue button to create user and show main menu"""
#     await safe_answer_callback(callback)
#
#     data = await state.get_data()
#     lang = data.get('lang', 'ru')
#     nickname = data.get('nickname', '')
#
#     logger.debug(f"handle_continue_to_main called for user {callback.from_user.id}")
#     logger.debug(f"State data: {data}")
#     logger.debug(f"Nickname: '{nickname}', Lang: '{lang}'")
#
#     if not nickname:
#         logger.error(f"Error: No nickname found in state data for user {callback.from_user.id}")
#         await callback.message.answer("❌ Ошибка: никнейм не найден!")
#         await state.clear()
#         return
#
#     # Check if user already exists
#     db = await get_database()
#     existing_user = await db.get_user(callback.from_user.id)
#
#     if existing_user:
#         # User already exists, just accept agreement and show main menu
#         await db.accept_agreement(existing_user['id'], lang)
#         # Clear all caches to ensure fresh data is loaded
#         await clear_user_cache(callback.from_user.id)
#         try:
#             # Используем унифицированную систему кеширования
#             await _CacheAccessor.invalidate_user_data(callback.from_user.id)
#         except Exception as e:
#             logger.warning(f"Could not invalidate Redis cache: {e}")
#
#         # Wait a moment to ensure database operations are committed
#         import asyncio
#         await asyncio.sleep(0.1)
#
#         logger.debug(f"About to call show_main_menu for existing user {callback.from_user.id}")
#         await show_main_menu(callback.message, lang, force_refresh=True, telegram_id=callback.from_user.id)
#         await state.clear()
#     else:
#         # Create new user
#         user_id = await db.create_user_if_not_exists(
#             telegram_id=callback.from_user.id,
#             username=callback.from_user.username or '',
#             nickname=nickname,
#             lang=lang
#         )
#
#         if user_id:
#             logger.debug(f"Created user with ID {user_id}, nickname='{nickname}', lang='{lang}'")
#
#             # Accept agreement
#             await db.accept_agreement(user_id, lang)
#
#             # Clear all caches to ensure fresh data is loaded with new nickname and language
#             await clear_user_cache(callback.from_user.id)
#             try:
#                 # Используем унифицированную систему кеширования
#                 await _CacheAccessor.invalidate_user_data(callback.from_user.id)
#             except Exception as e:
#                 logger.warning(f"Could not invalidate Redis cache: {e}")
#
#             # Wait a moment to ensure database operations are committed
#             import asyncio
#             await asyncio.sleep(0.1)
#
#             # Show main menu with force refresh to ensure fresh data is loaded
#             logger.debug(f"About to call show_main_menu for user {callback.from_user.id}")
#             await show_main_menu(callback.message, lang, force_refresh=True, telegram_id=callback.from_user.id)
#             await state.clear()
#         else:
#             await callback.message.answer("❌ Ошибка при создании пользователя!")
#             await state.clear()


from enhanced_rate_limiter import enhanced_rate_limit
import time
import hashlib

# Множество для хранения обработанных сообщений (по хэшу)
# Используется для гарантии что каждое сообщение обрабатывается только один раз
_processed_messages = set()
_processed_messages_timestamps = {}
_start_lock = asyncio.Lock()  # Блокировка для атомарной проверки дубликатов

def _get_message_hash(message: Message) -> str:
    """Создает уникальный хэш для сообщения"""
    unique_string = f"{message.from_user.id}:{message.message_id}:{message.date}"
    return hashlib.md5(unique_string.encode()).hexdigest()

@router.message(Command("start"))
# @enhanced_rate_limit("command")  # ВРЕМЕННО ОТКЛЮЧЕН для отладки дубликатов
async def handle_start_command(message: Message, state: FSMContext):
    """Handle /start command with registration flow and referral code processing"""
    import time
    start_time = time.time()
    user_id = message.from_user.id
    message_id = message.message_id
    current_time = time.time()

    logger.info(f"⏱️ [START] Command received at {current_time:.3f}")

    # Создаем уникальный хэш для сообщения
    message_hash = _get_message_hash(message)

    # Используем блокировку для атомарной проверки и добавления
    async with _start_lock:
        # Проверяем, обрабатывалось ли это сообщение
        if message_hash in _processed_messages:
            logger.debug(f"🔇 Skipping duplicate /start (already processed): user_id={user_id}, message_id={message_id}, hash={message_hash[:8]}")
            return

        # Добавляем хэш в обработанные (внутри блокировки для гарантии атомарности)
        _processed_messages.add(message_hash)
        _processed_messages_timestamps[message_hash] = current_time

        # Очищаем старые хэши (старше 60 секунд) ВНУТРИ LOCK для предотвращения race condition
        if len(_processed_messages) > 100:  # Очистка только если накопилось много записей
            hashes_to_remove = []
            for hash_key, timestamp in _processed_messages_timestamps.items():
                if current_time - timestamp > 60:
                    hashes_to_remove.append(hash_key)

            for hash_key in hashes_to_remove:
                _processed_messages.discard(hash_key)
                _processed_messages_timestamps.pop(hash_key, None)

            if hashes_to_remove:
                logger.debug(f"🧹 Cleaned {len(hashes_to_remove)} old message hashes")

    await state.clear()
    logger.info(f"⏱️ [START] State cleared after {(time.time() - start_time)*1000:.0f}ms")

    # ========== ОБРАБОТКА РЕФЕРАЛЬНОГО КОДА ==========
    referral_code = None
    if message.text and len(message.text.split()) > 1:
        potential_code = message.text.split()[1]
        if potential_code.startswith("REF"):
            is_valid, error_message = validate_referral_code(potential_code, user_id)
            if is_valid:
                referral_code = potential_code
                logger.info(f"🎁 [REFERRAL] Valid referral code detected: {referral_code} for user {user_id}")
            else:
                logger.warning(f"🎁 [REFERRAL] Invalid referral code: {potential_code} - {error_message}")
    if referral_code:
        await state.update_data(referral_code=referral_code)

    db = await get_database()
    logger.info(f"⏱️ [START] DB connection after {(time.time() - start_time)*1000:.0f}ms")

    user = await db.get_user(message.from_user.id)
    logger.info(f"⏱️ [START] User fetched after {(time.time() - start_time)*1000:.0f}ms")

    logger.debug(f"🔍 User data for {message.from_user.id}: {user}")

    if not user or 'id' not in user:
        # New user - show start button
        logger.info(f"⏱️ [START] New user detected after {(time.time() - start_time)*1000:.0f}ms")
        await show_start_button(message, state)
        logger.info(f"⏱️ [START] Total time: {(time.time() - start_time)*1000:.0f}ms")
    else:
        # Existing user - check if agreement accepted
        has_agreement = await db.has_accepted_agreement(user['id'])
        logger.info(f"⏱️ [START] Agreement checked after {(time.time() - start_time)*1000:.0f}ms")

        if not has_agreement:
            # User exists but no agreement - show agreement
            await show_agreement(message, user['lang'])
            logger.info(f"⏱️ [START] Total time: {(time.time() - start_time)*1000:.0f}ms")
        else:
            # User with agreement - show main menu (use cache)
            # Передаём user для избежания дублирующего запроса get_user
            await show_main_menu(message, user['lang'], user=user)
            logger.info(f"⏱️ [START] Total time: {(time.time() - start_time)*1000:.0f}ms")


# @router.message(F.text == "/help")
# async def handle_help_command(message: Message, state: FSMContext):
#     """Handle /help command"""
#     await state.clear()
#     await show_main_menu(message, message.from_user.language_code or 'en')


@router.message(F.text.in_(["🏠 Главное меню", "🏠 Main Menu"]))
async def handle_main_menu_text(message: Message, state: FSMContext):
    """Handle main menu text command"""
    await state.clear()
    await show_main_menu(message, message.from_user.language_code or 'en')


@router.callback_query(F.data == "back_button")
async def handle_back_button(callback: CallbackQuery, state: FSMContext):
    """Universal back button handler"""
    from utils import safe_send_message
    
    try:
        await safe_answer_callback(callback)
    except Exception as e:
        logger.debug(f"Ignoring exception: {e}")  # Ignore callback answer errors
    
    # Get current state to determine where to go back
    current_state = await state.get_state()
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    
    if not user:
        # Don't create user here - this should not happen during registration
        # If we're here, something is wrong with the registration process
        logger.info(f"Error: User should exist at this point in registration flow for telegram_id {callback.from_user.id}")
        await safe_send_message(
            callback,
            "❌ Ошибка: пользователь не найден. Пожалуйста, начните регистрацию заново.",
            reply_markup=None
        )
        return
    
    # Determine where to go back based on current state
    if current_state == "SendFileForm:select_type":
        # From send type selection -> main menu
        await handle_main_menu_button(callback, state)
    elif current_state == "SettingsForm:change_language":
        # From language selection -> settings
        from src.keyboards.inline_keyboards import settings_keyboard
        await safe_send_message(
            callback,
            get_text(Texts.SETTINGS_MENU, user.get('lang', 'ru')),
            reply_markup=settings_keyboard(user.get('lang', 'ru')),
            bot=callback.bot
        )
        await state.clear()
    elif current_state == "PaymentForm:waiting_screenshot":
        # From payment -> subscription options
        user_info = await db.get_user_subscription_info(callback.from_user.id)
        if user_info and user_info.get('is_active'):
            from src.keyboards.inline_keyboards import subscription_options_keyboard
            subscription = user_info.get('subscription', {})
            subscription_name = subscription.get('name_ru', '') if user['lang'] == 'ru' else subscription.get('name_en', '')
            
            if user['lang'] == 'ru':
                text = f'<tg-emoji emoji-id="5328150786046175119">💎</tg-emoji> У вас активная подписка: {subscription_name}\n\nВыберите действие:'
            else:
                text = f'<tg-emoji emoji-id="5328150786046175119">💎</tg-emoji> You have an active subscription: {subscription_name}\n\nChoose an action:'
            
            await safe_send_message(
                callback,
                text,
                reply_markup=subscription_options_keyboard(user.get('lang', 'ru'), user_info),
                bot=callback.bot
            )
        else:
            # Back to subscriptions list
            subscriptions = await db.get_subscriptions()
            from src.keyboards.inline_keyboards import subscriptions_keyboard
            await safe_send_message(
                callback,
                get_text(Texts.SUBSCRIPTIONS_MENU, user.get('lang', 'ru')),
                reply_markup=subscriptions_keyboard(subscriptions, user.get('lang', 'ru')),
                bot=callback.bot
            )
        await state.clear()
    elif current_state == "AdminForm:edit_requisites":
        # From admin requisites editing -> admin panel
        from src.keyboards.inline_keyboards import admin_panel_keyboard
        await safe_send_message(
            callback,
            get_text(Texts.ADMIN_PANEL, user.get('lang', 'ru')),
            reply_markup=admin_panel_keyboard(user.get('lang', 'ru')),
            bot=callback.bot
        )
        await state.clear()
    elif current_state == "AdminForm:create_promocode":
        # From promocode creation -> admin panel
        from src.keyboards.inline_keyboards import admin_panel_keyboard
        await safe_send_message(
            callback,
            get_text(Texts.ADMIN_PANEL, user.get('lang', 'ru')),
            reply_markup=admin_panel_keyboard(user.get('lang', 'ru')),
            bot=callback.bot
        )
        await state.clear()
    elif current_state == "AdminForm:create_promocode_discount":
        # From promocode discount input -> admin panel
        from src.keyboards.inline_keyboards import admin_panel_keyboard
        await safe_send_message(
            callback,
            get_text(Texts.ADMIN_PANEL, user.get('lang', 'ru')),
            reply_markup=admin_panel_keyboard(user.get('lang', 'ru')),
            bot=callback.bot
        )
        await state.clear()
    elif current_state == "PaymentForm:enter_promocode":
        # From promocode input -> back to payment details or payment method selection
        data = await state.get_data()
        subscription_id = data.get('subscription_id')
        has_discount = data.get('has_discount', False)
        discount_percent = data.get('discount_percent', 0)
        payment_method = data.get('payment_method')  # Check if a payment method was already selected

        if subscription_id:
            subscription = await db.get_subscription(subscription_id)
            if subscription:
                # If payment method was already selected, go back to payment details
                if payment_method and payment_method in ['paypal', 'stripe', 'cashapp', 'apple_pay']:
                    # Import the handler function
                    from src.handlers.subscription_handlers import handle_eng_payment_method
                    # Call the payment method handler to show requisites again
                    await handle_eng_payment_method(callback, state, payment_method)
                    return

                # Otherwise, show payment method selection (PayPal, CashApp, etc.)
                # Check for discount and calculate prices
                price_usd = subscription.get('price', subscription.get('price_en', 0))
                if isinstance(price_usd, str):
                    price_usd = float(price_usd.replace('$', ''))
                else:
                    price_usd = float(price_usd)

                if has_discount and discount_percent > 0:
                    discounted_usd = round(price_usd * (100 - discount_percent) / 100, 2)
                    subscription_text = f"""
💎 {subscription['name_en']}
💰 Price: ${discounted_usd} ({discount_percent}% off from ${price_usd})
📝 {subscription.get('description_en', '')}

<b>Choose your payment method:</b>
                    """.strip()
                else:
                    subscription_text = f"""
💎 {subscription['name_en']}
💰 Price: ${price_usd}
📝 {subscription.get('description_en', '')}

<b>Choose your payment method:</b>
                    """.strip()

                # Show payment methods keyboard (PayPal, CashApp, Stripe, Apple Pay)
                from src.keyboards.inline_keyboards import eng_payment_methods_keyboard
                keyboard = eng_payment_methods_keyboard(user.get('lang', 'ru'))

                await safe_send_message(
                    callback,
                    subscription_text,
                    reply_markup=keyboard,
                    bot=callback.bot
                )
                await state.set_state(PaymentForm.payment_method)
                return
        
        # If no subscription, go to main menu
        await handle_main_menu_button(callback, state)
    elif current_state == "PaymentForm:payment_method":
        # From payment method -> subscription info
        data = await state.get_data()
        subscription_id = data.get('subscription_id')
        
        if subscription_id:
            subscription = await db.get_subscription(subscription_id)
            if subscription:
                name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
                price_key = 'price_ru' if user['lang'] == 'ru' else 'price_en'
                description_key = 'description_ru' if user['lang'] == 'ru' else 'description_en'
                
                if user.get('lang', 'ru') == 'ru':
                    subscription_text = format_text(
                        Texts.SUBSCRIPTION_INFO,
                        user.get('lang', 'ru'),
                        name=subscription.get(name_key, ''),
                        beats_limit=subscription.get('beats_limit', 0),
                        loops_limit=subscription.get('loops_limit', 0),
                        description=subscription.get(description_key, '')
                    )
                else:
                    subscription_text = format_text(
                        Texts.SUBSCRIPTION_INFO,
                        user.get('lang', 'ru'),
                        name=subscription.get(name_key, ''),
                        price=subscription.get(price_key, subscription.get('price', '0')),
                        beats_limit=subscription.get('beats_limit', 0),
                        loops_limit=subscription.get('loops_limit', 0),
                        description=subscription.get(description_key, '')
                    )
                
                from src.keyboards.inline_keyboards import subscription_info_keyboard
                await safe_send_message(
                    callback,
                    subscription_text,
                    reply_markup=subscription_info_keyboard(subscription['id'], user.get('lang', 'ru')),
                    bot=callback.bot
                )
                await state.clear()
                return
        
        # If no subscription, go to subscriptions list
        subscriptions = await db.get_subscriptions()
        from src.keyboards.inline_keyboards import subscriptions_keyboard
        await safe_send_message(
            callback,
            get_text(Texts.SUBSCRIPTIONS_MENU, user.get('lang', 'ru')),
            reply_markup=subscriptions_keyboard(subscriptions, user.get('lang', 'ru')),
            bot=callback.bot
        )
        await state.clear()
    elif current_state == "PaymentForm:screenshot":
        # From screenshot -> payment method
        data = await state.get_data()
        subscription_id = data.get('subscription_id')
        
        if subscription_id:
            subscription = await db.get_subscription(subscription_id)
            if subscription:
                name_key = 'name_ru' if user['lang'] == 'ru' else 'name_en'
                price_key = 'price_ru' if user['lang'] == 'ru' else 'price_en'
                
                if user['lang'] == 'ru':
                    text = f"""
💎 Подписка: {subscription[name_key]}
💰 Цена: {subscription[price_key]}

Нажмите "Оплата звёздами" для оплаты
                    """.strip()
                else:
                    text = f"""
<tg-emoji emoji-id="5449867144147776540">💎</tg-emoji> Subscription: {subscription[name_key]}
💰 Price: {subscription[price_key]}

Click "Show Payment Details" to pay
                    """.strip()
                
                from src.keyboards.inline_keyboards import subscription_payment_keyboard
                
                await safe_send_message(
                    callback,
                    text,
                    reply_markup=subscription_payment_keyboard(user.get('lang', 'ru')),
                    bot=callback.bot
                )
                await state.set_state(PaymentForm.payment_method)
                return
        
        # If no subscription, go to main menu
        await handle_main_menu_button(callback, state)
    else:
        # Default: go to main menu
        await handle_main_menu_button(callback, state)


# Helper function for internal use (NOT a callback handler - handler is in send_more.py)
async def back_to_send_type(callback: CallbackQuery, state: FSMContext):
    """Go back to send type selection - helper for internal calls"""
    from database_init import get_database
    
    await safe_answer_callback(callback)
    
    # Clear current state
    await state.clear()
    
    # Show send type keyboard
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    from src.keyboards.inline_keyboards import send_type_keyboard
    await safe_edit_message_text(callback, 
        get_text(Texts.CHOOSE_TYPE, user.get('lang', 'ru')),
        reply_markup=send_type_keyboard(user.get('lang', 'ru'))
    )


@router.callback_query(F.data == "back_to_artists")
async def back_to_artists(callback: CallbackQuery, state: FSMContext):
    """Go back to artists selection"""
    from database_init import get_database
    
    await safe_answer_callback(callback)
    
    # Get current state data
    data = await state.get_data()
    file_type = data.get('file_type')
    
    if not file_type:
        # If no file type, go back to send type
        await back_to_send_type(callback, state)
        return
    
    # Show artists keyboard
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    artists = await db.get_artists_with_access(user['id'])
    from src.keyboards.inline_keyboards import artists_keyboard_paginated, main_menu_button

    if file_type == 'beats':
        text = get_text(Texts.CHOOSE_ARTIST, user.get('lang', 'ru'))
    else:
        text = get_text(Texts.CHOOSE_PRODUCER, user.get('lang', 'ru'))

    # Store artists in state for pagination
    await state.update_data(all_artists=artists)

    # Use paginated keyboard
    keyboard = artists_keyboard_paginated(artists, user.get('lang', 'ru'), page=1)
    # Add main menu button
    keyboard.inline_keyboard.append([main_menu_button(user.get('lang', 'ru'))])

    await safe_edit_message_text(callback,
        text,
        reply_markup=keyboard
    )


@router.callback_query(F.data == "back_to_producers")
async def back_to_producers(callback: CallbackQuery, state: FSMContext):
    """Go back to producers selection"""
    from database_init import get_database

    await safe_answer_callback(callback)

    # Get current state data
    data = await state.get_data()
    file_type = data.get('file_type')
    artist_id = data.get('artist_id')

    if not file_type or not artist_id:
        # If no data, go back to artists
        await back_to_artists(callback, state)
        return

    # Show producers keyboard
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    producers = await db.get_producers_with_access(user['id'])
    from src.keyboards.inline_keyboards import producers_keyboard_paginated, main_menu_button

    # Store producers in state for pagination
    await state.update_data(all_producers=producers)

    # Use paginated keyboard
    keyboard = producers_keyboard_paginated(producers, user.get('lang', 'ru'), page=1)
    # Add main menu button
    keyboard.inline_keyboard.append([main_menu_button(user.get('lang', 'ru'))])

    await safe_edit_message_text(callback,
        get_text(Texts.CHOOSE_PRODUCER, user.get('lang', 'ru')),
        reply_markup=keyboard
    )


async def build_main_menu_data_fast(telegram_id: int, lang: str, force_refresh: bool = False):
    """FAST version of build_main_menu_data with caching and minimal DB calls"""
    import time
    start_time = time.time()

    # Выносим тяжелые операции в фоновые задачи для ускорения ответа
    async def heavy_cache_operations():
        """Тяжелые операции с кешем в фоне"""
        try:
            if force_refresh:
                await clear_user_cache(telegram_id)
                # Объединяем множественные вызовы в один
                await _CacheAccessor.invalidate_user_data(telegram_id)
        except Exception as e:
            logger.warning(f"Cache operations failed: {e}")

    # Запускаем кеш операции в фоне, не ждем их завершения
    if force_refresh:
        asyncio.create_task(heavy_cache_operations())

    # Быстро получаем данные из БД
    from database_init import get_database
    db = await get_database()
    logger.info(f"⏱️ [BUILD_MENU] DB connection in {(time.time() - start_time)*1000:.0f}ms")

    logger.debug(f"build_main_menu_data_fast called for {telegram_id}")

    # OPTIMIZED: Use get_user_subscription_info directly - it calls get_user internally
    # This reduces 2 DB calls to 1
    user_info = await db.get_user_subscription_info(telegram_id, force_refresh=force_refresh)
    logger.info(f"⏱️ [BUILD_MENU] User info fetched in {(time.time() - start_time)*1000:.0f}ms")

    # Пользователь должен быть создан ТОЛЬКО после принятия соглашения
    # Если пользователь не найден - возвращаем None
    if not user_info:
        logger.debug(f"User {telegram_id} not found - returning None (user must complete registration first)")
        return None

    if user_info:
        # Debug: Print user data to see what we're getting
        user = user_info.get('user', {})

        # IMPORTANT: Override the language from cached data with the passed parameter
        # This ensures we always use the correct language
        logger.info(f"User data for {telegram_id}: DB lang='{user.get('lang', '')}', passed lang='{lang}'")
        if lang and lang != user.get('lang'):
            logger.warning(f"Language mismatch! DB has '{user.get('lang')}' but using passed '{lang}'")
            user['lang'] = lang  # Use the passed language parameter
            user_info['user'] = user

        # DON'T cache if we're forcing refresh or if language was overridden
        if not force_refresh and lang == user.get('lang'):
            try:
                cs = _CacheAccessor.get_cache_service()
                if cs and hasattr(cs, 'set_user_data'):
                    await cs.set_user_data(telegram_id, user_info, ttl=600)
            except Exception as e:
                logger.debug(f"Cache operation failed: {e}")
    else:
        # This should not happen in normal flow, but handle gracefully
        logger.error(f"Error: No user data found for telegram_id {telegram_id}")
        logger.error(f"Error: This should not happen during registration flow")
        
        # Let's try to get user directly from database to debug
        try:
            direct_user = await db._get_user_direct(telegram_id)
            logger.debug(f"Direct user query result: {direct_user}")
        except Exception as e:
            logger.debug(f"Direct user query failed: {e}")
        
        return None
    
    user = user_info['user']

    # ULTRA-OPTIMIZED: Skip role check for /start to improve performance
    # Role will be checked lazily when user clicks admin buttons
    # For most users (non-admins), this saves 1 DB query

    # Check if user is in the role field directly (available in user data)
    user_role = user.get('role', 'user')
    admin_role = user.get('admin_role')  # From admin_roles table

    # Determine permissions based on cached role AND admin_role (no extra DB calls)
    is_super_admin = (user_role == 'super_admin') or (admin_role == 'super_admin')
    is_admin = (user_role in ['admin', 'super_admin']) or (admin_role in ['admin', 'super_admin'])
    is_moderator = (user_role in ['moderator', 'admin', 'super_admin']) or (admin_role in ['moderator', 'admin', 'super_admin'])
    user_is_admin = is_admin or is_super_admin

    # Load admin user from config (no longer hardcoded)
    from config import config
    if config.ADMIN_PANEL_ENABLED and telegram_id == config.ADMIN_USER_ID:
        user_is_admin = True
        user_role = 'admin'

    # Fast A&R check: A&R access = subscription_id == 3
    has_ar_access = user.get('subscription_id') == 3

    logger.debug(f"User {telegram_id} role from user data: {user_role}, is_admin: {user_is_admin}, is_moderator: {is_moderator}")

    result = await build_menu_text_and_keyboard(user_info, user_is_admin, has_ar_access, user_role, lang, is_moderator)
    logger.info(f"⏱️ [BUILD_MENU] Total build time: {(time.time() - start_time)*1000:.0f}ms")
    return result


async def build_main_menu_data(telegram_id: int, lang: str, force_refresh: bool = False):
    """Build main menu data - OPTIMIZED version with minimal DB calls"""
    logger.debug(f"build_main_menu_data called for {telegram_id}, lang='{lang}', force_refresh={force_refresh}")
    # Use fast version for better performance
    return await build_main_menu_data_fast(telegram_id, lang, force_refresh)


async def build_menu_text_and_keyboard(user_info, user_is_admin, has_ar_access, user_role, lang=None, is_moderator=False):
    """Build menu text and keyboard from prepared data"""
    user = user_info['user']

    # Use provided language or fall back to user's language
    display_lang = lang or user.get('lang', 'ru')
    logger.info(f"🎨 [MENU_BUILD] Building menu: passed lang={lang}, user lang={user.get('lang')}, using display_lang={display_lang}")

    # Check if user is a partner (by role OR by having partner_payment_split)
    from utils import is_user_partner
    is_partner = is_user_partner(user)

    # Build text
    if user_info:
        subscription = user_info.get('subscription', {})

        # Always show user info, even without subscription
        if True:  # Always show user info
            # Format subscription info
            if subscription:
                subscription_name = subscription.get('name_ru', '') if display_lang == 'ru' else subscription.get('name_en', '')

                # Format expiry date
                expiry_text = ""

                # Fast check: subscription ID 1 is permanent
                if subscription.get('id') == 1:
                    expiry_text = "♾️" if display_lang == 'ru' else "♾️"
                elif user_info.get('expiry_date'):
                    from datetime import datetime
                    import pytz
                    try:
                        # Часовой пояс Москвы
                        msk_tz = pytz.timezone('Europe/Moscow')

                        # Парсим дату из БД
                        expiry_date = datetime.fromisoformat(user_info['expiry_date'])

                        # Конвертируем в МСК
                        if expiry_date.tzinfo is not None:
                            expiry_date_msk = expiry_date.astimezone(msk_tz)
                        else:
                            # Считаем что дата в UTC
                            utc_tz = pytz.UTC
                            expiry_date_utc = utc_tz.localize(expiry_date)
                            expiry_date_msk = expiry_date_utc.astimezone(msk_tz)

                        # Текущее время по МСК
                        now_msk = datetime.now(msk_tz)

                        if expiry_date_msk < now_msk:
                            expiry_text = "❌ Истекла" if display_lang == 'ru' else "❌ Expired"
                        else:
                            # Форматируем дату в московском времени (без метки МСК)
                            expiry_text = f"{expiry_date_msk.strftime('%d.%m.%Y %H:%M')}"
                    except Exception as e:
                        logger.error(f"Error parsing expiry date: {e}")
                        expiry_text = "❌ Ошибка" if display_lang == 'ru' else "❌ Error"
                else:
                    expiry_text = "❌ Не активна" if display_lang == 'ru' else "❌ Not active"
            else:
                # No subscription
                subscription_name = "Бесплатный" if display_lang == 'ru' else "Free"
                expiry_text = "♾️" if display_lang == 'ru' else "♾️"

            # ИСПРАВЛЕНИЕ: Получаем актуальные лимиты (включая кастомные) через get_user_limits
            db = await get_database()
            user_limits = await db.get_user_limits(user.get('telegram_id'))

            # Get limits from get_user_limits (which includes custom limits)
            beats_limit = user_limits.get('beats_limit', subscription.get('beats_limit', 0) if subscription else 2)
            loops_limit = user_limits.get('loops_limit', subscription.get('loops_limit', 0) if subscription else 2)

            logger.debug(f"📊 build_menu_text_and_keyboard user_limits: beats={beats_limit}, loops={loops_limit}")

            # Create user info block
            if display_lang == 'ru':
                # Add role display only for administrators
                role_display = ""
                if user_role and user_role in ['moderator', 'admin', 'super_admin']:
                    role_icons = {
                        'moderator': '🛡️ Модератор',
                        'admin': '👑 Администратор',
                        'super_admin': '⚡ Супер-администратор'
                    }
                    role_display = f"\n🔐 Статус: {role_icons.get(user_role, user_role)}"

                # Use bits_used/loops_used if available, otherwise calculate from beats_left
                if 'bits_used' in user_limits:
                    beats_used = user_limits.get('bits_used', 0)
                else:
                    beats_left = user_limits.get('beats_left', 0)
                    beats_used = beats_limit - beats_left

                if 'loops_used' in user_limits:
                    loops_used = user_limits.get('loops_used', 0)
                else:
                    loops_left = user_limits.get('loops_left', 0)
                    loops_used = loops_limit - loops_left

                user_info_text = f"""
👤 Ник: {user.get('nickname', '')}
<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_used}/{beats_limit}
• Лупы: {loops_used}/{loops_limit}
<tg-emoji emoji-id="5460995473131185530">💎</tg-emoji> Подписка: {subscription_name}
⏳Статус: {expiry_text}{role_display}
                """.strip()
            else:
                # Add role display only for administrators
                role_display = ""
                if user_role and user_role in ['moderator', 'admin', 'super_admin']:
                    role_icons = {
                        'moderator': '🛡️ Moderator',
                        'admin': '👑 Administrator',
                        'super_admin': '⚡ Super Administrator'
                    }
                    role_display = f"\n🔐 Status: {role_icons.get(user_role, user_role)}"

                # Use bits_used/loops_used if available, otherwise calculate from beats_left
                if 'bits_used' in user_limits:
                    beats_used = user_limits.get('bits_used', 0)
                else:
                    beats_left = user_limits.get('beats_left', 0)
                    beats_used = beats_limit - beats_left

                if 'loops_used' in user_limits:
                    loops_used = user_limits.get('loops_used', 0)
                else:
                    loops_left = user_limits.get('loops_left', 0)
                    loops_used = loops_limit - loops_left

                user_info_text = f"""
👤 Nickname: {user.get('nickname', '')}
<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• <b>Beats: {beats_used}/{beats_limit}</b>
• <b>Loops: {loops_used}/{loops_limit}</b>
<tg-emoji emoji-id="5460995473131185530">💎</tg-emoji> Subscription: {subscription_name}
⏳ Status: {expiry_text}{role_display}
                """.strip()
            
            full_text = f"{user_info_text}\n\n{get_text(Texts.MAIN_MENU, display_lang)}"
        else:
            full_text = get_text(Texts.MAIN_MENU, display_lang)
    else:
        full_text = get_text(Texts.MAIN_MENU, display_lang)
    
    return {
        'text': full_text,
        'keyboard': main_menu_keyboard(display_lang, user_is_admin, has_ar_access, user_info, is_partner, is_moderator),
        'user_is_admin': user_is_admin,
        'has_ar_access': has_ar_access,
        'is_partner': is_partner,
        'user_info': user_info
    }


# Кеш file_id для главного меню (для оптимизации)
_main_menu_photo_file_id = None

async def show_main_menu(message: Message, lang: str, force_refresh: bool = False, telegram_id: int = None, user: dict = None):
    """Show main menu with user info (OPTIMIZED with file_id caching and FAST text-only response)

    Args:
        message: Telegram сообщение
        lang: Язык интерфейса
        force_refresh: Принудительное обновление кеша
        telegram_id: Опциональный Telegram ID (если отличается от message.from_user.id)
        user: Опционально - уже загруженные данные пользователя (для избежания дублирующего запроса)
    """
    import time
    start_time = time.time()
    global _main_menu_photo_file_id
    from aiogram.types import FSInputFile
    import os

    # Use provided telegram_id or fall back to message.from_user.id
    user_id = telegram_id if telegram_id is not None else message.from_user.id
    logger.debug(f"show_main_menu called for user {user_id}, lang='{lang}', force_refresh={force_refresh}")
    # Используем menu_service для загрузки свежих данных (включая кастомные лимиты)
    # Передаём user если он уже был загружен ранее (оптимизация - исключает дублирующий запрос)
    # menu_service imported at top level
    menu_data = await menu_service.build_main_menu_data(user_id, lang, user=user)
    logger.info(f"⏱️ [MENU] Menu data built in {(time.time() - start_time)*1000:.0f}ms")

    if not menu_data:
        # Fallback if menu data is not available
        await safe_send_message(
            message,
            "❌ Ошибка загрузки меню. Попробуйте позже.",
            reply_markup=None
        )
        return

    # Отправляем сообщение с картинкой главного меню через photo_cache
    before_send = time.time()

    sent_message = await photo_cache.send_photo(
        message=message,
        file_path=photo_cache.MAIN_MENU_PHOTO,
        caption=menu_data['text'],
        reply_markup=menu_data['keyboard'],
        parse_mode='HTML'
    )

    if sent_message:
        logger.info(f"⏱️ [MENU] Photo message sent in {(time.time() - before_send)*1000:.0f}ms")
    else:
        logger.warning(f"Main menu image not found, sending text only")
        # Отправляем текст без фото
        await safe_send_message(
            message,
            menu_data['text'],
            reply_markup=menu_data['keyboard']
        )
        logger.info(f"⏱️ [MENU] Text message sent in {(time.time() - before_send)*1000:.0f}ms")

    logger.info(f"⏱️ [MENU] Total show_main_menu time: {(time.time() - start_time)*1000:.0f}ms")


@router.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    """Return to main menu"""
    from database_init import get_database

    # Clear cache before getting user data to ensure fresh language
    await clear_user_cache(callback.from_user.id)
    await _CacheAccessor.invalidate_user_data(callback.from_user.id)

    db = await get_database()
    # Use cache for better performance
    logger.info(f"📍 [MAIN_MENU] Getting user for {callback.from_user.id}")
    user = await db.get_user(callback.from_user.id)
    lang = user.get('lang', 'ru') if user else 'ru'
    logger.info(f"📍 [MAIN_MENU] User lang from DB: {lang} (user exists: {user is not None})")

    # Используем menu_service для загрузки свежих данных (включая кастомные лимиты)
    # Передаём user для избежания дублирующего запроса get_user
    logger.info(f"📍 [MAIN_MENU] Building menu with lang={lang}")
    # menu_service imported at top level
    menu_data = await menu_service.build_main_menu_data(callback.from_user.id, lang, user=user)

    if not menu_data:
        await safe_edit_message(
            callback.message,
            "❌ Ошибка загрузки меню. Попробуйте позже.",
            reply_markup=None
        )
        return

    # Используем photo_cache для отправки главного меню с фото
    from src.services.photo_cache_service import photo_cache

    sent_message = await photo_cache.send_or_edit_photo(
        callback_or_message=callback,
        file_path=photo_cache.MAIN_MENU_PHOTO,
        caption=menu_data['text'],
        reply_markup=menu_data['keyboard'],
        parse_mode='HTML'
    )

    if not sent_message:
        # Fallback: отправляем текст без фото
        await safe_edit_message(
            callback.message,
            menu_data['text'],
            reply_markup=menu_data['keyboard']
        )


# NOTE: "main_menu" callback handler moved to src/handlers/user/back_navigation.py
# to avoid duplicate registration conflict. Handler is handle_main_menu_from_payment()


@router.callback_query(F.data == "refresh_profile")
async def handle_refresh_profile(callback: CallbackQuery, state: FSMContext):
    """Handle refresh profile button press - works as 'refresh' to main menu"""
    try:
        await safe_answer_callback(callback, "🔄 Обновляем профиль..." if callback.from_user.language_code == 'ru' else "🔄 Refreshing profile...")
    except Exception as e:
        logger.debug(f"Ignoring exception: {e}")  # Ignore timeout errors
    
    # Автоматическая очистка чата теперь происходит через декоратор @track_chat_history
    
    await state.clear()
    
    # Получаем АКТУАЛЬНЫЕ данные из БД
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await callback.message.answer("❌ Пользователь не найден!")
        return

    lang = user['lang']

    # Убрано сообщение о времени для супер админа

    # ГЛАВНОЕ ИЗМЕНЕНИЕ: Используем safe_edit_message и menu_service для получения свежих данных
    # Передаём user для избежания дублирующего запроса get_user
    # menu_service imported at top level
    menu_data = await menu_service.build_main_menu_data(callback.from_user.id, lang, user=user)
    
    if not menu_data:
        from utils import safe_edit_message
        await safe_edit_message(
            callback.message,
            "❌ Ошибка загрузки меню. Попробуйте позже.",
            reply_markup=None
        )
        return
    
    from utils import safe_edit_message
    await safe_edit_message(
        callback.message,
        menu_data['text'],
        reply_markup=menu_data['keyboard']
    )


async def show_main_menu_as_new_message(message: Message, lang: str, force_refresh: bool = False):
    """Show main menu as NEW message (for refresh functionality)"""
    from aiogram.types import FSInputFile
    import pathlib

    # Используем menu_service для загрузки свежих данных (включая кастомные лимиты)
    # menu_service imported at top level
    menu_data = await menu_service.build_main_menu_data(message.from_user.id, lang)

    if not menu_data:
        await message.answer(
            "❌ Ошибка загрузки меню. Попробуйте позже.",
            reply_markup=None
        )
        return

    # Отправляем НОВОЕ сообщение с фото через photo_cache
    sent_message = await photo_cache.send_photo(
        message=message,
        file_path=photo_cache.MAIN_MENU_PHOTO,
        caption=menu_data['text'],
        reply_markup=menu_data['keyboard'],
        parse_mode='HTML'
    )

    if not sent_message:
        logger.warning(f"Main menu image not found, sending text only")
        await message.answer(
            menu_data['text'],
            reply_markup=menu_data['keyboard']
        )