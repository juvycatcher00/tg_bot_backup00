"""
Send more handlers - handle sending more files to artists/producers.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message
)
from callback_utils import safe_edit_message_text
from forms import SendFileForm
from texts import Texts, get_text
from src.keyboards.inline_keyboards import (
    main_menu_button,
    send_type_keyboard,
    artists_keyboard_paginated,
    producers_keyboard_paginated
)

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data.startswith("send_more"))
async def send_more(callback: CallbackQuery, state: FSMContext):
    """Handle send more button with file type or redirect to artist/producer"""
    from input_validation import InputValidator

    print(f"🔥 send_more handler called! callback.data={callback.data}")
    logger.info(f"send_more handler called! callback.data={callback.data}")

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    # Check if this is a redirect to specific artist/producer
    if callback.data.startswith("send_more_to_artist_"):
        # SECURITY FIX #5: Safe callback parsing
        # Extract artist_id, file_type, category, page: send_more_to_artist_13_beats_UNDERGROUND_1
        # Format: send_more_to_artist_{id}_{file_type}_{category}_{page}
        parts = callback.data.split('_')

        # Minimum 6 parts for old format, 8 for new format with navigation context
        if len(parts) < 6:
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        try:
            # Parse: send_more_to_artist_13_beats_UNDERGROUND_1
            # parts[0]=send, [1]=more, [2]=to, [3]=artist, [4]=id, [5]=file_type, [6]=category, [7]=page
            artist_id = int(parts[4])
            file_type = parts[5]

            # Get navigation context (new format with category and page)
            if len(parts) >= 8:
                artist_category = parts[6] if parts[6] else None  # Empty string means no category (favorites)
                current_page = int(parts[7]) if parts[7] else 1
            else:
                # Old format without navigation context
                artist_category = None
                current_page = 1
        except (ValueError, IndexError):
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        # Validate file_type
        if file_type not in ('beats', 'loops'):
            await safe_answer_callback(callback, "❌ Invalid file type!")
            return

        logger.debug(f"Redirecting to artist {artist_id}, file_type={file_type}, category={artist_category}, page={current_page}")

        # Get artist info
        query = """
            SELECT id, name, reference, max_people
            FROM artists
            WHERE id = $1
        """
        artist = await db.fetchrow(query, artist_id)

        if not artist:
            await safe_answer_callback(callback, "❌ Артист не найден!")
            return

        # Update state with file_type and navigation context for back navigation
        await state.update_data(
            artist_producer_name=artist['name'],
            selected_type='artist',
            selected_id=artist_id,
            recipient_id=artist_id,
            recipient_type='artist',
            file_type=file_type,
            artist_category=artist_category,
            current_page=current_page
        )

        # Show artist info
        if user['lang'] == 'ru':
            info_text = f"""
🎤 <b>Артист:</b> {artist['name']}
📝 <b>Референс:</b> {artist.get('reference') or 'Не указан'}
👥 <b>Максимальное кол-во человек в бите:</b> {artist.get('max_people') or 1}
"""
        else:
            info_text = f"""
🎤 <b>Artist:</b> {artist['name']}
📝 <b>Reference:</b> {artist.get('reference') or 'Not specified'}
👥 <b>Max people in beat:</b> {artist.get('max_people') or 1}
"""

        is_favorite = await db.is_favorite_artist(user['id'], artist_id)

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Продолжить" if user['lang'] == 'ru' else "✅ Continue",
                    callback_data="continue_to_upload_artist"
                )
            ],
            [
                InlineKeyboardButton(
                    text=("⭐ Удалить из Избранного" if is_favorite else "⭐ Добавить в Избранное") if user['lang'] == 'ru'
                         else ("⭐ Remove from Favorites" if is_favorite else "⭐ Add to Favorites"),
                    callback_data=f"remove_favorite_artist_{artist_id}" if is_favorite else f"add_favorite_artist_{artist_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="◀️ Назад" if user['lang'] == 'ru' else "◀️ Back",
                    callback_data="back_to_artists_list"
                ),
                main_menu_button(user['lang'])
            ]
        ])

        await safe_edit_message(
            callback.message,
            info_text.strip(),
            keyboard,
            parse_mode="HTML"
        )

        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)
        return

    elif callback.data.startswith("send_more_to_producer_"):
        # SECURITY FIX #5: Safe callback parsing
        # Extract producer_id, file_type, category, page: send_more_to_producer_23_loops__1
        # Format: send_more_to_producer_{id}_{file_type}_{category}_{page}
        parts = callback.data.split('_')

        # Minimum 6 parts for old format, 8 for new format with navigation context
        if len(parts) < 6:
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        try:
            # Parse: send_more_to_producer_23_loops__1
            # parts[0]=send, [1]=more, [2]=to, [3]=producer, [4]=id, [5]=file_type, [6]=category(empty), [7]=page
            producer_id = int(parts[4])
            file_type = parts[5]

            # Get navigation context (new format with category and page)
            # Note: producers don't have categories, but we keep current_page
            if len(parts) >= 8:
                current_page = int(parts[7]) if parts[7] else 1
            else:
                current_page = 1
        except (ValueError, IndexError):
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        # Validate file_type
        if file_type not in ('beats', 'loops'):
            await safe_answer_callback(callback, "❌ Invalid file type!")
            return

        logger.debug(f"Redirecting to producer {producer_id}, file_type={file_type}, page={current_page}")

        # Get producer info
        query = """
            SELECT id, name, reference, max_people
            FROM producers
            WHERE id = $1
        """
        producer = await db.fetchrow(query, producer_id)

        if not producer:
            await safe_answer_callback(callback, "❌ Продюсер не найден!")
            return

        # Update state with file_type and navigation context for back navigation
        await state.update_data(
            artist_producer_name=producer['name'],
            selected_type='producer',
            selected_id=producer_id,
            recipient_id=producer_id,
            recipient_type='producer',
            file_type=file_type,
            current_page=current_page
        )

        # Show producer info
        if user['lang'] == 'ru':
            info_text = f"""
🎵 <b>Продюсер:</b> {producer['name']}
📝 <b>Референс:</b> {producer.get('reference') or 'Не указан'}
👥 <b>Максимальное кол-во человек в лупе:</b> {producer.get('max_people') or 1}
"""
        else:
            info_text = f"""
🎵 <b>Producer:</b> {producer['name']}
📝 <b>Reference:</b> {producer.get('reference') or 'Not specified'}
👥 <b>Max people in loop:</b> {producer.get('max_people') or 1}
"""

        is_favorite = await db.is_favorite_producer(user['id'], producer_id)

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Продолжить" if user['lang'] == 'ru' else "✅ Continue",
                    callback_data="continue_to_upload_producer"
                )
            ],
            [
                InlineKeyboardButton(
                    text=("⭐ Удалить из Избранного" if is_favorite else "⭐ Добавить в Избранное") if user['lang'] == 'ru'
                         else ("⭐ Remove from Favorites" if is_favorite else "⭐ Add to Favorites"),
                    callback_data=f"remove_favorite_producer_{producer_id}" if is_favorite else f"add_favorite_producer_{producer_id}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="◀️ Назад" if user['lang'] == 'ru' else "◀️ Back",
                    callback_data="back_to_producers_list"
                ),
                main_menu_button(user['lang'])
            ]
        ])

        await safe_edit_message(
            callback.message,
            info_text.strip(),
            keyboard,
            parse_mode="HTML"
        )

        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)
        return

    # SECURITY FIX #5: Safe callback parsing for default behavior
    # Default behavior: send_more_beats or send_more_loops
    parts = InputValidator.parse_callback_safe(callback.data, 3, ['str', 'str', 'str'])
    if not parts or len(parts) < 3:
        await safe_answer_callback(callback, "❌ Invalid callback format!")
        return

    file_type = parts[2]  # send_more_beats or send_more_loops

    # Validate file_type
    if file_type not in ('beats', 'loops'):
        await safe_answer_callback(callback, "❌ Invalid file type!")
        return

    # Check if user has limits left
    if hasattr(db, 'get_user_limits'):
        user_limits = await db.get_user_limits(user['telegram_id'])
    else:
        user_limits = {
            'beats_left': user.get('beats_left', 0),
            'loops_left': user.get('loops_left', 0)
        }

    limit_type = 'beats' if file_type == 'beats' else 'loops'
    current_limit = user_limits[f'{limit_type}_left']

    if current_limit <= 0:
        # No limits left
        if user['lang'] == 'ru':
            error_text = "❌ Лимит исчерпан, обновится в 00:00 по МСК"
        else:
            error_text = "❌ Limit exhausted, resets at 00:00 MSK"

        from src.keyboards.inline_keyboards import main_menu_button_only
        await callback.message.answer(error_text, reply_markup=main_menu_button_only(user['lang']))
        await safe_answer_callback(callback)
        return

    # Set file type in state and show artist/producer selection
    await state.update_data(file_type=file_type)

    if file_type == 'beats':
        # Show artists selection for beats with pagination
        artists = await db.get_artists_with_access(user['id'])
        await state.update_data(all_artists=artists)
        keyboard = artists_keyboard_paginated(artists, user['lang'], page=1)
        keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

        await safe_edit_message_text(callback,
            get_text(Texts.ARTIST_SELECTION, user['lang']),
            reply_markup=keyboard
        )
        await state.set_state(SendFileForm.select_artist_producer)
    else:
        # Show producers selection for loops with pagination
        producers = await db.get_producers_with_access(user['id'])
        await state.update_data(all_producers=producers)
        keyboard = producers_keyboard_paginated(producers, user['lang'], page=1)
        keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

        await safe_edit_message_text(callback,
            get_text(Texts.PRODUCER_SELECTION, user['lang']),
            reply_markup=keyboard
        )
        await state.set_state(SendFileForm.select_artist_producer)

    await safe_answer_callback(callback)


# NOTE: Removed duplicate handlers send_more_generic, send_more_to_artist, send_more_to_producer
# They were DEAD CODE - never executed because send_more() handler with F.data.startswith("send_more")
# catches ALL these callbacks first and handles them via if/elif logic inside.


@router.callback_query(F.data == "back_to_send_type")
async def back_to_send_type(callback: CallbackQuery, state: FSMContext):
    """Return to send type selection"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    keyboard = send_type_keyboard(user['lang'])

    # Add main menu button to send type selection
    keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

    await safe_edit_message(
        callback.message,
        get_text(Texts.SEND_TYPE_SELECTION, user['lang']),
        keyboard
    )

    await state.set_state(SendFileForm.select_type)
    await safe_answer_callback(callback)
