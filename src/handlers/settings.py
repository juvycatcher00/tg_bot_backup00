"""
Settings handlers - language, notifications, agreement, support.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message,
    get_text, format_text, Texts, config,
    settings_keyboard, language_keyboard, main_menu_button, back_button,
    SettingsForm
)
from src.services.photo_cache_service import photo_cache

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "main_settings")
async def settings_menu(callback: CallbackQuery, user: dict = None):
    """Handle settings button from main menu"""
    db = await get_database()
    # Используем user из middleware или загружаем из БД
    if not user:
        user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    notify_enabled = bool(user.get('notify_limits', 1))
    keyboard = settings_keyboard(user['lang'], notify_enabled)
    settings_text = get_text(Texts.SETTINGS_MENU, user['lang'])

    sent_message = await photo_cache.send_or_edit_photo(
        callback_or_message=callback,
        file_path=photo_cache.MAIN_MENU_PHOTO,
        caption=settings_text,
        reply_markup=keyboard
    )

    if not sent_message:
        logger.warning("Failed to send/edit settings photo, sending text only")
        await callback.bot.send_message(
            chat_id=callback.message.chat.id,
            text=settings_text,
            reply_markup=keyboard
        )

    await safe_answer_callback(callback)


@router.callback_query(F.data == "settings_language")
async def change_language(callback: CallbackQuery, state: FSMContext, user: dict = None):
    """Handle language change"""
    if not user:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
    lang = user['lang'] if user else 'ru'

    keyboard = language_keyboard()
    keyboard.inline_keyboard.append([main_menu_button(lang)])

    await safe_edit_message(
        callback.message,
        get_text(Texts.LANGUAGE_SELECTION, lang),
        keyboard
    )

    await state.set_state(SettingsForm.change_language)
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("lang_"), SettingsForm.change_language)
async def language_changed(callback: CallbackQuery, state: FSMContext, user: dict = None):
    """Handle new language selection in settings"""
    # SAFE PARSING: Validate callback data format
    try:
        parts = callback.data.split("_")
        if len(parts) < 2 or parts[1] not in ('ru', 'en'):
            await safe_answer_callback(callback, "❌ Invalid language!")
            return
        new_lang = parts[1]
    except (IndexError, AttributeError):
        await safe_answer_callback(callback, "❌ Invalid request!")
        return

    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    logger.info(f"Updating language for user {callback.from_user.id} from {user['lang']} to {new_lang}")
    updated_user = await db.update_user(callback.from_user.id, lang=new_lang)

    try:
        # CIRCULAR DEPENDENCY FIX: Import from dedicated module
        from src.utils.cache_utils import clear_user_cache, invalidate_user_data
        await clear_user_cache(callback.from_user.id)
        await invalidate_user_data(callback.from_user.id)
    except Exception as e:
        logger.warning(f"Failed to clear cache: {e}")

    if updated_user:
        user = dict(updated_user)
    else:
        user = await db.get_user(callback.from_user.id)

    notify_enabled = bool(user.get('notify_limits', 1))
    keyboard = settings_keyboard(new_lang, notify_enabled)
    await safe_edit_message(
        callback.message,
        get_text(Texts.LANGUAGE_CHANGED, new_lang),
        keyboard
    )

    await state.clear()
    await safe_answer_callback(callback)


# NOTE: general_language_handler removed - was causing conflict.
# Language selection is now handled by:
# - registration_handlers.py: handle_registration_language_selection() with RegistrationForm.language state filter
# - settings.py: language_changed() with SettingsForm.change_language state filter
# This ensures proper routing based on user's current state (registration vs settings)


@router.callback_query(F.data == "settings_agreement")
async def view_agreement(callback: CallbackQuery, user: dict = None):
    """Show agreement"""
    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    agreement_url = config.AGREEMENT_RU if user['lang'] == 'ru' else config.AGREEMENT_ENG
    text = ('<tg-emoji emoji-id="5462932554921290978">📜</tg-emoji> Пользовательское соглашение\n\n' if user['lang'] == 'ru' else "📜 User Agreement\n\n") + agreement_url

    from src.keyboards.inline_keyboards import back_button_only
    kb = back_button_only("main_settings", user['lang'])
    await safe_edit_message(callback.message, text, kb)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "settings_faq")
async def settings_faq(callback: CallbackQuery, user: dict = None):
    """Show FAQ / Help"""
    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    url = "https://telegra.ph/FAQ--AR-BOT-01-18" if user['lang'] == 'ru' else "https://telegra.ph/FAQ--Help-08-21"
    text = ('<tg-emoji emoji-id="5462932554921290978">📚</tg-emoji> FAQ / Помощь\n\n' if user['lang'] == 'ru' else "📚 FAQ / Help\n\n") + url

    from src.keyboards.inline_keyboards import back_button_only
    kb = back_button_only("main_settings", user['lang'])
    await safe_edit_message(callback.message, text, kb)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "settings_toggle_notify")
async def toggle_notify(callback: CallbackQuery, user: dict = None):
    """Toggle daily limits notification"""
    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    new_value = not bool(user.get('notify_limits', 1))
    await db.update_user(callback.from_user.id, notify_limits=new_value)

    user = await db.get_user(callback.from_user.id)
    # NULL CHECK FIX #9: Prevent AttributeError when user is None
    if not user:
        await safe_answer_callback(callback, "❌ User not found!")
        return
    keyboard = settings_keyboard(user['lang'], bool(user.get('notify_limits', 1)))
    await safe_edit_message(
        callback.message,
        get_text(Texts.SETTINGS_MENU, user['lang']),
        keyboard
    )
    await safe_answer_callback(callback,
        ("🔔 Уведомления включены" if new_value else "🔕 Уведомления отключены") if user['lang'] == 'ru' else
        ("🔔 Notifications enabled" if new_value else "🔕 Notifications disabled")
    )


@router.callback_query(F.data == "support_contact")
async def support_contact(callback: CallbackQuery, user: dict = None):
    """Show support contact"""
    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    text = "💬 Поддержка\n\nНажмите кнопку ниже для связи с поддержкой:" if user['lang'] == 'ru' else \
           "💬 Support\n\nClick the button below to contact support:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="💬 Чат поддержки" if user['lang'] == 'ru' else "💬 Support chat",
            url="https://t.me/juvycatcher"
        )],
        [main_menu_button(user['lang'])]
    ])

    await safe_edit_message(callback.message, text, keyboard)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "settings_support")
async def settings_support_contact(callback: CallbackQuery, user: dict = None):
    """Show support from settings menu"""
    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)
    # NULL CHECK FIX #9: Prevent AttributeError when user is None
    if not user:
        await safe_answer_callback(callback, "❌ User not found!")
        return

    text = "💬 Поддержка\n\nНажмите кнопку ниже для связи с поддержкой:" if user['lang'] == 'ru' else \
           "💬 Support\n\nClick the button below to contact support:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="💬 Чат поддержки" if user['lang'] == 'ru' else "💬 Support chat",
            url="https://t.me/juvycatcher"
        )],
        [back_button(user['lang'])]
    ])

    await safe_edit_message(callback.message, text, keyboard)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "back_to_settings")
async def back_to_settings(callback: CallbackQuery, state: FSMContext, user: dict = None):
    """Go back to settings menu"""
    await safe_answer_callback(callback)
    await state.clear()

    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    keyboard = settings_keyboard(user['lang'])
    await safe_edit_message(
        callback.message,
        get_text(Texts.SETTINGS_MENU, user['lang']),
        keyboard
    )


@router.callback_query(F.data == "back_to_language")
async def back_to_language(callback: CallbackQuery, state: FSMContext, user: dict = None):
    """Go back to language selection"""
    await safe_answer_callback(callback)
    await state.clear()

    db = await get_database()
    if not user:
        user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    keyboard = language_keyboard()
    keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

    await safe_edit_message(
        callback.message,
        get_text(Texts.LANGUAGE_SELECTION, user['lang']),
        keyboard
    )
