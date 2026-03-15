"""
Admin Broadcast Handlers

Handlers for creating and managing broadcast messages (mass mailings).

Flow:
1. Admin selects "Рассылка" from admin panel
2. Creates new broadcast:
   - Enters text
   - Optionally adds media (photo/video)
   - Optionally adds inline buttons
   - Selects target audience
   - Selects when to send (now/scheduled)
   - Preview and confirm
3. Broadcast is saved and processed by scheduler
"""

import logging
import json
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
import pytz

from aiogram import Router, F
from aiogram.types import (
    CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton,
    ContentType
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database_init import get_database

logger = logging.getLogger(__name__)
router = Router(name="admin_broadcast")

MSK = pytz.timezone('Europe/Moscow')


class BroadcastForm(StatesGroup):
    """FSM states for broadcast creation"""
    enter_text = State()
    enter_text_en = State()  # Optional English text
    add_media = State()
    upload_media = State()
    add_buttons = State()
    enter_button_text = State()
    enter_button_action = State()
    select_audience = State()
    enter_single_user = State()  # For single user broadcast
    select_schedule = State()
    enter_schedule_time = State()
    preview = State()


# =============================================================================
# KEYBOARDS
# =============================================================================

def broadcast_menu_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Main broadcast menu keyboard"""
    buttons = [
        [InlineKeyboardButton(
            text="✏️ Создать рассылку" if lang == 'ru' else "✏️ Create Broadcast",
            callback_data="broadcast_create"
        )],
        [InlineKeyboardButton(
            text="📋 Запланированные" if lang == 'ru' else "📋 Scheduled",
            callback_data="broadcast_scheduled"
        )],
        [InlineKeyboardButton(
            text="📊 История рассылок" if lang == 'ru' else "📊 Broadcast History",
            callback_data="broadcast_history"
        )],
        [InlineKeyboardButton(
            text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
            callback_data="admin_menu"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def add_media_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Keyboard for adding media to broadcast"""
    buttons = [
        [InlineKeyboardButton(
            text="📷 Добавить фото" if lang == 'ru' else "📷 Add Photo",
            callback_data="broadcast_add_photo"
        )],
        [InlineKeyboardButton(
            text="🎥 Добавить видео" if lang == 'ru' else "🎥 Add Video",
            callback_data="broadcast_add_video"
        )],
        [InlineKeyboardButton(
            text="⏭ Пропустить" if lang == 'ru' else "⏭ Skip",
            callback_data="broadcast_skip_media"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
            callback_data="broadcast_cancel"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def add_buttons_keyboard(lang: str = 'ru', has_buttons: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for adding inline buttons"""
    buttons = [
        [InlineKeyboardButton(
            text="➕ Добавить кнопку" if lang == 'ru' else "➕ Add Button",
            callback_data="broadcast_add_button"
        )]
    ]

    if has_buttons:
        buttons.append([InlineKeyboardButton(
            text="🗑 Удалить все кнопки" if lang == 'ru' else "🗑 Remove All Buttons",
            callback_data="broadcast_clear_buttons"
        )])

    buttons.append([InlineKeyboardButton(
        text="⏭ Продолжить" if lang == 'ru' else "⏭ Continue",
        callback_data="broadcast_buttons_done"
    )])
    buttons.append([InlineKeyboardButton(
        text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
        callback_data="broadcast_cancel"
    )])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def audience_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Keyboard for selecting target audience"""
    buttons = [
        [InlineKeyboardButton(
            text="👥 Все пользователи" if lang == 'ru' else "👥 All Users",
            callback_data="broadcast_audience_all"
        )],
        [InlineKeyboardButton(
            text="🆓 Только FREE" if lang == 'ru' else "🆓 FREE Only",
            callback_data="broadcast_audience_free"
        )],
        [InlineKeyboardButton(
            text="⚡ Только PRO" if lang == 'ru' else "⚡ PRO Only",
            callback_data="broadcast_audience_pro"
        )],
        [InlineKeyboardButton(
            text="💎 Только PREMIUM" if lang == 'ru' else "💎 PREMIUM Only",
            callback_data="broadcast_audience_premium"
        )],
        [InlineKeyboardButton(
            text="👑 Только UNLIMITED" if lang == 'ru' else "👑 UNLIMITED Only",
            callback_data="broadcast_audience_unlimited"
        )],
        [InlineKeyboardButton(
            text="👤 Одному пользователю" if lang == 'ru' else "👤 Single User",
            callback_data="broadcast_audience_single"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
            callback_data="broadcast_cancel"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def schedule_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Keyboard for selecting when to send"""
    buttons = [
        [InlineKeyboardButton(
            text="🚀 Отправить сейчас" if lang == 'ru' else "🚀 Send Now",
            callback_data="broadcast_send_now"
        )],
        [InlineKeyboardButton(
            text="⏰ Запланировать" if lang == 'ru' else "⏰ Schedule",
            callback_data="broadcast_schedule"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
            callback_data="broadcast_cancel"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def preview_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Keyboard for preview confirmation"""
    buttons = [
        [InlineKeyboardButton(
            text="✅ Подтвердить" if lang == 'ru' else "✅ Confirm",
            callback_data="broadcast_confirm"
        )],
        [InlineKeyboardButton(
            text="✏️ Редактировать текст" if lang == 'ru' else "✏️ Edit Text",
            callback_data="broadcast_edit_text"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
            callback_data="broadcast_cancel"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def button_type_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Keyboard for selecting button type"""
    buttons = [
        [InlineKeyboardButton(
            text="🔗 Ссылка (URL)" if lang == 'ru' else "🔗 Link (URL)",
            callback_data="broadcast_btn_url"
        )],
        [InlineKeyboardButton(
            text="📋 Callback (меню бота)" if lang == 'ru' else "📋 Callback (bot menu)",
            callback_data="broadcast_btn_callback"
        )],
        [InlineKeyboardButton(
            text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
            callback_data="broadcast_buttons_done"
        )]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# =============================================================================
# HANDLERS
# =============================================================================

@router.callback_query(F.data == "admin_broadcast")
async def show_broadcast_menu(callback: CallbackQuery, state: FSMContext):
    """Show broadcast management menu"""
    await state.clear()

    text = (
        "📢 <b>Управление рассылками</b>\n\n"
        "Выберите действие:"
    )

    try:
        # Try to edit text first (works for text messages)
        if callback.message.photo:
            # For photo messages, send a new message instead
            await callback.message.answer(
                text,
                parse_mode='HTML',
                reply_markup=broadcast_menu_keyboard()
            )
        else:
            await callback.message.edit_text(
                text,
                parse_mode='HTML',
                reply_markup=broadcast_menu_keyboard()
            )
    except Exception as e:
        # Fallback: send new message
        logger.warning(f"Could not edit message, sending new: {e}")
        await callback.message.answer(
            text,
            parse_mode='HTML',
            reply_markup=broadcast_menu_keyboard()
        )
    await callback.answer()


@router.callback_query(F.data == "broadcast_create")
async def start_create_broadcast(callback: CallbackQuery, state: FSMContext):
    """Start creating a new broadcast"""
    await state.clear()
    await state.update_data(
        broadcast_buttons=[],
        media_type=None,
        media_file_id=None
    )

    text = (
        "✏️ <b>Создание рассылки</b>\n\n"
        "Введите текст сообщения (поддерживается HTML):\n\n"
        "<i>Пример форматирования:</i>\n"
        "<code>&lt;b&gt;Жирный&lt;/b&gt;</code>\n"
        "<code>&lt;i&gt;Курсив&lt;/i&gt;</code>\n"
        "<code>&lt;a href=\"url\"&gt;Ссылка&lt;/a&gt;</code>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="broadcast_cancel"
        )
    ]])

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_text)
    await callback.answer()


@router.message(BroadcastForm.enter_text)
async def process_broadcast_text(message: Message, state: FSMContext):
    """Process broadcast text input"""
    text = message.text or message.caption

    if not text:
        await message.answer("❌ Пожалуйста, введите текст сообщения.")
        return

    if len(text) > 4000:
        await message.answer("❌ Текст слишком длинный (максимум 4000 символов).")
        return

    await state.update_data(message_text=text)

    # Ask about English version
    ask_text = (
        "📝 Текст сохранён!\n\n"
        "Хотите добавить английскую версию для пользователей с английским языком?\n\n"
        "(Если нет — всем будет отправлен русский текст)"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇬🇧 Добавить английский", callback_data="broadcast_add_en")],
        [InlineKeyboardButton(text="⏭ Пропустить", callback_data="broadcast_skip_en")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel")]
    ])

    await message.answer(ask_text, reply_markup=keyboard)


@router.callback_query(F.data == "broadcast_add_en")
async def ask_english_text(callback: CallbackQuery, state: FSMContext):
    """Ask for English version of text"""
    text = "🇬🇧 Введите текст на английском:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⏭ Пропустить", callback_data="broadcast_skip_en")
    ]])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_text_en)
    await callback.answer()


@router.message(BroadcastForm.enter_text_en)
async def process_english_text(message: Message, state: FSMContext):
    """Process English text input"""
    text = message.text
    if text:
        await state.update_data(message_text_en=text)

    # Move to media
    await ask_add_media(message, state)


@router.callback_query(F.data == "broadcast_skip_en")
async def skip_english_text(callback: CallbackQuery, state: FSMContext):
    """Skip English text"""
    await ask_add_media(callback.message, state, edit=True)
    await callback.answer()


async def ask_add_media(message: Message, state: FSMContext, edit: bool = False):
    """Ask about adding media"""
    text = (
        "📷 <b>Добавить медиа?</b>\n\n"
        "Вы можете добавить фото или видео к рассылке."
    )

    if edit:
        await message.edit_text(text, parse_mode='HTML', reply_markup=add_media_keyboard())
    else:
        await message.answer(text, parse_mode='HTML', reply_markup=add_media_keyboard())

    await state.set_state(BroadcastForm.add_media)


@router.callback_query(F.data == "broadcast_add_photo", BroadcastForm.add_media)
async def ask_upload_photo(callback: CallbackQuery, state: FSMContext):
    """Ask to upload photo"""
    await state.update_data(expecting_media='photo')

    text = "📷 Отправьте фото для рассылки:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel_media")
    ]])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await state.set_state(BroadcastForm.upload_media)
    await callback.answer()


@router.callback_query(F.data == "broadcast_add_video", BroadcastForm.add_media)
async def ask_upload_video(callback: CallbackQuery, state: FSMContext):
    """Ask to upload video"""
    await state.update_data(expecting_media='video')

    text = "🎥 Отправьте видео для рассылки:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel_media")
    ]])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await state.set_state(BroadcastForm.upload_media)
    await callback.answer()


@router.message(BroadcastForm.upload_media, F.content_type.in_({ContentType.PHOTO, ContentType.VIDEO}))
async def process_media_upload(message: Message, state: FSMContext):
    """Process uploaded media"""
    data = await state.get_data()
    expecting = data.get('expecting_media', 'photo')

    if message.photo and expecting == 'photo':
        file_id = message.photo[-1].file_id  # Largest photo
        await state.update_data(media_type='photo', media_file_id=file_id)
        await message.answer("✅ Фото добавлено!")
    elif message.video and expecting == 'video':
        file_id = message.video.file_id
        await state.update_data(media_type='video', media_file_id=file_id)
        await message.answer("✅ Видео добавлено!")
    else:
        await message.answer(f"❌ Ожидалось {expecting}. Попробуйте ещё раз.")
        return

    # Move to buttons
    await ask_add_buttons(message, state)


@router.callback_query(F.data == "broadcast_skip_media")
async def skip_media(callback: CallbackQuery, state: FSMContext):
    """Skip adding media"""
    await ask_add_buttons(callback.message, state, edit=True)
    await callback.answer()


@router.callback_query(F.data == "broadcast_cancel_media")
async def cancel_media(callback: CallbackQuery, state: FSMContext):
    """Cancel media upload and go back"""
    await ask_add_media(callback.message, state, edit=True)
    await callback.answer()


async def ask_add_buttons(message: Message, state: FSMContext, edit: bool = False):
    """Ask about adding inline buttons"""
    data = await state.get_data()
    buttons_list = data.get('broadcast_buttons', [])

    if buttons_list:
        buttons_text = "\n".join([f"• {b['text']}" for b in buttons_list])
        text = (
            f"🔘 <b>Кнопки:</b>\n{buttons_text}\n\n"
            "Добавить ещё или продолжить?"
        )
    else:
        text = (
            "🔘 <b>Добавить кнопки?</b>\n\n"
            "Вы можете добавить инлайн-кнопки к сообщению\n"
            "(ссылки или переходы в меню бота)."
        )

    keyboard = add_buttons_keyboard(has_buttons=bool(buttons_list))

    if edit:
        await message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)
    else:
        await message.answer(text, parse_mode='HTML', reply_markup=keyboard)

    await state.set_state(BroadcastForm.add_buttons)


@router.callback_query(F.data == "broadcast_add_button", BroadcastForm.add_buttons)
async def start_add_button(callback: CallbackQuery, state: FSMContext):
    """Start adding a new button"""
    text = "🔘 Выберите тип кнопки:"

    await callback.message.edit_text(text, reply_markup=button_type_keyboard())
    await callback.answer()


@router.callback_query(F.data == "broadcast_btn_url")
async def button_type_url(callback: CallbackQuery, state: FSMContext):
    """Selected URL button type"""
    await state.update_data(new_button_type='url')

    text = "📝 Введите текст кнопки:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_buttons_done")
    ]])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_button_text)
    await callback.answer()


@router.callback_query(F.data == "broadcast_btn_callback")
async def button_type_callback(callback: CallbackQuery, state: FSMContext):
    """Selected callback button type"""
    await state.update_data(new_button_type='callback')

    text = "📝 Введите текст кнопки:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_buttons_done")
    ]])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_button_text)
    await callback.answer()


@router.message(BroadcastForm.enter_button_text)
async def process_button_text(message: Message, state: FSMContext):
    """Process button text"""
    text = message.text
    if not text or len(text) > 64:
        await message.answer("❌ Текст кнопки должен быть от 1 до 64 символов.")
        return

    await state.update_data(new_button_text=text)
    data = await state.get_data()
    btn_type = data.get('new_button_type', 'url')

    if btn_type == 'url':
        prompt = "🔗 Введите URL (начинается с https://):"
    else:
        prompt = (
            "📋 Введите callback_data:\n\n"
            "<i>Примеры:</i>\n"
            "<code>main_menu</code> — главное меню\n"
            "<code>main_send</code> — отправить (артисты/продюсеры)\n"
            "<code>main_subscriptions</code> — подписки\n"
            "<code>rating_menu</code> — рейтинг\n"
            "<code>main_settings</code> — настройки\n"
            "<code>my_submissions</code> — мои отправки"
        )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_buttons_done")
    ]])

    await message.answer(prompt, parse_mode='HTML', reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_button_action)


@router.message(BroadcastForm.enter_button_action)
async def process_button_action(message: Message, state: FSMContext):
    """Process button URL or callback_data"""
    action = message.text
    data = await state.get_data()
    btn_type = data.get('new_button_type', 'url')
    btn_text = data.get('new_button_text', 'Button')

    if btn_type == 'url':
        if not action.startswith('http://') and not action.startswith('https://'):
            await message.answer("❌ URL должен начинаться с http:// или https://")
            return
        new_button = {'text': btn_text, 'url': action}
    else:
        new_button = {'text': btn_text, 'callback_data': action}

    # Add to buttons list
    buttons_list = data.get('broadcast_buttons', [])
    buttons_list.append(new_button)
    await state.update_data(broadcast_buttons=buttons_list)

    await message.answer(f"✅ Кнопка «{btn_text}» добавлена!")

    # Go back to buttons menu
    await ask_add_buttons(message, state)


@router.callback_query(F.data == "broadcast_clear_buttons")
async def clear_buttons(callback: CallbackQuery, state: FSMContext):
    """Clear all buttons"""
    await state.update_data(broadcast_buttons=[])
    await callback.answer("🗑 Все кнопки удалены")
    await ask_add_buttons(callback.message, state, edit=True)


@router.callback_query(F.data == "broadcast_buttons_done")
async def buttons_done(callback: CallbackQuery, state: FSMContext):
    """Finished adding buttons, select audience"""
    text = (
        "👥 <b>Выберите аудиторию:</b>\n\n"
        "Кому отправить рассылку?"
    )

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=audience_keyboard())
    await state.set_state(BroadcastForm.select_audience)
    await callback.answer()


@router.callback_query(F.data == "broadcast_audience_single", BroadcastForm.select_audience)
async def select_single_user(callback: CallbackQuery, state: FSMContext):
    """Ask for single user identifier"""
    text = (
        "👤 <b>Отправка одному пользователю</b>\n\n"
        "Введите username (без @) или Telegram ID пользователя:"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel")
    ]])

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_single_user)
    await callback.answer()


@router.message(BroadcastForm.enter_single_user)
async def process_single_user(message: Message, state: FSMContext):
    """Process single user input (username or telegram_id)"""
    db = await get_database()
    user_input = message.text.strip().lstrip('@')

    # Try to find user by telegram_id or username
    user = None
    if user_input.isdigit():
        # Search by telegram_id
        user = await db.fetchrow(
            "SELECT id, telegram_id, username FROM users WHERE telegram_id = $1",
            int(user_input)
        )

    if not user:
        # Search by username (case insensitive)
        user = await db.fetchrow(
            "SELECT id, telegram_id, username FROM users WHERE LOWER(username) = LOWER($1)",
            user_input
        )

    if not user:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel")
        ]])
        await message.answer(
            f"❌ Пользователь <code>{user_input}</code> не найден.\n\n"
            "Попробуйте ещё раз или отмените операцию.",
            parse_mode='HTML',
            reply_markup=keyboard
        )
        return

    # Save single user data
    await state.update_data(
        target_audience='single',
        single_user_id=user['id'],
        single_user_telegram_id=user['telegram_id'],
        single_user_username=user['username']
    )

    username_display = f"@{user['username']}" if user['username'] else str(user['telegram_id'])
    await message.answer(
        f"✅ Пользователь найден: {username_display}\n"
        f"ID: <code>{user['telegram_id']}</code>",
        parse_mode='HTML'
    )

    # Move to schedule selection
    text = (
        "⏰ <b>Когда отправить?</b>\n\n"
        "Выберите время отправки:"
    )

    await message.answer(text, parse_mode='HTML', reply_markup=schedule_keyboard())
    await state.set_state(BroadcastForm.select_schedule)


@router.callback_query(F.data.startswith("broadcast_audience_"), BroadcastForm.select_audience)
async def select_audience(callback: CallbackQuery, state: FSMContext):
    """Process audience selection"""
    audience = callback.data.replace("broadcast_audience_", "")
    await state.update_data(target_audience=audience)

    text = (
        "⏰ <b>Когда отправить?</b>\n\n"
        "Выберите время отправки:"
    )

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=schedule_keyboard())
    await state.set_state(BroadcastForm.select_schedule)
    await callback.answer()


@router.callback_query(F.data == "broadcast_send_now", BroadcastForm.select_schedule)
async def send_now(callback: CallbackQuery, state: FSMContext):
    """Send broadcast immediately"""
    await state.update_data(scheduled_at=None)
    await show_preview(callback, state)


@router.callback_query(F.data == "broadcast_schedule", BroadcastForm.select_schedule)
async def ask_schedule_time(callback: CallbackQuery, state: FSMContext):
    """Ask for schedule time"""
    text = (
        "⏰ <b>Время отправки</b>\n\n"
        "Введите дату и время в формате:\n"
        "<code>ДД.ММ.ГГГГ ЧЧ:ММ</code>\n\n"
        "Например: <code>29.01.2026 15:00</code>\n\n"
        "<i>Время указывается по МСК</i>"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel")
    ]])

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_schedule_time)
    await callback.answer()


@router.message(BroadcastForm.enter_schedule_time)
async def process_schedule_time(message: Message, state: FSMContext):
    """Process schedule time input"""
    try:
        # Parse datetime
        dt = datetime.strptime(message.text.strip(), "%d.%m.%Y %H:%M")
        dt_msk = MSK.localize(dt)

        # Check if in future
        now = datetime.now(MSK)
        if dt_msk <= now:
            await message.answer("❌ Время должно быть в будущем.")
            return

        await state.update_data(scheduled_at=dt_msk.replace(tzinfo=None))
        await message.answer(f"✅ Запланировано на: {dt_msk.strftime('%d.%m.%Y %H:%M')} МСК")

        # Show preview
        await show_preview_message(message, state)

    except ValueError:
        await message.answer("❌ Неверный формат. Используйте: ДД.ММ.ГГГГ ЧЧ:ММ")


async def show_preview(callback: CallbackQuery, state: FSMContext):
    """Show preview of broadcast"""
    await show_preview_message(callback.message, state, edit=True)
    await callback.answer()


async def show_preview_message(message: Message, state: FSMContext, edit: bool = False):
    """Show preview message"""
    db = await get_database()
    data = await state.get_data()

    # Get recipient count
    audience = data.get('target_audience', 'all')

    if audience == 'single':
        # Single user broadcast
        count = 1
        single_username = data.get('single_user_username')
        single_telegram_id = data.get('single_user_telegram_id')
        audience_display = f"@{single_username}" if single_username else str(single_telegram_id)
    else:
        query_conditions = ["is_active = TRUE", "is_blocked = FALSE"]

        if audience == 'free':
            query_conditions.append("subscription_id = 1")
        elif audience == 'pro':
            query_conditions.append("subscription_id = 2")
        elif audience == 'premium':
            query_conditions.append("subscription_id = 3")
        elif audience == 'unlimited':
            query_conditions.append("subscription_id = 4")

        where_clause = " AND ".join(query_conditions)
        count = await db.fetchval(f"SELECT COUNT(*) FROM users WHERE {where_clause}")
        audience_display = None

    # Build preview text
    audience_names = {
        'all': 'Все пользователи',
        'free': 'FREE',
        'pro': 'PRO',
        'premium': 'PREMIUM',
        'unlimited': 'UNLIMITED',
        'single': 'Один пользователь'
    }

    scheduled_at = data.get('scheduled_at')
    if scheduled_at:
        schedule_text = f"🕐 Запланировано: {scheduled_at.strftime('%d.%m.%Y %H:%M')} МСК"
    else:
        schedule_text = "🚀 Отправка: сразу после подтверждения"

    buttons_list = data.get('broadcast_buttons', [])
    buttons_text = ""
    if buttons_list:
        buttons_text = "\n🔘 Кнопки:\n" + "\n".join([f"  • {b['text']}" for b in buttons_list])

    media_text = ""
    if data.get('media_type'):
        media_text = f"\n📎 Медиа: {data['media_type']}"

    # Build audience line
    if audience == 'single' and audience_display:
        audience_line = f"👤 Получатель: <b>{audience_display}</b>"
    else:
        audience_line = f"👥 Аудитория: {audience_names.get(audience, audience)}\n📊 Получателей: <b>{count}</b>"

    preview_info = (
        f"📋 <b>Предпросмотр рассылки</b>\n\n"
        f"{audience_line}\n"
        f"{schedule_text}"
        f"{media_text}"
        f"{buttons_text}\n\n"
        f"━━━━━━━━━━━━━━━\n\n"
    )

    # Add message preview
    full_preview = preview_info + data.get('message_text', '')

    await state.update_data(recipients_count=count)
    await state.set_state(BroadcastForm.preview)

    try:
        if edit:
            await message.edit_text(full_preview, parse_mode='HTML', reply_markup=preview_keyboard())
        else:
            await message.answer(full_preview, parse_mode='HTML', reply_markup=preview_keyboard())
    except Exception as e:
        # If HTML parsing fails, try without parse_mode
        logger.warning(f"HTML parse error in preview: {e}, trying without parse_mode")
        try:
            if edit:
                await message.edit_text(full_preview, reply_markup=preview_keyboard())
            else:
                await message.answer(full_preview, reply_markup=preview_keyboard())
        except Exception as e2:
            logger.error(f"Failed to show preview: {e2}")
            error_text = "❌ Ошибка отображения превью. Возможно, текст содержит некорректный HTML."
            if edit:
                await message.edit_text(error_text, reply_markup=preview_keyboard())
            else:
                await message.answer(error_text, reply_markup=preview_keyboard())


@router.callback_query(F.data == "broadcast_edit_text", BroadcastForm.preview)
async def edit_broadcast_text(callback: CallbackQuery, state: FSMContext):
    """Edit broadcast text"""
    text = "✏️ Введите новый текст сообщения:"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel")
    ]])

    await callback.message.edit_text(text, reply_markup=keyboard)
    await state.set_state(BroadcastForm.enter_text)
    await callback.answer()


@router.callback_query(F.data == "broadcast_confirm", BroadcastForm.preview)
async def confirm_broadcast(callback: CallbackQuery, state: FSMContext):
    """Confirm and save broadcast"""
    db = await get_database()
    data = await state.get_data()

    user = await db.get_user(callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return

    # Save broadcast to database
    buttons_json = json.dumps(data.get('broadcast_buttons', [])) if data.get('broadcast_buttons') else None

    # For single user, encode telegram_id in target_audience
    target_audience = data.get('target_audience', 'all')
    if target_audience == 'single':
        single_telegram_id = data.get('single_user_telegram_id')
        target_audience = f"single_{single_telegram_id}"

    try:
        broadcast_id = await db.fetchval("""
            INSERT INTO scheduled_broadcasts (
                created_by, message_text, message_text_en,
                media_type, media_file_id, buttons,
                target_audience, scheduled_at, recipients_count
            ) VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7, $8, $9)
            RETURNING id
        """,
            user['id'],
            data.get('message_text'),
            data.get('message_text_en'),
            data.get('media_type'),
            data.get('media_file_id'),
            buttons_json,
            target_audience,
            data.get('scheduled_at'),
            data.get('recipients_count', 0)
        )

        scheduled_at = data.get('scheduled_at')
        if scheduled_at:
            status_text = f"⏰ Рассылка #{broadcast_id} запланирована на {scheduled_at.strftime('%d.%m.%Y %H:%M')} МСК"
        else:
            status_text = f"🚀 Рассылка #{broadcast_id} поставлена в очередь на отправку"

        await callback.message.edit_text(
            f"✅ {status_text}\n\n"
            f"📊 Получателей: {data.get('recipients_count', 0)}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="📋 К рассылкам", callback_data="admin_broadcast")
            ]])
        )

        logger.info(f"Broadcast #{broadcast_id} created by admin {callback.from_user.id}")

    except Exception as e:
        logger.error(f"Error creating broadcast: {e}", exc_info=True)
        await callback.message.edit_text(
            f"❌ Ошибка создания рассылки: {e}",
            reply_markup=broadcast_menu_keyboard()
        )

    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "broadcast_cancel")
async def cancel_broadcast(callback: CallbackQuery, state: FSMContext):
    """Cancel broadcast creation"""
    await state.clear()
    await show_broadcast_menu(callback, state)


@router.callback_query(F.data == "broadcast_scheduled")
async def show_scheduled_broadcasts(callback: CallbackQuery, state: FSMContext):
    """Show scheduled broadcasts"""
    db = await get_database()

    broadcasts = await db.fetch("""
        SELECT id, message_text, target_audience, scheduled_at, recipients_count, status
        FROM scheduled_broadcasts
        WHERE status = 'pending'
        ORDER BY COALESCE(scheduled_at, created_at)
        LIMIT 10
    """)

    if not broadcasts:
        text = "📋 <b>Запланированные рассылки</b>\n\nНет запланированных рассылок."
    else:
        text = "📋 <b>Запланированные рассылки:</b>\n\n"
        for b in broadcasts:
            sched = b['scheduled_at']
            sched_text = sched.strftime('%d.%m %H:%M') if sched else "Сейчас"
            preview = (b['message_text'][:50] + '...') if len(b['message_text']) > 50 else b['message_text']
            text += f"#{b['id']} | {sched_text} | 👥{b['recipients_count']}\n"
            text += f"<i>{preview}</i>\n\n"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_broadcast")
    ]])

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "broadcast_history")
async def show_broadcast_history(callback: CallbackQuery, state: FSMContext):
    """Show broadcast history"""
    db = await get_database()

    broadcasts = await db.fetch("""
        SELECT id, message_text, target_audience, sent_count, failed_count, status, completed_at
        FROM scheduled_broadcasts
        WHERE status IN ('completed', 'failed')
        ORDER BY completed_at DESC
        LIMIT 10
    """)

    if not broadcasts:
        text = "📊 <b>История рассылок</b>\n\nИстория пуста."
    else:
        text = "📊 <b>История рассылок:</b>\n\n"
        for b in broadcasts:
            status_emoji = "✅" if b['status'] == 'completed' else "❌"
            completed = b['completed_at'].strftime('%d.%m %H:%M') if b['completed_at'] else "-"
            text += f"{status_emoji} #{b['id']} | {completed}\n"
            text += f"   ✉️ {b['sent_count']} / ❌ {b['failed_count']}\n\n"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_broadcast")
    ]])

    await callback.message.edit_text(text, parse_mode='HTML', reply_markup=keyboard)
    await callback.answer()
