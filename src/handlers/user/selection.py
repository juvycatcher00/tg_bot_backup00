"""
Selection handlers - artist and producer selection flow.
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
from texts import Texts, get_text, format_text
from src.keyboards.inline_keyboards import (
    main_menu_button,
    send_type_keyboard,
    instruction_keyboard,
    artists_keyboard_paginated,
    producers_keyboard_paginated
)
from utilities.rating import calculate_artist_rating, calculate_producer_rating, get_rating_display
from src.services.photo_cache_service import photo_cache
from enhanced_rate_limiter import enhanced_rate_limit

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "main_send")
@enhanced_rate_limit("callback")
async def send_menu(callback: CallbackQuery, state: FSMContext):
    """Handle send button from main menu - show artist/producer selection"""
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
        [main_menu_button(user['lang'])]
    ])

    new_text = "Выберите тип контента:" if user['lang'] == 'ru' else "Choose content type:"

    # Используем умную отправку/редактирование
    sent_message = await photo_cache.send_or_edit_photo(
        callback_or_message=callback,
        file_path=photo_cache.MAIN_MENU_PHOTO,
        caption=new_text,
        reply_markup=keyboard
    )

    if not sent_message:
        logger.warning("Failed to send/edit photo, sending text only")
        await callback.bot.send_message(
            chat_id=callback.message.chat.id,
            text=new_text,
            reply_markup=keyboard
        )

    await state.set_state(SendFileForm.select_type)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "show_artists")
async def show_artists(callback: CallbackQuery, state: FSMContext):
    """Handle artists selection"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Set file type to beats for artists
    await state.update_data(file_type='beats')
    logger.debug("File type set to 'beats' for artists selection")

    # Show category selection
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
                text="⭐ Избранные Артисты" if user['lang'] == 'ru' else "⭐ Favorite Artists",
                callback_data="favorite_artists"
            )
        ],
        [
            InlineKeyboardButton(
                text="⬅️ Назад" if user['lang'] == 'ru' else "⬅️ Back",
                callback_data="back_to_artist_producer_selection"
            )
        ],
        [main_menu_button(user['lang'])]
    ])

    new_text = "Выберите категорию артистов:" if user['lang'] == 'ru' else "Choose artist category:"

    await safe_edit_message(callback.message, new_text, keyboard)
    await state.set_state(SendFileForm.select_artist_category)
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("artist_category_"), SendFileForm.select_artist_category)
async def select_artist_category(callback: CallbackQuery, state: FSMContext):
    """Handle artist category selection"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Extract category from callback data
    category = callback.data.replace("artist_category_", "")

    # Get artists by category with access info
    artists = await db.get_artists_with_access(user['id'], category)
    if not artists:
        await safe_answer_callback(
            callback,
            f"❌ Артисты в категории {category} не найдены!" if user['lang'] == 'ru'
            else f"❌ No artists found in {category} category!"
        )
        return

    # Store category and artists in state
    await state.update_data(artist_category=category, all_artists=artists, current_page=1, viewing_favorites=False)

    # Use paginated keyboard
    keyboard = artists_keyboard_paginated(artists, user['lang'], page=1)

    category_names = {
        'UNDERGROUND': '🌍 UNDERGROUND',
        'MAJOR': '🏆 MAJOR',
        'RU': '🇷🇺 RU'
    }

    new_text = (
        f"{category_names.get(category, category)} - Выберите артиста:" if user['lang'] == 'ru'
        else f"{category_names.get(category, category)} - Choose artist:"
    )

    await safe_edit_message(callback.message, new_text, keyboard)
    await state.set_state(SendFileForm.select_artist_producer)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "show_producers")
async def show_producers(callback: CallbackQuery, state: FSMContext):
    """Handle producers selection"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Set file type to loops for producers
    await state.update_data(file_type='loops')
    logger.debug("File type set to 'loops' for producers selection")

    # Get all producers with access info
    producers = await db.get_producers_with_access(user['id'])
    if not producers:
        await safe_answer_callback(callback, "❌ Продюсеры не найдены!")
        return

    # Use paginated keyboard
    keyboard = producers_keyboard_paginated(producers, user['lang'], page=1)

    # Store producers in state for pagination
    await state.update_data(all_producers=producers, viewing_favorites=False, current_page=1)

    new_text = "🎛️ Выберите продюсера:" if user['lang'] == 'ru' else "🎛️ Choose producer:"

    await safe_edit_message(callback.message, new_text, keyboard)
    await state.set_state(SendFileForm.select_artist_producer)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "send_beats", SendFileForm.select_type)
async def send_beats(callback: CallbackQuery, state: FSMContext):
    """Handle beats selection"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Check limits
    if user['beats_left'] <= 0:
        keyboard = send_type_keyboard(user['lang'])
        keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

        await safe_edit_message(
            callback.message,
            get_text(Texts.LIMITS_EXCEEDED, user['lang']),
            keyboard
        )
        await safe_answer_callback(callback)
        return

    # Store file type in FSM
    await state.update_data(file_type='beats')

    # Show instruction
    keyboard = instruction_keyboard(user['lang'])
    await safe_edit_message(
        callback.message,
        format_text(Texts.BEATS_INSTRUCTION, user['lang'], nickname=user['nickname']),
        keyboard
    )

    await state.set_state(SendFileForm.instruction)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "send_loops", SendFileForm.select_type)
async def send_loops(callback: CallbackQuery, state: FSMContext):
    """Handle loops selection"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Check limits
    if user['loops_left'] <= 0:
        keyboard = send_type_keyboard(user['lang'])
        keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

        await safe_edit_message(
            callback.message,
            get_text(Texts.LIMITS_EXCEEDED, user['lang']),
            keyboard
        )
        await safe_answer_callback(callback)
        return

    # Store file type in FSM
    await state.update_data(file_type='loops')

    # Show instruction
    keyboard = instruction_keyboard(user['lang'])
    await safe_edit_message(
        callback.message,
        format_text(Texts.LOOPS_INSTRUCTION, user['lang'], nickname=user['nickname']),
        keyboard
    )

    await state.set_state(SendFileForm.instruction)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "instruction_ok", SendFileForm.instruction)
async def instruction_ok(callback: CallbackQuery, state: FSMContext):
    """Handle instruction confirmation"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    data = await state.get_data()
    file_type = data.get('file_type')

    if file_type == 'beats':
        # Show artists with pagination
        artists = await db.get_artists_with_access(user['id'])
        if not artists:
            keyboard = send_type_keyboard(user['lang'])
            keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

            await safe_edit_message(
                callback.message,
                "❌ Артисты не найдены! Обратитесь к администратору." if user['lang'] == 'ru'
                else "❌ No artists found! Contact administrator.",
                keyboard
            )
            await safe_answer_callback(callback)
            return

        # Use paginated keyboard
        keyboard = artists_keyboard_paginated(artists, user['lang'], page=1)
        await state.update_data(all_artists=artists)

        await safe_edit_message(
            callback.message,
            get_text(Texts.ARTIST_SELECTION, user['lang']),
            keyboard
        )
    else:
        # Show producers with pagination
        producers = await db.get_producers_with_access(user['id'])
        if not producers:
            keyboard = send_type_keyboard(user['lang'])
            keyboard.inline_keyboard.append([main_menu_button(user['lang'])])

            await safe_edit_message(
                callback.message,
                "❌ Продюсеры не найдены! Обратитесь к администратору." if user['lang'] == 'ru'
                else "❌ No producers found! Contact administrator.",
                keyboard
            )
            await safe_answer_callback(callback)
            return

        # Use paginated keyboard
        keyboard = producers_keyboard_paginated(producers, user['lang'], page=1)
        await state.update_data(all_producers=producers)

        await safe_edit_message(
            callback.message,
            get_text(Texts.PRODUCER_SELECTION, user['lang']),
            keyboard
        )

    await state.set_state(SendFileForm.select_artist_producer)
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("artist_") & ~F.data.startswith("artist_category_"), SendFileForm.select_artist_producer)
async def artist_selected(callback: CallbackQuery, state: FSMContext):
    """Handle artist selection - show info menu"""
    from input_validation import InputValidator

    # SECURITY FIX #5: Safe callback parsing
    parts = InputValidator.parse_callback_safe(callback.data, 2, ['str', 'int'])
    if not parts:
        await safe_answer_callback(callback, "❌ Invalid artist selection!")
        return

    artist_id = int(parts[1])

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    # Check access
    access_info = await db.check_artist_access(user['id'], artist_id)

    if not access_info or not access_info['has_access']:
        required_level = access_info['required_level'] if access_info else 2

        if required_level == 2:
            required_subs_ru = "PRO, PREMIUM и UNLIMITED"
            required_subs_en = "PRO, PREMIUM and UNLIMITED"
        elif required_level == 3:
            required_subs_ru = "PREMIUM и UNLIMITED"
            required_subs_en = "PREMIUM and UNLIMITED"
        else:  # level 4
            required_subs_ru = "UNLIMITED"
            required_subs_en = "UNLIMITED"

        message_text = (
            f"🔒 Этот артист доступен только с {required_subs_ru} подпиской.\n\n"
            f"📊 Ваша текущая подписка: {access_info['subscription_name'] if access_info else 'Free'}\n\n"
            f"Для получения доступа обновите подписку на один из доступных уровней."
            if user['lang'] == 'ru'
            else
            f"🔒 This artist is only available with {required_subs_en} subscription.\n\n"
            f"📊 Your current subscription: {access_info['subscription_name'] if access_info else 'Free'}\n\n"
            f"To get access, upgrade your subscription."
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="💎 Выбрать подписку" if user['lang'] == 'ru' else "💎 Choose Subscription",
                callback_data="main_subscriptions"
            )],
            [InlineKeyboardButton(
                text="⬅️ Назад" if user['lang'] == 'ru' else "⬅️ Back",
                callback_data="back_to_artists_list"
            )]
        ])

        await safe_edit_message_text(callback, message_text, reply_markup=keyboard)
        await safe_answer_callback(callback)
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

    # Get current page from state to preserve it
    state_data = await state.get_data()
    current_page = state_data.get('current_page', 1)

    await state.update_data(
        artist_producer_name=artist['name'],
        selected_type='artist',
        selected_id=artist_id,
        recipient_id=artist_id,
        recipient_type='artist',
        current_page=current_page
    )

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
                text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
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


@router.callback_query(F.data.startswith("producer_"), SendFileForm.select_artist_producer)
async def producer_selected(callback: CallbackQuery, state: FSMContext):
    """Handle producer selection - show info menu"""
    from input_validation import InputValidator

    # SECURITY FIX #5: Safe callback parsing
    parts = InputValidator.parse_callback_safe(callback.data, 2, ['str', 'int'])
    if not parts:
        await safe_answer_callback(callback, "❌ Invalid producer selection!")
        return

    producer_id = int(parts[1])

    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    # Check access
    access_info = await db.check_producer_access(user['id'], producer_id)

    if not access_info or not access_info['has_access']:
        required_level = access_info['required_level'] if access_info else 2

        if required_level == 2:
            required_subs_ru = "PRO, PREMIUM и UNLIMITED"
            required_subs_en = "PRO, PREMIUM and UNLIMITED"
        elif required_level == 3:
            required_subs_ru = "PREMIUM и UNLIMITED"
            required_subs_en = "PREMIUM and UNLIMITED"
        else:  # level 4
            required_subs_ru = "UNLIMITED"
            required_subs_en = "UNLIMITED"

        message_text = (
            f"🔒 Этот продюсер доступен только с {required_subs_ru} подпиской.\n\n"
            f"📊 Ваша текущая подписка: {access_info['subscription_name'] if access_info else 'Free'}\n\n"
            f"Для получения доступа обновите подписку на один из доступных уровней."
            if user['lang'] == 'ru'
            else
            f"🔒 This producer is only available with {required_subs_en} subscription.\n\n"
            f"📊 Your current subscription: {access_info['subscription_name'] if access_info else 'Free'}\n\n"
            f"To get access, upgrade your subscription."
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="💎 Выбрать подписку" if user['lang'] == 'ru' else "💎 Choose Subscription",
                callback_data="main_subscriptions"
            )],
            [InlineKeyboardButton(
                text="⬅️ Назад" if user['lang'] == 'ru' else "⬅️ Back",
                callback_data="back_to_producers_list"
            )]
        ])

        await safe_edit_message_text(callback, message_text, reply_markup=keyboard)
        await safe_answer_callback(callback)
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

    # Get current page from state to preserve it
    state_data = await state.get_data()
    current_page = state_data.get('current_page', 1)

    await state.update_data(
        artist_producer_name=producer['name'],
        selected_type='producer',
        selected_id=producer_id,
        recipient_id=producer_id,
        recipient_type='producer',
        current_page=current_page
    )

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
                text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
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
