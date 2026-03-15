"""
Moderation panel handlers - accessible from main menu for moderators
Simple workflow: view queue -> send all files -> approve/reject each
"""

from datetime import datetime
from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from logger import get_logger
from typing import Optional

from database_postgresql_pgbouncer import get_database


def safe_extract_id(data: str, prefix: str) -> Optional[int]:
    """Safely extract ID from callback data with prefix."""
    try:
        if not data or not data.startswith(prefix):
            return None
        return int(data[len(prefix):])
    except (ValueError, TypeError, IndexError):
        return None


from src.services.submission_notifications import notify_user_status_change

logger = get_logger("moderation_panel")


class ModerationStates(StatesGroup):
    """States for moderation panel"""
    entering_custom_reason = State()
    waiting_proof_screenshot = State()


router = Router(name="moderation_panel")


async def check_moderator_access(telegram_id: int) -> bool:
    """Check if user has moderator or admin role (checks both users.role AND admin_roles table)"""
    db = await get_database()
    # Use db.is_moderator which checks both users.role AND admin_roles table
    return await db.is_moderator(telegram_id)


@router.callback_query(F.data == "moderation_panel")
async def show_moderation_panel(callback: CallbackQuery, state: FSMContext):
    """Show main moderation panel"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        await callback.message.answer("Доступ запрещён")
        return

    db = await get_database()

    # Get queue statistics
    stats = await db.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE status IN ('pending', 'assigned', 'reviewing')) as in_queue,
            COUNT(*) FILTER (WHERE status = 'approved') as approved,
            COUNT(*) FILTER (WHERE status = 'rejected') as rejected
        FROM submissions
    """)

    in_queue = stats['in_queue'] or 0
    approved = stats['approved'] or 0
    rejected = stats['rejected'] or 0

    # Get pending proofs count
    pending_proofs = await db.fetchval("""
        SELECT COUNT(*) FROM submissions
        WHERE status = 'approved' AND proof_status = 'pending'
    """) or 0

    text = (
        f"<b>🛡 Панель модерации</b>\n\n"
        f"🟡 В очереди: {in_queue}\n"
        f"✅ Одобрено: {approved}\n"
        f"❌ Отклонено: {rejected}\n"
        f"📸 Ожидают пруфов: {pending_proofs}\n"
    )

    buttons = [
        [InlineKeyboardButton(
            text=f"🟡 Очередь ({in_queue})",
            callback_data="mod_show_queue"
        )],
        [InlineKeyboardButton(
            text=f"📸 Пруфы ({pending_proofs})",
            callback_data="mod_proof_menu"
        )],
        [InlineKeyboardButton(
            text="📊 Статистика",
            callback_data="mod_stats"
        )],
        [InlineKeyboardButton(
            text="📦 Управление AR",
            callback_data="ar_admin_menu"
        )],
        [InlineKeyboardButton(
            text="📢 Рассылка",
            callback_data="admin_broadcast"
        )],
        [InlineKeyboardButton(
            text="⚙️ Настройки бота",
            callback_data="admin_bot_settings"
        )],
        [InlineKeyboardButton(
            text="🔙 Главное меню",
            callback_data="back_to_main"
        )]
    ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        logger.debug(f"Could not edit message: {e}")
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "mod_show_queue")
async def show_queue(callback: CallbackQuery, state: FSMContext):
    """Show files in queue"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        return

    db = await get_database()

    # Get all pending submissions
    submissions = await db.fetch("""
        SELECT s.id, s.file_name, s.file_type, s.created_at,
               COALESCE(a.name, p.name) as recipient_name,
               u.username as sender_username
        FROM submissions s
        JOIN users u ON s.user_id = u.id
        LEFT JOIN artists a ON s.artist_id = a.id
        LEFT JOIN producers p ON s.producer_id = p.id
        WHERE s.status IN ('pending', 'assigned', 'reviewing')
        ORDER BY s.created_at ASC
        LIMIT 50
    """)

    if not submissions:
        text = "<b>🟡 Очередь модерации</b>\n\nОчередь пуста ✅"
        buttons = [[InlineKeyboardButton(text="🔙 Назад", callback_data="moderation_panel")]]
    else:
        text = f"<b>🟡 Очередь модерации ({len(submissions)})</b>\n\n"

        for i, sub in enumerate(submissions, 1):
            file_name = (sub.get('file_name') or 'file')[:20]
            recipient = (sub.get('recipient_name') or '?')[:15]
            sender = sub.get('sender_username') or '?'

            # Format date
            created = sub['created_at']
            if created:
                date_str = created.strftime('%d.%m %H:%M')
            else:
                date_str = ''

            text += f"🟡 {i}. {file_name}\n"
            text += f"   → {recipient} | @{sender} | {date_str}\n\n"

        buttons = [
            [InlineKeyboardButton(
                text=f"📤 Отправить все ({len(submissions)})",
                callback_data="mod_send_all"
            )],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="moderation_panel")]
        ]

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "mod_send_all")
async def send_all_files(callback: CallbackQuery, state: FSMContext):
    """Send all pending files to moderator's chat"""
    await callback.answer("Отправляю файлы...")

    if not await check_moderator_access(callback.from_user.id):
        return

    db = await get_database()
    moderator = await db.get_user(callback.from_user.id)

    if not moderator:
        return

    # Get all pending submissions with file_id
    submissions = await db.fetch("""
        SELECT s.id, s.file_id, s.file_name, s.file_type,
               COALESCE(a.name, p.name) as recipient_name,
               u.username as sender_username
        FROM submissions s
        JOIN users u ON s.user_id = u.id
        LEFT JOIN artists a ON s.artist_id = a.id
        LEFT JOIN producers p ON s.producer_id = p.id
        WHERE s.status IN ('pending', 'assigned', 'reviewing')
        AND s.file_id IS NOT NULL AND s.file_id != ''
        ORDER BY s.created_at ASC
        LIMIT 20
    """)

    if not submissions:
        await callback.message.answer("Нет файлов для отправки")
        return

    sent_count = 0
    for sub in submissions:
        file_id = sub.get('file_id')
        if not file_id:
            continue

        file_name = sub.get('file_name') or 'file'
        recipient = sub.get('recipient_name') or 'Unknown'
        sender = sub.get('sender_username') or 'unknown'
        submission_id = sub['id']

        # Caption for the file
        caption = (
            f"📄 <b>Заявка #{submission_id}</b>\n"
            f"📁 {file_name}\n"
            f"🎤 → {recipient}\n"
            f"👤 @{sender}"
        )

        # Buttons for approve/reject
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Принять", callback_data=f"mod_approve_{submission_id}"),
                InlineKeyboardButton(text="❌ Отклонить", callback_data=f"mod_reject_{submission_id}")
            ]
        ])

        try:
            # Send audio file with buttons
            await callback.message.answer_audio(
                audio=file_id,
                caption=caption,
                reply_markup=keyboard,
                parse_mode="HTML"
            )

            # Mark as assigned to this moderator
            await db.execute("""
                UPDATE submissions
                SET status = 'reviewing',
                    assigned_moderator_id = $1,
                    assigned_at = NOW()
                WHERE id = $2
            """, moderator['id'], submission_id)

            sent_count += 1
        except Exception as e:
            logger.error(f"Failed to send file {submission_id}: {e}")

    await callback.message.answer(f"✅ Отправлено {sent_count} файлов для проверки")


@router.callback_query(F.data.startswith("mod_approve_"))
async def approve_file(callback: CallbackQuery, state: FSMContext):
    """Approve a submission and delete the message"""
    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    # SAFE PARSING: Validate callback data
    submission_id = safe_extract_id(callback.data, "mod_approve_")
    if submission_id is None:
        await callback.answer("❌ Неверный формат запроса", show_alert=True)
        return

    db = await get_database()
    moderator = await db.get_user(callback.from_user.id)

    if not moderator:
        await callback.answer("Ошибка", show_alert=True)
        return

    # Get submission info
    sub = await db.fetchrow("SELECT * FROM submissions WHERE id = $1", submission_id)

    if not sub:
        await callback.answer("Заявка не найдена", show_alert=True)
        # Delete the message anyway
        try:
            await callback.message.delete()
        except Exception:
            # BARE EXCEPT FIX #8: Message may already be deleted
            pass
        return

    # Update submission status and set proof_status to pending
    await db.execute("""
        UPDATE submissions
        SET status = 'approved',
            reviewed_by = $1,
            reviewed_at = NOW(),
            proof_status = 'pending'
        WHERE id = $2
    """, moderator['id'], submission_id)

    # Notify user
    try:
        await notify_user_status_change(
            bot=callback.bot,
            submission_id=submission_id,
            old_status=sub['status'],
            new_status='approved'
        )
    except Exception as e:
        logger.error(f"Failed to send approval notification: {e}")

    await callback.answer("✅ Файл принят!", show_alert=True)

    # Delete the message with the file
    try:
        await callback.message.delete()
    except Exception as e:
        logger.debug(f"Could not delete message: {e}")


@router.callback_query(F.data.startswith("mod_reject_"))
async def reject_file(callback: CallbackQuery, state: FSMContext):
    """Show rejection reason options"""
    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    # SAFE PARSING: Validate callback data
    submission_id = safe_extract_id(callback.data, "mod_reject_")
    if submission_id is None:
        await callback.answer("❌ Неверный формат запроса", show_alert=True)
        return

    # Show rejection reasons
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🎵 Не по референсу",
            callback_data=f"mod_rej_do_{submission_id}_quality"
        )],
        [InlineKeyboardButton(
            text="📝 Бит должен быть без тэгов",
            callback_data=f"mod_rej_do_{submission_id}_format"
        )],
        [InlineKeyboardButton(
            text="👥 Слишком много продюсеров",
            callback_data=f"mod_rej_do_{submission_id}_toomanyprods"
        )],
        [InlineKeyboardButton(
            text="🔞 Неприемлемый контент",
            callback_data=f"mod_rej_do_{submission_id}_inappropriate"
        )],
        [InlineKeyboardButton(
            text="✏️ Своя причина",
            callback_data=f"mod_rej_custom_{submission_id}"
        )],
        [InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"mod_cancel_reject_{submission_id}"
        )]
    ])

    await callback.answer()

    # Update the message to show rejection options
    try:
        current_caption = callback.message.caption or ""
        new_caption = current_caption + "\n\n<b>Выберите причину отклонения:</b>"
        await callback.message.edit_caption(
            caption=new_caption,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    except Exception as e:
        logger.debug(f"Could not edit caption: {e}")


@router.callback_query(F.data.startswith("mod_cancel_reject_"))
async def cancel_reject(callback: CallbackQuery, state: FSMContext):
    """Cancel rejection and restore approve/reject buttons"""
    await state.clear()  # Clear any pending state

    # SAFE PARSING: Validate callback data
    submission_id = safe_extract_id(callback.data, "mod_cancel_reject_")
    if submission_id is None:
        await callback.answer("❌ Неверный формат запроса", show_alert=True)
        return

    db = await get_database()
    sub = await db.fetchrow("""
        SELECT s.id, s.file_name,
               COALESCE(a.name, p.name) as recipient_name,
               u.username as sender_username
        FROM submissions s
        JOIN users u ON s.user_id = u.id
        LEFT JOIN artists a ON s.artist_id = a.id
        LEFT JOIN producers p ON s.producer_id = p.id
        WHERE s.id = $1
    """, submission_id)

    if not sub:
        await callback.answer("Заявка не найдена", show_alert=True)
        return

    file_name = sub.get('file_name') or 'file'
    recipient = sub.get('recipient_name') or 'Unknown'
    sender = sub.get('sender_username') or 'unknown'

    caption = (
        f"📄 <b>Заявка #{submission_id}</b>\n"
        f"📁 {file_name}\n"
        f"🎤 → {recipient}\n"
        f"👤 @{sender}"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Принять", callback_data=f"mod_approve_{submission_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"mod_reject_{submission_id}")
        ]
    ])

    await callback.answer()

    try:
        await callback.message.edit_caption(
            caption=caption,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    except Exception as e:
        logger.debug(f"Could not edit caption: {e}")


@router.callback_query(F.data.startswith("mod_rej_custom_"))
async def ask_custom_reason(callback: CallbackQuery, state: FSMContext):
    """Ask for custom rejection reason"""
    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    # SAFE PARSING: Validate callback data
    submission_id = safe_extract_id(callback.data, "mod_rej_custom_")
    if submission_id is None:
        await callback.answer("❌ Неверный формат запроса", show_alert=True)
        return

    await state.set_state(ModerationStates.entering_custom_reason)
    # Save submission_id and message info for later deletion
    await state.update_data(
        submission_id=submission_id,
        audio_message_id=callback.message.message_id,
        audio_chat_id=callback.message.chat.id
    )

    await callback.answer()

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🔙 Отмена",
            callback_data=f"mod_cancel_reject_{submission_id}"
        )]
    ])

    try:
        current_caption = callback.message.caption or ""
        new_caption = current_caption + "\n\n<b>✏️ Введите причину отклонения:</b>"
        await callback.message.edit_caption(
            caption=new_caption,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    except Exception as e:
        logger.debug(f"Could not edit caption: {e}")
        await callback.message.answer(
            "<b>✏️ Введите причину отклонения:</b>",
            reply_markup=keyboard,
            parse_mode="HTML"
        )


@router.message(ModerationStates.entering_custom_reason)
async def process_custom_reason(message: Message, state: FSMContext):
    """Process custom rejection reason"""
    if not await check_moderator_access(message.from_user.id):
        return

    data = await state.get_data()
    submission_id = data.get('submission_id')
    audio_message_id = data.get('audio_message_id')
    audio_chat_id = data.get('audio_chat_id')

    if not submission_id:
        await state.clear()
        return

    rejection_reason = message.text.strip()

    if not rejection_reason or len(rejection_reason) < 3:
        await message.answer("❌ Причина слишком короткая. Введите минимум 3 символа.")
        return

    if len(rejection_reason) > 500:
        await message.answer("❌ Причина слишком длинная. Максимум 500 символов.")
        return

    await state.clear()

    db = await get_database()
    moderator = await db.get_user(message.from_user.id)

    if not moderator:
        await message.answer("❌ Ошибка")
        return

    # Get submission
    sub = await db.fetchrow("SELECT * FROM submissions WHERE id = $1", submission_id)

    if not sub:
        await message.answer("❌ Заявка не найдена")
        return

    # Get bot instance
    bot = message.bot

    # Update submission status
    await db.execute("""
        UPDATE submissions
        SET status = 'rejected',
            rejection_reason = $1,
            reviewed_by = $2,
            reviewed_at = NOW()
        WHERE id = $3
    """, rejection_reason, moderator['id'], submission_id)

    # Notify user
    try:
        await notify_user_status_change(
            bot=bot,
            submission_id=submission_id,
            old_status=sub['status'],
            new_status='rejected',
            rejection_reason=rejection_reason
        )
    except Exception as e:
        logger.error(f"Failed to send rejection notification: {e}")

    await message.answer(f"✅ Заявка #{submission_id} отклонена")

    # Delete the audio message
    if audio_message_id and audio_chat_id:
        try:
            await bot.delete_message(chat_id=audio_chat_id, message_id=audio_message_id)
        except Exception as e:
            logger.debug(f"Could not delete audio message: {e}")


@router.callback_query(F.data.startswith("mod_rej_do_"))
async def do_reject(callback: CallbackQuery, state: FSMContext):
    """Actually reject the submission with reason"""
    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("Доступ запрещён", show_alert=True)
        return

    # Parse: mod_rej_do_{id}_{reason}
    parts = callback.data.split("_")
    submission_id = int(parts[3])
    reason_code = parts[4]

    reason_texts = {
        "quality": "Не по референсу",
        "format": "Бит должен быть без тэгов",
        "toomanyprods": "Слишком много продюсеров",
        "inappropriate": "Неприемлемый контент",
    }

    rejection_reason = reason_texts.get(reason_code, "Отклонено модератором")

    db = await get_database()
    moderator = await db.get_user(callback.from_user.id)

    if not moderator:
        await callback.answer("Ошибка", show_alert=True)
        return

    # Get submission
    sub = await db.fetchrow("SELECT * FROM submissions WHERE id = $1", submission_id)

    if not sub:
        await callback.answer("Заявка не найдена", show_alert=True)
        try:
            await callback.message.delete()
        except Exception:
            # BARE EXCEPT FIX #8: Message may already be deleted
            pass
        return

    # Update submission
    await db.execute("""
        UPDATE submissions
        SET status = 'rejected',
            rejection_reason = $1,
            reviewed_by = $2,
            reviewed_at = NOW()
        WHERE id = $3
    """, rejection_reason, moderator['id'], submission_id)

    # Notify user
    try:
        await notify_user_status_change(
            bot=callback.bot,
            submission_id=submission_id,
            old_status=sub['status'],
            new_status='rejected',
            rejection_reason=rejection_reason
        )
    except Exception as e:
        logger.error(f"Failed to send rejection notification: {e}")

    await callback.answer("❌ Файл отклонён", show_alert=True)

    # Delete the message
    try:
        await callback.message.delete()
    except Exception as e:
        logger.debug(f"Could not delete message: {e}")


@router.callback_query(F.data == "mod_stats")
async def show_stats(callback: CallbackQuery, state: FSMContext):
    """Show moderation statistics"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        return

    db = await get_database()

    # Overall stats
    overall = await db.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE status = 'approved') as approved,
            COUNT(*) FILTER (WHERE status = 'rejected') as rejected,
            COUNT(*) FILTER (WHERE status IN ('pending', 'assigned', 'reviewing')) as in_queue,
            COUNT(*) as total
        FROM submissions
    """)

    # Today's stats
    today = await db.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE status = 'approved' AND DATE(reviewed_at) = CURRENT_DATE) as approved_today,
            COUNT(*) FILTER (WHERE status = 'rejected' AND DATE(reviewed_at) = CURRENT_DATE) as rejected_today,
            COUNT(*) FILTER (WHERE DATE(created_at) = CURRENT_DATE) as created_today
        FROM submissions
    """)

    text = (
        f"<b>📊 Статистика модерации</b>\n\n"
        f"<b>Всего:</b>\n"
        f"✅ Одобрено: {overall['approved'] or 0}\n"
        f"❌ Отклонено: {overall['rejected'] or 0}\n"
        f"🟡 В очереди: {overall['in_queue'] or 0}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"📦 Всего заявок: {overall['total'] or 0}\n\n"
        f"<b>Сегодня:</b>\n"
        f"📥 Создано: {today['created_today'] or 0}\n"
        f"✅ Одобрено: {today['approved_today'] or 0}\n"
        f"❌ Отклонено: {today['rejected_today'] or 0}\n"
    )

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="moderation_panel")]
    ])

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


# ============== PROOF SYSTEM HANDLERS ==============

@router.callback_query(F.data == "mod_proof_menu")
async def show_proof_menu(callback: CallbackQuery, state: FSMContext):
    """Show proof sending menu"""
    await callback.answer()
    await state.clear()

    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("❌ Доступ запрещен", show_alert=True)
        return

    db = await get_database()

    pending_count = await db.fetchval("""
        SELECT COUNT(*) FROM submissions
        WHERE status = 'approved' AND proof_status = 'pending'
    """) or 0

    text = f"""📸 <b>Система пруфов</b>

📋 Ожидают отправки пруфов: <b>{pending_count}</b> файлов

Выберите действие:"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📸 Отправить пруфы", callback_data="mod_proof_select")],
        [InlineKeyboardButton(text="📊 Статистика пруфов", callback_data="mod_proof_stats")],
        [InlineKeyboardButton(text="🗑️ Очистить пруфы", callback_data="mod_proof_clear_confirm")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="moderation_panel")]
    ])

    try:
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "mod_proof_select")
async def select_proof_type(callback: CallbackQuery, state: FSMContext):
    """Choose between artists or producers for proof sending"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        return

    text = """📸 <b>Отправка пруфов</b>

Выберите тип получателей:"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎤 Артисты", callback_data="mod_proof_list_artists_0")],
        [InlineKeyboardButton(text="🎵 Продюсеры", callback_data="mod_proof_list_producers_0")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="mod_proof_menu")]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data.startswith("mod_proof_list_artists_"))
async def show_artists_proof_list(callback: CallbackQuery, state: FSMContext):
    """Show paginated list of artists with pending proofs"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        return

    # Extract page number
    page = int(callback.data.split("_")[-1])
    items_per_page = 8

    db = await get_database()

    artists_pending = await db.fetch("""
        SELECT a.id, a.name, COUNT(s.id) as pending_count, COUNT(DISTINCT s.user_id) as users_count
        FROM submissions s
        JOIN artists a ON s.artist_id = a.id
        WHERE s.status = 'approved' AND s.proof_status = 'pending'
        GROUP BY a.id, a.name
        ORDER BY pending_count DESC
    """)

    if not artists_pending:
        text = "✅ Нет артистов с ожидающими пруфами!"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="mod_proof_select")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
        return

    total_items = len(artists_pending)
    total_pages = (total_items + items_per_page - 1) // items_per_page
    page = max(0, min(page, total_pages - 1))

    start_idx = page * items_per_page
    end_idx = start_idx + items_per_page
    page_items = artists_pending[start_idx:end_idx]

    buttons = []
    for artist in page_items:
        buttons.append([InlineKeyboardButton(
            text=f"{artist['name']} - {artist['pending_count']} файлов ({artist['users_count']} юзеров)",
            callback_data=f"mod_proof_artist_{artist['id']}"
        )])

    # Pagination buttons
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"mod_proof_list_artists_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"mod_proof_list_artists_{page+1}"))
    
    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([InlineKeyboardButton(text="🔙 К выбору типа", callback_data="mod_proof_select")])

    text = f"""🎤 <b>Артисты с ожидающими пруфами</b>

📊 Всего: {total_items} артистов
📄 Страница {page+1} из {total_pages}

Выберите артиста:"""

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")


@router.callback_query(F.data.startswith("mod_proof_list_producers_"))
async def show_producers_proof_list(callback: CallbackQuery, state: FSMContext):
    """Show paginated list of producers with pending proofs"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        return

    # Extract page number
    page = int(callback.data.split("_")[-1])
    items_per_page = 8

    db = await get_database()

    producers_pending = await db.fetch("""
        SELECT p.id, p.name, COUNT(s.id) as pending_count, COUNT(DISTINCT s.user_id) as users_count
        FROM submissions s
        JOIN producers p ON s.producer_id = p.id
        WHERE s.status = 'approved' AND s.proof_status = 'pending'
        GROUP BY p.id, p.name
        ORDER BY pending_count DESC
    """)

    if not producers_pending:
        text = "✅ Нет продюсеров с ожидающими пруфами!"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="mod_proof_select")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
        return

    total_items = len(producers_pending)
    total_pages = (total_items + items_per_page - 1) // items_per_page
    page = max(0, min(page, total_pages - 1))

    start_idx = page * items_per_page
    end_idx = start_idx + items_per_page
    page_items = producers_pending[start_idx:end_idx]

    buttons = []
    for producer in page_items:
        buttons.append([InlineKeyboardButton(
            text=f"{producer['name']} - {producer['pending_count']} файлов ({producer['users_count']} юзеров)",
            callback_data=f"mod_proof_producer_{producer['id']}"
        )])

    # Pagination buttons
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"mod_proof_list_producers_{page-1}"))
    nav_buttons.append(InlineKeyboardButton(text=f"{page+1}/{total_pages}", callback_data="ignore"))
    if page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(text="Вперёд ➡️", callback_data=f"mod_proof_list_producers_{page+1}"))
    
    if nav_buttons:
        buttons.append(nav_buttons)

    buttons.append([InlineKeyboardButton(text="🔙 К выбору типа", callback_data="mod_proof_select")])

    text = f"""🎵 <b>Продюсеры с ожидающими пруфами</b>

📊 Всего: {total_items} продюсеров
📄 Страница {page+1} из {total_pages}

Выберите продюсера:"""

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML")



@router.callback_query(F.data.startswith("mod_proof_artist_"))
async def select_artist_for_proof(callback: CallbackQuery, state: FSMContext):
    """Select artist and wait for screenshot"""
    await callback.answer()

    artist_id = safe_extract_id(callback.data, "mod_proof_artist_")
    if artist_id is None:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if not await check_moderator_access(callback.from_user.id):
        return

    db = await get_database()

    artist = await db.fetchrow("SELECT id, name FROM artists WHERE id = $1", artist_id)
    if not artist:
        await callback.answer("❌ Артист не найден", show_alert=True)
        return

    pending_info = await db.fetch("""
        SELECT s.id, s.file_name, u.username, u.telegram_id
        FROM submissions s
        JOIN users u ON s.user_id = u.id
        WHERE s.artist_id = $1 AND s.status = 'approved' AND s.proof_status = 'pending'
        ORDER BY s.reviewed_at DESC
    """, artist_id)

    if not pending_info:
        await callback.answer("✅ Нет файлов для этого артиста", show_alert=True)
        return

    await state.update_data(
        proof_type='artist',
        proof_recipient_id=artist_id,
        proof_recipient_name=artist['name'],
        pending_submissions=[dict(s) for s in pending_info]
    )
    await state.set_state(ModerationStates.waiting_proof_screenshot)

    users_list = "\n".join([f"• @{s['username'] or s['telegram_id']} - {s['file_name']}" for s in pending_info[:15]])
    if len(pending_info) > 15:
        users_list += f"\n... и ещё {len(pending_info) - 15}"

    text = f"""📸 <b>Отправка пруфа для: {artist['name']}</b>

👥 Получатели ({len(pending_info)}):
{users_list}

📤 <b>Отправьте скриншот</b> с доказательством отправки материала артисту."""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="mod_proof_select")]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data.startswith("mod_proof_producer_"))
async def select_producer_for_proof(callback: CallbackQuery, state: FSMContext):
    """Select producer and wait for screenshot"""
    await callback.answer()

    producer_id = safe_extract_id(callback.data, "mod_proof_producer_")
    if producer_id is None:
        await callback.answer("❌ Ошибка", show_alert=True)
        return

    if not await check_moderator_access(callback.from_user.id):
        return

    db = await get_database()

    producer = await db.fetchrow("SELECT id, name FROM producers WHERE id = $1", producer_id)
    if not producer:
        await callback.answer("❌ Продюсер не найден", show_alert=True)
        return

    pending_info = await db.fetch("""
        SELECT s.id, s.file_name, u.username, u.telegram_id
        FROM submissions s
        JOIN users u ON s.user_id = u.id
        WHERE s.producer_id = $1 AND s.status = 'approved' AND s.proof_status = 'pending'
        ORDER BY s.reviewed_at DESC
    """, producer_id)

    if not pending_info:
        await callback.answer("✅ Нет файлов для этого продюсера", show_alert=True)
        return

    await state.update_data(
        proof_type='producer',
        proof_recipient_id=producer_id,
        proof_recipient_name=producer['name'],
        pending_submissions=[dict(s) for s in pending_info]
    )
    await state.set_state(ModerationStates.waiting_proof_screenshot)

    users_list = "\n".join([f"• @{s['username'] or s['telegram_id']} - {s['file_name']}" for s in pending_info[:15]])
    if len(pending_info) > 15:
        users_list += f"\n... и ещё {len(pending_info) - 15}"

    text = f"""📸 <b>Отправка пруфа для: {producer['name']}</b>

👥 Получатели ({len(pending_info)}):
{users_list}

📤 <b>Отправьте скриншот</b> с доказательством отправки материала продюсеру."""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Отмена", callback_data="mod_proof_select")]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


@router.message(ModerationStates.waiting_proof_screenshot, F.photo)
async def process_proof_screenshot(message: Message, state: FSMContext):
    """Process uploaded proof screenshot and send to users"""
    if not await check_moderator_access(message.from_user.id):
        await message.answer("❌ Доступ запрещен")
        return

    db = await get_database()

    state_data = await state.get_data()
    proof_type = state_data.get('proof_type')
    recipient_id = state_data.get('proof_recipient_id')
    recipient_name = state_data.get('proof_recipient_name')
    pending_submissions = state_data.get('pending_submissions', [])

    if not pending_submissions:
        await message.answer("❌ Нет файлов для отправки пруфа")
        await state.clear()
        return

    photo = message.photo[-1]
    file_id = photo.file_id

    sent_count = 0
    failed_count = 0

    users_submissions = {}
    for sub in pending_submissions:
        telegram_id = sub['telegram_id']
        if telegram_id not in users_submissions:
            users_submissions[telegram_id] = []
        users_submissions[telegram_id].append(sub)

    type_emoji = "🎤" if proof_type == 'artist' else "🎵"
    type_name = "Артист" if proof_type == 'artist' else "Продюсер"

    for telegram_id, subs in users_submissions.items():
        try:
            files_text = "\n".join([f"• {s['file_name']}" for s in subs])

            caption = f"""✅ <b>Ваш материал отправлен!</b>

{type_emoji} <b>{type_name}:</b> {recipient_name}
🎵 <b>Файлы ({len(subs)}):</b>
{files_text}

📸 Пруф отправки выше ☝️"""

            await message.bot.send_photo(chat_id=telegram_id, photo=file_id, caption=caption, parse_mode="HTML")
            sent_count += 1
        except Exception as e:
            logger.error(f"Failed to send proof to {telegram_id}: {e}")
            failed_count += 1

    if proof_type == 'artist':
        await db.execute("""
            UPDATE submissions
            SET proof_status = 'proof_sent', proof_file_id = $1, proof_sent_at = NOW()
            WHERE artist_id = $2 AND status = 'approved' AND proof_status = 'pending'
        """, file_id, recipient_id)
    else:
        await db.execute("""
            UPDATE submissions
            SET proof_status = 'proof_sent', proof_file_id = $1, proof_sent_at = NOW()
            WHERE producer_id = $2 AND status = 'approved' AND proof_status = 'pending'
        """, file_id, recipient_id)

    await state.clear()

    result_text = f"""✅ <b>Пруфы отправлены!</b>

{type_emoji} {type_name}: <b>{recipient_name}</b>
📤 Отправлено: <b>{sent_count}</b> пользователям
❌ Ошибок: <b>{failed_count}</b>
📁 Файлов обработано: <b>{len(pending_submissions)}</b>"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📸 Отправить ещё", callback_data="mod_proof_select")],
        [InlineKeyboardButton(text="🔙 Меню пруфов", callback_data="mod_proof_menu")]
    ])

    await message.answer(result_text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "mod_proof_stats")
async def show_proof_stats(callback: CallbackQuery):
    """Show proof statistics"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        return

    db = await get_database()

    stats = await db.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE status = 'approved' AND proof_status = 'pending') as pending,
            COUNT(*) FILTER (WHERE status = 'approved' AND proof_status = 'proof_sent') as sent,
            COUNT(*) FILTER (WHERE status = 'approved') as total_approved
        FROM submissions
    """)

    today_stats = await db.fetchrow("""
        SELECT COUNT(*) FILTER (WHERE proof_sent_at::date = CURRENT_DATE) as sent_today
        FROM submissions WHERE proof_status = 'proof_sent'
    """)

    text = f"""📊 <b>Статистика пруфов</b>

📋 Ожидают пруфов: <b>{stats['pending'] or 0}</b>
✅ Пруфы отправлены: <b>{stats['sent'] or 0}</b>
📁 Всего одобрено: <b>{stats['total_approved'] or 0}</b>

📅 Отправлено сегодня: <b>{today_stats['sent_today'] or 0}</b>"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="mod_proof_menu")]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "mod_proof_clear_confirm")
async def confirm_clear_proofs(callback: CallbackQuery, state: FSMContext):
    """Ask for confirmation before clearing all proofs"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("❌ Доступ запрещен", show_alert=True)
        return

    db = await get_database()

    pending_count = await db.fetchval("""
        SELECT COUNT(*) FROM submissions
        WHERE status = 'approved' AND proof_status = 'pending'
    """) or 0

    if pending_count == 0:
        await callback.answer("✅ Нет пруфов для очистки", show_alert=True)
        return

    text = f"""⚠️ <b>Подтверждение очистки</b>

Вы уверены, что хотите очистить все запросы на пруфы?

📋 Будет удалено: <b>{pending_count}</b> запросов

⚠️ Это действие нельзя отменить!"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, очистить", callback_data="mod_proof_clear_execute")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="mod_proof_menu")]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "mod_proof_clear_execute")
async def execute_clear_proofs(callback: CallbackQuery, state: FSMContext):
    """Execute clearing all proof requests"""
    await callback.answer()

    if not await check_moderator_access(callback.from_user.id):
        await callback.answer("❌ Доступ запрещен", show_alert=True)
        return

    db = await get_database()

    # Count before deletion
    pending_count = await db.fetchval("""
        SELECT COUNT(*) FROM submissions
        WHERE status = 'approved' AND proof_status = 'pending'
    """) or 0

    if pending_count == 0:
        await callback.answer("✅ Нет пруфов для очистки", show_alert=True)
        await callback.message.edit_text(
            "✅ Нет пруфов для очистки",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="mod_proof_menu")]
            ])
        )
        return

    # Update all pending proofs to sent status
    await db.execute("""
        UPDATE submissions
        SET proof_status = 'sent', proof_sent_at = NOW()
        WHERE status = 'approved' AND proof_status = 'pending'
    """)

    text = f"""✅ <b>Пруфы очищены</b>

Удалено запросов: <b>{pending_count}</b>

Все запросы на пруфы были помечены как отправленные."""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Меню пруфов", callback_data="mod_proof_menu")]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
