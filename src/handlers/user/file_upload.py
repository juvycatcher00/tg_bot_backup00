from aiogram import Router, F, Bot
from aiogram.filters import StateFilter, Command
from aiogram.types import Message, CallbackQuery, Audio, Document, InputMediaAudio, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from datetime import timedelta, datetime
import asyncio
import uuid
import aiosqlite
from aiogram.exceptions import TelegramBadRequest, TelegramMigrateToChat
import time
import logging
from html import escape as html_escape
from callback_utils import safe_answer_callback, safe_edit_message_text, safe_edit_message_reply_markup
from callback_decorator import safe_callback_with_auto_answer

logger = logging.getLogger(__name__)

# Global debug will be added to router below

from database_postgresql_pgbouncer import get_database
from enhanced_rate_limiter import enhanced_rate_limit
from config import config
from forms import SendFileForm, SettingsForm, PaymentForm
from texts import Texts, Buttons, get_text, format_text
from input_validation import InputValidator
from src.keyboards.inline_keyboards import (
    send_type_keyboard,
    instruction_keyboard,
    artists_keyboard,
    producers_keyboard,
    artists_keyboard_paginated,
    producers_keyboard_paginated,
    file_sent_keyboard,
    settings_keyboard,
    language_keyboard,
    main_menu_keyboard,
    main_menu_button,
    back_button,
    back_to_artist_producer_selection_button,
    dismiss_keyboard
)
from src.keyboards.reply_keyboards import remove_keyboard
from chat_history_manager import track_chat_history, chat_manager
from utilities.rating import calculate_artist_rating, calculate_producer_rating, record_submission, get_rating_display

# Import session manager instead of global variables
from session_manager import session_manager
# from security_fixes import SecurityFixer  # Временно отключено
from secure_handlers import SecureHandlers
from src.services.photo_cache_service import photo_cache
from src.utils import mp3_validator, quick_validate_mp3, FileValidationResult, validate_file_name
from src.services.referral_service import ReferralService

router = Router()


def get_submission_priority(subscription_type: str) -> int:
    """Calculate submission priority based on subscription type.
    Higher value = higher priority (processed first).
    """
    priority_map = {
        'premium': 100,      # VIP users - highest priority
        'pro': 75,           # Pro subscribers
        'basic': 50,         # Basic subscribers
        'free': 25,          # Free users
        None: 25             # Default for unknown
    }
    return priority_map.get(subscription_type, 25)


async def get_sla_deadline(db, priority: int) -> datetime:
    """Get SLA deadline based on priority from sla_config table."""
    # Try to get SLA config from database
    config_row = await db.fetchrow("""
        SELECT max_hours FROM sla_config
        WHERE priority_min <= $1 AND priority_max >= $1
        ORDER BY priority_min DESC
        LIMIT 1
    """, priority)

    if config_row:
        hours = config_row['max_hours']
    else:
        # Default SLA deadlines if not configured
        if priority >= 90:
            hours = 2    # VIP: 2 hours
        elif priority >= 70:
            hours = 6    # Pro: 6 hours
        elif priority >= 40:
            hours = 12   # Basic: 12 hours
        else:
            hours = 24   # Free: 24 hours

    return datetime.utcnow() + timedelta(hours=hours)


async def create_moderation_submission(
    db,
    user_id: int,
    file_id: str,
    file_name: str,
    file_type: str,
    artist_id: int = None,
    producer_id: int = None,
    subscription_type: str = None,
    batch_id: str = None
) -> str:
    """Create a new submission record for moderation.
    Returns the submission UUID.
    """
    priority = get_submission_priority(subscription_type)
    sla_deadline = await get_sla_deadline(db, priority)

    # Insert and get the generated ID and UUID
    result = await db.fetchrow("""
        INSERT INTO submissions (
            user_id, file_id, file_name, file_type,
            artist_id, producer_id, status, priority, sla_deadline,
            created_at, batch_id
        ) VALUES ($1, $2, $3, $4, $5, $6, 'pending', $7, $8, NOW(), $9)
        RETURNING id, uuid
    """, user_id, file_id, file_name, file_type,
        artist_id, producer_id, priority, sla_deadline, batch_id)

    submission_id = result['id']
    submission_uuid = str(result['uuid'])

    # Record initial history entry
    await db.execute("""
        INSERT INTO submission_history (submission_id, old_status, new_status, created_at)
        VALUES ($1, NULL, 'pending', NOW())
    """, submission_id)

    return submission_uuid



async def safe_delete_single_message(bot: Bot, chat_id: int, message_id: int):
    """Safely delete a single message"""
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception as e:
        # Игнорируем ошибки удаления (сообщение уже удалено или недоступно)
        logger.debug(f"Failed to delete message {message_id}: {e}")
        pass


async def safe_edit_message(message, text: str, reply_markup=None, parse_mode='HTML'):
    """
    Safely edit message with error handling for common Telegram errors
    """
    try:
        # Check if message has photo (caption) or text
        if message.photo:
            # Edit caption for photo messages
            await message.edit_caption(caption=text, reply_markup=reply_markup, parse_mode=parse_mode)
        else:
            # Edit text for regular messages
            await message.edit_text(text, reply_markup=reply_markup, parse_mode=parse_mode)
        return True
    except TelegramBadRequest as e:
        error_msg = str(e).lower()
        if "message is not modified" in error_msg:
            # Message content is the same, just return success
            logger.debug(f"Message not modified (same content)")
            return True
        elif "message to edit not found" in error_msg or "message to delete not found" in error_msg:
            # Message was deleted or no longer exists
            logger.debug(f"Message not found (already deleted or expired)")
            return False
        else:
            # Re-raise other Telegram errors
            raise
    except Exception as e:
        # Log other errors but don't crash
        logger.error(f"Error editing message: {e}")
        return False

async def edit_or_send_main_menu(user, message_id):
    """Edit the main menu message or send a new one if it doesn't exist"""
    db = await get_database()
    user_data = await db.get_user(user['telegram_id'])
    menu_text, keyboard = await render_main_menu(user_data)
    try:
        await bot.edit_message_text(
            text=menu_text,
            chat_id=user['telegram_id'],
            message_id=message_id,
            reply_markup=keyboard
        )
    except TelegramBadRequest as e:
        if "message to edit not found" in str(e):
            await bot.send_message(
                chat_id=user['telegram_id'],
                text=menu_text,
                reply_markup=keyboard
            )
        else:
            raise

# A&R handlers moved to src/handlers/user/ar_access.py


# Selection handlers moved to src/handlers/user/selection.py


@router.message(F.audio | F.document, SendFileForm.file)
async def file_received(message: Message, state: FSMContext):
    """Handle single file upload with dynamic progress tracking"""
    try:
        logger.debug(f"Starting file processing for user {message.from_user.id}")
        
        # Check if this is a media group - handle it with media group logic
        if message.media_group_id:
            logger.debug(f"Media group detected in file_received, processing with media group logic")
            logger.debug(f"Current state in file_received: {await state.get_state()}")
            logger.debug(f"Message type: audio={message.audio is not None}, document={message.document is not None}")
            logger.debug(f"Media group ID: {message.media_group_id}")
            # Process as media group album
            await process_media_group_album(message, state)
            return
        
        db = await get_database()
        logger.debug(f"Database connection established")
        
        user = await db.get_user(message.from_user.id)
        if not user:
            logger.error(f"User not found for telegram_id {message.from_user.id}")
            await message.answer("❌ Пользователь не найден!")
            return
        logger.debug(f"User data retrieved: {user.get('nickname', 'NO_NICKNAME')}")
        
        data = await state.get_data()
        file_type = data.get('file_type')
        artist_producer_name = data.get('artist_producer_name')
        logger.debug(f"File type: {file_type}, Artist/Producer: {artist_producer_name}")
        
        # Check user limits before processing
        logger.debug(f"Checking user limits...")
        
        # Check database type and get limits accordingly
        if hasattr(db, 'get_user_limits'):
            user_limits = await db.get_user_limits(user['telegram_id'])
            logger.debug(f"User limits via get_user_limits: {user_limits}")
        else:
            # Fallback: get limits directly from user data
            logger.warning(f"get_user_limits method not available, using fallback")
            user_limits = {
                'beats_left': user.get('beats_left', 0),
                'loops_left': user.get('loops_left', 0),
                'beats_limit': user.get('beats_limit', 0),
                'loops_limit': user.get('loops_limit', 0)
            }
            logger.debug(f"User limits via fallback: {user_limits}")
        
        limit_type = 'beats' if file_type == 'beats' else 'loops'
        current_limit = user_limits[f'{limit_type}_left']
        logger.debug(f"Current limit for {limit_type}: {current_limit}")
        
        if current_limit <= 0:
            # Limit exhausted
            logger.error(f"Limit exhausted for {limit_type}")
            from datetime import datetime
            import pytz
            
            moscow_tz = pytz.timezone('Europe/Moscow')
            now = datetime.now(moscow_tz)
            next_reset = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            
            if user['lang'] == 'ru':
                error_text = f"❌ Лимит исчерпан, обновится в 00:00 по МСК"
            else:
                error_text = f"❌ Limit exhausted, resets at 00:00 MSK"

            from src.keyboards.inline_keyboards import main_menu_button_only
            await message.answer(error_text, reply_markup=main_menu_button_only(user['lang']))
            await state.clear()
            return
        
        # Validate file type
        logger.debug(f"Validating file type...")
        if not is_valid_mp3_file(message):
            logger.error(f"Invalid file type")

            # Get selected artist/producer ID from state
            selected_id = data.get('selected_id')

            # Create keyboard with retry and main menu buttons
            from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

            # Include selected_id in callback data for retry
            retry_callback = f"retry_send_{file_type}_{selected_id}" if selected_id else f"retry_send_{file_type}"

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="📤 Отправить" if user['lang'] == 'ru' else "📤 Send",
                    callback_data=retry_callback
                )],
                [InlineKeyboardButton(
                    text="🏠 Главное меню" if user['lang'] == 'ru' else "🏠 Main Menu",
                    callback_data="main_menu"
                )]
            ])

            await message.answer(
                get_text(Texts.ERROR_ONLY_MP3, user['lang']),
                reply_markup=keyboard
            )
            return
        logger.debug(f"Quick file type validation passed")

        # Full magic bytes validation (download and check actual content)
        logger.debug(f"Starting magic bytes validation...")
        validation_result = await validate_mp3_file_content(message.bot, message)

        if not validation_result.is_valid:
            logger.error(f"Magic bytes validation failed: {validation_result.error_message}")

            selected_id = data.get('selected_id')
            retry_callback = f"retry_send_{file_type}_{selected_id}" if selected_id else f"retry_send_{file_type}"

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="📤 Отправить" if user['lang'] == 'ru' else "📤 Send",
                    callback_data=retry_callback
                )],
                [InlineKeyboardButton(
                    text="🏠 Главное меню" if user['lang'] == 'ru' else "🏠 Main Menu",
                    callback_data="main_menu"
                )]
            ])

            # Provide user-friendly error message
            if validation_result.details and validation_result.details.get('dangerous_type'):
                error_msg = (
                    f"⛔ Обнаружен опасный файл: {validation_result.details['dangerous_type']}"
                    if user['lang'] == 'ru' else
                    f"⛔ Dangerous file detected: {validation_result.details['dangerous_type']}"
                )
            else:
                error_msg = get_text(Texts.ERROR_ONLY_MP3, user['lang'])

            await message.answer(error_msg, reply_markup=keyboard)
            return

        logger.debug(f"Magic bytes validation passed: {validation_result.detected_type.value}")

        # Initialize or get upload session
        session_key = f"{user['telegram_id']}_{file_type}"
        logger.debug(f"Session key: {session_key}")
        
        # Check if there's already a session for this user and file type
        existing_session = await session_manager.get_upload_session(user['telegram_id'], file_type)
        if existing_session:
            logger.debug(f"Found existing session: {existing_session}")
            # If existing session is being processed, skip
            if existing_session.get('processing', False):
                logger.warning(f"Session {session_key} is already being processed, skipping")
                return
            # If existing session exists but not processing, use it
            session = existing_session
            logger.debug(f"Using existing session")
        else:
            # Create new session
            logger.debug(f"Creating new session")
            session = {
                'user_id': user['telegram_id'],
                'file_type': file_type,
                'artist_producer_name': artist_producer_name,
                'files': [],
                'progress_message': None,
                'started_at': asyncio.get_event_loop().time(),
                'processing': False  # Flag to prevent multiple processing
            }
            await session_manager.set_upload_session(user['telegram_id'], file_type, session)
            logger.debug(f"New session created: {session}")
        
        # Check if file is already in session (prevent duplicates)
        file_id = get_file_id(message)
        logger.debug(f"File ID: {file_id}")
        if any(f['file_id'] == file_id for f in session['files']):
            logger.warning(f"File {file_id} already in session, skipping duplicate")
            return
        
        # Add file to session
        # Get file name from message
        if message.audio:
            file_name = message.audio.file_name or f"audio_{file_id[:8]}.mp3"
        elif message.document:
            file_name = message.document.file_name or f"file_{file_id[:8]}.mp3"
        else:
            file_name = f"file_{file_id[:8]}.mp3"

        # Validate file name format (strict mode - blocks invalid names)
        name_validation = validate_file_name(file_name)
        if not name_validation.is_valid:
            logger.error(f"File name validation failed: {file_name} | errors: {name_validation.errors}")

            # Build error messages
            error_messages = []
            lang = user.get('lang', 'ru')

            for error in name_validation.errors:
                if error == 'missing_bpm':
                    error_messages.append(Texts.FILE_NAME_MISSING_BPM.get(lang, Texts.FILE_NAME_MISSING_BPM['ru']))
                elif error == 'missing_mention':
                    error_messages.append(Texts.FILE_NAME_MISSING_MENTION.get(lang, Texts.FILE_NAME_MISSING_MENTION['ru']))
                elif error == 'missing_name':
                    error_messages.append(Texts.FILE_NAME_MISSING_NAME.get(lang, Texts.FILE_NAME_MISSING_NAME['ru']))

            errors_text = "\n".join(error_messages)

            # Get the error message template
            error_template = Texts.FILE_NAME_INVALID.get(lang, Texts.FILE_NAME_INVALID['ru'])
            error_msg = error_template.format(filename=html_escape(file_name), errors=errors_text)

            await message.answer(error_msg, parse_mode='HTML', reply_markup=dismiss_keyboard(lang))
            return  # Block the upload

        file_info = {
            'message_id': message.message_id,
            'chat_id': message.chat.id,
            'file_id': file_id,
            'file_name': file_name,
            'timestamp': asyncio.get_event_loop().time()
        }
        session['files'].append(file_info)
        await session_manager.set_upload_session(user['telegram_id'], file_type, session)
        logger.debug(f"File added to session. Total files: {len(session['files'])}")
        
        # Check if we can add more files
        if len(session['files']) > current_limit:
            # Limit exceeded
            logger.warning(f"Limit exceeded. Files: {len(session['files'])}, Limit: {current_limit}")
            excess_files = len(session['files']) - current_limit
            if user['lang'] == 'ru':
                warning_text = f"⚠️ Превышен лимит. Можно загрузить только {current_limit} из {current_limit + excess_files} {limit_type}."
            else:
                warning_text = f"⚠️ Limit exceeded. Can only upload {current_limit} out of {current_limit + excess_files} {limit_type}."
            
            await message.answer(warning_text)
            # Remove excess files
            session['files'] = session['files'][:current_limit]
            return
        
        # Update progress message
        logger.debug(f"Updating progress message...")
        await update_upload_progress(message.bot, session, user)
        # Save session with progress message
        await session_manager.set_upload_session(user['telegram_id'], file_type, session)
        logger.debug(f"Progress message updated")
        
        # Check if we should process the batch immediately
        if len(session['files']) >= 10:
            # Max files reached, process immediately
            logger.debug(f"Max files reached (10), processing immediately")
            if not session.get('processing', False):
                try:
                    await process_file_batch(message.bot, session, user, state)
                    logger.debug(f"Batch processing completed")
                except Exception as e:
                    logger.error(f"ERROR in batch processing: {e}")
                    import traceback
                    traceback.print_exc()
        else:
            # Wait a bit to collect more files, then process
            # Reduced from 3 to 1.5 seconds for faster response
            logger.debug(f"Waiting to collect more files... (current: {len(session['files'])})")
            await asyncio.sleep(1.5)
            
            # Check if this is still the latest session and process
            current_session = await session_manager.get_upload_session(user['telegram_id'], file_type)
            if (current_session and 
                current_session == session and 
                not session.get('processing', False)):
                logger.debug(f"Processing batch after delay (files: {len(session['files'])})")
                try:
                    await process_file_batch(message.bot, session, user, state)
                    logger.debug(f"Delayed batch processing completed")
                except Exception as e:
                    logger.error(f"ERROR in delayed batch processing: {e}")
                    import traceback
                    traceback.print_exc()
            else:
                logger.warning(f"Session changed during delay, skipping processing")
        
        logger.debug(f"File processing completed successfully")
        
    except Exception as e:
        logger.error(f"ERROR in file_received: {e}")
        import traceback
        traceback.print_exc()
        await message.answer("❌ An error occurred while processing your file. Please try again later.")
        await state.clear()
        
        # Clean up session on error
        try:
            data = await state.get_data()
            file_type = data.get('file_type')
            if file_type:
                await session_manager.delete_upload_session(message.from_user.id, file_type)
                logger.debug(f"Session cleaned up on error")
        except Exception as cleanup_error:
            logger.warning(f"Error cleaning up session: {cleanup_error}")


def is_valid_mp3_file(message: Message) -> bool:
    """
    Quick check if message contains potential MP3 file (based on metadata).
    For full validation with magic bytes, use validate_mp3_file_content().
    """
    if message.audio:
        file = message.audio
        # Quick metadata check - full validation happens later
        if file.mime_type and file.mime_type not in ('audio/mpeg', 'audio/mp3'):
            return False
        if file.file_name and not file.file_name.lower().endswith('.mp3'):
            return False
        return True
    elif message.document:
        file = message.document
        # Accept files claiming to be MP3
        if file.mime_type in ('audio/mpeg', 'audio/mp3') or (file.file_name and file.file_name.lower().endswith('.mp3')):
            # Reject obviously wrong extensions
            if file.file_name:
                lower_name = file.file_name.lower()
                if any(lower_name.endswith(ext) for ext in ('.wav', '.flac', '.ogg', '.m4a', '.aac', '.exe', '.zip')):
                    return False
            return True
        return False
    return False


async def validate_mp3_file_content(bot: Bot, message: Message) -> FileValidationResult:
    """
    Full MP3 validation using magic bytes (file signatures).
    Downloads file content and verifies it's actually an MP3.

    Security: Validates actual file content, not just metadata from Telegram.
    """
    try:
        if message.audio:
            file = message.audio
        elif message.document:
            file = message.document
        else:
            from src.utils import FileType
            return FileValidationResult(
                is_valid=False,
                detected_type=FileType.UNKNOWN,
                mime_type='',
                error_message="No audio or document in message"
            )

        # Use the comprehensive validator
        result = await mp3_validator.validate_telegram_file(
            bot=bot,
            file_id=file.file_id,
            filename=file.file_name,
            claimed_mime=file.mime_type,
            file_size=file.file_size
        )

        if not result.is_valid:
            logger.warning(
                f"File validation failed: {result.error_message} | "
                f"filename={file.file_name}, claimed_mime={file.mime_type}"
            )

        return result

    except Exception as e:
        logger.error(f"Error during file validation: {e}")
        from src.utils import FileType
        return FileValidationResult(
            is_valid=False,
            detected_type=FileType.UNKNOWN,
            mime_type='',
            error_message=f"Validation error: {str(e)}"
        )


def get_file_id(message: Message) -> str:
    """Extract file ID from message"""
    if message.audio:
        return message.audio.file_id
    elif message.document:
        return message.document.file_id
    return ""


# Function removed - simplified logic in main handler


async def update_upload_progress(bot: Bot, session: dict, user: dict):
    """Update or create progress message"""
    file_count = len(session['files'])
    
    if file_count == 1:
        # Create initial progress message without buttons
        progress_text = f"🔄 Файлы загружаются.." if user['lang'] == 'ru' else f"🔄 Files are loading.."
        
        progress_message = await bot.send_message(
            session['user_id'],
            progress_text
        )
        session['progress_message'] = progress_message
    else:
        # Update existing progress message without buttons
        if session['progress_message']:
            progress_text = f"🔄 Файлы загружаются.." if user['lang'] == 'ru' else f"🔄 Files are loading.."
            
            try:
                await bot.edit_message_text(
                    progress_text,
                    chat_id=session['user_id'],
                    message_id=session['progress_message'].message_id
                )
            except Exception as e:
                logger.info(f"Error updating progress message: {e}")


async def process_file_batch(bot: Bot, session: dict, user: dict, state: FSMContext):
    """Process a batch of uploaded files"""
    try:
        logger.debug(f"Starting batch processing for user {session['user_id']}")
        
        # Set processing flag to prevent multiple processing
        session['processing'] = True
        await session_manager.set_upload_session(session['user_id'], session['file_type'], session)
        logger.debug(f"Processing flag set")
        
        # Check if final status was already shown
        if session.get('final_status_shown', False):
            logger.warning("Final status already shown for this session, skipping")
            return
        
        # Check if files are already processed
        if not session['files']:
            logger.error("No files to process, skipping")
            return
        
        file_count = len(session['files'])
        file_type = session['file_type']
        artist_producer_name = session['artist_producer_name']
        logger.debug(f"Processing {file_count} files of type {file_type} for {artist_producer_name}")
        
        # Get user limits
        logger.debug(f"Getting user limits...")
        database = await get_database()
        
        # Check database type and get limits accordingly
        if hasattr(database, 'get_user_limits'):
            user_limits = await database.get_user_limits(session['user_id'])
            logger.debug(f"User limits via get_user_limits: {user_limits}")
        else:
            # Fallback: get limits directly from user data
            logger.warning(f"get_user_limits method not available, using fallback")
            user_limits = {
                'beats_left': user.get('beats_left', 0),
                'loops_left': user.get('loops_left', 0),
                'beats_limit': user.get('beats_limit', 0),
                'loops_limit': user.get('loops_limit', 0)
            }
            logger.debug(f"User limits via fallback: {user_limits}")
        
        limit_type = 'beats' if file_type == 'beats' else 'loops'
        current_limit = user_limits[f'{limit_type}_left']
        logger.debug(f"Current daily limit for {limit_type}: {current_limit}")

        # For UNLIMITED users (subscription_id=4), also check hourly limit
        hourly_limit_exceeded = False
        files_blocked_by_hourly_limit = 0

        if user.get('subscription_id') == 4:
            logger.debug(f"UNLIMITED user detected, checking hourly limit...")
            # Get current hourly usage from Redis
            try:
                from redis_queue import get_redis_queue
                from datetime import datetime

                redis_queue = await get_redis_queue()
                if redis_queue and redis_queue.redis:
                    current_hour = datetime.now().strftime("%Y-%m-%d-%H")
                    redis_key = f"hourly_limit:{session['user_id']}:{limit_type}:{current_hour}"
                    current_hourly_usage = await redis_queue.redis.get(redis_key)
                    current_hourly_usage = int(current_hourly_usage) if current_hourly_usage else 0

                    HOURLY_LIMIT = 20
                    hourly_available = HOURLY_LIMIT - current_hourly_usage

                    logger.debug(f"Hourly usage: {current_hourly_usage}/{HOURLY_LIMIT}, available: {hourly_available}")

                    # Apply hourly limit if it's more restrictive than daily limit
                    if hourly_available < current_limit:
                        logger.warning(f"Hourly limit ({hourly_available}) is more restrictive than daily limit ({current_limit})")
                        files_blocked_by_hourly_limit = file_count - hourly_available
                        current_limit = hourly_available

                    if current_limit <= 0:
                        hourly_limit_exceeded = True
                        logger.error(f"Hourly limit exhausted, no files can be processed")
                else:
                    logger.warning(f"Redis not available, skipping hourly limit check")
            except Exception as e:
                logger.error(f"Error checking hourly limit: {e}")
                import traceback
                traceback.print_exc()

        # Check if we can process all files
        if file_count > current_limit:
            logger.warning(f"Adjusting file count from {file_count} to {current_limit}")
            original_file_count = file_count
            file_count = current_limit
            session['files'] = session['files'][:current_limit]

            # Store info about blocked files for later notification
            if files_blocked_by_hourly_limit > 0:
                session['hourly_blocked_count'] = files_blocked_by_hourly_limit

        # If hourly limit is exhausted completely, show message and return
        if hourly_limit_exceeded or file_count <= 0:
            logger.error(f"Cannot process any files due to hourly limit")
            if user['lang'] == 'ru':
                limit_text = "⏰ Лимит отправок на текущий час исчерпан.\n\n" \
                            "Пожалуйста, попробуйте еще раз через час.\n\n" \
                            "Подписка UNLIMITED позволяет неограниченные отправки, но с почасовым ограничением в 20 файлов для предотвращения перегрузки бота."
            else:
                limit_text = "⏰ Hourly upload limit exhausted.\n\n" \
                            "Please try again in one hour.\n\n" \
                            "UNLIMITED subscription allows unlimited uploads, but with an hourly limit of 20 files to prevent bot overload."

            from src.keyboards.inline_keyboards import main_menu_button_only
            await bot.send_message(
                session['user_id'],
                limit_text,
                reply_markup=main_menu_button_only(user['lang'])
            )
            return

        try:
            # Get artist/producer-specific group ID from database
            artist_producer_name = session.get('artist_producer_name')
            file_type = session.get('file_type')
            group_id = None

            if artist_producer_name:
                logger.debug(f"Looking up group ID for {file_type}: {artist_producer_name}")
                try:
                    async with database.pool.acquire() as conn:
                        # Для beats ищем в artists, для loops - в producers
                        if file_type == 'beats':
                            result = await conn.fetchrow("""
                                SELECT group_id
                                FROM artists
                                WHERE LOWER(name) = LOWER($1) AND is_active = true AND group_id IS NOT NULL
                                LIMIT 1
                            """, artist_producer_name)
                        else:
                            result = await conn.fetchrow("""
                                SELECT group_id
                                FROM producers
                                WHERE LOWER(name) = LOWER($1) AND is_active = true AND group_id IS NOT NULL
                                LIMIT 1
                            """, artist_producer_name)

                        if result and result['group_id']:
                            group_id = result['group_id']
                            logger.debug(f"Found group ID: {group_id} for {artist_producer_name}")
                        else:
                            logger.warning(f"No group_id found for {artist_producer_name}, using fallback")
                except Exception as e:
                    logger.error(f"Error looking up group: {e}")
                    import traceback
                    traceback.print_exc()

            # Fallback to default groups if artist-specific group not found
            if not group_id:
                group_id = config.BEATS_GROUP_ID if file_type == 'beats' else config.LOOPS_GROUP_ID
                logger.debug(f"Using fallback group ID: {group_id}")

            logger.debug(f"Files to process: {[f['file_id'] for f in session['files']]}")
            
            if file_count == 1:
                # Single file - send individually
                logger.debug(f"Processing single file...")
                await process_single_file(bot, session, user, group_id)
                logger.debug(f"Single file processed")
            else:
                # Multiple files - send as album
                logger.debug(f"Processing {file_count} files as album...")
                await process_album_files(bot, session, user, group_id, file_count)
                logger.debug(f"Album files processed")

            # Record submission for rating system
            logger.debug(f"Recording submission for rating system...")
            data = await state.get_data()
            selected_type = data.get('selected_type')  # 'artist' or 'producer'
            selected_id = data.get('selected_id')  # artist_id or producer_id

            # Note: record_submission removed - moderation submission already records everything needed for rating

            # Create moderation submission records
            logger.debug(f"Creating moderation submission records...")
            try:
                subscription_type = user.get('subscription_type', 'free')

                # Generate batch_id for grouping files in this submission
                import uuid as uuid_module
                batch_id = str(uuid_module.uuid4())
                logger.debug(f"Generated batch_id: {batch_id[:8]}")

                for file_info in session['files']:
                    file_id = file_info['file_id']
                    file_name = file_info.get('file_name', f"{session['file_type']}_{file_id[:8]}")

                    artist_id = selected_id if selected_type == 'artist' else None
                    producer_id = selected_id if selected_type == 'producer' else None

                    submission_uuid = await create_moderation_submission(
                        db=database,
                        user_id=user['id'],
                        file_id=file_id,
                        file_name=file_name,
                        file_type=session['file_type'],
                        artist_id=artist_id,
                        producer_id=producer_id,
                        subscription_type=subscription_type,
                        batch_id=batch_id
                    )
                    logger.debug(f"Moderation submission created: {submission_uuid[:8]}")
            except Exception as e:
                logger.error(f"Failed to create moderation submission: {e}")
                logger.warning(f"Failed to create moderation submission: {e}")

            # Add all file records to database at once
            logger.debug(f"Adding file records to database...")
            updated_user = await database.get_user(session['user_id'])
            file_ids = [file_info['file_id'] for file_info in session['files']]

            # ========== REFERRAL SYSTEM: Check if first file ==========
            user_file_count_before = 0
            try:
                if hasattr(database, 'get_user_file_count'):
                    user_file_count_before = await database.get_user_file_count(session['user_id'])
                    logger.info(f"📊 User file count before upload: {user_file_count_before}")
            except Exception as e:
                logger.debug(f"Could not get user file count: {e}")

            # Check database type and add files accordingly
            if hasattr(database, 'add_multiple_user_files'):
                await database.add_multiple_user_files(
                    user_id=updated_user['id'],
                    file_type=session['file_type'],
                    file_ids=file_ids,
                    artist_producer_name=session['artist_producer_name']
                )
                logger.debug(f"File records added to database via add_multiple_user_files")
            else:
                # Fallback: add files one by one
                logger.warning(f"add_multiple_user_files method not available, using fallback")
                for file_id in file_ids:
                    if hasattr(database, 'add_user_file'):
                        try:
                            # Try with artist_producer_name first
                            await database.add_user_file(
                                user_id=updated_user['id'],
                                file_type=session['file_type'],
                                file_id=file_id,
                                file_name=f"{session['file_type']}_{file_id[:8]}",  # Generate filename
                                artist_producer_name=session['artist_producer_name']
                            )
                        except TypeError as e:
                            # If that fails, try without artist_producer_name
                            logger.warning(f"artist_producer_name not supported, trying without it: {e}")
                            try:
                                await database.add_user_file(
                                    user_id=updated_user['id'],
                                    file_type=session['file_type'],
                                    file_id=file_id,
                                    file_name=f"{session['file_type']}_{file_id[:8]}"  # Generate filename
                                )
                            except TypeError as e2:
                                # If that also fails, try with minimal parameters
                                logger.warning(f"file_name not supported, trying with minimal params: {e2}")
                                await database.add_user_file(
                                    user_id=updated_user['id'],
                                    file_type=session['file_type'],
                                    file_id=file_id
                                )
                    else:
                        logger.warning(f"add_user_file method also not available, skipping file record")
                logger.debug(f"File records added to database via fallback")

            # ========== REFERRAL SYSTEM: Trigger reward on first file ==========
            if user_file_count_before == 0:
                logger.info(f"🎁 [REFERRAL] First file detected for user {session['user_id']}, triggering referral reward...")
                try:
                    from unified_cache_system import unified_cache
                    referral_service = ReferralService(db=database, cache=unified_cache, bot=bot)
                    await referral_service.reward_referrer_on_first_file(updated_user['id'])
                    logger.debug(f"[REFERRAL] Referral reward processing completed")
                except Exception as e:
                    logger.error(f"[REFERRAL] Error processing first file reward: {e}")
                    logger.warning(f"[REFERRAL] Error processing reward: {e}")

            # Validate and update user limits for all files at once
            logger.debug(f"Updating user limits...")

            # Validate file_count to prevent negative or excessive values
            if not isinstance(file_count, int):
                logger.error(f"Invalid file_count type: {type(file_count)}, expected int")
                file_count = 0
            elif file_count <= 0:
                logger.error(f"Invalid file_count: {file_count}, skipping limit update")
            elif file_count > 100:
                logger.warning(f"File count {file_count} exceeds maximum (100), capping at 100")
                file_count = 100

            if file_count > 0:
                # Use the proper database methods for updating limits
                if hasattr(database, 'increment_user_bits_used') and hasattr(database, 'increment_user_loops_used'):
                    # Use the increment methods for PostgreSQL with user_subscriptions
                    logger.debug(f"Using increment methods for limit updates")
                    try:
                        if limit_type == 'beats':
                            success = await database.increment_user_bits_used(session['user_id'], file_count)
                            logger.debug(f"Incremented bits_used by {file_count}: {success}")
                        else:
                            success = await database.increment_user_loops_used(session['user_id'], file_count)
                            logger.debug(f"Incremented loops_used by {file_count}: {success}")

                        # Refresh materialized view after increment to get fresh data
                        if success and hasattr(database, 'refresh_user_limits_view'):
                            try:
                                await database.refresh_user_limits_view(session['user_id'])
                                logger.debug(f"Materialized view refreshed after increment")
                            except Exception as e:
                                logger.warning(f"Failed to refresh materialized view: {e}")

                        if not success:
                            logger.error(f"Failed to increment {limit_type}_used - possibly hourly limit exceeded")
                            # Check if user has UNLIMITED subscription (hourly limit applies)
                            user_subscription_info = await database.get_user_subscription_info(session['user_id'])
                            if user_subscription_info and user_subscription_info.get('subscription', {}).get('id') == 4:
                                # Hourly limit exceeded for UNLIMITED user
                                if user['lang'] == 'ru':
                                    limit_text = "⏰ Лимит отправок на текущий час исчерпан.\n\n" \
                                                "Пожалуйста, попробуйте еще раз через час.\n\n" \
                                                "Подписка UNLIMITED позволяет неограниченные отправки, но с почасовым ограничением в 20 файлов для предотвращения перегрузки бота."
                                else:
                                    limit_text = "⏰ Hourly upload limit exhausted.\n\n" \
                                                "Please try again in one hour.\n\n" \
                                                "UNLIMITED subscription allows unlimited uploads, but with an hourly limit of 20 files to prevent bot overload."

                                # Send message with Main Menu button
                                from src.keyboards.inline_keyboards import main_menu_button_only
                                await bot.send_message(
                                    session['user_id'],
                                    limit_text,
                                    reply_markup=main_menu_button_only(user['lang'])
                                )
                            return  # Stop processing
                    except Exception as e:
                        logger.error(f"Error incrementing {limit_type}_used: {e}")
                        import traceback
                        traceback.print_exc()
                elif hasattr(database, 'use_multiple_limits'):
                    success = await database.use_multiple_limits(session['user_id'], limit_type, file_count)
                    if success:
                        logger.debug(f"User limits updated via use_multiple_limits")
                    else:
                        logger.error(f"Failed to update limits via use_multiple_limits")
                else:
                    # Fallback: update limits one by one
                    logger.warning(f"use_multiple_limits method not available, using fallback")
                    if hasattr(database, 'use_limit'):
                        successful_updates = 0
                        for _ in range(min(file_count, 100)):  # Additional safety check
                            if await database.use_limit(session['user_id'], limit_type):
                                successful_updates += 1
                        logger.debug(f"User limits updated via fallback ({successful_updates}/{file_count} successful)")
                    else:
                        # Manual limit update for PostgreSQL or other databases
                        logger.warning(f"use_limit method also not available, updating manually")
                        try:
                            # Get current user data
                            current_user = await database.get_user(session['user_id'])
                            if current_user:
                                # Calculate new limits
                                new_beats_left = current_user.get('beats_left', 0)
                                new_loops_left = current_user.get('loops_left', 0)

                                if limit_type == 'beats':
                                    new_beats_left = max(0, new_beats_left - file_count)
                                else:
                                    new_loops_left = max(0, new_loops_left - file_count)

                                # Update user limits in database
                                update_data = {}
                                if limit_type == 'beats':
                                    update_data['beats_left'] = new_beats_left
                                else:
                                    update_data['loops_left'] = new_loops_left

                                # Try to update using available methods
                                if hasattr(database, 'update_user'):
                                    await database.update_user(session['user_id'], **update_data)
                                    logger.debug(f"User limits updated manually via update_user")
                                else:
                                    # Direct database update as last resort
                                    logger.warning(f"update_user method not available, using direct SQL")
                                    # Check database type and use appropriate method
                                    if config.USE_POSTGRESQL:
                                        # PostgreSQL direct update
                                        import asyncpg
                                        conn = await asyncpg.connect(
                                            host=config.DB_HOST,
                                            port=config.DB_PORT,
                                            user=config.DB_USER,
                                            password=config.DB_PASSWORD,
                                            database=config.DB_NAME
                                        )
                                        try:
                                            if limit_type == 'beats':
                                                await conn.execute(
                                                    'UPDATE users SET beats_left = $1 WHERE telegram_id = $2',
                                                    new_beats_left, session['user_id']
                                                )
                                            else:
                                                await conn.execute(
                                                    'UPDATE users SET loops_left = $1 WHERE telegram_id = $2',
                                                    new_loops_left, session['user_id']
                                                )
                                            logger.debug(f"User limits updated manually via PostgreSQL")
                                        finally:
                                            await conn.close()
                                    else:
                                        # SQLite direct update
                                        import aiosqlite
                                        async with aiosqlite.connect(config.DATABASE_PATH) as db_conn:
                                            if limit_type == 'beats':
                                                await db_conn.execute(
                                                    'UPDATE users SET beats_left = ? WHERE telegram_id = ?',
                                                    (new_beats_left, session['user_id'])
                                                )
                                            else:
                                                await db_conn.execute(
                                                    'UPDATE users SET loops_left = ? WHERE telegram_id = ?',
                                                    (new_loops_left, session['user_id'])
                                                )
                                            await db_conn.commit()
                                        logger.debug(f"User limits updated manually via SQLite")
                        except Exception as e:
                            logger.error(f"Error updating user limits manually: {e}")
                            import traceback
                            traceback.print_exc()
            
            # Invalidate user cache to ensure fresh data
            try:
                from unified_cache_system import cache_service
                await cache_service.invalidate_user_data(session['user_id'])
                logger.debug(f"User cache invalidated")
            except Exception as e:
                logger.warning(f"Error invalidating user cache: {e}")
            
            # Get updated user info with new limits (force refresh to get fresh data after increment)
            updated_user = await database.get_user(session['user_id'], force_refresh=True)
            logger.debug(f"Updated user data retrieved (force_refresh=True)")

            # Get updated user limits after database update
            logger.debug(f"Getting updated user limits...")
            if hasattr(database, 'get_user_limits'):
                # Use get_user_limits to get complete limit info including subscription data
                updated_user_limits = await database.get_user_limits(session['user_id'])
                logger.debug(f"Updated user limits via get_user_limits: {updated_user_limits}")

                # Important: Ensure we have the correctly calculated remaining limits
                # The get_user_limits method should already return beats_left and loops_left
                # But let's double-check and recalculate if needed
                if 'beats_left' not in updated_user_limits:
                    # If beats_left is missing, calculate it from beats_limit - bits_used
                    beats_limit = updated_user_limits.get('beats_limit', 0)
                    bits_used = updated_user_limits.get('bits_used', 0)
                    updated_user_limits['beats_left'] = max(0, beats_limit - bits_used)

                if 'loops_left' not in updated_user_limits:
                    # If loops_left is missing, calculate it from loops_limit - loops_used
                    loops_limit = updated_user_limits.get('loops_limit', 0)
                    loops_used = updated_user_limits.get('loops_used', 0)
                    updated_user_limits['loops_left'] = max(0, loops_limit - loops_used)
            else:
                # Fallback: get limits directly from updated user data
                logger.warning(f"get_user_limits method not available, using fallback with updated user")
                updated_user_limits = {
                    'beats_left': updated_user.get('beats_left', 0),
                    'loops_left': updated_user.get('loops_left', 0),
                    'beats_limit': updated_user.get('beats_limit', 0),
                    'loops_limit': updated_user.get('loops_limit', 0)
                }
                logger.debug(f"Updated user limits via fallback: {updated_user_limits}")
            
            # Show final status message only once per batch
            logger.debug(f"Showing final status...")
            try:
                # Check if this is the last batch or single file processing
                if not session.get('final_status_shown', False):
                    # Get recipient info and navigation context from state
                    state_data = await state.get_data()
                    recipient_id = state_data.get('recipient_id')
                    recipient_type = state_data.get('recipient_type')
                    # Get navigation context for proper back navigation
                    artist_category = state_data.get('artist_category')
                    current_page = state_data.get('current_page', 1)
                    logger.debug(f"process_file_batch: Got from state - recipient_id={recipient_id}, recipient_type={recipient_type}")
                    logger.debug(f"process_file_batch: Navigation context - artist_category={artist_category}, current_page={current_page}")
                    logger.debug(f"process_file_batch: Full state_data keys: {list(state_data.keys())}")

                    await show_final_status(bot, session, user, updated_user, file_count, updated_user_limits, recipient_id, recipient_type, artist_category, current_page)

                    # If some files were blocked by hourly limit, notify user
                    if session.get('hourly_blocked_count', 0) > 0:
                        blocked_count = session['hourly_blocked_count']
                        logger.warning(f"{blocked_count} files were blocked by hourly limit")

                        if user['lang'] == 'ru':
                            blocked_text = f"⏰ <b>Внимание!</b> {blocked_count} файл(ов) не были отправлены из-за почасового лимита.\n\n" \
                                         f"✅ Отправлено: {file_count} файл(ов)\n" \
                                         f"❌ Заблокировано: {blocked_count} файл(ов)\n\n" \
                                         "Вы можете отправить оставшиеся файлы через час."
                        else:
                            blocked_text = f"⏰ <b>Attention!</b> {blocked_count} file(s) were not sent due to hourly limit.\n\n" \
                                         f"✅ Sent: {file_count} file(s)\n" \
                                         f"❌ Blocked: {blocked_count} file(s)\n\n" \
                                         "You can send the remaining files in one hour."

                        from src.keyboards.inline_keyboards import main_menu_button_only
                        await bot.send_message(
                            session['user_id'],
                            blocked_text,
                            parse_mode="HTML",
                            reply_markup=main_menu_button_only(user['lang'])
                        )
                        logger.debug(f"Hourly limit notification sent")

                    session['final_status_shown'] = True
                    await session_manager.set_upload_session(session['user_id'], session['file_type'], session)
                    logger.debug(f"Final status shown successfully")
                else:
                    logger.warning(f"Final status already shown, skipping")
            except Exception as e:
                logger.error(f"ERROR showing final status: {e}")
                import traceback
                traceback.print_exc()
                # Send simple success message as fallback
                try:
                    await bot.send_message(
                        session['user_id'],
                        f"🎧 {file_count} файл отправлен успешно!" if user['lang'] == 'ru' else f"🎧 {file_count} file sent successfully!"
                    )
                    logger.debug(f"Fallback success message sent")
                except Exception as e2:
                    logger.error(f"ERROR sending fallback message: {e2}")
            
            # Clear FSM state AFTER showing final status
            logger.debug(f"Clearing FSM state...")
            try:
                await state.clear()
                logger.debug(f"FSM state cleared")
            except Exception as e:
                logger.warning(f"Error clearing FSM state: {e}")
            
        except Exception as e:
            logger.error(f"ERROR during file processing: {e}")
            import traceback
            traceback.print_exc()
            error_text = "❌ Ошибка при обработке файлов" if user['lang'] == 'ru' else "❌ Error processing files"
            await bot.send_message(session['user_id'], error_text)
            raise  # Re-raise to be caught by outer try-catch
        
    except Exception as e:
        logger.error(f"ERROR in process_file_batch: {e}")
        import traceback
        traceback.print_exc()
        error_text = "❌ Ошибка при обработке файлов" if user['lang'] == 'ru' else "❌ Error processing files"
        try:
            await bot.send_message(session['user_id'], error_text)
        except Exception as e:
            logger.error(f"Failed to send error message: {e}")
            pass  # Ignore errors in error reporting
    
    finally:
        logger.debug(f"Cleaning up session...")
        # Clean up session
        if session['progress_message']:
            try:
                await bot.delete_message(session['user_id'], session['progress_message'].message_id)
                logger.debug(f"Progress message deleted")
            except Exception as e:
                logger.warning(f"Error deleting progress message: {e}")
        
        # Remove session
        await session_manager.delete_upload_session(session['user_id'], session['file_type'])
        logger.debug(f"Session removed from session_manager")
        
        logger.debug(f"Batch processing cleanup completed")


async def process_single_file(bot: Bot, session: dict, user: dict, group_id: int):
    """Process single file upload"""
    try:
        logger.debug(f"Processing single file for user {user['telegram_id']}")
        
        file_info = session['files'][0]
        logger.debug(f"File info: {file_info}")
        
        # Create caption with user info
        caption = f"""
📁 Файл от пользователя
👤 ID: {user['telegram_id']}
✏️ Ник: {user['nickname']}
📱 Username: @{user.get('username', 'N/A')}
🎵 {session['artist_producer_name']}
        """.strip()
        
        logger.debug(f"Caption created: {caption}")
        
        # Forward single file to group
        logger.debug(f"Forwarding file to group {group_id}...")
        try:
            try:
                await bot.copy_message(
                    chat_id=group_id,
                    from_chat_id=file_info['chat_id'],
                    message_id=file_info['message_id'],
                    caption=caption
                )
                logger.debug(f"File forwarded successfully")
            except TelegramMigrateToChat as migrate_error:
                # Group migrated to supergroup, update database and retry
                new_chat_id = migrate_error.migrate_to_chat_id
                logger.warning(f"Group {group_id} migrated to {new_chat_id}, updating database...")
                db = await get_database()
                await db.execute("UPDATE artists SET group_id =  WHERE group_id = ", new_chat_id, group_id)
                await db.execute("UPDATE artist_groups SET group_id =  WHERE group_id = ", new_chat_id, group_id)
                logger.info(f"Database updated, retrying with new chat_id {new_chat_id}")
                
                await bot.copy_message(
                    chat_id=new_chat_id,
                    from_chat_id=file_info['chat_id'],
                    message_id=file_info['message_id'],
                    caption=caption
                )
                logger.debug(f"File forwarded successfully after migration")
        except Exception as e:
            logger.error(f"ERROR forwarding file: {e}")
            import traceback
            traceback.print_exc()
            raise
        
        # File record will be added in process_file_batch
        pass
        
    except Exception as e:
        logger.error(f"ERROR in process_single_file: {e}")
        import traceback
        traceback.print_exc()
        raise


async def process_album_files(bot: Bot, session: dict, user: dict, group_id: int, file_count: int):
    """Process multiple files as album (one message with multiple files)"""
    try:
        logger.debug(f"Processing {file_count} files as album for user {user['telegram_id']}")
        
        # Create caption for album
        caption = f"""
👤 ID: {user['telegram_id']}
✏️ Ник: {user['nickname']}
📱 Username: @{user.get('username', 'N/A')}

🎵 {session['artist_producer_name']}
        """.strip()
        
        logger.debug(f"Album caption created: {caption}")
        
        # Try to send as media group first
        try:
            logger.debug(f"Attempting to send as media group...")
            logger.debug(f"File details: {[(i, f['file_id'], f['message_id']) for i, f in enumerate(session['files'])]}")
            
            # Create media group with InputMediaAudio
            media_group = []
            last_file_index = len(session['files']) - 1
            for i, file_info in enumerate(session['files']):
                try:
                    # Create InputMediaAudio for each file
                    media_item = InputMediaAudio(
                        media=file_info['file_id'],
                        caption=caption if i == last_file_index else None  # Only last file gets caption
                    )
                    media_group.append(media_item)
                    logger.debug(f"Added file {i+1} to media group: {file_info['file_id']}")
                except Exception as e:
                    logger.error(f"Error creating InputMediaAudio for file {i+1}: {e}")
                    continue
            
            if media_group:
                logger.debug(f"Sending media group with {len(media_group)} files...")
                await bot.send_media_group(
                    chat_id=group_id,
                    media=media_group
                )
                logger.debug(f"Media group sent successfully")
                return
            else:
                logger.warning(f"No valid media items created, falling back to individual sending")
                
        except Exception as e:
            logger.error(f"Error sending media group: {e}")
            logger.warning(f"Falling back to individual file sending...")
            import traceback
            traceback.print_exc()
        
        # Fallback: send files individually
        await send_files_individually(bot, session, user, group_id, file_count, caption)
        
    except Exception as e:
        logger.error(f"ERROR in process_album_files: {e}")
        import traceback
        traceback.print_exc()
        raise


async def send_files_individually(bot: Bot, session: dict, user: dict, group_id: int, file_count: int, caption: str = None):
    """Fallback: send files individually if media group fails"""
    if not caption:
        caption = f"""
👤 ID: {user['telegram_id']}
✏️ Ник: {user['nickname']}
📱 Username: @{user.get('username', 'N/A')}

🎵 {session['artist_producer_name']}
        """.strip()
    
    logger.debug(f"Sending {len(session['files'])} files individually...")
    
    # IMPORTANT: Caption is attached to the LAST file when sending individually
    # This ensures the info message appears at the end of the album
    last_file_index = len(session['files']) - 1
    
    for i, file_info in enumerate(session['files']):
        file_caption = caption if i == last_file_index else None
        
        try:
            logger.debug(f"Sending file {i+1}/{len(session['files'])}: {file_info['file_id']}")
            
            # Use copy_message directly (more reliable than forward_message)
            try:
                await bot.copy_message(
                    chat_id=group_id,
                    from_chat_id=file_info['chat_id'],
                    message_id=file_info['message_id'],
                    caption=file_caption
                )
            except TelegramMigrateToChat as migrate_error:
                # Group migrated to supergroup, update database and retry
                new_chat_id = migrate_error.migrate_to_chat_id
                logger.warning(f"Group {group_id} migrated to {new_chat_id}, updating database...")
                db = await get_database()
                await db.execute("UPDATE artists SET group_id =  WHERE group_id = ", new_chat_id, group_id)
                await db.execute("UPDATE artist_groups SET group_id =  WHERE group_id = ", new_chat_id, group_id)
                logger.info(f"Database updated, retrying with new chat_id {new_chat_id}")
                group_id = new_chat_id
                
                await bot.copy_message(
                    chat_id=new_chat_id,
                    from_chat_id=file_info['chat_id'],
                    message_id=file_info['message_id'],
                    caption=file_caption
                )
            
            logger.debug(f"File {i+1} sent successfully")
            
            # Small delay between files
            if i < len(session['files']) - 1:
                await asyncio.sleep(0.3)
                
        except Exception as e:
            logger.error(f"Error sending file {i+1} individually: {e}")
            import traceback
            traceback.print_exc()
    
    logger.debug(f"All {len(session['files'])} files sent individually")


# Global cache for media group files collection
# MEMORY FIX #15: Added TTL and max size eviction policy
import time as _time
media_group_cache = {}
_media_group_cache_max_size = 100  # Max concurrent media groups
_media_group_cache_ttl = 300  # 5 minutes TTL


def _evict_media_group_cache():
    """MEMORY FIX #15: Evict expired and oldest media group entries."""
    current_time = _time.time()
    expired_keys = []

    # Find expired entries (entries older than TTL)
    for key, entry in media_group_cache.items():
        if 'timestamp' in entry:
            if current_time - entry['timestamp'] > _media_group_cache_ttl:
                expired_keys.append(key)
        else:
            # No timestamp, mark for removal
            expired_keys.append(key)

    # Remove expired entries
    for key in expired_keys:
        del media_group_cache[key]

    # If still over max size, remove oldest entries
    if len(media_group_cache) > _media_group_cache_max_size:
        sorted_entries = sorted(
            media_group_cache.items(),
            key=lambda x: x[1].get('timestamp', 0)
        )
        entries_to_remove = len(media_group_cache) - _media_group_cache_max_size
        for key, _ in sorted_entries[:entries_to_remove]:
            del media_group_cache[key]

async def process_media_group_album(message: Message, state: FSMContext):
    """Process a media group as an album, sending all files together."""
    try:
        logger.debug(f"Processing media group album for user {message.from_user.id}")
        
        db = await get_database()
        user = await db.get_user(message.from_user.id)
        if not user:
            logger.error(f"User not found for telegram_id {message.from_user.id}")
            await message.answer("❌ Пользователь не найден!")
            return
        
        data = await state.get_data()
        file_type = data.get('file_type')
        artist_producer_name = data.get('artist_producer_name')
        current_state = await state.get_state()
        
        logger.debug(f"File type: {file_type}, Artist/Producer: {artist_producer_name}, State: {current_state}")
        
        # If user is not in upload state or no file type selected, ignore the files
        if current_state != SendFileForm.file or not file_type:
            logger.warning(f"User not in upload context (state={current_state}, file_type={file_type}), ignoring files")
            # Silently ignore files sent outside of upload context
            return
        
        # Get all messages in the media group
        media_group_id = message.media_group_id
        logger.debug(f"Media group ID: {media_group_id}")
        
        # Check user limits
        telegram_id = user.get('telegram_id') if hasattr(user, 'get') else user['telegram_id']
        user_lang = user.get('lang', 'ru') if hasattr(user, 'get') else user.get('lang', 'ru')

        if hasattr(db, 'get_user_limits'):
            user_limits = await db.get_user_limits(telegram_id)
        else:
            user_limits = {
                'beats_left': user.get('beats_left', 0) if hasattr(user, 'get') else user.get('beats_left', 0),
                'loops_left': user.get('loops_left', 0) if hasattr(user, 'get') else user.get('loops_left', 0)
            }

        limit_type = 'beats' if file_type == 'beats' else 'loops'
        current_limit = user_limits[f'{limit_type}_left']

        if current_limit <= 0:
            # Check if we already showed error for this media group to avoid spam
            if media_group_id not in media_group_cache or not media_group_cache.get(media_group_id, {}).get('limit_error_shown'):
                # Mark error as shown for this media group
                if media_group_id not in media_group_cache:
                    media_group_cache[media_group_id] = {}
                media_group_cache[media_group_id]['limit_error_shown'] = True

                # Show error message with main menu button
                from src.keyboards.inline_keyboards import main_menu_button_only
                error_text = "❌ Лимит исчерпан, обновится в 00:00 по МСК" if user_lang == 'ru' else "❌ Limit exhausted, resets at 00:00 MSK"
                await message.answer(error_text, reply_markup=main_menu_button_only(user_lang))
                await state.clear()
            return
        
        # Process media group immediately
        media_group_id = message.media_group_id
        logger.debug(f"Processing media group {media_group_id} immediately")

        # Quick file type check (sync, fast)
        if not is_valid_mp3_file(message):
            logger.error(f"Invalid file in media group (quick check)")
            if media_group_id not in media_group_cache or not media_group_cache.get(media_group_id, {}).get('invalid_file_shown'):
                if media_group_id not in media_group_cache:
                    media_group_cache[media_group_id] = {}
                media_group_cache[media_group_id]['invalid_file_shown'] = True
                await message.answer(get_text(Texts.ERROR_ONLY_MP3, user_lang))
            return

        # FIRST: Add file to cache immediately (before any async validation)
        # Get file name from message
        file_id = get_file_id(message)
        if message.audio:
            file_name = message.audio.file_name or f"audio_{file_id[:8]}.mp3"
        elif message.document:
            file_name = message.document.file_name or f"file_{file_id[:8]}.mp3"
        else:
            file_name = f"file_{file_id[:8]}.mp3"

        # Validate file name format (strict mode - blocks invalid names)
        name_validation = validate_file_name(file_name)

        # Initialize cache for this media group if not exists (before validation check)
        if media_group_id not in media_group_cache:
            media_group_cache[media_group_id] = {
                'files': [],
                'invalid_files': [],  # Collect all invalid files
                'pending_validation': [],
                'user_id': telegram_id,
                'file_type': file_type,
                'artist_producer_name': artist_producer_name,
                'state': state,
                'bot': message.bot,
                'user_lang': user_lang,
                'timestamp': _time.time()
            }

        if not name_validation.is_valid:
            logger.error(f"File name validation failed (media group): {file_name} | errors: {name_validation.errors}")

            # Collect invalid file info instead of showing error immediately
            invalid_file_info = {
                'file_name': file_name,
                'errors': name_validation.errors
            }

            # Add to invalid files list if not already there
            if not any(f['file_name'] == file_name for f in media_group_cache[media_group_id]['invalid_files']):
                media_group_cache[media_group_id]['invalid_files'].append(invalid_file_info)
                logger.warning(f"Added invalid file to list. Total invalid: {len(media_group_cache[media_group_id]['invalid_files'])}")

            # Don't return - continue to check if we should start processing
            # The error will be shown after all files are collected

        file_info = {
            'message_id': message.message_id,
            'chat_id': message.chat.id,
            'file_id': file_id,
            'file_name': file_name,
            'timestamp': asyncio.get_event_loop().time()
        }

        # MEMORY FIX #15: Evict old entries before adding new ones
        if len(media_group_cache) > _media_group_cache_max_size // 2:
            _evict_media_group_cache()

        # Only add VALID files to the files list (invalid files already tracked separately)
        if not name_validation.is_valid:
            # Invalid file - don't add to files list, just continue to trigger processing
            logger.warning(f"Skipping invalid file from files list: {file_name}")
        else:
            # Add valid file to cache immediately
            if not any(f['file_id'] == file_info['file_id'] for f in media_group_cache[media_group_id]['files']):
                media_group_cache[media_group_id]['files'].append(file_info)
                logger.debug(f"Added file to cache. Total files: {len(media_group_cache[media_group_id]['files'])}")
            else:
                logger.warning(f"File {file_info['file_id']} already in cache")
                return

        # Check if this media group is already being processed by another handler
        if media_group_cache[media_group_id].get('processing', False):
            logger.warning(f"Media group {media_group_id} is already being processed, file added to cache")
            return

        # Mark as processing to prevent duplicate processing
        media_group_cache[media_group_id]['processing'] = True
        logger.debug(f"Marked media group {media_group_id} as processing")
        
        # Send loading message
        loading_message = await message.bot.send_message(
            message.chat.id,
            "🔄 Файлы загружаются.." if user['lang'] == 'ru' else "🔄 Files are loading.."
        )
        logger.debug(f"Loading message sent")
        
        # Store loading message in cache for later replacement
        media_group_cache[media_group_id]['loading_message'] = loading_message
        
        # Wait to collect all files from the media group
        # Use dynamic waiting: wait until no new files arrive for 0.5 seconds
        logger.debug(f"Waiting to collect all files from media group...")

        max_wait_time = 5  # Maximum wait time in seconds
        check_interval = 0.3  # Check every 0.3 seconds
        stable_count = 0  # How many checks with same file count
        # Count both valid and invalid files for stability check
        last_file_count = len(media_group_cache[media_group_id]['files']) + len(media_group_cache[media_group_id].get('invalid_files', []))
        total_wait = 0

        while total_wait < max_wait_time:
            await asyncio.sleep(check_interval)
            total_wait += check_interval

            # Count both valid and invalid files
            current_count = len(media_group_cache[media_group_id]['files']) + len(media_group_cache[media_group_id].get('invalid_files', []))
            if current_count == last_file_count:
                stable_count += 1
                # If file count stable for 2 checks (0.6 sec), assume all files received
                if stable_count >= 2:
                    logger.debug(f"File count stable at {current_count} (valid + invalid), proceeding...")
                    break
            else:
                stable_count = 0
                last_file_count = current_count
                logger.debug(f"New file arrived, count now: {current_count} (valid + invalid)")

        logger.debug(f"Total wait time: {total_wait:.1f}s, collected {last_file_count} files")

        # Process the collected files
        cache_data = media_group_cache[media_group_id]
        files = cache_data['files']
        invalid_files = cache_data.get('invalid_files', [])
        lang = user_lang

        logger.debug(f"Total files: {len(files)} valid, {len(invalid_files)} invalid")

        # If ALL files are invalid - show error and return
        if invalid_files and not files:
            logger.error(f"All {len(invalid_files)} files have invalid names")

            # Delete loading message
            try:
                if loading_message:
                    await loading_message.delete()
            except Exception:
                pass

            # Build combined error message
            error_parts = []
            for invalid_file in invalid_files:
                file_name = invalid_file['file_name']
                errors = invalid_file['errors']
                error_messages = []
                for error in errors:
                    if error == 'missing_bpm':
                        error_messages.append(Texts.FILE_NAME_MISSING_BPM.get(lang, Texts.FILE_NAME_MISSING_BPM['ru']))
                    elif error == 'missing_mention':
                        error_messages.append(Texts.FILE_NAME_MISSING_MENTION.get(lang, Texts.FILE_NAME_MISSING_MENTION['ru']))
                    elif error == 'missing_name':
                        error_messages.append(Texts.FILE_NAME_MISSING_NAME.get(lang, Texts.FILE_NAME_MISSING_NAME['ru']))
                errors_text = ", ".join(error_messages)
                error_parts.append(f"<code>{html_escape(file_name)}</code>\n   └ {errors_text}")

            if lang == 'ru':
                header = f"❌ <b>Найдено {len(invalid_files)} файл(ов) с неверными названиями:</b>\n\n"
                footer = "\n\n📝 Исправьте названия и отправьте файлы снова."
            else:
                header = f"❌ <b>Found {len(invalid_files)} file(s) with invalid names:</b>\n\n"
                footer = "\n\n📝 Fix the names and send the files again."

            combined_error = header + "\n\n".join(error_parts) + footer
            await message.answer(combined_error, parse_mode='HTML', reply_markup=dismiss_keyboard(lang))

            # Clean up cache and return
            if media_group_id in media_group_cache:
                del media_group_cache[media_group_id]
            return

        if not files:
            logger.warning(f"No files found in media group {media_group_id}")
            # Delete loading message
            try:
                if loading_message:
                    await loading_message.delete()
            except Exception:
                pass
            return

        # Store invalid_files info in cache for showing after processing valid files
        cache_data['invalid_files_to_report'] = invalid_files if invalid_files else []

        logger.debug(f"Processing {len(files)} valid files from media group {media_group_id}")
        
        # Create session for batch processing
        session = {
            'user_id': user['telegram_id'],
            'file_type': file_type,
            'artist_producer_name': artist_producer_name,
            'files': files,
            'progress_message': loading_message,  # Use the loading message from media group
            'started_at': asyncio.get_event_loop().time(),
            'processing': False,
            'media_group_id': media_group_id
        }
        
        # Process the album using the existing batch processing logic
        # process_file_batch will handle showing the final status
        try:
            await process_file_batch(message.bot, session, user, state)
            logger.debug(f"Media group album processed successfully")

            # After processing valid files, show error for invalid files (if any)
            invalid_files_to_report = cache_data.get('invalid_files_to_report', [])
            if invalid_files_to_report:
                logger.warning(f"Reporting {len(invalid_files_to_report)} invalid files after processing")

                # Build error message for skipped invalid files
                error_parts = []
                for invalid_file in invalid_files_to_report:
                    file_name = invalid_file['file_name']
                    errors = invalid_file['errors']
                    error_messages = []
                    for error in errors:
                        if error == 'missing_bpm':
                            error_messages.append(Texts.FILE_NAME_MISSING_BPM.get(lang, Texts.FILE_NAME_MISSING_BPM['ru']))
                        elif error == 'missing_mention':
                            error_messages.append(Texts.FILE_NAME_MISSING_MENTION.get(lang, Texts.FILE_NAME_MISSING_MENTION['ru']))
                        elif error == 'missing_name':
                            error_messages.append(Texts.FILE_NAME_MISSING_NAME.get(lang, Texts.FILE_NAME_MISSING_NAME['ru']))
                    errors_text = ", ".join(error_messages)
                    error_parts.append(f"<code>{html_escape(file_name)}</code>\n   └ {errors_text}")

                if lang == 'ru':
                    header = f"⚠️ <b>Пропущено {len(invalid_files_to_report)} файл(ов) с неверными названиями:</b>\n\n"
                    footer = "\n\n📝 Исправьте названия и отправьте эти файлы снова."
                else:
                    header = f"⚠️ <b>Skipped {len(invalid_files_to_report)} file(s) with invalid names:</b>\n\n"
                    footer = "\n\n📝 Fix the names and send these files again."

                combined_error = header + "\n\n".join(error_parts) + footer
                await message.answer(combined_error, parse_mode='HTML', reply_markup=dismiss_keyboard(lang))

        except Exception as e:
            logger.error(f"ERROR processing media group album: {e}")
            import traceback
            traceback.print_exc()
            # Send simple fallback message
            try:
                await message.bot.send_message(
                    message.chat.id,
                    f"🎧 {len(files)} файл отправлен успешно!" if user['lang'] == 'ru' else f"🎧 {len(files)} file sent successfully!"
                )
            except Exception as e:
                logger.debug(f"Failed to send success message: {e}")
                pass

        # Clean up cache
        if media_group_id in media_group_cache:
            del media_group_cache[media_group_id]
            logger.debug(f"Cleaned up cache for media group {media_group_id}")
        
        return
        
    except Exception as e:
        logger.error(f"ERROR in process_media_group_album: {e}")
        import traceback
        traceback.print_exc()
        # Safe access to user lang
        error_msg_ru = "❌ Ошибка при обработке альбома. Попробуйте позже."
        error_msg_en = "❌ Error processing album. Please try again later."
        try:
            lang = user.get('lang', 'ru') if hasattr(user, 'get') else 'ru'
            error_msg = error_msg_ru if lang == 'ru' else error_msg_en
        except Exception:
            # BARE EXCEPT FIX #8: Fallback to English on lang access error
            error_msg = error_msg_en
        await message.answer(error_msg)
        await state.clear()


async def show_final_status(bot: Bot, session: dict, user: dict, updated_user: dict, file_count: int, user_limits: dict = None, recipient_id: int = None, recipient_type: str = None, artist_category: str = None, current_page: int = 1):
    """Show final status message with updated limits"""
    try:
        # Create final status message
        if file_count == 1:
            status_text = f"🎵 {file_count} файл отправлен." if user['lang'] == 'ru' else f"🎵 {file_count} file sent."
        else:
            status_text = f"🎵 {file_count} файлов отправлено." if user['lang'] == 'ru' else f"🎵 {file_count} files sent."
        
        # Add limits information - use user_limits if available, otherwise fallback to updated_user
        if user_limits:
            beats_limit = user_limits.get('beats_limit', 0)
            loops_limit = user_limits.get('loops_limit', 0)

            # Use bits_used/loops_used if available, otherwise calculate from beats_left
            if 'bits_used' in user_limits:
                beats_used = user_limits.get('bits_used', 0)
            else:
                beats_left = user_limits.get('beats_left', 0)
                beats_used = beats_limit - beats_left

            if 'loops_used' in user_limits:
                loops_used = user_limits.get('loops_used', 0)
            else:
                loops_left = user_limits.get('loops_left', 0)
                loops_used = loops_limit - loops_left

            # Debug logging
            logger.info(f"📊 Using user_limits:")
            logger.info(f"  - beats_used: {beats_used}, beats_limit: {beats_limit}")
            logger.info(f"  - loops_used: {loops_used}, loops_limit: {loops_limit}")
            logger.info(f"  - Full user_limits: {user_limits}")
        else:
            beats_limit = updated_user.get('beats_limit', 0)
            loops_limit = updated_user.get('loops_limit', 0)

            # Use bits_used/loops_used if available, otherwise calculate from beats_left
            if 'bits_used' in updated_user:
                beats_used = updated_user.get('bits_used', 0)
            else:
                beats_left = updated_user.get('beats_left', 0)
                beats_used = beats_limit - beats_left

            if 'loops_used' in updated_user:
                loops_used = updated_user.get('loops_used', 0)
            else:
                loops_left = updated_user.get('loops_left', 0)
                loops_used = loops_limit - loops_left

            # Debug logging
            logger.info(f"📊 Using updated_user:")
            logger.info(f"  - beats_used: {beats_used}, beats_limit: {beats_limit}")
            logger.info(f"  - loops_used: {loops_used}, loops_limit: {loops_limit}")

        # Format limits with ♾️ for UNLIMITED subscription
        subscription_id = updated_user.get('subscription_id') or user.get('subscription_id', 1)
        if subscription_id == 4:  # UNLIMITED
            beats_display = f"{beats_used} / ♾️"
            loops_display = f"{loops_used} / ♾️"
        else:
            beats_display = f"{beats_used} / {beats_limit}"
            loops_display = f"{loops_used} / {loops_limit}"

        if user['lang'] == 'ru':
            status_text += f"""

📊 Текущий лимит:
- Биты: {beats_display}
- Лупы: {loops_display}"""
        else:
            status_text += f"""

📊 Current limit:
- Beats: {beats_display}
- Loops: {loops_display}"""
        
        # Create keyboard with action buttons
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

        # Create callback data for "Send More" button
        # If recipient info is available, redirect to same artist/producer
        # Include navigation context (category, page) for proper back navigation
        logger.debug(f"show_final_status: recipient_id={recipient_id}, recipient_type={recipient_type}, file_type={session['file_type']}")
        logger.debug(f"show_final_status: Navigation context - artist_category={artist_category}, current_page={current_page}")
        if recipient_id and recipient_type:
            # Include file_type and navigation context in callback_data
            # Format: send_more_to_artist_13_beats_UNDERGROUND_1 or send_more_to_producer_23_loops__1
            category_part = artist_category if artist_category else ""
            send_more_callback = f"send_more_to_{recipient_type}_{recipient_id}_{session['file_type']}_{category_part}_{current_page}"
            logger.debug(f"Using direct redirect callback: {send_more_callback}")
        else:
            # Fallback to file type selection if no recipient info
            send_more_callback = f"send_more_{session['file_type']}"
            logger.warning(f"Using fallback callback: {send_more_callback}")

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📤 Отправить ещё" if user['lang'] == 'ru' else "📤 Send More",
                    callback_data=send_more_callback
                )
            ],
            [
                InlineKeyboardButton(
                    text="◀️ Назад" if user['lang'] == 'ru' else "◀️ Back",
                    callback_data="back_to_artist_producer_selection"
                ),
                InlineKeyboardButton(
                    text="🏠 Главное меню" if user['lang'] == 'ru' else "🏠 Main Menu",
                    callback_data="main_menu"
                )
            ]
        ])
        
        # Delete progress message if exists
        if session.get('progress_message'):
            try:
                await bot.delete_message(session['user_id'], session['progress_message'].message_id)
                logger.info(f"🗑️ Progress message deleted")
            except Exception as del_error:
                logger.debug(f"Failed to delete progress message: {del_error}")
                pass
            # Clear progress_message after deletion
            session['progress_message'] = None

        # Send new message with photo
        try:
            from aiogram.types import FSInputFile

            # Determine what to send: file_id or local file
            if photo_cache.MAIN_MENU_FILE_ID:
                photo_to_send = photo_cache.MAIN_MENU_FILE_ID
            else:
                # Use FSInputFile for local file path
                photo_to_send = FSInputFile(photo_cache.MAIN_MENU_PHOTO)

            await bot.send_photo(
                chat_id=session['user_id'],
                photo=photo_to_send,
                caption=status_text,
                reply_markup=keyboard
            )
            logger.debug(f"Final status message with photo sent")
        except Exception as photo_error:
            # Fallback to text message if photo fails
            logger.warning(f"Photo send failed: {photo_error}, sending text message")
            await bot.send_message(
                session['user_id'],
                status_text,
                reply_markup=keyboard
            )
            logger.debug(f"Final status text message sent")
        
    except Exception as e:
        logger.error(f"Error in show_final_status: {e}")
        import traceback
        traceback.print_exc()
        # Send simple fallback message with photo
        try:
            from aiogram.types import FSInputFile
            fallback_text = f"🎧 {file_count} файл отправлен успешно!" if user['lang'] == 'ru' else f"🎧 {file_count} file sent successfully!"
            try:
                # Determine what to send: file_id or local file
                if photo_cache.MAIN_MENU_FILE_ID:
                    photo_to_send = photo_cache.MAIN_MENU_FILE_ID
                else:
                    photo_to_send = FSInputFile(photo_cache.MAIN_MENU_PHOTO)
                await bot.send_photo(
                    chat_id=session['user_id'],
                    photo=photo_to_send,
                    caption=fallback_text
                )
            except Exception:
                # BARE EXCEPT FIX #8: If photo fails, send text message
                await bot.send_message(
                    session['user_id'],
                    fallback_text
                )
        except Exception as e:
            logger.error(f"Failed to send fallback message: {e}")
            pass



@router.callback_query(F.data == "dismiss_message")
async def dismiss_message(callback: CallbackQuery):
    """Handle OK button to dismiss/delete validation error message"""
    try:
        await callback.message.delete()
    except Exception as e:
        logger.debug(f"Could not delete message: {e}")
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("retry_send_"))
async def retry_send(callback: CallbackQuery, state: FSMContext):
    """Handle retry send button - return to file upload with same artist/producer"""
    parts = callback.data.split("_")
    file_type = parts[2]  # 'beats' or 'loops'
    selected_id = int(parts[3]) if len(parts) > 3 else None

    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    if selected_id:
        # User has already selected an artist/producer - restore the state and show instruction
        if file_type == 'beats':
            # Get artist info
            query = "SELECT id, name FROM artists WHERE id = $1"
            artist = await db.fetchrow(query, selected_id)

            if not artist:
                await safe_answer_callback(callback, "❌ Артист не найден!")
                return

            # Restore state with artist selection
            await state.set_state(SendFileForm.file)
            await state.update_data(
                artist_producer_name=artist['name'],
                selected_type='artist',
                selected_id=selected_id,
                recipient_id=selected_id,
                recipient_type='artist',
                file_type='beats'
            )

            # Show instruction message
            text = f"📤 Отправьте MP3 файл(ы) для артиста {artist['name']}" if user['lang'] == 'ru' else f"📤 Send MP3 file(s) for artist {artist['name']}"
        else:
            # Get producer info
            query = "SELECT id, name FROM producers WHERE id = $1"
            producer = await db.fetchrow(query, selected_id)

            if not producer:
                await safe_answer_callback(callback, "❌ Продюсер не найден!")
                return

            # Restore state with producer selection
            await state.set_state(SendFileForm.file)
            await state.update_data(
                artist_producer_name=producer['name'],
                selected_type='producer',
                selected_id=selected_id,
                recipient_id=selected_id,
                recipient_type='producer',
                file_type='loops'
            )

            # Show instruction message
            text = f"📤 Отправьте MP3 файл(ы) для продюсера {producer['name']}" if user['lang'] == 'ru' else f"📤 Send MP3 file(s) for producer {producer['name']}"

        # Create keyboard with back button
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [main_menu_button(user['lang'])]
        ])

        await safe_edit_message(callback.message, text, keyboard)
        await safe_answer_callback(callback)
    else:
        # No artist/producer selected - show selection menu
        await state.clear()
        await state.set_state(SendFileForm.select_type)

        # Show artist/producer selection menu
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

        await safe_edit_message(callback.message, new_text, keyboard)
        await safe_answer_callback(callback)


# Back navigation handlers moved to src/handlers/user/back_navigation.py
# Pagination handlers moved to src/handlers/user/pagination.py


# Old media group handler removed - replaced with new upload session logic


# Out-of-context media groups are now ignored


@router.message(F.media_group_id, SendFileForm.file)
async def handle_media_group_in_upload_state(message: Message, state: FSMContext):
    """Handle media group files when user is in upload state"""
    try:
        logger.debug(f"handle_media_group_in_upload_state called for message {message.message_id}, media_group_id: {message.media_group_id}")
        logger.debug(f"Current state: {await state.get_state()}")
        logger.debug(f"Message type: audio={message.audio is not None}, document={message.document is not None}")
        
        # Check if this is a media group with MP3 files
        if message.media_group_id and is_valid_mp3_file(message):
            logger.debug(f"Media group with MP3 detected in upload state, processing as album")
            
            # Process the media group album directly
            await process_media_group_album(message, state)
            return
        
        # For other media types, inform user
        await message.answer("❌ Неподдерживаемый тип файла в медиа-группе. Отправляйте только MP3 файлы.")
        
    except Exception as e:
        logger.info(f"Error in handle_media_group_in_upload_state: {e}")
        import traceback
        traceback.print_exc()
        await message.answer("❌ Ошибка при обработке медиа-группы. Попробуйте позже.")


@router.message(F.media_group_id, F.audio | F.document)
async def handle_media_group_any_state(message: Message, state: FSMContext):
    """Handle media group files - only in upload context"""
    try:
        logger.debug(f"handle_media_group_any_state called for message {message.message_id}, media_group_id: {message.media_group_id}")
        current_state = await state.get_state()
        logger.debug(f"Current state: {current_state}")
        logger.debug(f"Message type: audio={message.audio is not None}, document={message.document is not None}")

        # Skip if this is an A&R Admin upload state - let ar_management handle it
        if current_state and 'ARAdminStates' in str(current_state):
            logger.info(f"🔄 AR Admin state detected, skipping to let ar_management handle it")
            return

        # Get state data to check if user is in upload context
        data = await state.get_data()
        file_type = data.get('file_type')

        # Only process if user is in upload context
        if current_state != SendFileForm.file or not file_type:
            logger.warning(f"User not in upload context (state={current_state}, file_type={file_type}), ignoring media group")
            # Silently ignore files sent outside of upload context
            return

        # Check if this is a media group with MP3 files
        if message.media_group_id and is_valid_mp3_file(message):
            logger.debug(f"Media group with MP3 detected in upload context, processing as album")
            await process_media_group_album(message, state)
            return

        # For other media types, inform user
        await message.answer("❌ Неподдерживаемый тип файла в медиа-группе. Отправляйте только MP3 файлы." if data.get('lang', 'ru') == 'ru' else "❌ Unsupported file type in media group. Send only MP3 files.")

    except Exception as e:
        logger.info(f"Error in handle_media_group_any_state: {e}")
        import traceback
        traceback.print_exc()


# Album handlers removed - out-of-context uploads are now ignored


# Send more handlers moved to src/handlers/user/send_more.py


# Settings handlers moved to src/handlers/user/settings.py


# ==================== FAVORITES HANDLERS ====================
# Favorites handlers moved to src/handlers/user/favorites.py


# Handler removed - no more "send now" button


