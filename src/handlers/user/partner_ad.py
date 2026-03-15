"""
Partner advertisement handlers - show partner ad for FREE users.
Also handles file format guide before upload.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message
)
from forms import SendFileForm
from texts import Texts, get_text
from src.keyboards.inline_keyboards import main_menu_button

logger = logging.getLogger(__name__)
router = Router()


# Helper function to show file upload prompt
async def _show_file_upload_prompt(callback: CallbackQuery, state: FSMContext, user: dict, back_callback: str):
    """Show file upload prompt with back button"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
                callback_data=back_callback
            ),
            main_menu_button(user['lang'])
        ]
    ])

    await safe_edit_message(
        callback.message,
        get_text(Texts.FILE_REQUEST, user['lang']),
        keyboard
    )

    await state.set_state(SendFileForm.file)
    await safe_answer_callback(callback)


# Helper function to show partner ad
async def _show_partner_ad(callback: CallbackQuery, state: FSMContext, user: dict, ok_callback: str):
    """Show partner advertisement for FREE users"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🔗 Перейти",
                url="https://t.me/+vkcCyVdkvrRiNTdi"
            )
        ],
        [
            InlineKeyboardButton(
                text="OK",
                callback_data=ok_callback
            )
        ]
    ])

    await safe_edit_message(
        callback.message,
        get_text(Texts.PARTNER_AD, user['lang']),
        keyboard
    )

    await state.set_state(SendFileForm.partner_ad)
    await safe_answer_callback(callback)


# Helper function to show format guide
async def _show_format_guide(callback: CallbackQuery, state: FSMContext, user: dict, recipient_type: str):
    """Show file format guide with OK and Don't show again buttons"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="OK",
                callback_data=f"format_guide_ok_{recipient_type}"
            )
        ],
        [
            InlineKeyboardButton(
                text="🚫 Больше не показывать" if user['lang'] == 'ru' else "🚫 Don't show again",
                callback_data=f"format_guide_dont_show_{recipient_type}"
            )
        ]
    ])

    await safe_edit_message(
        callback.message,
        get_text(Texts.FILE_FORMAT_GUIDE, user['lang']),
        keyboard,
        parse_mode="HTML"
    )

    await state.set_state(SendFileForm.format_guide)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "show_partner_ad")
async def show_partner_ad(callback: CallbackQuery, state: FSMContext):
    """Show partner advertisement from main menu"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Create keyboard with "Перейти" and "Назад" buttons
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🔗 Перейти" if user['lang'] == 'ru' else "🔗 Go to",
                url="https://t.me/+vkcCyVdkvrRiNTdi"
            )
        ],
        [
            InlineKeyboardButton(
                text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
                callback_data="back_to_main"
            )
        ]
    ])

    # Show partner ad
    await safe_edit_message(
        callback.message,
        get_text(Texts.PARTNER_AD, user['lang']),
        keyboard
    )

    await safe_answer_callback(callback)


@router.callback_query(F.data == "continue_to_upload_artist")
async def continue_to_upload_artist(callback: CallbackQuery, state: FSMContext):
    """Continue to file upload after viewing artist info - show format guide and/or ad for FREE users"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        logger.debug(f"continue_to_upload_artist: user_id={user.get('telegram_id')}, subscription_id={user.get('subscription_id')}")

        # Check if we should show format guide
        show_format_guide = user.get('show_format_guide', True)

        if show_format_guide:
            # Show format guide first
            logger.debug(f"Showing format guide for user {user.get('telegram_id')}")
            await _show_format_guide(callback, state, user, "artist")
        else:
            # Skip format guide, proceed to partner ad or file upload
            await _proceed_after_format_guide_artist(callback, state, user, db)

    except Exception as e:
        logger.error(f"Error continuing to upload artist: {e}")
        import traceback
        traceback.print_exc()
        await safe_answer_callback(callback, "❌ Ошибка при переходе к загрузке")


async def _proceed_after_format_guide_artist(callback: CallbackQuery, state: FSMContext, user: dict, db):
    """Proceed to partner ad or file upload after format guide"""
    # Check if ads are enabled in settings
    show_ads = await db.get_bot_setting('show_ads_after_submission', 'true') == 'true'

    # Check if user has FREE subscription (subscription_id == 1) AND Russian language AND ads enabled
    if show_ads and user.get('subscription_id') == 1 and user.get('lang') == 'ru':
        logger.debug(f"Showing partner ad for FREE user {user.get('telegram_id')}")
        await _show_partner_ad(callback, state, user, "partner_ad_ok_artist")
    else:
        logger.debug(f"Skipping ad for user {user.get('telegram_id')}, subscription_id={user.get('subscription_id')}, show_ads={show_ads}")
        await _show_file_upload_prompt(callback, state, user, "back_to_artist_info")


@router.callback_query(F.data == "continue_to_upload_producer")
async def continue_to_upload_producer(callback: CallbackQuery, state: FSMContext):
    """Continue to file upload after viewing producer info - show format guide and/or ad for FREE users"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        logger.debug(f"continue_to_upload_producer: user_id={user.get('telegram_id')}, subscription_id={user.get('subscription_id')}")

        # Check if we should show format guide
        show_format_guide = user.get('show_format_guide', True)

        if show_format_guide:
            # Show format guide first
            logger.debug(f"Showing format guide for user {user.get('telegram_id')}")
            await _show_format_guide(callback, state, user, "producer")
        else:
            # Skip format guide, proceed to partner ad or file upload
            await _proceed_after_format_guide_producer(callback, state, user, db)

    except Exception as e:
        logger.error(f"Error continuing to upload producer: {e}")
        import traceback
        traceback.print_exc()
        await safe_answer_callback(callback, "❌ Ошибка при переходе к загрузке")


async def _proceed_after_format_guide_producer(callback: CallbackQuery, state: FSMContext, user: dict, db):
    """Proceed to partner ad or file upload after format guide"""
    # Check if ads are enabled in settings
    show_ads = await db.get_bot_setting('show_ads_after_submission', 'true') == 'true'

    # Check if user has FREE subscription (subscription_id == 1) AND Russian language AND ads enabled
    if show_ads and user.get('subscription_id') == 1 and user.get('lang') == 'ru':
        logger.debug(f"Showing partner ad for FREE user {user.get('telegram_id')}")
        await _show_partner_ad(callback, state, user, "partner_ad_ok_producer")
    else:
        logger.debug(f"Skipping ad for user {user.get('telegram_id')}, subscription_id={user.get('subscription_id')}, show_ads={show_ads}")
        await _show_file_upload_prompt(callback, state, user, "back_to_producer_info")


@router.callback_query(F.data == "partner_ad_ok_artist", SendFileForm.partner_ad)
async def partner_ad_ok_artist(callback: CallbackQuery, state: FSMContext):
    """Handle OK button after partner ad - continue to file upload for artist"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Show file request message with back button to artist info
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
                    callback_data="back_to_artist_info"
                ),
                main_menu_button(user['lang'])
            ]
        ])

        await safe_edit_message(
            callback.message,
            get_text(Texts.FILE_REQUEST, user['lang']),
            keyboard
        )

        await state.set_state(SendFileForm.file)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error after partner ad OK: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при переходе к загрузке")


@router.callback_query(F.data == "partner_ad_ok_producer", SendFileForm.partner_ad)
async def partner_ad_ok_producer(callback: CallbackQuery, state: FSMContext):
    """Handle OK button after partner ad - continue to file upload for producer"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Show file request message with back button to producer info
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔙 Назад" if user['lang'] == 'ru' else "🔙 Back",
                    callback_data="back_to_producer_info"
                ),
                main_menu_button(user['lang'])
            ]
        ])

        await safe_edit_message(
            callback.message,
            get_text(Texts.FILE_REQUEST, user['lang']),
            keyboard
        )

        await state.set_state(SendFileForm.file)
        await safe_answer_callback(callback)

    except Exception as e:
        logger.error(f"Error after partner ad OK: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при переходе к загрузке")


# Format guide handlers
@router.callback_query(F.data == "format_guide_ok_artist", SendFileForm.format_guide)
async def format_guide_ok_artist(callback: CallbackQuery, state: FSMContext):
    """Handle OK button after format guide - continue to partner ad or file upload for artist"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        await _proceed_after_format_guide_artist(callback, state, user, db)

    except Exception as e:
        logger.error(f"Error after format guide OK: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при переходе к загрузке")


@router.callback_query(F.data == "format_guide_ok_producer", SendFileForm.format_guide)
async def format_guide_ok_producer(callback: CallbackQuery, state: FSMContext):
    """Handle OK button after format guide - continue to partner ad or file upload for producer"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        await _proceed_after_format_guide_producer(callback, state, user, db)

    except Exception as e:
        logger.error(f"Error after format guide OK: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при переходе к загрузке")


@router.callback_query(F.data == "format_guide_dont_show_artist", SendFileForm.format_guide)
async def format_guide_dont_show_artist(callback: CallbackQuery, state: FSMContext):
    """Handle 'Don't show again' button - update preference and continue for artist"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Update user preference to not show format guide again
        await db.update_show_format_guide(callback.from_user.id, False)
        logger.info(f"User {callback.from_user.id} disabled format guide")

        await _proceed_after_format_guide_artist(callback, state, user, db)

    except Exception as e:
        logger.error(f"Error disabling format guide: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при сохранении настройки")


@router.callback_query(F.data == "format_guide_dont_show_producer", SendFileForm.format_guide)
async def format_guide_dont_show_producer(callback: CallbackQuery, state: FSMContext):
    """Handle 'Don't show again' button - update preference and continue for producer"""
    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        # Update user preference to not show format guide again
        await db.update_show_format_guide(callback.from_user.id, False)
        logger.info(f"User {callback.from_user.id} disabled format guide")

        await _proceed_after_format_guide_producer(callback, state, user, db)

    except Exception as e:
        logger.error(f"Error disabling format guide: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при сохранении настройки")
