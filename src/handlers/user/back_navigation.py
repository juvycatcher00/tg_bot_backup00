"""
Back navigation handlers - handle back button navigation.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message
)
from forms import SendFileForm
from src.keyboards.inline_keyboards import (
    main_menu_button,
    artists_keyboard_paginated,
    producers_keyboard_paginated
)
from utilities.rating import calculate_artist_rating, calculate_producer_rating, get_rating_display
from src.services.photo_cache_service import photo_cache
from src.services.menu_service import menu_service  # CIRCULAR DEPENDENCY FIX: Moved to top-level

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "main_menu")
async def handle_main_menu_from_payment(callback: CallbackQuery, state: FSMContext):
    """Handle main menu button from payment confirmation"""
    # Clear state and go to main menu
    await state.clear()

    # menu_service imported at top level
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    lang = user.get('lang', 'ru') if user else 'ru'

    # Build main menu using menu_service (with custom limits support)
    # Передаём user для избежания дублирующего запроса get_user
    menu_data = await menu_service.build_main_menu_data(callback.from_user.id, lang, user=user)

    if not menu_data:
        await callback.message.answer(
            "❌ Ошибка загрузки меню. Попробуйте позже."
        )
        return

    # Редактируем текущее сообщение (не отправляем новое)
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


@router.callback_query(F.data == "back_to_artist_producer_selection")
async def back_to_artist_producer_selection(callback: CallbackQuery, state: FSMContext):
    """Return to artist/producer selection menu"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Show artist/producer selection instead of beats/loops
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎤 Артисты" if user['lang'] == 'ru' else "🎤 Artists",
                    callback_data="show_artists"
                ),
                InlineKeyboardButton(
                    text="🎵 Продюсеры" if user['lang'] == 'ru' else "🎵 Producers",
                    callback_data="show_producers"
                )
            ],
            [main_menu_button(user['lang'])]  # Use main menu button instead of back button
        ])

        new_text = "Выберите тип контента:" if user['lang'] == 'ru' else "Choose content type:"

        await safe_edit_message(callback.message, new_text, keyboard)

        await state.set_state(SendFileForm.select_type)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error returning to artist/producer selection: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к выбору артиста/продюсера")


@router.callback_query(F.data == "back_to_artists_list")
async def back_to_artists_list(callback: CallbackQuery, state: FSMContext):
    """Return to artists list from file upload menu"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Keep file type as beats for artists
        await state.update_data(file_type='beats')

        # Check if we have a category, favorites, and saved page in state
        state_data = await state.get_data()
        category = state_data.get('artist_category')
        viewing_favorites = state_data.get('viewing_favorites', False)
        current_page = state_data.get('current_page', 1)
        previous_page = state_data.get('previous_page', 1)

        if viewing_favorites:
            # Exiting favorites - return to category selection menu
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
            await state.set_state(SendFileForm.select_artist_category)
            await safe_answer_callback(callback)
            return
        elif category:
            # Get artists by category
            artists = await db.get_artists_with_access(user['id'], category)
            await state.update_data(all_artists=artists, artist_category=category, current_page=current_page)

            category_names = {
                'UNDERGROUND': '🌍 UNDERGROUND',
                'MAJOR': '🏆 MAJOR',
                'RU': '🇷🇺 RU'
            }
            new_text = (
                f"{category_names.get(category, category)} - Выберите артиста:" if user['lang'] == 'ru'
                else f"{category_names.get(category, category)} - Choose artist:"
            )
        else:
            # Get all artists
            artists = await db.get_artists_with_access(user['id'])
            if not artists:
                await safe_answer_callback(callback, "❌ Артисты не найдены!")
                return
            await state.update_data(all_artists=artists, current_page=current_page)
            new_text = "Выберите артиста:" if user['lang'] == 'ru' else "Choose artist:"

        # Create paginated keyboard (return to saved page)
        keyboard = artists_keyboard_paginated(artists, user['lang'], page=current_page)

        await safe_edit_message(callback.message, new_text, keyboard)
        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error returning to artists list: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к списку артистов")


@router.callback_query(F.data == "back_to_producers_list")
async def back_to_producers_list(callback: CallbackQuery, state: FSMContext):
    """Return to producers list from file upload menu"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Keep file type as loops for producers
        await state.update_data(file_type='loops')

        # Check if we have favorites and saved page in state
        state_data = await state.get_data()
        viewing_favorites = state_data.get('viewing_favorites', False)
        current_page = state_data.get('current_page', 1)
        previous_page = state_data.get('previous_page', 1)

        if viewing_favorites:
            # Exiting favorites - return to previous list on previous page
            await state.update_data(viewing_favorites=False, current_page=previous_page)
            current_page = previous_page

            # Return to all producers list
            producers = await db.get_producers_with_access(user['id'])
            if not producers:
                await safe_answer_callback(callback, "❌ Продюсеры не найдены!")
                return
            await state.update_data(all_producers=producers)
            new_text = "🎛️ Выберите продюсера:" if user['lang'] == 'ru' else "🎛️ Choose producer:"
        else:
            # Get all producers
            producers = await db.get_producers_with_access(user['id'])
            if not producers:
                await safe_answer_callback(callback, "❌ Продюсеры не найдены!")
                return
            await state.update_data(all_producers=producers, current_page=current_page)
            new_text = "🎛️ Выберите продюсера:" if user['lang'] == 'ru' else "🎛️ Choose producer:"

        # Create paginated keyboard (return to saved page)
        keyboard = producers_keyboard_paginated(producers, user['lang'], page=current_page)

        await safe_edit_message(callback.message, new_text, keyboard)
        await state.set_state(SendFileForm.select_artist_producer)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error returning to producers list: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к списку продюсеров")


@router.callback_query(F.data == "back_to_artist_info")
async def back_to_artist_info(callback: CallbackQuery, state: FSMContext):
    """Return to artist info from file upload screen"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Get stored artist id
        state_data = await state.get_data()
        artist_id = state_data.get('selected_id')

        if not artist_id:
            await safe_answer_callback(callback, "❌ Артист не выбран!")
            return

        # Get artist with additional info
        query = """
            SELECT id, name, reference, max_people
            FROM artists
            WHERE id = $1
        """
        artist = await db.fetchrow(query, artist_id)

        if not artist:
            await safe_answer_callback(callback, "❌ Артист не найден!")
            return

        # Check if artist is in favorites
        is_favorite = await db.is_favorite_artist(user['id'], artist_id)

        # Calculate rating
        rating_data = await calculate_artist_rating(artist_id)
        rating = rating_data['rating']
        emoji = rating_data['emoji']
        emoji_old, description = await get_rating_display(rating, user['lang'])

        # Create info message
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

        await state.set_state(SendFileForm.show_info)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error returning to artist info: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к информации об артисте")


@router.callback_query(F.data == "back_to_producer_info")
async def back_to_producer_info(callback: CallbackQuery, state: FSMContext):
    """Return to producer info from file upload screen"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Get stored producer id
        state_data = await state.get_data()
        producer_id = state_data.get('selected_id')

        if not producer_id:
            await safe_answer_callback(callback, "❌ Продюсер не выбран!")
            return

        # Get producer with additional info
        query = """
            SELECT id, name, reference, max_people
            FROM producers
            WHERE id = $1
        """
        producer = await db.fetchrow(query, producer_id)

        if not producer:
            await safe_answer_callback(callback, "❌ Продюсер не найден!")
            return

        # Check if producer is in favorites
        is_favorite = await db.is_favorite_producer(user['id'], producer_id)

        # Calculate rating
        rating_data = await calculate_producer_rating(producer_id)
        rating = rating_data['rating']
        emoji = rating_data['emoji']
        emoji_old, description = await get_rating_display(rating, user['lang'])

        # Create info message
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

        await state.set_state(SendFileForm.show_info)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error returning to producer info: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при возврате к информации о продюсере")


@router.callback_query(F.data == "dismiss_notification")
async def dismiss_notification(callback: CallbackQuery):
    """Удалить уведомление по нажатию кнопки OK"""
    try:
        await callback.message.delete()
    except Exception as e:
        logger.debug(f"Could not delete notification message: {e}")
        # Если не удалось удалить, просто отвечаем на callback
        await safe_answer_callback(callback)
