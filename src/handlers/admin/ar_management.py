#!/usr/bin/env python3
"""
Admin handlers for A&R Beat Packs management
Allows admins to create packs, upload files, and manage content
"""

import logging
import asyncio
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from database_postgresql_pgbouncer import get_database
from src.services.ar_service import get_ar_service, parse_beat_filename
from src.keyboards.ar_keyboards import (
    ar_admin_menu_keyboard,
    ar_admin_content_type_keyboard,
    ar_admin_sections_keyboard,
    ar_admin_categories_keyboard,
    ar_admin_pack_created_keyboard,
    ar_admin_files_uploaded_keyboard,
    ar_admin_packs_list_keyboard,
    ar_admin_cancel_keyboard
)

logger = logging.getLogger(__name__)
router = Router()


# ==================== Debug Handler REMOVED ====================
# The debug handler was catching ALL audio/document messages and blocking them
# from reaching user handlers. Removed to fix file upload issues.
# AR admin file uploads are now handled by the proper state-based handler below.


async def _process_ar_file(message: Message, state: FSMContext):
    """Process AR admin file upload (called from debug handler)"""
    data = await state.get_data()
    pack_id = data.get('pack_id')

    if not pack_id:
        await message.answer("❌ Ошибка: пак не найден")
        return

    ar_service = get_ar_service()

    # Check file count
    existing_files = await ar_service.get_pack_files(pack_id)
    if len(existing_files) >= 10:
        await message.answer("❌ Максимум 10 файлов в паке")
        return

    # Allowed audio file extensions
    ALLOWED_EXTENSIONS = {'mp3', 'wav', 'flac', 'm4a', 'ogg', 'aac', 'aiff'}

    # Get file info
    if message.audio:
        file_id = message.audio.file_id
        file_name = message.audio.file_name or f"audio_{message.audio.file_unique_id}.mp3"
    elif message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name or f"file_{message.document.file_unique_id}"

        # Validate file extension for documents
        ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
        if ext not in ALLOWED_EXTENSIONS:
            await message.answer(f"❌ Неподдерживаемый формат файла.\n\nРазрешены: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
            return
    else:
        return

    # Parse filename
    parsed = parse_beat_filename(file_name)

    # Save to database
    await ar_service.add_pack_file(
        pack_id=pack_id,
        file_id=file_id,
        original_name=file_name,
        parsed_name=parsed['name'],
        bpm=parsed['bpm'],
        file_extension=parsed['extension']
    )

    # Track uploaded count in this session
    session_count = data.get('session_upload_count', 0) + 1
    await state.update_data(session_upload_count=session_count)

    # Get total files count and pack info
    files = await ar_service.get_pack_files(pack_id)
    pack = await ar_service.get_pack(pack_id)

    # Show updated status with action buttons
    files_list = ""
    for i, f in enumerate(files, 1):
        bpm_str = f" ({f['bpm']} BPM)" if f['bpm'] else ""
        files_list += f"  {i}. {f['parsed_name']}{bpm_str}\n"

    text = (
        f"📦 <b>{pack['name']}</b>\n"
        f"📂 {pack['category_name']}\n\n"
        f"<b>Загружено файлов: {len(files)}/10</b>\n\n"
        f"{files_list}\n"
        f"Отправьте ещё файлы или сохраните пак."
    )

    await message.answer(
        text=text,
        reply_markup=ar_admin_files_uploaded_keyboard(pack_id, files),
        parse_mode="HTML"
    )


class ARAdminStates(StatesGroup):
    """FSM states for admin A&R management"""
    selecting_section = State()
    selecting_category = State()
    entering_pack_name = State()
    uploading_files = State()
    editing_file_name = State()
    editing_file_bpm = State()


async def is_admin(telegram_id: int) -> bool:
    """Check if user is admin"""
    db = await get_database()
    user = await db.get_user(telegram_id)
    if not user:
        return False
    return user.get('role') in ['admin', 'super_admin', 'moderator']


async def safe_edit_message(callback: CallbackQuery, text: str, reply_markup=None):
    """Safely edit message - handles both photo and text messages"""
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
    except Exception as e:
        logger.debug(f"Could not edit message: {e}")
        await callback.message.answer(
            text=text,
            reply_markup=reply_markup,
            parse_mode="HTML"
        )


# ==================== Admin Menu ====================

@router.callback_query(F.data == "ar_admin_menu")
async def show_ar_admin_menu(callback: CallbackQuery, state: FSMContext):
    """Show admin A&R management menu"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    await state.clear()

    ar_service = get_ar_service()
    stats = await ar_service.get_global_stats()

    text = (
        "📦 <b>Управление A&R Паками</b>\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Паков: {stats['total_packs']}\n"
        f"• Файлов: {stats['total_files']}\n"
        f"• Скачиваний: {stats['total_downloads']}"
    )

    await safe_edit_message(callback, text, ar_admin_menu_keyboard())
    await callback.answer()


# ==================== Create Pack Flow ====================

@router.callback_query(F.data == "ar_admin_create_pack")
async def start_create_pack(callback: CallbackQuery, state: FSMContext):
    """Start pack creation - select content type first"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    await state.clear()

    text = "📁 <b>Создание пака</b>\n\nВыберите тип контента:"

    await safe_edit_message(callback, text, ar_admin_content_type_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("ar_admin_type_"))
async def select_content_type(callback: CallbackQuery, state: FSMContext):
    """Content type selected - show sections"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    content_type = callback.data.replace("ar_admin_type_", "")  # 'beats' or 'loops'

    # Validate content_type to prevent injection
    if content_type not in ('beats', 'loops'):
        await callback.answer("❌ Неверный тип контента", show_alert=True)
        return

    ar_service = get_ar_service()
    sections = await ar_service.get_sections(content_type)

    await state.update_data(content_type=content_type)
    await state.set_state(ARAdminStates.selecting_section)

    type_name = "🎵 Биты" if content_type == 'beats' else "🔁 Лупы"
    text = f"📁 <b>Создание пака - {type_name}</b>\n\nВыберите раздел:"

    await safe_edit_message(callback, text, ar_admin_sections_keyboard(sections, 'create'))
    await callback.answer()


@router.callback_query(F.data.startswith("ar_admin_create_section_"))
async def select_section_for_pack(callback: CallbackQuery, state: FSMContext):
    """Section selected - show categories"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    section_id = int(callback.data.replace("ar_admin_create_section_", ""))

    ar_service = get_ar_service()
    section = await ar_service.get_section(section_id)
    categories = await ar_service.get_categories(section_id)

    await state.update_data(section_id=section_id, section_name=section['name'])
    await state.set_state(ARAdminStates.selecting_category)

    text = f"📁 <b>{section['name']}</b>\n\nВыберите категорию:"

    await safe_edit_message(callback, text, ar_admin_categories_keyboard(categories, 'create'))
    await callback.answer()


@router.callback_query(F.data.startswith("ar_admin_create_category_"))
async def select_category_for_pack(callback: CallbackQuery, state: FSMContext):
    """Category selected - ask for pack name"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    category_id = int(callback.data.replace("ar_admin_create_category_", ""))

    ar_service = get_ar_service()
    category = await ar_service.get_category(category_id)

    await state.update_data(category_id=category_id, category_name=category['name'])
    await state.set_state(ARAdminStates.entering_pack_name)

    text = (
        f"📂 <b>{category['name']}</b>\n\n"
        "Введите название пака:\n\n"
        "Пример: <code>BEATPACK 01.24.2026</code>"
    )

    await safe_edit_message(callback, text, ar_admin_cancel_keyboard())
    await callback.answer()


@router.message(ARAdminStates.entering_pack_name)
async def process_pack_name(message: Message, state: FSMContext):
    """Process pack name and create pack"""
    if not await is_admin(message.from_user.id):
        return

    pack_name = message.text.strip()

    if len(pack_name) < 3:
        await message.answer("❌ Название должно быть минимум 3 символа")
        return

    if len(pack_name) > 100:
        await message.answer("❌ Название не должно превышать 100 символов")
        return

    # Sanitize HTML special characters to prevent injection
    pack_name = pack_name.replace('<', '').replace('>', '').replace('&', '')

    data = await state.get_data()
    category_id = data.get('category_id')
    category_name = data.get('category_name')

    db = await get_database()
    user = await db.get_user(message.from_user.id)
    user_id = user['id'] if user else None

    ar_service = get_ar_service()
    pack_id = await ar_service.create_pack(category_id, pack_name, user_id)

    await state.update_data(pack_id=pack_id, pack_name=pack_name)
    await state.set_state(ARAdminStates.uploading_files)
    current_state = await state.get_state()
    logger.info(f"📤 Pack created. State set to: {current_state} for user {message.from_user.id}")
    print(f"📤 Pack created. State set to: {current_state} for user {message.from_user.id}")

    text = (
        f"✅ <b>Пак создан!</b>\n\n"
        f"📦 {pack_name}\n"
        f"📂 {category_name}\n\n"
        f"Теперь отправьте аудиофайлы (до 10 штук).\n"
        f"Бот автоматически распарсит название и BPM."
    )

    await message.answer(
        text=text,
        reply_markup=ar_admin_pack_created_keyboard(pack_id),
        parse_mode="HTML"
    )


# ==================== Upload Files ====================

@router.callback_query(F.data.startswith("ar_admin_upload_"))
async def start_file_upload(callback: CallbackQuery, state: FSMContext):
    """Start uploading files to pack"""
    logger.info(f"📤 start_file_upload called for user {callback.from_user.id}")
    print(f"📤 start_file_upload called for user {callback.from_user.id}")

    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    pack_id = int(callback.data.replace("ar_admin_upload_", ""))

    await state.update_data(pack_id=pack_id)
    await state.set_state(ARAdminStates.uploading_files)
    current_state = await state.get_state()
    logger.info(f"📤 State set to: {current_state} for user {callback.from_user.id}")
    print(f"📤 State set to: {current_state} for user {callback.from_user.id}")

    ar_service = get_ar_service()
    pack = await ar_service.get_pack(pack_id)
    files = await ar_service.get_pack_files(pack_id)

    text = (
        f"📤 <b>Загрузка файлов</b>\n\n"
        f"📦 {pack['name']}\n"
        f"📁 Загружено: {len(files)} файлов\n\n"
        f"Отправьте аудиофайлы (mp3, wav, flac).\n"
        f"Максимум 10 файлов в паке."
    )

    await safe_edit_message(callback, text, ar_admin_cancel_keyboard())
    await callback.answer()


@router.message(ARAdminStates.uploading_files, F.audio | F.document)
async def process_file_upload(message: Message, state: FSMContext):
    """Process uploaded file"""
    logger.info(f"📤 AR Admin file upload handler triggered for user {message.from_user.id}")
    print(f"📤 AR Admin file upload handler triggered for user {message.from_user.id}")

    if not await is_admin(message.from_user.id):
        logger.warning(f"User {message.from_user.id} is not admin, skipping")
        return

    data = await state.get_data()
    pack_id = data.get('pack_id')

    if not pack_id:
        await message.answer("❌ Ошибка: пак не найден")
        return

    ar_service = get_ar_service()

    # Check file count
    existing_files = await ar_service.get_pack_files(pack_id)
    if len(existing_files) >= 10:
        await message.answer("❌ Максимум 10 файлов в паке")
        return

    # Allowed audio file extensions
    ALLOWED_EXTENSIONS = {'mp3', 'wav', 'flac', 'm4a', 'ogg', 'aac', 'aiff'}

    # Get file info
    if message.audio:
        file_id = message.audio.file_id
        file_name = message.audio.file_name or f"audio_{message.audio.file_unique_id}.mp3"
    elif message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name or f"file_{message.document.file_unique_id}"

        # Validate file extension for documents
        ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
        if ext not in ALLOWED_EXTENSIONS:
            await message.answer(f"❌ Неподдерживаемый формат файла.\n\nРазрешены: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
            return
    else:
        await message.answer("❌ Отправьте аудиофайл")
        return

    # Parse filename
    parsed = parse_beat_filename(file_name)

    # Save to database
    file_record_id = await ar_service.add_pack_file(
        pack_id=pack_id,
        file_id=file_id,
        original_name=file_name,
        parsed_name=parsed['name'],
        bpm=parsed['bpm'],
        file_extension=parsed['extension']
    )

    # Track uploaded count in this session
    session_count = data.get('session_upload_count', 0) + 1
    await state.update_data(session_upload_count=session_count)

    # Get total files count
    files = await ar_service.get_pack_files(pack_id)

    # Brief confirmation - just update count (no verbose messages)
    # Will be deleted after a short delay to keep chat clean
    try:
        confirm_msg = await message.answer(f"✅ {len(files)}/10")
        await asyncio.sleep(1.5)
        await confirm_msg.delete()
    except:
        pass  # Ignore if can't delete


# ==================== Save/Delete Pack ====================

@router.callback_query(F.data.startswith("ar_admin_save_pack_"))
async def save_pack(callback: CallbackQuery, state: FSMContext):
    """Save pack (finalize)"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    pack_id = int(callback.data.replace("ar_admin_save_pack_", ""))

    ar_service = get_ar_service()
    pack = await ar_service.get_pack(pack_id)
    files = await ar_service.get_pack_files(pack_id)

    # Build files list
    files_list = ""
    for i, f in enumerate(files, 1):
        bpm_str = f" ({f['bpm']} BPM)" if f['bpm'] else ""
        files_list += f"  {i}. {f['parsed_name']}{bpm_str}\n"

    await state.clear()

    text = (
        f"✅ <b>Пак сохранён!</b>\n\n"
        f"📦 {pack['name']}\n"
        f"📂 {pack['category_name']}\n"
        f"🎵 Файлов: {len(files)}\n\n"
        f"<b>Загружено:</b>\n{files_list}\n"
        f"Пак доступен пользователям с подпиской Pro+."
    )

    await safe_edit_message(callback, text, ar_admin_menu_keyboard())
    await callback.answer("✅ Пак сохранён!")


@router.callback_query(F.data.startswith("ar_admin_delete_pack_"))
async def delete_pack(callback: CallbackQuery, state: FSMContext):
    """Delete pack"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    pack_id = int(callback.data.replace("ar_admin_delete_pack_", ""))

    ar_service = get_ar_service()
    await ar_service.delete_pack(pack_id)

    await state.clear()

    await safe_edit_message(callback, "🗑 <b>Пак удалён</b>", ar_admin_menu_keyboard())
    await callback.answer("🗑 Пак удалён")


# ==================== Edit File ====================

@router.callback_query(F.data.startswith("ar_admin_edit_file_"))
async def edit_file(callback: CallbackQuery, state: FSMContext):
    """Edit file name/BPM"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    file_id = int(callback.data.replace("ar_admin_edit_file_", ""))

    await state.update_data(editing_file_id=file_id)
    await state.set_state(ARAdminStates.editing_file_name)

    text = (
        "✏️ <b>Редактирование файла</b>\n\n"
        "Введите новое название (без BPM):\n\n"
        "Пример: <code>Smooth Vibes</code>"
    )

    await safe_edit_message(callback, text, ar_admin_cancel_keyboard())
    await callback.answer()


@router.message(ARAdminStates.editing_file_name)
async def process_edit_file_name(message: Message, state: FSMContext):
    """Process new file name"""
    if not await is_admin(message.from_user.id):
        return

    new_name = message.text.strip()

    if len(new_name) < 1:
        await message.answer("❌ Введите название")
        return

    await state.update_data(new_parsed_name=new_name)
    await state.set_state(ARAdminStates.editing_file_bpm)

    text = (
        f"✅ Название: <b>{new_name}</b>\n\n"
        "Теперь введите BPM (число от 60 до 200):\n\n"
        "Или отправьте <code>0</code> если BPM неизвестен."
    )

    await message.answer(text, parse_mode="HTML")


@router.message(ARAdminStates.editing_file_bpm)
async def process_edit_file_bpm(message: Message, state: FSMContext):
    """Process new BPM and save"""
    if not await is_admin(message.from_user.id):
        return

    try:
        bpm = int(message.text.strip())
        if bpm != 0 and (bpm < 60 or bpm > 200):
            await message.answer("❌ BPM должен быть от 60 до 200 (или 0)")
            return
        if bpm == 0:
            bpm = None
    except ValueError:
        await message.answer("❌ Введите число")
        return

    data = await state.get_data()
    file_id = data.get('editing_file_id')
    new_name = data.get('new_parsed_name')
    pack_id = data.get('pack_id')

    ar_service = get_ar_service()
    await ar_service.update_pack_file(file_id, new_name, bpm)

    # Show updated files
    files = await ar_service.get_pack_files(pack_id)

    await state.set_state(ARAdminStates.uploading_files)

    bpm_str = f"({bpm} BPM)" if bpm else "(? BPM)"
    text = (
        f"✅ Файл обновлён!\n\n"
        f"🎵 <b>{new_name}</b> {bpm_str}\n\n"
        f"Продолжайте загрузку или сохраните пак."
    )

    await message.answer(
        text=text,
        reply_markup=ar_admin_files_uploaded_keyboard(pack_id, files),
        parse_mode="HTML"
    )


# ==================== List Packs ====================

@router.callback_query(F.data == "ar_admin_list_packs")
async def list_packs(callback: CallbackQuery, state: FSMContext):
    """Show list of all packs"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    db = await get_database()
    packs = await db.fetch("""
        SELECT p.id, p.name, p.release_date,
               (SELECT COUNT(*) FROM ar_pack_files WHERE pack_id = p.id) as files_count,
               c.name as category_name
        FROM ar_packs p
        JOIN ar_categories c ON p.category_id = c.id
        WHERE p.is_active = true
        ORDER BY p.created_at DESC
    """)

    packs_list = [dict(p) for p in packs]

    text = f"📋 <b>Список паков</b>\n\nВсего: {len(packs_list)}"

    await safe_edit_message(callback, text, ar_admin_packs_list_keyboard(packs_list))
    await callback.answer()


@router.callback_query(F.data.startswith("ar_admin_packs_page_"))
async def packs_page(callback: CallbackQuery, state: FSMContext):
    """Navigate pack pages"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    page = int(callback.data.replace("ar_admin_packs_page_", ""))

    db = await get_database()
    packs = await db.fetch("""
        SELECT p.id, p.name, p.release_date,
               (SELECT COUNT(*) FROM ar_pack_files WHERE pack_id = p.id) as files_count
        FROM ar_packs p
        WHERE p.is_active = true
        ORDER BY p.created_at DESC
    """)

    packs_list = [dict(p) for p in packs]

    text = f"📋 <b>Список паков</b>\n\nВсего: {len(packs_list)}"

    await safe_edit_message(callback, text, ar_admin_packs_list_keyboard(packs_list, page))
    await callback.answer()


@router.callback_query(F.data.startswith("ar_admin_view_pack_"))
async def view_pack(callback: CallbackQuery, state: FSMContext):
    """View pack details"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    pack_id = int(callback.data.replace("ar_admin_view_pack_", ""))

    ar_service = get_ar_service()
    pack = await ar_service.get_pack(pack_id)
    files = await ar_service.get_pack_files(pack_id)
    stats = await ar_service.get_pack_stats(pack_id)

    files_list = ""
    for i, f in enumerate(files, 1):
        bpm_str = f"({f['bpm']} BPM)" if f['bpm'] else ""
        files_list += f"  {i}. {f['parsed_name']} {bpm_str}\n"

    text = (
        f"📦 <b>{pack['name']}</b>\n\n"
        f"📂 {pack['category_name']}\n"
        f"🎵 Файлов: {pack['files_count']}\n"
        f"📥 Скачиваний: {stats['total_downloads']}\n"
        f"👥 Уникальных: {stats['unique_users']}\n\n"
        f"<b>Файлы:</b>\n{files_list}"
    )

    await state.update_data(pack_id=pack_id)

    await safe_edit_message(callback, text, ar_admin_files_uploaded_keyboard(pack_id, files))
    await callback.answer()


# ==================== Statistics ====================

@router.callback_query(F.data == "ar_admin_stats")
async def show_stats(callback: CallbackQuery, state: FSMContext):
    """Show A&R statistics"""
    if not await is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return

    ar_service = get_ar_service()
    stats = await ar_service.get_global_stats()

    db = await get_database()

    # Top downloaded packs
    top_packs = await db.fetch("""
        SELECT p.name, COUNT(d.id) as downloads
        FROM ar_packs p
        LEFT JOIN ar_downloads d ON p.id = d.pack_id
        GROUP BY p.id, p.name
        ORDER BY downloads DESC
        LIMIT 5
    """)

    top_list = ""
    for i, p in enumerate(top_packs, 1):
        top_list += f"  {i}. {p['name']} - {p['downloads']} скач.\n"

    text = (
        f"📊 <b>Статистика A&R</b>\n\n"
        f"📦 Паков: {stats['total_packs']}\n"
        f"🎵 Файлов: {stats['total_files']}\n"
        f"📥 Всего скачиваний: {stats['total_downloads']}\n\n"
        f"<b>Топ паков:</b>\n{top_list or '  Нет данных'}"
    )

    await safe_edit_message(callback, text, ar_admin_menu_keyboard())
    await callback.answer()


# ==================== Noop ====================

@router.callback_query(F.data == "ar_admin_noop")
async def admin_noop(callback: CallbackQuery):
    """Handle noop"""
    await callback.answer()
