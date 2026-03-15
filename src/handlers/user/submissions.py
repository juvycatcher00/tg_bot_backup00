"""
Handlers for user submissions - view status of sent materials
Grouped by batch (submission session)
With pagination support
"""

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from logger import get_logger
from database_postgresql_pgbouncer import get_database
from texts import get_text, Texts, Buttons

logger = get_logger("submissions_handlers")
router = Router(name="submissions")

# Pagination settings
ITEMS_PER_PAGE = 10


def get_status_emoji(status: str) -> str:
    """Get emoji for submission status"""
    status_emojis = {
        'pending': '⏳',
        'assigned': '👁️',
        'reviewing': '🔍',
        'approved': '✅',
        'rejected': '❌',
        'revision': '📝',
        'published': '🎉'
    }
    return status_emojis.get(status, '❓')


def get_status_text(status: str, lang: str) -> str:
    """Get localized status text"""
    status_texts = {
        'pending': {'ru': 'В очереди', 'en': 'In queue'},
        'assigned': {'ru': 'Назначено модератору', 'en': 'Assigned to moderator'},
        'reviewing': {'ru': 'На проверке', 'en': 'Under review'},
        'approved': {'ru': 'Одобрено', 'en': 'Approved'},
        'rejected': {'ru': 'Отклонено', 'en': 'Rejected'},
        'revision': {'ru': 'На доработке', 'en': 'Needs revision'},
        'published': {'ru': 'Опубликовано', 'en': 'Published'}
    }
    return status_texts.get(status, {}).get(lang, status)


def get_batch_status(statuses: list) -> str:
    """Determine overall batch status from individual file statuses"""
    # Priority order: rejected > revision > reviewing > assigned > pending > approved > published
    if 'rejected' in statuses:
        return 'rejected'
    if 'revision' in statuses:
        return 'revision'
    if 'reviewing' in statuses:
        return 'reviewing'
    if 'assigned' in statuses:
        return 'assigned'
    if 'pending' in statuses:
        return 'pending'
    if 'approved' in statuses:
        return 'approved'
    if 'published' in statuses:
        return 'published'
    return 'pending'


@router.callback_query(F.data == "my_submissions_clear")
async def show_my_submissions_and_clear(callback: CallbackQuery, state: FSMContext):
    """Show user's submissions and delete all approval notification messages"""
    await callback.answer()

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.message.answer("User not found")
        return

    user_id = user['id']
    lang = user.get('lang', 'ru')

    # Get all notification message IDs for this user
    notifications = await db.fetch("""
        SELECT notification_message_id
        FROM submissions
        WHERE user_id = $1
        AND notification_message_id IS NOT NULL
    """, user_id)

    # Delete all notification messages INCLUDING current one
    current_message_id = callback.message.message_id
    deleted_count = 0

    import asyncio
    for notif in notifications:
        msg_id = notif['notification_message_id']
        if msg_id:
            try:
                await callback.bot.delete_message(
                    chat_id=callback.from_user.id,
                    message_id=msg_id
                )
                deleted_count += 1
                # Small delay to avoid rate limiting
                if deleted_count % 5 == 0:
                    await asyncio.sleep(0.1)
            except Exception:
                pass

    # Also delete current message if it wasn't in the list
    try:
        await callback.message.delete()
    except Exception:
        pass

    # Clear notification_message_id in database
    await db.execute("""
        UPDATE submissions
        SET notification_message_id = NULL
        WHERE user_id = $1
    """, user_id)

    if deleted_count > 0:
        logger.info(f"Deleted {deleted_count} notification messages for user {callback.from_user.id}")

    # Send fresh "My Submissions" message (not edit, since we deleted the original)
    await state.update_data(submissions_filter=None, submissions_page=0)

    # Get submissions statistics
    stats = await db.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE status IN ('pending', 'assigned', 'reviewing')) as pending_count,
            COUNT(*) FILTER (WHERE status = 'approved' OR status = 'published') as approved_count,
            COUNT(*) FILTER (WHERE status = 'rejected') as rejected_count,
            COUNT(*) as total_count,
            COUNT(DISTINCT batch_id) as batch_count
        FROM submissions
        WHERE user_id = $1
    """, user_id)

    pending = stats['pending_count'] or 0
    approved = stats['approved_count'] or 0
    rejected = stats['rejected_count'] or 0
    total = stats['total_count'] or 0
    batch_count = stats['batch_count'] or 0

    if total == 0:
        text = (
            '<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>Мои отправки</b>\n\n'
            "У вас пока нет отправленных материалов."
            if lang == 'ru' else
            '<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>My Submissions</b>\n\n'
            "You haven't submitted any materials yet."
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="🔙 Главное меню" if lang == 'ru' else "🔙 Main Menu",
                callback_data="back_to_main"
            )]
        ])
    else:
        text = (
            f'<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>Мои отправки</b>\n\n'
            f'<tg-emoji emoji-id="5462932554921290978">📁</tg-emoji> Файлов: {total}\n'
            f"━━━━━━━━━━━━━━━\n"
            f'<tg-emoji emoji-id="5217697679030637222">⏳</tg-emoji> На модерации: {pending}\n'
            f'<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Одобрено: {approved}\n'
            f'<tg-emoji emoji-id="5330452484789904596">❌</tg-emoji> Отклонено: {rejected}'
            if lang == 'ru' else
            f'<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>My Submissions</b>\n\n'
            f'<tg-emoji emoji-id="5462932554921290978">📁</tg-emoji> Files: {total}\n'
            f"━━━━━━━━━━━━━━━\n"
            f'<tg-emoji emoji-id="5217697679030637222">⏳</tg-emoji> Pending: {pending}\n'
            f'<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Approved: {approved}\n'
            f'<tg-emoji emoji-id="5330452484789904596">❌</tg-emoji> Rejected: {rejected}'
        )

        # Get recent batches for buttons
        batches = await db.fetch("""
            SELECT
                batch_id,
                COALESCE(a.name, p.name) as recipient_name,
                MIN(s.created_at) as created_at,
                COUNT(*) as file_count,
                array_agg(s.status) as statuses
            FROM submissions s
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.user_id = $1
            GROUP BY batch_id, a.name, p.name
            ORDER BY MIN(s.created_at) DESC
            LIMIT 10
        """, user_id)

        buttons = []
        for batch in batches:
            statuses = batch['statuses'] or []
            batch_status = get_batch_status(statuses)
            status_emoji = get_status_emoji(batch_status)

            recipient = batch.get('recipient_name', 'Unknown')[:20]
            file_count = batch['file_count']
            created = batch['created_at']
            date_str = created.strftime('%d.%m') if created else ''

            btn_text = f"{status_emoji} {recipient} ({file_count}) - {date_str}"
            buttons.append([InlineKeyboardButton(
                text=btn_text,
                callback_data=f"batch_{batch['batch_id']}"
            )])

        buttons.append([InlineKeyboardButton(
            text="🔙 Главное меню" if lang == 'ru' else "🔙 Main Menu",
            callback_data="back_to_main"
        )])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    # Send new message
    await callback.bot.send_message(
        chat_id=callback.from_user.id,
        text=text,
        reply_markup=keyboard,
        parse_mode="HTML"
    )


@router.callback_query(F.data == "my_submissions")
async def show_my_submissions(callback: CallbackQuery, state: FSMContext):
    """Show user's submissions list grouped by batches"""
    await callback.answer()
    await state.update_data(submissions_filter=None, submissions_page=0)

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.message.answer("User not found")
        return

    lang = user.get('lang', 'ru')
    user_id = user['id']

    # Get submissions statistics
    stats = await db.fetchrow("""
        SELECT
            COUNT(*) FILTER (WHERE status IN ('pending', 'assigned', 'reviewing')) as pending_count,
            COUNT(*) FILTER (WHERE status = 'approved' OR status = 'published') as approved_count,
            COUNT(*) FILTER (WHERE status = 'rejected') as rejected_count,
            COUNT(*) as total_count,
            COUNT(DISTINCT batch_id) as batch_count
        FROM submissions
        WHERE user_id = $1
    """, user_id)

    pending = stats['pending_count'] or 0
    approved = stats['approved_count'] or 0
    rejected = stats['rejected_count'] or 0
    total = stats['total_count'] or 0
    batch_count = stats['batch_count'] or 0

    if total == 0:
        # No submissions yet
        text = (
            '<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>Мои отправки</b>\n\n'
            "У вас пока нет отправленных материалов.\n\n"
            "Отправьте бит или луп артисту/продюсеру, "
            "и здесь появится статус модерации."
            if lang == 'ru' else
            '<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>My Submissions</b>\n\n'
            "You haven't submitted any materials yet.\n\n"
            "Send a beat or loop to an artist/producer, "
            "and the moderation status will appear here."
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📤 Отправить" if lang == 'ru' else "📤 Send",
                callback_data="main_send"
            )],
            [InlineKeyboardButton(
                text="🔙 Назад" if lang == 'ru' else "🔙 Back",
                callback_data="back_to_main"
            )]
        ])
    else:
        text = (
            f'<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>Мои отправки</b>\n\n'
            f'<tg-emoji emoji-id="5462932554921290978">📁</tg-emoji> Файлов: {total}\n'
            f"━━━━━━━━━━━━━━━\n"
            f'<tg-emoji emoji-id="5217697679030637222">⏳</tg-emoji> На модерации: {pending}\n'
            f'<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Одобрено: {approved}\n'
            f'<tg-emoji emoji-id="5330452484789904596">❌</tg-emoji> Отклонено: {rejected}'
            if lang == 'ru' else
            f'<tg-emoji emoji-id="5465138475894319266">📋</tg-emoji> <b>My Submissions</b>\n\n'
            f'<tg-emoji emoji-id="5462932554921290978">📁</tg-emoji> Files: {total}\n'
            f"━━━━━━━━━━━━━━━\n"
            f'<tg-emoji emoji-id="5217697679030637222">⏳</tg-emoji> Pending: {pending}\n'
            f'<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Approved: {approved}\n'
            f'<tg-emoji emoji-id="5330452484789904596">❌</tg-emoji> Rejected: {rejected}'
        )

        buttons = []

        if pending > 0:
            buttons.append([InlineKeyboardButton(
                text=f"⏳ На модерации ({pending})" if lang == 'ru' else f"⏳ Pending ({pending})",
                callback_data="submissions_pending_0"
            )])

        if approved > 0:
            buttons.append([InlineKeyboardButton(
                text=f"✅ Одобренные ({approved})" if lang == 'ru' else f"✅ Approved ({approved})",
                callback_data="submissions_approved_0"
            )])

        if rejected > 0:
            buttons.append([InlineKeyboardButton(
                text=f"❌ Отклонённые ({rejected})" if lang == 'ru' else f"❌ Rejected ({rejected})",
                callback_data="submissions_rejected_0"
            )])

        buttons.append([InlineKeyboardButton(
            text="📜 Вся история" if lang == 'ru' else "📜 Full history",
            callback_data="submissions_all_0"
        )])

        buttons.append([InlineKeyboardButton(
            text="🔙 Назад" if lang == 'ru' else "🔙 Back",
            callback_data="back_to_main"
        )])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        logger.debug(f"Could not edit message: {e}")
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


# Pagination handlers
@router.callback_query(F.data.startswith("submissions_pending_"))
async def show_pending_submissions(callback: CallbackQuery, state: FSMContext):
    """Show pending submissions grouped by batch with pagination"""
    await callback.answer()
    page = int(callback.data.split("_")[-1])
    await state.update_data(submissions_filter='pending', submissions_page=page)
    await _show_batches_by_status(callback, state, ['pending', 'assigned', 'reviewing'], 'pending', page)


@router.callback_query(F.data.startswith("submissions_approved_"))
async def show_approved_submissions(callback: CallbackQuery, state: FSMContext):
    """Show approved submissions grouped by batch with pagination"""
    await callback.answer()
    page = int(callback.data.split("_")[-1])
    await state.update_data(submissions_filter='approved', submissions_page=page)
    await _show_batches_by_status(callback, state, ['approved', 'published'], 'approved', page)


@router.callback_query(F.data.startswith("submissions_rejected_"))
async def show_rejected_submissions(callback: CallbackQuery, state: FSMContext):
    """Show rejected submissions grouped by batch with pagination"""
    await callback.answer()
    page = int(callback.data.split("_")[-1])
    await state.update_data(submissions_filter='rejected', submissions_page=page)
    await _show_batches_by_status(callback, state, ['rejected'], 'rejected', page)


@router.callback_query(F.data.startswith("submissions_all_"))
async def show_all_submissions(callback: CallbackQuery, state: FSMContext):
    """Show all submissions grouped by batch with pagination"""
    await callback.answer()
    page = int(callback.data.split("_")[-1])
    await state.update_data(submissions_filter='all', submissions_page=page)
    await _show_batches_by_status(callback, state, None, 'all', page)


# Legacy handlers for backward compatibility (redirect to page 0)
@router.callback_query(F.data == "submissions_pending")
async def show_pending_submissions_legacy(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.update_data(submissions_filter='pending', submissions_page=0)
    await _show_batches_by_status(callback, state, ['pending', 'assigned', 'reviewing'], 'pending', 0)


@router.callback_query(F.data == "submissions_approved")
async def show_approved_submissions_legacy(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.update_data(submissions_filter='approved', submissions_page=0)
    await _show_batches_by_status(callback, state, ['approved', 'published'], 'approved', 0)


@router.callback_query(F.data == "submissions_rejected")
async def show_rejected_submissions_legacy(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.update_data(submissions_filter='rejected', submissions_page=0)
    await _show_batches_by_status(callback, state, ['rejected'], 'rejected', 0)


@router.callback_query(F.data == "submissions_all")
async def show_all_submissions_legacy(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.update_data(submissions_filter='all', submissions_page=0)
    await _show_batches_by_status(callback, state, None, 'all', 0)


async def _show_batches_by_status(callback: CallbackQuery, state: FSMContext, statuses: list, filter_type: str, page: int = 0):
    """Helper to show submission batches filtered by status with pagination"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        return

    lang = user.get('lang', 'ru')
    user_id = user['id']
    offset = page * ITEMS_PER_PAGE

    logger.info(f"🔍 _show_batches_by_status: user_id={user_id}, filter_type={filter_type}, page={page}, offset={offset}")

    try:
        # Get total count for pagination
        if statuses:
            total_count_row = await db.fetchrow("""
                SELECT COUNT(DISTINCT batch_id) as total
                FROM submissions
                WHERE user_id = $1 AND status = ANY($2)
            """, user_id, statuses)
        else:
            total_count_row = await db.fetchrow("""
                SELECT COUNT(DISTINCT batch_id) as total
                FROM submissions
                WHERE user_id = $1
            """, user_id)

        total_count = total_count_row['total'] if total_count_row else 0
        total_pages = (total_count + ITEMS_PER_PAGE - 1) // ITEMS_PER_PAGE if total_count > 0 else 1

        # Get batches with aggregated info
        if statuses:
            batches = await db.fetch("""
                SELECT
                    batch_id,
                    COALESCE(a.name, p.name) as recipient_name,
                    COUNT(*) as file_count,
                    MIN(s.created_at) as created_at,
                    array_agg(DISTINCT s.status) as statuses,
                    MAX(s.file_type) as file_type,
                    BOOL_OR(s.artist_id IS NOT NULL) as has_artist
                FROM submissions s
                LEFT JOIN artists a ON s.artist_id = a.id
                LEFT JOIN producers p ON s.producer_id = p.id
                WHERE s.user_id = $1 AND s.status = ANY($2)
                GROUP BY batch_id, a.name, p.name
                ORDER BY MIN(s.created_at) DESC
                LIMIT $3 OFFSET $4
            """, user_id, statuses, ITEMS_PER_PAGE, offset)
        else:
            batches = await db.fetch("""
                SELECT
                    batch_id,
                    COALESCE(a.name, p.name) as recipient_name,
                    COUNT(*) as file_count,
                    MIN(s.created_at) as created_at,
                    array_agg(DISTINCT s.status) as statuses,
                    MAX(s.file_type) as file_type,
                    BOOL_OR(s.artist_id IS NOT NULL) as has_artist
                FROM submissions s
                LEFT JOIN artists a ON s.artist_id = a.id
                LEFT JOIN producers p ON s.producer_id = p.id
                WHERE s.user_id = $1
                GROUP BY batch_id, a.name, p.name
                ORDER BY MIN(s.created_at) DESC
                LIMIT $2 OFFSET $3
            """, user_id, ITEMS_PER_PAGE, offset)
    except Exception as e:
        logger.error(f"Error fetching batches: {e}")
        import traceback
        traceback.print_exc()
        batches = []
        total_count = 0
        total_pages = 1

    if batches is None:
        batches = []

    logger.info(f"🔍 Found {len(batches)} batches on page {page + 1}/{total_pages}")

    titles = {
        'pending': {'ru': '<tg-emoji emoji-id="5217697679030637222">⏳</tg-emoji> На модерации', 'en': '<tg-emoji emoji-id="5217697679030637222">⏳</tg-emoji> Pending'},
        'approved': {'ru': '<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Одобренные', 'en': '<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Approved'},
        'rejected': {'ru': '<tg-emoji emoji-id="5330452484789904596">❌</tg-emoji> Отклонённые', 'en': '<tg-emoji emoji-id="5330452484789904596">❌</tg-emoji> Rejected'},
        'all': {'ru': '<tg-emoji emoji-id="5465138475894319266">📜</tg-emoji> Все отправки', 'en': '<tg-emoji emoji-id="5465138475894319266">📜</tg-emoji> All submissions'}
    }

    title = titles.get(filter_type, {}).get(lang, 'Submissions')

    if not batches:
        text = f"<b>{title}</b>\n\n" + (
            "Нет записей" if lang == 'ru' else "No records"
        )
        buttons = []
    else:
        # Show page info
        page_info = f" ({page + 1}/{total_pages})" if total_pages > 1 else ""
        text = f"<b>{title}</b>{page_info}\n\n"
        text += ("Выберите отправку для просмотра файлов:" if lang == 'ru'
                 else "Select a submission to view files:")

        buttons = []
        for batch in batches:
            batch_id = batch['batch_id']
            if not batch_id:
                continue

            recipient = batch.get('recipient_name') or 'Unknown'
            file_count = batch['file_count']
            created = batch['created_at']
            statuses_list = batch['statuses'] or ['pending']
            file_type = batch.get('file_type') or ''

            # Determine overall status
            overall_status = get_batch_status(statuses_list)
            status_emoji = get_status_emoji(overall_status)

            # Format date
            if created:
                date_str = created.strftime('%d.%m')
            else:
                date_str = '-'

            # File type emoji - also check artist_id/producer_id as fallback
            is_beats = file_type == 'beats' or batch.get('has_artist', False)
            type_emoji = '🎵' if is_beats else '🎹'

            # Create button text: emoji + recipient + file count + date
            button_text = f"{status_emoji} {type_emoji} {recipient} ({file_count}) • {date_str}"

            buttons.append([InlineKeyboardButton(
                text=button_text,
                callback_data=f"batch_{str(batch_id)[:32]}"
            )])

    # Add pagination buttons
    if total_pages > 1:
        pagination_row = []

        # Previous button
        if page > 0:
            pagination_row.append(InlineKeyboardButton(
                text="◀️",
                callback_data=f"submissions_{filter_type}_{page - 1}"
            ))

        # Page indicator
        pagination_row.append(InlineKeyboardButton(
            text=f"{page + 1}/{total_pages}",
            callback_data="noop"
        ))

        # Next button
        if page < total_pages - 1:
            pagination_row.append(InlineKeyboardButton(
                text="▶️",
                callback_data=f"submissions_{filter_type}_{page + 1}"
            ))

        buttons.append(pagination_row)

    buttons.append([InlineKeyboardButton(
        text="🔙 Назад" if lang == 'ru' else "🔙 Back",
        callback_data="my_submissions"
    )])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        logger.debug(f"Could not edit message: {e}")
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


# Handler for noop (page indicator button)
@router.callback_query(F.data == "noop")
async def noop_handler(callback: CallbackQuery):
    """Do nothing - just answer the callback"""
    await callback.answer()


@router.callback_query(F.data.startswith("batch_"))
async def show_batch_detail(callback: CallbackQuery, state: FSMContext):
    """Show detailed view of files in a batch"""
    await callback.answer()

    batch_id_short = callback.data.replace("batch_", "")

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        return

    lang = user.get('lang', 'ru')
    user_id = user['id']

    # Get current filter and page from state for back button
    state_data = await state.get_data()
    submissions_filter = state_data.get('submissions_filter')
    submissions_page = state_data.get('submissions_page', 0)

    # Find batch by partial UUID match
    try:
        files = await db.fetch("""
            SELECT s.*,
                   COALESCE(a.name, p.name) as recipient_name
            FROM submissions s
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.user_id = $1 AND CAST(s.batch_id AS TEXT) LIKE $2
            ORDER BY s.created_at ASC
        """, user_id, f"{batch_id_short}%")
    except Exception as e:
        logger.error(f"Error fetching batch files: {e}")
        files = []

    if not files:
        await callback.message.answer(
            "Отправка не найдена" if lang == 'ru' else "Submission not found"
        )
        return

    # Get batch info from first file
    first_file = files[0]
    recipient = first_file.get('recipient_name') or 'Unknown'
    file_type = first_file.get('file_type') or ''
    created = first_file['created_at']

    # Determine if it's beats based on file_type or artist_id presence
    is_beats = file_type == 'beats' or first_file.get('artist_id') is not None

    # Filter files if viewing from rejected filter - show only rejected files
    if submissions_filter == 'rejected':
        display_files = [f for f in files if f['status'] == 'rejected']
    else:
        display_files = files

    # Collect all statuses (from display files)
    statuses = [f['status'] for f in display_files]
    overall_status = get_batch_status(statuses)
    status_emoji = get_status_emoji(overall_status)
    status_text = get_status_text(overall_status, lang)

    # Format date
    if created:
        date_str = created.strftime('%d.%m.%Y %H:%M')
    else:
        date_str = '-'

    type_emoji = '🎵' if is_beats else '🎹'
    type_name = ('Биты' if lang == 'ru' else 'Beats') if is_beats else ('Лупы' if lang == 'ru' else 'Loops')

    text = (
        f"📦 <b>Отправка</b>\n\n"
        f"→ {recipient}\n"
        f"📁 {type_name}: {len(display_files)}\n"
        f"📅 {date_str}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"{status_emoji} <b>{status_text}</b>\n\n"
        if lang == 'ru' else
        f"📦 <b>Submission</b>\n\n"
        f"→ {recipient}\n"
        f"📁 {type_name}: {len(display_files)}\n"
        f"📅 {date_str}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"{status_emoji} <b>{status_text}</b>\n\n"
    )

    text += "<b>Файлы:</b>\n" if lang == 'ru' else "<b>Files:</b>\n"

    for i, f in enumerate(display_files, 1):
        file_status_emoji = get_status_emoji(f['status'])
        file_name = (f.get('file_name') or 'file')[:25]
        text += f"{i}. {type_emoji} {file_name} {file_status_emoji}\n"

        # Show rejection reason if rejected
        if f['status'] == 'rejected' and f.get('rejection_reason'):
            reason = f['rejection_reason'][:40]
            text += f"   💬 {reason}\n"

    buttons = []

    # Back button - return to the same page user was on
    if submissions_filter and submissions_filter != 'None':
        back_callback = f"submissions_{submissions_filter}_{submissions_page}"
    else:
        back_callback = "my_submissions"

    buttons.append([InlineKeyboardButton(
        text="🔙 Назад" if lang == 'ru' else "🔙 Back",
        callback_data=back_callback
    )])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        logger.debug(f"Could not edit message: {e}")
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data.startswith("cancel_batch_"))
async def cancel_batch(callback: CallbackQuery, state: FSMContext):
    """Cancel all pending files in a batch"""
    await callback.answer()

    batch_id_short = callback.data.replace("cancel_batch_", "")

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        return

    lang = user.get('lang', 'ru')
    user_id = user['id']

    # Delete all pending submissions in this batch
    try:
        result = await db.execute("""
            DELETE FROM submissions
            WHERE user_id = $1
            AND CAST(batch_id AS TEXT) LIKE $2
            AND status IN ('pending', 'assigned')
        """, user_id, f"{batch_id_short}%")

        await callback.message.edit_text(
            "✅ Отправка отменена" if lang == 'ru' else "✅ Submission cancelled",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🔙 К отправкам" if lang == 'ru' else "🔙 To submissions",
                    callback_data="my_submissions"
                )]
            ])
        )
    except Exception as e:
        logger.error(f"Error cancelling batch: {e}")
        await callback.message.answer(
            "❌ Ошибка при отмене" if lang == 'ru' else "❌ Error cancelling"
        )


# Keep old handlers for backward compatibility
@router.callback_query(F.data.startswith("submission_detail_"))
async def show_submission_detail(callback: CallbackQuery, state: FSMContext):
    """Show detailed view of a single submission (legacy)"""
    await callback.answer()

    submission_uuid = callback.data.replace("submission_detail_", "")

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        return

    lang = user.get('lang', 'ru')

    submission = await db.fetchrow("""
        SELECT s.*,
               COALESCE(a.name, p.name) as recipient_name
        FROM submissions s
        LEFT JOIN artists a ON s.artist_id = a.id
        LEFT JOIN producers p ON s.producer_id = p.id
        WHERE s.uuid = $1 AND s.user_id = $2
    """, submission_uuid, user['id'])

    if not submission:
        await callback.message.answer(
            "Заявка не найдена" if lang == 'ru' else "Submission not found"
        )
        return

    status_emoji = get_status_emoji(submission['status'])
    status_text = get_status_text(submission['status'], lang)
    recipient = submission['recipient_name'] or submission.get('artist_producer_name', 'Unknown')

    text = (
        f"📄 <b>Заявка #{str(submission['uuid'])[:8]}</b>\n\n"
        if lang == 'ru' else
        f"📄 <b>Submission #{str(submission['uuid'])[:8]}</b>\n\n"
    )

    text += f"🎵 {submission.get('file_name', 'file')}\n"
    text += f"→ {recipient}\n"
    text += f"━━━━━━━━━━━━━━━\n"
    text += f"{status_emoji} <b>{status_text}</b>\n\n"

    if submission['status'] == 'rejected' and submission.get('rejection_reason'):
        text += f"💬 <b>Причина:</b> {submission['rejection_reason']}\n\n"

    created = submission['created_at']
    if created:
        text += f"📅 Отправлено: {created.strftime('%d.%m.%Y %H:%M')}\n"

    if submission.get('reviewed_at'):
        reviewed = submission['reviewed_at']
        text += f"✅ Проверено: {reviewed.strftime('%d.%m.%Y %H:%M')}\n"

    buttons = []

    buttons.append([InlineKeyboardButton(
        text="🔙 Назад" if lang == 'ru' else "🔙 Back",
        callback_data="my_submissions"
    )])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=keyboard, parse_mode="HTML")
        else:
            await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    except Exception as e:
        logger.debug(f"Could not edit message: {e}")
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data.startswith("cancel_submission_"))
async def cancel_submission(callback: CallbackQuery, state: FSMContext):
    """Cancel a pending submission (legacy)"""
    await callback.answer()

    submission_uuid = callback.data.replace("cancel_submission_", "")

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        return

    lang = user.get('lang', 'ru')

    submission = await db.fetchrow("""
        SELECT * FROM submissions
        WHERE uuid = $1 AND user_id = $2 AND status IN ('pending', 'assigned')
    """, submission_uuid, user['id'])

    if not submission:
        await callback.message.answer(
            "Заявку нельзя отменить" if lang == 'ru' else "Cannot cancel submission"
        )
        return

    await db.execute("""
        DELETE FROM submissions WHERE uuid = $1
    """, submission_uuid)

    await callback.message.edit_text(
        "✅ Заявка отменена" if lang == 'ru' else "✅ Submission cancelled",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="🔙 К отправкам" if lang == 'ru' else "🔙 To submissions",
                callback_data="my_submissions"
            )]
        ])
    )
