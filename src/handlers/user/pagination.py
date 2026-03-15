"""
Pagination handlers - artists and producers list pagination.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message, get_user_from_middleware_or_db
)
from forms import SendFileForm
from texts import Texts, get_text
from src.keyboards.inline_keyboards import (
    artists_keyboard_paginated,
    producers_keyboard_paginated
)

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "ignore")
async def ignore_callback(callback: CallbackQuery):
    """Handle ignore callbacks for non-clickable buttons"""
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("artists_page_"), SendFileForm.select_artist_producer)
async def artists_page_navigation(callback: CallbackQuery, state: FSMContext, **kwargs):
    """Handle artists list pagination"""
    from input_validation import InputValidator

    # ВАЖНО: Отвечаем на callback СРАЗУ, чтобы убрать "часики"
    await safe_answer_callback(callback)

    try:
        # SECURITY FIX #5: Safe callback parsing
        parts = InputValidator.parse_callback_safe(callback.data, 3, ['str', 'str', 'int'])
        if not parts:
            return

        page = int(parts[-1])

        # Используем данные из middleware если доступны
        user = await get_user_from_middleware_or_db(callback.from_user.id, kwargs)
        if not user:
            return

        # Get stored artists and category from state
        state_data = await state.get_data()
        artists = state_data.get('all_artists')
        category = state_data.get('artist_category')
        viewing_favorites = state_data.get('viewing_favorites', False)

        # Store current page for back navigation
        await state.update_data(current_page=page)

        if not artists:
            db = await get_database()
            # If no category stored, fetch all artists
            if not category:
                artists = await db.get_artists_with_access(user['id'])
            else:
                # Fetch artists by category
                artists = await db.get_artists_with_access(user['id'], category)
            await state.update_data(all_artists=artists)

        # Create paginated keyboard (already includes main menu button)
        keyboard = artists_keyboard_paginated(artists, user['lang'], page=page, viewing_favorites=viewing_favorites)

        # Prepare message text based on context
        if viewing_favorites:
            # Show favorites header
            new_text = '<tg-emoji emoji-id="5449867144147776540">⭐</tg-emoji> Ваши избранные артисты:' if user['lang'] == 'ru' else "⭐ Your favorite artists:"
        elif category:
            # Show category header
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
            # Show default header
            new_text = get_text(Texts.ARTIST_SELECTION, user['lang'])

        await safe_edit_message(
            callback.message,
            new_text,
            keyboard
        )

    except Exception as e:
        logger.error(f"Error in artists pagination: {e}")


@router.callback_query(F.data.startswith("producers_page_"), SendFileForm.select_artist_producer)
async def producers_page_navigation(callback: CallbackQuery, state: FSMContext, **kwargs):
    """Handle producers list pagination"""
    from input_validation import InputValidator

    # ВАЖНО: Отвечаем на callback СРАЗУ, чтобы убрать "часики"
    await safe_answer_callback(callback)

    try:
        # SECURITY FIX #5: Safe callback parsing
        parts = InputValidator.parse_callback_safe(callback.data, 3, ['str', 'str', 'int'])
        if not parts:
            return

        page = int(parts[-1])

        # Используем данные из middleware если доступны
        user = await get_user_from_middleware_or_db(callback.from_user.id, kwargs)
        if not user:
            return

        # Get stored producers from state
        state_data = await state.get_data()
        producers = state_data.get('all_producers')
        viewing_favorites = state_data.get('viewing_favorites', False)

        # Store current page for back navigation
        await state.update_data(current_page=page)

        if not producers:
            db = await get_database()
            # Fetch producers if not in state
            producers = await db.get_producers_with_access(user['id'])
            await state.update_data(all_producers=producers)

        # Create paginated keyboard (already includes main menu button)
        keyboard = producers_keyboard_paginated(producers, user['lang'], page=page, viewing_favorites=viewing_favorites)

        # Prepare message text based on context
        if viewing_favorites:
            # Show favorites header
            new_text = '<tg-emoji emoji-id="5449867144147776540">⭐</tg-emoji> Ваши избранные продюсеры:' if user['lang'] == 'ru' else "⭐ Your favorite producers:"
        else:
            # Show default header
            new_text = get_text(Texts.PRODUCER_SELECTION, user['lang'])

        await safe_edit_message(
            callback.message,
            new_text,
            keyboard
        )

    except Exception as e:
        logger.error(f"Error in producers pagination: {e}")
