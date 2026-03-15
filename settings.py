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
from src.services.notification_service import notification_service

logger = logging.getLogger(__name__)
router = Router()


def notification_settings_keyboard(lang: str, settings: dict) -> InlineKeyboardMarkup:
    """
    Create notification settings keyboard with toggles.

    Settings dict keys:
    - limits_updated: daily notification about limits reset
    - limits_reminder: reminder about unused limits
    - inactivity_reminder: "haven't sent for a while" notifications
    - broadcasts: custom broadcast messages from admin
    """
    def toggle_icon(enabled: bool) -> str:
        return "✅" if enabled else "❌"

    if lang == 'ru':
        buttons = [
            [InlineKeyboardButton(
                text=f"{toggle_icon(settings.get('limits_updated', True))} Обновление лимитов",
                callback_data="toggle_notify_limits_updated"
            )],
            [InlineKeyboardButton(
                text=f"{toggle_icon(settings.get('limits_reminder', True))} Напоминание о лимитах",
                callback_data="toggle_notify_limits_reminder"
            )],
            [InlineKeyboardButton(
                text=f"{toggle_icon(settings.get('inactivity_reminder', True))} Напоминание об активности",
                callback_data="toggle_notify_inactivity"
            )],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="main_settings")]
        ]
    else:
        buttons = [
            [InlineKeyboardButton(
                text=f"{toggle_icon(settings.get('limits_updated', True))} Limits Updated",
                callback_data="toggle_notify_limits_updated"
            )],
            [InlineKeyboardButton(
                text=f"{toggle_icon(settings.get('limits_reminder', True))} Limits Reminder",
                callback_data="toggle_notify_limits_reminder"
            )],
            [InlineKeyboardButton(
                text=f"{toggle_icon(settings.get('inactivity_reminder', True))} Activity Reminder",
                callback_data="toggle_notify_inactivity"
            )],
            [InlineKeyboardButton(text="◀️ Back", callback_data="main_settings")]
        ]

    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "main_settings")
async def settings_menu(callback: CallbackQuery):
    """Handle settings button from main menu"""
    db = await get_database()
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
async def change_language(callback: CallbackQuery, state: FSMContext):
    """Handle language change"""
    from texts import Buttons
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    lang = user['lang'] if user else 'ru'

    keyboard = language_keyboard()
    # Add back button that returns to settings (not main menu)
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(text=Buttons.BACK[lang], callback_data="main_settings")
    ])

    await safe_edit_message(
        callback.message,
        get_text(Texts.LANGUAGE_SELECTION, lang),
        keyboard
    )

    await state.set_state(SettingsForm.change_language)
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("lang_"), SettingsForm.change_language)
async def language_changed(callback: CallbackQuery, state: FSMContext):
    """Handle new language selection in settings"""
    from input_validation import InputValidator

    # SECURITY FIX #5: Safe callback parsing
    parts = InputValidator.parse_callback_safe(callback.data, 2, ['str', 'str'])
    if not parts:
        await safe_answer_callback(callback, "❌ Invalid language callback!")
        return

    new_lang = parts[1]

    # Validate language code
    if new_lang not in ('ru', 'en'):
        await safe_answer_callback(callback, "❌ Invalid language!")
        return

    db = await get_database()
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
async def view_agreement(callback: CallbackQuery):
    """Show agreement"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    agreement_url = config.AGREEMENT_RU if user['lang'] == 'ru' else config.AGREEMENT_ENG
    text = ('<tg-emoji emoji-id="5462932554921290978">📜</tg-emoji> Пользовательское соглашение\n\n' if user['lang'] == 'ru' else '<tg-emoji emoji-id="5462932554921290978">📜</tg-emoji> User Agreement\n\n') + agreement_url

    from src.keyboards.inline_keyboards import back_button_only
    kb = back_button_only("main_settings", user['lang'])
    await safe_edit_message(callback.message, text, kb)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "settings_faq")
async def settings_faq(callback: CallbackQuery):
    """Show FAQ / Help"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    url = "https://telegra.ph/FAQ--AR-BOT-01-18" if user['lang'] == 'ru' else "https://telegra.ph/FAQ--Help-08-21"
    text = ('<tg-emoji emoji-id="5462932554921290978">📚</tg-emoji> FAQ / Помощь\n\n' if user['lang'] == 'ru' else '<tg-emoji emoji-id="5462932554921290978">📚</tg-emoji> FAQ / Help\n\n') + url

    from src.keyboards.inline_keyboards import back_button_only
    kb = back_button_only("main_settings", user['lang'])
    await safe_edit_message(callback.message, text, kb)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "settings_toggle_notify")
async def toggle_notify(callback: CallbackQuery):
    """Toggle daily limits notification"""
    db = await get_database()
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
async def support_contact(callback: CallbackQuery):
    """Show support contact"""
    db = await get_database()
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
async def settings_support_contact(callback: CallbackQuery):
    """Show support from settings menu"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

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
async def back_to_settings(callback: CallbackQuery, state: FSMContext):
    """Go back to settings menu"""
    await safe_answer_callback(callback)
    await state.clear()

    db = await get_database()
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
async def back_to_language(callback: CallbackQuery, state: FSMContext):
    """Go back to language selection"""
    await safe_answer_callback(callback)
    await state.clear()

    db = await get_database()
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


# ==================== NOTIFICATION SETTINGS ====================

@router.callback_query(F.data == "settings_notifications")
async def notification_settings(callback: CallbackQuery):
    """Show notification settings menu"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    has_agreement = await db.has_accepted_agreement(user['id'])
    if not has_agreement:
        await safe_answer_callback(callback, "❌ Завершите регистрацию сначала!")
        return

    # Get user's notification settings
    settings = await notification_service.get_user_notification_settings(user['id'])

    if user['lang'] == 'ru':
        text = (
            '<tg-emoji emoji-id="5328150786046175119">🔔</tg-emoji> <b>Настройки уведомлений</b>\n\n'
            "Выберите, какие уведомления вы хотите получать:\n\n"
            "• <b>Обновление лимитов</b>\n"
            "Ежедневное уведомление в 10:00 МСК о том, что ваши лимиты обновились\n\n"
            "• <b>Напоминание о лимитах</b>\n"
            "Напоминание использовать оставшиеся лимиты, если вы давно не отправляли файлы\n\n"
            "• <b>Напоминание об активности</b>\n"
            "Уведомление, если вы давно не пользовались ботом"
        )
    else:
        text = (
            '<tg-emoji emoji-id="5328150786046175119">🔔</tg-emoji> <b>Notification Settings</b>\n\n'
            "Choose which notifications you want to receive:\n\n"
            "• <b>Limits Updated</b>\n"
            "Daily notification at 10:00 MSK when your limits reset\n\n"
            "• <b>Limits Reminder</b>\n"
            "Reminder to use your remaining limits if you haven't sent files recently\n\n"
            "• <b>Activity Reminder</b>\n"
            "Notification if you haven't used the bot for a while"
        )

    keyboard = notification_settings_keyboard(user['lang'], settings)
    await safe_edit_message(callback.message, text, keyboard, parse_mode="HTML")
    await safe_answer_callback(callback)


@router.callback_query(F.data == "toggle_notify_limits_updated")
async def toggle_limits_updated(callback: CallbackQuery):
    """Toggle limits updated notification"""
    await _toggle_notification_setting(callback, 'limits_updated')


@router.callback_query(F.data == "toggle_notify_limits_reminder")
async def toggle_limits_reminder(callback: CallbackQuery):
    """Toggle limits reminder notification"""
    await _toggle_notification_setting(callback, 'limits_reminder')


@router.callback_query(F.data == "toggle_notify_inactivity")
async def toggle_inactivity_reminder(callback: CallbackQuery):
    """Toggle inactivity reminder notification"""
    await _toggle_notification_setting(callback, 'inactivity_reminder')


async def _toggle_notification_setting(callback: CallbackQuery, setting: str):
    """Helper to toggle a notification setting and refresh the menu"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Get current settings
    settings = await notification_service.get_user_notification_settings(user['id'])
    current_value = settings.get(setting, True)
    new_value = not current_value

    # Update the setting
    success = await notification_service.update_user_notification_settings(
        user['id'], setting, new_value
    )

    if not success:
        await safe_answer_callback(
            callback,
            "❌ Ошибка сохранения" if user['lang'] == 'ru' else "❌ Save error"
        )
        return

    # Refresh settings
    settings = await notification_service.get_user_notification_settings(user['id'])

    # Update keyboard
    if user['lang'] == 'ru':
        text = (
            '<tg-emoji emoji-id="5328150786046175119">🔔</tg-emoji> <b>Настройки уведомлений</b>\n\n'
            "Выберите, какие уведомления вы хотите получать:\n\n"
            "• <b>Обновление лимитов</b>\n"
            "Ежедневное уведомление в 10:00 МСК о том, что ваши лимиты обновились\n\n"
            "• <b>Напоминание о лимитах</b>\n"
            "Напоминание использовать оставшиеся лимиты, если вы давно не отправляли файлы\n\n"
            "• <b>Напоминание об активности</b>\n"
            "Уведомление, если вы давно не пользовались ботом"
        )
    else:
        text = (
            '<tg-emoji emoji-id="5328150786046175119">🔔</tg-emoji> <b>Notification Settings</b>\n\n'
            "Choose which notifications you want to receive:\n\n"
            "• <b>Limits Updated</b>\n"
            "Daily notification at 10:00 MSK when your limits reset\n\n"
            "• <b>Limits Reminder</b>\n"
            "Reminder to use your remaining limits if you haven't sent files recently\n\n"
            "• <b>Activity Reminder</b>\n"
            "Notification if you haven't used the bot for a while"
        )

    keyboard = notification_settings_keyboard(user['lang'], settings)
    await safe_edit_message(callback.message, text, keyboard, parse_mode="HTML")

    # Show status message
    setting_names = {
        'ru': {
            'limits_updated': 'Обновление лимитов',
            'limits_reminder': 'Напоминание о лимитах',
            'inactivity_reminder': 'Напоминание об активности'
        },
        'en': {
            'limits_updated': 'Limits Updated',
            'limits_reminder': 'Limits Reminder',
            'inactivity_reminder': 'Activity Reminder'
        }
    }
    name = setting_names.get(user['lang'], setting_names['en']).get(setting, setting)
    status = "✅" if new_value else "❌"

    await safe_answer_callback(callback, f"{status} {name}")
