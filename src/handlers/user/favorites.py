"""
Favorites handlers - add/remove artists and producers from favorites.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message,
    artists_keyboard_paginated, producers_keyboard_paginated,
    main_menu_button, SendFileForm
)
from utilities.rating import calculate_artist_rating, calculate_producer_rating, get_rating_display

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "favorite_artists")
async def show_favorite_artists(callback: CallbackQuery, state: FSMContext):
    """Show user's favorite artists"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        favorite_artists = await db.get_favorite_artists(user['id'])

        if not favorite_artists:
            if user['lang'] == 'ru':
                alert_text = """⭐ Ваш список избранных артистов пуст.

Для того чтобы добавить в избранное, необходимо:
1️⃣ Выбрать артиста из списка
2️⃣ Нажать «⭐ Добавить в Избранное»"""
            else:
                alert_text = """⭐ Your favorite artists list is empty.

To add to favorites:
1️⃣ Select an artist from the list
2️⃣ Press «⭐ Add to Favorites»"""

            await safe_answer_callback(callback, alert_text, show_alert=True)
            return

        state_data = await state.get_data()
        previous_page = state_data.get('current_page', 1)

        await state.update_data(
            all_artists=favorite_artists,
            current_page=1,
            previous_page=previous_page,
            viewing_favorites=True
        )

        keyboard = artists_keyboard_paginated(favorite_artists, user['lang'], page=1, viewing_favorites=True)

        await safe_edit_message(
            callback.message,
            '<tg-emoji emoji-id="5449867144147776540">⭐</tg-emoji> Ваши избранные артисты:' if user['lang'] == 'ru' else "⭐ Your favorite artists:",
            keyboard
        )

        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error showing favorite artists: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке избранных артистов!")


@router.callback_query(F.data == "favorite_producers")
async def show_favorite_producers(callback: CallbackQuery, state: FSMContext):
    """Show user's favorite producers"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        favorite_producers = await db.get_favorite_producers(user['id'])

        if not favorite_producers:
            if user['lang'] == 'ru':
                alert_text = """⭐ Ваш список избранных продюсеров пуст.

Для того чтобы добавить в избранное, необходимо:
1️⃣ Выбрать продюсера из списка
2️⃣ Нажать «⭐ Добавить в Избранное»"""
            else:
                alert_text = """⭐ Your favorite producers list is empty.

To add to favorites:
1️⃣ Select a producer from the list
2️⃣ Press «⭐ Add to Favorites»"""

            await safe_answer_callback(callback, alert_text, show_alert=True)
            return

        state_data = await state.get_data()
        previous_page = state_data.get('current_page', 1)

        await state.update_data(
            all_producers=favorite_producers,
            current_page=1,
            previous_page=previous_page,
            viewing_favorites=True
        )

        keyboard = producers_keyboard_paginated(favorite_producers, user['lang'], page=1, viewing_favorites=True)

        await safe_edit_message(
            callback.message,
            '<tg-emoji emoji-id="5449867144147776540">⭐</tg-emoji> Ваши избранные продюсеры:' if user['lang'] == 'ru' else "⭐ Your favorite producers:",
            keyboard
        )

        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error showing favorite producers: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке избранных продюсеров!")


async def _build_artist_info_keyboard(user, artist, is_favorite):
    """Build keyboard for artist info card"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="✅ Продолжить" if user['lang'] == 'ru' else "✅ Continue",
            callback_data="continue_to_upload_artist"
        )],
        [InlineKeyboardButton(
            text=("⭐ Удалить из Избранного" if is_favorite else "⭐ Добавить в Избранное") if user['lang'] == 'ru'
                 else ("⭐ Remove from Favorites" if is_favorite else "⭐ Add to Favorites"),
            callback_data=f"remove_favorite_artist_{artist['id']}" if is_favorite else f"add_favorite_artist_{artist['id']}"
        )],
        [
            InlineKeyboardButton(
                text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
                callback_data="back_to_artists_list"
            ),
            main_menu_button(user['lang'])
        ]
    ])


async def _build_producer_info_keyboard(user, producer, is_favorite):
    """Build keyboard for producer info card"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="✅ Продолжить" if user['lang'] == 'ru' else "✅ Continue",
            callback_data="continue_to_upload_producer"
        )],
        [InlineKeyboardButton(
            text=("⭐ Удалить из Избранного" if is_favorite else "⭐ Добавить в Избранное") if user['lang'] == 'ru'
                 else ("⭐ Remove from Favorites" if is_favorite else "⭐ Add to Favorites"),
            callback_data=f"remove_favorite_producer_{producer['id']}" if is_favorite else f"add_favorite_producer_{producer['id']}"
        )],
        [
            InlineKeyboardButton(
                text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
                callback_data="back_to_producers_list"
            ),
            main_menu_button(user['lang'])
        ]
    ])


@router.callback_query(F.data.startswith("add_favorite_artist_"))
async def add_favorite_artist(callback: CallbackQuery, state: FSMContext):
    """Add artist to favorites"""
    from input_validation import InputValidator

    try:
        # SECURITY FIX #5: Safe callback parsing
        # Format: add_favorite_artist_123 -> ['add', 'favorite', 'artist', '123']
        parts = InputValidator.parse_callback_safe(callback.data, 4, ['str', 'str', 'str', 'int'])
        if not parts:
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        artist_id = int(parts[-1])

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        success = await db.add_favorite_artist(user['id'], artist_id)

        if success:
            await safe_answer_callback(
                callback,
                "⭐ Артист добавлен в Избранное!" if user['lang'] == 'ru' else "⭐ Artist added to Favorites!",
                show_alert=True
            )

            artist = await db.fetchrow(
                "SELECT id, name, reference, max_people FROM artists WHERE id = $1",
                artist_id
            )

            if artist:
                is_favorite = await db.is_favorite_artist(user['id'], artist_id)

                # Calculate rating
                rating_data = await calculate_artist_rating(artist_id)
                rating = rating_data['rating']
                emoji = rating_data['emoji']
                emoji_old, description = await get_rating_display(rating, user['lang'])

                if user['lang'] == 'ru':
                    info_text = f"""
🎤 <b>Артист:</b> {artist['name']}
📝 <b>Референс:</b> {artist.get('reference') or 'Не указан'}
👥 <b>Максимальное кол-во человек в бите:</b> {artist.get('max_people') or 1}

{emoji} <b>Конкуренция:</b> {rating}/10 - {description}
<i>Показывает конкуренцию - сколько пользователей отправляют биты этому артисту</i>
"""
                else:
                    info_text = f"""
🎤 <b>Artist:</b> {artist['name']}
📝 <b>Reference:</b> {artist.get('reference') or 'Not specified'}
👥 <b>Max people in beat:</b> {artist.get('max_people') or 1}

{emoji} <b>Difficulty:</b> {rating}/10 - {description}
<i>Shows competition - how many users are sending beats to this artist</i>
"""
                keyboard = await _build_artist_info_keyboard(user, artist, is_favorite)
                await safe_edit_message(callback.message, info_text.strip(), keyboard, parse_mode="HTML")
        else:
            await safe_answer_callback(callback, "❌ Ошибка при добавлении в избранное!")

    except Exception as e:
        logger.error(f"Error adding favorite artist: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при добавлении в избранное!")


@router.callback_query(F.data.startswith("remove_favorite_artist_"))
async def remove_favorite_artist(callback: CallbackQuery, state: FSMContext):
    """Remove artist from favorites"""
    from input_validation import InputValidator

    try:
        # SECURITY FIX #5: Safe callback parsing
        # Format: remove_favorite_artist_123 -> ['remove', 'favorite', 'artist', '123']
        parts = InputValidator.parse_callback_safe(callback.data, 4, ['str', 'str', 'str', 'int'])
        if not parts:
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        artist_id = int(parts[-1])

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return
        success = await db.remove_favorite_artist(user['id'], artist_id)

        if success:
            state_data = await state.get_data()
            if state_data.get('viewing_favorites', False):
                all_artists = state_data.get('all_artists', [])
                updated_artists = [a for a in all_artists if a['id'] != artist_id]
                await state.update_data(all_artists=updated_artists)

            await safe_answer_callback(
                callback,
                "⭐ Артист удалён из Избранного!" if user['lang'] == 'ru' else "⭐ Artist removed from Favorites!",
                show_alert=True
            )

            artist = await db.fetchrow(
                "SELECT id, name, reference, max_people FROM artists WHERE id = $1",
                artist_id
            )

            if artist:
                is_favorite = await db.is_favorite_artist(user['id'], artist_id)

                # Calculate rating
                rating_data = await calculate_artist_rating(artist_id)
                rating = rating_data['rating']
                emoji = rating_data['emoji']
                emoji_old, description = await get_rating_display(rating, user['lang'])

                if user['lang'] == 'ru':
                    info_text = f"""
🎤 <b>Артист:</b> {artist['name']}
📝 <b>Референс:</b> {artist.get('reference') or 'Не указан'}
👥 <b>Максимальное кол-во человек в бите:</b> {artist.get('max_people') or 1}

{emoji} <b>Конкуренция:</b> {rating}/10 - {description}
<i>Показывает конкуренцию - сколько пользователей отправляют биты этому артисту</i>
"""
                else:
                    info_text = f"""
🎤 <b>Artist:</b> {artist['name']}
📝 <b>Reference:</b> {artist.get('reference') or 'Not specified'}
👥 <b>Max people in beat:</b> {artist.get('max_people') or 1}

{emoji} <b>Difficulty:</b> {rating}/10 - {description}
<i>Shows competition - how many users are sending beats to this artist</i>
"""
                keyboard = await _build_artist_info_keyboard(user, artist, is_favorite)
                await safe_edit_message(callback.message, info_text.strip(), keyboard, parse_mode="HTML")
        else:
            await safe_answer_callback(callback, "❌ Ошибка при удалении из избранного!")

    except Exception as e:
        logger.error(f"Error removing favorite artist: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при удалении из избранного!")


@router.callback_query(F.data.startswith("add_favorite_producer_"))
async def add_favorite_producer(callback: CallbackQuery, state: FSMContext):
    """Add producer to favorites"""
    from input_validation import InputValidator

    try:
        # SECURITY FIX #5: Safe callback parsing
        # Format: add_favorite_producer_123 -> ['add', 'favorite', 'producer', '123']
        parts = InputValidator.parse_callback_safe(callback.data, 4, ['str', 'str', 'str', 'int'])
        if not parts:
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        producer_id = int(parts[-1])

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        success = await db.add_favorite_producer(user['id'], producer_id)

        if success:
            await safe_answer_callback(
                callback,
                "⭐ Продюсер добавлен в Избранное!" if user['lang'] == 'ru' else "⭐ Producer added to Favorites!",
                show_alert=True
            )

            producer = await db.fetchrow(
                "SELECT id, name, reference, max_people FROM producers WHERE id = $1",
                producer_id
            )

            if producer:
                is_favorite = await db.is_favorite_producer(user['id'], producer_id)

                # Calculate rating
                rating_data = await calculate_producer_rating(producer_id)
                rating = rating_data['rating']
                emoji = rating_data['emoji']
                emoji_old, description = await get_rating_display(rating, user['lang'])

                if user['lang'] == 'ru':
                    info_text = f"""
🎵 <b>Продюсер:</b> {producer['name']}
📝 <b>Референс:</b> {producer.get('reference') or 'Не указан'}
👥 <b>Максимальное кол-во человек в лупе:</b> {producer.get('max_people') or 1}

{emoji} <b>Конкуренция:</b> {rating}/10 - {description}
<i>Показывает конкуренцию - сколько пользователей отправляют лупы этому продюсеру</i>
"""
                else:
                    info_text = f"""
🎵 <b>Producer:</b> {producer['name']}
📝 <b>Reference:</b> {producer.get('reference') or 'Not specified'}
👥 <b>Max people in loop:</b> {producer.get('max_people') or 1}

{emoji} <b>Difficulty:</b> {rating}/10 - {description}
<i>Shows competition - how many users are sending loops to this producer</i>
"""
                keyboard = await _build_producer_info_keyboard(user, producer, is_favorite)
                await safe_edit_message(callback.message, info_text.strip(), keyboard, parse_mode="HTML")
        else:
            await safe_answer_callback(callback, "❌ Ошибка при добавлении в избранное!")

    except Exception as e:
        logger.error(f"Error adding favorite producer: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при добавлении в избранное!")


@router.callback_query(F.data.startswith("remove_favorite_producer_"))
async def remove_favorite_producer(callback: CallbackQuery, state: FSMContext):
    """Remove producer from favorites"""
    from input_validation import InputValidator

    try:
        # SECURITY FIX #5: Safe callback parsing
        # Format: remove_favorite_producer_123 -> ['remove', 'favorite', 'producer', '123']
        parts = InputValidator.parse_callback_safe(callback.data, 4, ['str', 'str', 'str', 'int'])
        if not parts:
            await safe_answer_callback(callback, "❌ Invalid callback format!")
            return

        producer_id = int(parts[-1])

        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        success = await db.remove_favorite_producer(user['id'], producer_id)

        if success:
            state_data = await state.get_data()
            if state_data.get('viewing_favorites', False):
                all_producers = state_data.get('all_producers', [])
                updated_producers = [p for p in all_producers if p['id'] != producer_id]
                await state.update_data(all_producers=updated_producers)

            await safe_answer_callback(
                callback,
                "⭐ Продюсер удалён из Избранного!" if user['lang'] == 'ru' else "⭐ Producer removed from Favorites!",
                show_alert=True
            )

            producer = await db.fetchrow(
                "SELECT id, name, reference, max_people FROM producers WHERE id = $1",
                producer_id
            )

            if producer:
                is_favorite = await db.is_favorite_producer(user['id'], producer_id)

                # Calculate rating
                rating_data = await calculate_producer_rating(producer_id)
                rating = rating_data['rating']
                emoji = rating_data['emoji']
                emoji_old, description = await get_rating_display(rating, user['lang'])

                if user['lang'] == 'ru':
                    info_text = f"""
🎵 <b>Продюсер:</b> {producer['name']}
📝 <b>Референс:</b> {producer.get('reference') or 'Не указан'}
👥 <b>Максимальное кол-во человек в лупе:</b> {producer.get('max_people') or 1}

{emoji} <b>Конкуренция:</b> {rating}/10 - {description}
<i>Показывает конкуренцию - сколько пользователей отправляют лупы этому продюсеру</i>
"""
                else:
                    info_text = f"""
🎵 <b>Producer:</b> {producer['name']}
📝 <b>Reference:</b> {producer.get('reference') or 'Not specified'}
👥 <b>Max people in loop:</b> {producer.get('max_people') or 1}

{emoji} <b>Difficulty:</b> {rating}/10 - {description}
<i>Shows competition - how many users are sending loops to this producer</i>
"""
                keyboard = await _build_producer_info_keyboard(user, producer, is_favorite)
                await safe_edit_message(callback.message, info_text.strip(), keyboard, parse_mode="HTML")
        else:
            await safe_answer_callback(callback, "❌ Ошибка при удалении из избранного!")

    except Exception as e:
        logger.error(f"Error removing favorite producer: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при удалении из избранного!")


@router.callback_query(F.data == "exit_favorite_artists")
async def exit_favorite_artists(callback: CallbackQuery, state: FSMContext):
    """Exit favorites and return to artist category selection menu"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        await state.update_data(viewing_favorites=False)

        # Build category selection menu
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🌍 UNDERGROUND",
                    callback_data="artist_category_UNDERGROUND"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏆 MAJOR",
                    callback_data="artist_category_MAJOR"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🇷🇺 RU",
                    callback_data="artist_category_RU"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⭐ Избранные" if user['lang'] == 'ru' else "⭐ Favorites",
                    callback_data="favorite_artists"
                )
            ],
            [main_menu_button(user['lang'])]
        ])

        new_text = "Выберите категорию артистов:" if user['lang'] == 'ru' else "Choose artist category:"

        await safe_edit_message(callback.message, new_text, keyboard)
        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error exiting favorite artists: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к меню категорий")


@router.callback_query(F.data == "exit_favorite_producers")
async def exit_favorite_producers(callback: CallbackQuery, state: FSMContext):
    """Exit favorites and return to producers list"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        state_data = await state.get_data()
        previous_page = state_data.get('previous_page', 1)

        await state.update_data(viewing_favorites=False, current_page=previous_page)

        producers = await db.get_producers_with_access(user['id'])
        if not producers:
            await safe_answer_callback(callback, "❌ Продюсеры не найдены!")
            return
        await state.update_data(all_producers=producers)
        new_text = "🎛️ Выберите продюсера:" if user['lang'] == 'ru' else "🎛️ Choose producer:"

        keyboard = producers_keyboard_paginated(producers, user['lang'], page=previous_page, viewing_favorites=False)

        await safe_edit_message(callback.message, new_text, keyboard)
        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error exiting favorite producers: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к списку продюсеров")
