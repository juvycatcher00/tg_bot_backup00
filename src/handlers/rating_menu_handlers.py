from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from callback_utils import safe_answer_callback, safe_edit_message_text
from callback_decorator import safe_callback_with_auto_answer
import logging
import math

logger = logging.getLogger(__name__)

from database_postgresql_pgbouncer import get_database
from texts import Texts, get_text
from src.keyboards.inline_keyboards import rating_menu_keyboard, main_menu_keyboard
from utilities.rating import get_artists_with_ratings, get_producers_with_ratings, get_rating_display

router = Router()

# Items per page for pagination
ITEMS_PER_PAGE = 10


@router.callback_query(F.data == "rating_menu")
async def handle_rating_menu(callback: CallbackQuery):
    """Show rating menu with Artists/Producers/Main Menu options"""
    user_id = callback.from_user.id
    logger.info(f"=== RATING MENU HANDLER CALLED === User: {user_id}")

    # Answer callback query immediately
    await callback.answer()

    try:
        # Get user language from database
        db = await get_database()
        user = await db.get_user(user_id)
        lang = user.get('lang', 'ru') if user else 'ru'

        # Prepare rating menu text
        if lang == 'ru':
            text = "📊 **Рейтинг**\n\nВыберите категорию для просмотра рейтинга:"
        else:
            text = "📊 **Rating**\n\nSelect a category to view the rating:"

        # Show rating menu
        await safe_edit_message_text(
            callback,
            text=text,
            reply_markup=rating_menu_keyboard(lang),
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing rating menu: {e}")
        await safe_answer_callback(callback, "Error loading rating menu")


@router.callback_query(F.data.startswith("artists_rating"))
async def handle_artists_rating(callback: CallbackQuery):
    """Show artists rating list with pagination"""
    user_id = callback.from_user.id

    # Answer callback query immediately
    await callback.answer()

    try:
        # Get page number from callback data (default to page 1)
        callback_parts = callback.data.split(":")
        page = int(callback_parts[1]) if len(callback_parts) > 1 else 1

        # Get user language from database
        db = await get_database()
        user = await db.get_user(user_id)
        lang = user.get('lang', 'ru') if user else 'ru'

        # Get artists with ratings
        artists = await get_artists_with_ratings()
        total_artists = len(artists)
        total_pages = math.ceil(total_artists / ITEMS_PER_PAGE)

        # Ensure page is within bounds
        page = max(1, min(page, total_pages))

        # Calculate slice indices for pagination
        start_idx = (page - 1) * ITEMS_PER_PAGE
        end_idx = start_idx + ITEMS_PER_PAGE
        page_artists = artists[start_idx:end_idx]

        # Prepare text
        if lang == 'ru':
            text = f"🎤 **Рейтинг Артистов** (Страница {page}/{total_pages})\n\n"
            if not artists:
                text += "Пока нет данных о рейтинге артистов."
            else:
                for i, artist in enumerate(page_artists, start_idx + 1):
                    rating = artist['rating']
                    emoji, description = await get_rating_display(rating, lang)
                    text += f"{i}. **{artist['name']}** - {emoji} {rating}/10\n"

                # Add emoji legend at the bottom
                text += "\n" + "-" * 30 + "\n"
                text += "**Обозначения конкуренции:**\n"
                text += "❄️ Очень Низкая (0-2)\n"
                text += "🌀 Низкая (2-4)\n"
                text += "⚡ Средняя (4-6)\n"
                text += "🔥 Высокая (6-8)\n"
                text += "💥 Очень Высокая (8-9)\n"
                text += "🌟 Экстремальная (9-10)"
        else:
            text = f"🎤 **Artists Rating** (Page {page}/{total_pages})\n\n"
            if not artists:
                text += "No artist rating data available yet."
            else:
                for i, artist in enumerate(page_artists, start_idx + 1):
                    rating = artist['rating']
                    emoji, description = await get_rating_display(rating, lang)
                    text += f"{i}. **{artist['name']}** - {emoji} {rating}/10\n"

                # Add emoji legend at the bottom (English)
                text += "\n" + "-" * 30 + "\n"
                text += "**Competition Legend:**\n"
                text += "❄️ Very Low (0-2)\n"
                text += "🌀 Low (2-4)\n"
                text += "⚡ Medium (4-6)\n"
                text += "🔥 High (6-8)\n"
                text += "💥 Very High (8-9)\n"
                text += "🌟 Extreme (9-10)"

        # Create pagination keyboard
        keyboard = []

        # Pagination buttons
        if total_pages > 1:
            pagination_row = []
            if page > 1:
                pagination_row.append(
                    InlineKeyboardButton(
                        text="◀️" if lang == 'ru' else "◀️ Previous",
                        callback_data=f"artists_rating:{page-1}"
                    )
                )

            # Page indicator
            pagination_row.append(
                InlineKeyboardButton(
                    text=f"{page}/{total_pages}",
                    callback_data="noop"
                )
            )

            if page < total_pages:
                pagination_row.append(
                    InlineKeyboardButton(
                        text="➡️" if lang == 'ru' else "Next ➡️",
                        callback_data=f"artists_rating:{page+1}"
                    )
                )

            keyboard.append(pagination_row)

        # Back button
        keyboard.append([
            InlineKeyboardButton(
                text="◀️ Назад" if lang == 'ru' else "◀️ Back",
                callback_data="rating_menu"
            )
        ])

        reply_markup = InlineKeyboardMarkup(inline_keyboard=keyboard)

        # Show artists rating with pagination
        await safe_edit_message_text(
            callback,
            text=text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing artists rating: {e}")
        await safe_answer_callback(callback, "Error loading artists rating")


@router.callback_query(F.data.startswith("producers_rating"))
async def handle_producers_rating(callback: CallbackQuery):
    """Show producers rating list with pagination"""
    user_id = callback.from_user.id

    # Answer callback query immediately
    await callback.answer()

    try:
        # Get page number from callback data (default to page 1)
        callback_parts = callback.data.split(":")
        page = int(callback_parts[1]) if len(callback_parts) > 1 else 1

        # Get user language from database
        db = await get_database()
        user = await db.get_user(user_id)
        lang = user.get('lang', 'ru') if user else 'ru'

        # Get producers with ratings
        producers = await get_producers_with_ratings()
        total_producers = len(producers)
        total_pages = math.ceil(total_producers / ITEMS_PER_PAGE)

        # Ensure page is within bounds
        page = max(1, min(page, total_pages))

        # Calculate slice indices for pagination
        start_idx = (page - 1) * ITEMS_PER_PAGE
        end_idx = start_idx + ITEMS_PER_PAGE
        page_producers = producers[start_idx:end_idx]

        # Prepare text
        if lang == 'ru':
            text = f"🎹 **Рейтинг Продюсеров** (Страница {page}/{total_pages})\n\n"
            if not producers:
                text += "Пока нет данных о рейтинге продюсеров."
            else:
                for i, producer in enumerate(page_producers, start_idx + 1):
                    rating = producer['rating']
                    emoji, description = await get_rating_display(rating, lang)
                    text += f"{i}. **{producer['name']}** - {emoji} {rating}/10\n"

                # Add emoji legend at the bottom
                text += "\n" + "-" * 30 + "\n"
                text += "**Обозначения конкуренции:**\n"
                text += "❄️ Очень Низкая (0-2)\n"
                text += "🌀 Низкая (2-4)\n"
                text += "⚡ Средняя (4-6)\n"
                text += "🔥 Высокая (6-8)\n"
                text += "💥 Очень Высокая (8-9)\n"
                text += "🌟 Экстремальная (9-10)"
        else:
            text = f"🎹 **Producers Rating** (Page {page}/{total_pages})\n\n"
            if not producers:
                text += "No producer rating data available yet."
            else:
                for i, producer in enumerate(page_producers, start_idx + 1):
                    rating = producer['rating']
                    emoji, description = await get_rating_display(rating, lang)
                    text += f"{i}. **{producer['name']}** - {emoji} {rating}/10\n"

                # Add emoji legend at the bottom (English)
                text += "\n" + "-" * 30 + "\n"
                text += "**Competition Legend:**\n"
                text += "❄️ Very Low (0-2)\n"
                text += "🌀 Low (2-4)\n"
                text += "⚡ Medium (4-6)\n"
                text += "🔥 High (6-8)\n"
                text += "💥 Very High (8-9)\n"
                text += "🌟 Extreme (9-10)"

        # Create pagination keyboard
        keyboard = []

        # Pagination buttons
        if total_pages > 1:
            pagination_row = []
            if page > 1:
                pagination_row.append(
                    InlineKeyboardButton(
                        text="◀️" if lang == 'ru' else "◀️ Previous",
                        callback_data=f"producers_rating:{page-1}"
                    )
                )

            # Page indicator
            pagination_row.append(
                InlineKeyboardButton(
                    text=f"{page}/{total_pages}",
                    callback_data="noop"
                )
            )

            if page < total_pages:
                pagination_row.append(
                    InlineKeyboardButton(
                        text="➡️" if lang == 'ru' else "Next ➡️",
                        callback_data=f"producers_rating:{page+1}"
                    )
                )

            keyboard.append(pagination_row)

        # Back button
        keyboard.append([
            InlineKeyboardButton(
                text="◀️ Назад" if lang == 'ru' else "◀️ Back",
                callback_data="rating_menu"
            )
        ])

        reply_markup = InlineKeyboardMarkup(inline_keyboard=keyboard)

        # Show producers rating with pagination
        await safe_edit_message_text(
            callback,
            text=text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    except Exception as e:
        logger.error(f"Error showing producers rating: {e}")
        await safe_answer_callback(callback, "Error loading producers rating")
