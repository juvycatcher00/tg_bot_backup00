#!/usr/bin/env python3
"""
User handlers for A&R Beat Packs system
Allows Pro+ users to browse and download beat/loop packs
"""

import logging
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database_postgresql_pgbouncer import get_database
from src.services.ar_service import get_ar_service
from src.keyboards.ar_keyboards import (
    ar_main_menu_keyboard,
    ar_sections_keyboard,
    ar_categories_keyboard,
    ar_packs_keyboard,
    ar_pack_confirm_keyboard,
    ar_cancel_keyboard,
    ar_download_complete_keyboard,
    ar_history_keyboard
)

logger = logging.getLogger(__name__)
router = Router()

# Minimum subscription level for A&R access (Pro = 2)
MIN_SUBSCRIPTION_LEVEL = 2


async def safe_edit_message(callback: CallbackQuery, text: str, reply_markup=None):
    """Helper to edit both photo captions and text messages"""
    try:
        if callback.message.photo:
            await callback.message.edit_caption(
                caption=text,
                reply_markup=reply_markup,
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode="HTML"
            )
    except Exception:
        await callback.message.answer(
            text=text,
            reply_markup=reply_markup,
            parse_mode="HTML"
        )


class ARStates(StatesGroup):
    """FSM states for A&R flow"""
    waiting_nickname = State()


async def check_subscription(user_id: int, telegram_id: int) -> tuple[bool, str, str]:
    """
    Check if user has required subscription level AND subscription is not expired.

    SECURITY FIX: Now also checks subscription_end_date to prevent access
    with expired subscriptions.

    Returns:
        (has_access, lang, error_message)
    """
    from datetime import datetime

    db = await get_database()
    user = await db.get_user(telegram_id)

    if not user:
        return False, 'ru', "Пользователь не найден"

    lang = user.get('lang', 'ru')
    # subscription_id: 1=Free, 2=Pro, 3=Premium, 4=Unlimited
    subscription_level = user.get('subscription_id', 1) or 1

    if subscription_level < MIN_SUBSCRIPTION_LEVEL:
        if lang == 'ru':
            msg = "⚠️ Для доступа к A&R требуется подписка Pro или выше.\n\nОбновите подписку в разделе 💎 Подписка"
        else:
            msg = "⚠️ A&R access requires Pro subscription or higher.\n\nUpgrade in 💎 Subscription section"
        return False, lang, msg

    # SECURITY FIX: Check if subscription has expired
    # subscription_end_date / subscription_expiry may be named differently in DB
    expiry_date = user.get('subscription_end_date') or user.get('subscription_expiry')
    if expiry_date:
        # Convert string to datetime if needed
        if isinstance(expiry_date, str):
            try:
                expiry_date = datetime.fromisoformat(expiry_date.replace('Z', '+00:00'))
            except ValueError:
                # Try parsing common formats
                for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%Y-%m-%dT%H:%M:%S']:
                    try:
                        expiry_date = datetime.strptime(expiry_date, fmt)
                        break
                    except ValueError:
                        continue
                else:
                    # Could not parse, skip expiry check
                    expiry_date = None

        if expiry_date and expiry_date < datetime.now():
            if lang == 'ru':
                msg = "⚠️ Ваша подписка истекла.\n\nПродлите подписку в разделе 💎 Подписка"
            else:
                msg = "⚠️ Your subscription has expired.\n\nRenew in 💎 Subscription section"
            return False, lang, msg

    return True, lang, ""


# ==================== Main Menu ====================

@router.callback_query(F.data == "ar_menu")
async def show_ar_menu(callback: CallbackQuery, state: FSMContext):
    """Show main A&R menu"""
    await state.clear()

    has_access, lang, error = await check_subscription(0, callback.from_user.id)

    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    if lang == 'ru':
        text = (
            "🎵 <b>A&R</b>\n\n"
            "Выберите тип контента:"
        )
    else:
        text = (
            "🎵 <b>A&R</b>\n\n"
            "Select content type:"
        )

    await safe_edit_message(callback, text, ar_main_menu_keyboard(lang))
    await callback.answer()


# ==================== How It Works ====================

@router.callback_query(F.data == "ar_how_it_works")
async def show_how_it_works(callback: CallbackQuery):
    """Show how A&R works"""
    has_access, lang, error = await check_subscription(0, callback.from_user.id)

    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    if lang == 'ru':
        text = (
            "❔ <b>Как это работает?</b>\n\n"
            "В этом разделе предоставлен материал для A&R со стороны пользователя.\n\n"
            "Если вдруг вам понадобился материал, то вы с лёгкостью можете "
            "взять наш и отправить его вашему артисту/продюсеру.\n\n"
            "<i>Подробнее о сплитах и разделении гонораров вы можете ознакомиться в "
            "<a href='https://telegra.ph/FAQ--AR-BOT-01-18'>FAQ</a>.</i>"
        )
    else:
        text = (
            "❔ <b>How it works?</b>\n\n"
            "This section provides A&R material from the user's side.\n\n"
            "If you urgently need material, you can easily take ours and send it "
            "to your artist/producer.\n\n"
            "<i>Learn more about splits and royalty sharing in the "
            "<a href='https://telegra.ph/FAQ--AR-BOT-01-18'>FAQ</a>.</i>"
        )

    # Back button to A&R menu
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад" if lang == 'ru' else "◀️ Back", callback_data="ar_menu")]
    ])

    await safe_edit_message(callback, text, keyboard)
    await callback.answer()


# ==================== Content Type Selection ====================

@router.callback_query(F.data.startswith("ar_type_"))
async def select_content_type(callback: CallbackQuery, state: FSMContext):
    """User selected beats or loops"""
    content_type = callback.data.replace("ar_type_", "")

    # Validate content_type
    if content_type not in ('beats', 'loops'):
        await callback.answer("❌ Invalid content type", show_alert=True)
        return

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    ar_service = get_ar_service()
    sections = await ar_service.get_sections(content_type)

    if not sections:
        if lang == 'ru':
            await callback.answer("Разделы пока не добавлены", show_alert=True)
        else:
            await callback.answer("No sections available yet", show_alert=True)
        return

    # Store content type in state
    await state.update_data(content_type=content_type)

    type_name = "Биты" if content_type == "beats" else "Лупы"
    if lang != 'ru':
        type_name = "Beats" if content_type == "beats" else "Loops"

    if lang == 'ru':
        text = f"🎵 <b>{type_name}</b>\n\nВыберите раздел:"
    else:
        text = f"🎵 <b>{type_name}</b>\n\nSelect section:"

    await safe_edit_message(callback, text, ar_sections_keyboard(sections, content_type, lang))
    await callback.answer()


# ==================== Section Selection ====================

@router.callback_query(F.data.startswith("ar_section_"))
async def select_section(callback: CallbackQuery, state: FSMContext):
    """User selected a section (DARK, RNB, etc.)"""
    section_id = int(callback.data.replace("ar_section_", ""))

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    ar_service = get_ar_service()
    section = await ar_service.get_section(section_id)

    if not section:
        await callback.answer("Section not found", show_alert=True)
        return

    categories = await ar_service.get_categories(section_id)

    if not categories:
        if lang == 'ru':
            await callback.answer("Категории пока не добавлены", show_alert=True)
        else:
            await callback.answer("No categories available yet", show_alert=True)
        return

    # Get content_type from section data (more reliable than state)
    content_type = section.get('content_type', 'beats')

    await state.update_data(section_id=section_id, section_name=section['name'], content_type=content_type)

    # Build text with description if available
    description = section.get('description', '')
    if lang == 'ru':
        if description:
            text = f"📁 <b>{section['name']}</b>\n\n<i>{description}</i>\n\nВыберите категорию:"
        else:
            text = f"📁 <b>{section['name']}</b>\n\nВыберите категорию:"
    else:
        if description:
            text = f"📁 <b>{section['name']}</b>\n\n<i>{description}</i>\n\nSelect category:"
        else:
            text = f"📁 <b>{section['name']}</b>\n\nSelect category:"

    await safe_edit_message(callback, text, ar_categories_keyboard(categories, section_id, section['name'], lang, content_type))
    await callback.answer()


# ==================== Category Selection ====================

@router.callback_query(F.data.startswith("ar_category_"))
async def select_category(callback: CallbackQuery, state: FSMContext):
    """User selected a category (DARK [PIANO], etc.)"""
    category_id = int(callback.data.replace("ar_category_", ""))

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    ar_service = get_ar_service()
    category = await ar_service.get_category(category_id)

    if not category:
        await callback.answer("Category not found", show_alert=True)
        return

    packs = await ar_service.get_packs(category_id)

    await state.update_data(category_id=category_id, category_name=category['name'])

    # Build text with description if available
    description = category.get('description', '')
    if lang == 'ru':
        if description:
            text = f"📂 <b>{category['name']}</b>\n\n<i>{description}</i>\n\nВыберите пак:"
        else:
            text = f"📂 <b>{category['name']}</b>\n\nВыберите пак:"
    else:
        if description:
            text = f"📂 <b>{category['name']}</b>\n\n<i>{description}</i>\n\nSelect pack:"
        else:
            text = f"📂 <b>{category['name']}</b>\n\nSelect pack:"

    await safe_edit_message(callback, text, ar_packs_keyboard(packs, category_id, category['name'], lang))
    await callback.answer()


# ==================== Back Navigation ====================

@router.callback_query(F.data.startswith("ar_back_to_section_"))
async def back_to_section(callback: CallbackQuery, state: FSMContext):
    """Go back to section from packs list - show categories"""
    category_id = int(callback.data.replace("ar_back_to_section_", ""))

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    ar_service = get_ar_service()
    category = await ar_service.get_category(category_id)

    if not category:
        await callback.answer("Category not found", show_alert=True)
        return

    section_id = category['section_id']
    section = await ar_service.get_section(section_id)

    if not section:
        await callback.answer("Section not found", show_alert=True)
        return

    categories = await ar_service.get_categories(section_id)

    # Get content_type from section data (more reliable than state)
    content_type = section.get('content_type', 'beats')

    # Build text with description if available
    description = section.get('description', '')
    if lang == 'ru':
        if description:
            text = f"📁 <b>{section['name']}</b>\n\n<i>{description}</i>\n\nВыберите категорию:"
        else:
            text = f"📁 <b>{section['name']}</b>\n\nВыберите категорию:"
    else:
        if description:
            text = f"📁 <b>{section['name']}</b>\n\n<i>{description}</i>\n\nSelect category:"
        else:
            text = f"📁 <b>{section['name']}</b>\n\nSelect category:"

    await safe_edit_message(callback, text, ar_categories_keyboard(categories, section_id, section['name'], lang, content_type))
    await callback.answer()


@router.callback_query(F.data.startswith("ar_back_to_category_"))
async def back_to_category(callback: CallbackQuery, state: FSMContext):
    """Go back to category from pack details - show packs list"""
    pack_id = int(callback.data.replace("ar_back_to_category_", ""))

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    ar_service = get_ar_service()
    pack = await ar_service.get_pack(pack_id)

    if not pack:
        await callback.answer("Pack not found", show_alert=True)
        return

    category_id = pack['category_id']
    category = await ar_service.get_category(category_id)

    if not category:
        await callback.answer("Category not found", show_alert=True)
        return

    packs = await ar_service.get_packs(category_id)

    # Build text with description if available
    description = category.get('description', '')
    if lang == 'ru':
        if description:
            text = f"📂 <b>{category['name']}</b>\n\n<i>{description}</i>\n\nВыберите пак:"
        else:
            text = f"📂 <b>{category['name']}</b>\n\nВыберите пак:"
    else:
        if description:
            text = f"📂 <b>{category['name']}</b>\n\n<i>{description}</i>\n\nSelect pack:"
        else:
            text = f"📂 <b>{category['name']}</b>\n\nSelect pack:"

    await safe_edit_message(callback, text, ar_packs_keyboard(packs, category_id, category['name'], lang))
    await callback.answer()


# ==================== Pack Selection ====================

@router.callback_query(F.data.startswith("ar_pack_"))
async def select_pack(callback: CallbackQuery, state: FSMContext):
    """User selected a pack"""
    pack_id = int(callback.data.replace("ar_pack_", ""))

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    ar_service = get_ar_service()
    pack = await ar_service.get_pack(pack_id)

    if not pack:
        await callback.answer("Pack not found", show_alert=True)
        return

    files = await ar_service.get_pack_files(pack_id)

    await state.update_data(pack_id=pack_id, pack_name=pack['name'])

    # Format files list
    files_list = ""
    for i, f in enumerate(files[:10], 1):
        bpm_str = f" ({f['bpm']} BPM)" if f['bpm'] else ""
        files_list += f"  {i}. {f['parsed_name']}{bpm_str}\n"

    if lang == 'ru':
        text = (
            f"📦 <b>{pack['name']}</b>\n\n"
            f"📁 Категория: {pack['category_name']}\n"
            f"🎵 Файлов: {pack['files_count']}\n\n"
            f"<b>Содержимое:</b>\n{files_list}\n"
            f"Нажмите <b>Получить</b> чтобы скачать пак."
        )
    else:
        text = (
            f"📦 <b>{pack['name']}</b>\n\n"
            f"📁 Category: {pack['category_name']}\n"
            f"🎵 Files: {pack['files_count']}\n\n"
            f"<b>Contents:</b>\n{files_list}\n"
            f"Click <b>Get Pack</b> to download."
        )

    await safe_edit_message(callback, text, ar_pack_confirm_keyboard(pack_id, lang))
    await callback.answer()


# ==================== Confirm & Nickname ====================

@router.callback_query(F.data.startswith("ar_confirm_"))
async def confirm_pack(callback: CallbackQuery, state: FSMContext):
    """User confirmed pack - ask for nickname"""
    pack_id = int(callback.data.replace("ar_confirm_", ""))

    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    await state.update_data(pack_id=pack_id)
    await state.set_state(ARStates.waiting_nickname)

    if lang == 'ru':
        text = (
            "✍️ <b>Введите ваш @nickname</b>\n\n"
            "Этот никнейм будет добавлен в название каждого файла.\n\n"
            "Пример: @your_name"
        )
    else:
        text = (
            "✍️ <b>Enter your @nickname</b>\n\n"
            "This nickname will be added to each file name.\n\n"
            "Example: @your_name"
        )

    await safe_edit_message(callback, text, ar_cancel_keyboard(lang))
    await callback.answer()


@router.callback_query(F.data == "ar_cancel_nickname")
async def cancel_nickname(callback: CallbackQuery, state: FSMContext):
    """Cancel nickname input"""
    await state.clear()
    await show_ar_menu(callback, state)


@router.message(ARStates.waiting_nickname)
async def process_nickname(message: Message, state: FSMContext):
    """Process user's nickname and send files"""
    import re

    nickname = message.text.strip()

    # Validate nickname
    if not nickname:
        await message.answer("❌ Пожалуйста, введите никнейм")
        return

    # Remove @ if present
    nickname = nickname.lstrip('@')

    # Validate format
    if len(nickname) < 2 or len(nickname) > 32:
        await message.answer("❌ Никнейм должен быть от 2 до 32 символов")
        return

    # Validate characters - only allow alphanumeric, underscores, dots (safe for filenames)
    if not re.match(r'^[a-zA-Z0-9_\.]+$', nickname):
        await message.answer("❌ Никнейм может содержать только буквы, цифры, _ и .")
        return

    db = await get_database()
    user = await db.get_user(message.from_user.id)
    lang = user.get('lang', 'ru') if user else 'ru'
    user_id = user['id'] if user else 0

    data = await state.get_data()
    pack_id = data.get('pack_id')

    if not pack_id:
        await message.answer("❌ Ошибка: пак не найден. Начните заново.")
        await state.clear()
        return

    ar_service = get_ar_service()
    pack = await ar_service.get_pack(pack_id)

    if not pack:
        await message.answer("❌ Пак не найден")
        await state.clear()
        return

    # Send loading message
    if lang == 'ru':
        loading_msg = await message.answer(
            f"📦 <b>Подготовка пака...</b>\n\n"
            f"🎵 {pack['name']}\n"
            f"👤 @{nickname}\n\n"
            f"⏳ Отправка файлов...",
            parse_mode="HTML"
        )
    else:
        loading_msg = await message.answer(
            f"📦 <b>Preparing pack...</b>\n\n"
            f"🎵 {pack['name']}\n"
            f"👤 @{nickname}\n\n"
            f"⏳ Sending files...",
            parse_mode="HTML"
        )

    # Send files
    success, sent_count, error = await ar_service.send_pack_to_user(
        bot=message.bot,
        user_id=user_id,
        telegram_id=message.from_user.id,
        pack_id=pack_id,
        nickname=nickname
    )

    # Delete loading message
    # SECURITY FIX: Replace bare except with specific exception handling
    try:
        await loading_msg.delete()
    except Exception as e:
        logger.debug(f"Could not delete loading message: {e}")

    await state.clear()

    if success and sent_count > 0:
        if lang == 'ru':
            text = (
                f"✅ <b>Готово!</b>\n\n"
                f"📦 {pack['name']}\n"
                f"🎵 Отправлено файлов: {sent_count}\n"
                f"👤 Никнейм: @{nickname}"
            )
        else:
            text = (
                f"✅ <b>Done!</b>\n\n"
                f"📦 {pack['name']}\n"
                f"🎵 Files sent: {sent_count}\n"
                f"👤 Nickname: @{nickname}"
            )

        await message.answer(
            text=text,
            reply_markup=ar_download_complete_keyboard(lang),
            parse_mode="HTML"
        )
    else:
        if lang == 'ru':
            await message.answer(
                f"❌ Ошибка при отправке файлов: {error}\n\nПопробуйте позже.",
                reply_markup=ar_download_complete_keyboard(lang)
            )
        else:
            await message.answer(
                f"❌ Error sending files: {error}\n\nPlease try again later.",
                reply_markup=ar_download_complete_keyboard(lang)
            )


# ==================== History ====================

@router.callback_query(F.data == "ar_history")
async def show_history(callback: CallbackQuery, state: FSMContext):
    """Show user's download history"""
    has_access, lang, error = await check_subscription(0, callback.from_user.id)
    if not has_access:
        await callback.answer(error, show_alert=True)
        return

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.answer("User not found", show_alert=True)
        return

    ar_service = get_ar_service()
    downloads = await ar_service.get_user_downloads(user['id'], limit=10)

    if lang == 'ru':
        text = "📜 <b>История скачиваний</b>\n\n"
        if downloads:
            for dl in downloads[:5]:
                date_str = dl['downloaded_at'].strftime('%d.%m.%Y %H:%M')
                text += f"• {dl['pack_name']} (@{dl['nickname']})\n  {date_str}\n\n"
        else:
            text += "История пуста"
    else:
        text = "📜 <b>Download History</b>\n\n"
        if downloads:
            for dl in downloads[:5]:
                date_str = dl['downloaded_at'].strftime('%d.%m.%Y %H:%M')
                text += f"• {dl['pack_name']} (@{dl['nickname']})\n  {date_str}\n\n"
        else:
            text += "History is empty"

    await safe_edit_message(callback, text, ar_history_keyboard(downloads, lang))
    await callback.answer()


# ==================== Empty/Noop ====================

@router.callback_query(F.data == "ar_empty")
async def ar_empty_handler(callback: CallbackQuery):
    """Handle empty state"""
    await callback.answer()
