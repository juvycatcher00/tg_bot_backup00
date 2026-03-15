import asyncio
import logging
from aiogram.types import Message, CallbackQuery
from aiogram.exceptions import TelegramBadRequest
from security_validator import SecurityValidator

logger = logging.getLogger(__name__)

async def safe_validate_message(message: Message, input_type: str = "text") -> dict:
    """
    Безопасная валидация сообщения пользователя

    Args:
        message: Сообщение от пользователя
        input_type: Тип ввода (text, telegram_id, nickname)

    Returns:
        Dict с результатом валидации
    """
    if not message.text:
        return {
            'valid': False,
            'error': 'Пустое сообщение',
            'sanitized': ''
        }

    # Используем SecurityValidator для валидации
    text = message.text.strip()

    if input_type == "telegram_id":
        is_valid, error, telegram_id = SecurityValidator.validate_telegram_id(text)
        return {
            'is_valid': is_valid,
            'sanitized_text': str(telegram_id) if telegram_id else text,
            'error': error if not is_valid else None,
            'issues': [error] if not is_valid else []
        }
    elif input_type == "nickname":
        is_valid, error = SecurityValidator.validate_nickname(text)
        sanitized = SecurityValidator.sanitize_input(text) if is_valid else text
        return {
            'is_valid': is_valid,
            'sanitized_text': sanitized,
            'error': error if not is_valid else None,
            'issues': [error] if not is_valid else []
        }
    else:
        # Для обычного текста
        is_valid, error = SecurityValidator.validate_message_content(text)
        sanitized = SecurityValidator.sanitize_input(text)
        return {
            'is_valid': is_valid,
            'sanitized_text': sanitized,
            'error': error if not is_valid else None,
            'issues': [error] if not is_valid else []
        }

async def safe_send_message(message_or_callback, text: str, reply_markup=None, bot=None):
    """
    Safely send a message (with callback, message, or user_id) with error handling
    """
    import time
    start_time = time.time()
    message_sent = False  # Флаг для отслеживания отправки сообщения

    try:
        logger.debug(f"[SAFE_SEND] Start - type: {type(message_or_callback).__name__}")

        # Check if it's an integer (user_id)
        if isinstance(message_or_callback, int):
            if not bot:
                raise ValueError("Bot instance required when sending message by user_id")
            logger.debug(f"[SAFE_SEND] Sending via bot.send_message (user_id={message_or_callback})")
            before_api = time.time()
            await bot.send_message(message_or_callback, text, reply_markup=reply_markup)
            logger.info(f"[SAFE_SEND] bot.send_message took {(time.time() - before_api)*1000:.0f}ms")
            message_sent = True
            return

        # Check if it's a CallbackQuery or Message
        if hasattr(message_or_callback, 'message'):
            # It's a CallbackQuery
            callback = message_or_callback
            if callback.message.text:
                # It's a text message, try to edit
                logger.debug(f"[SAFE_SEND] Editing text message")
                before_api = time.time()
                await callback.message.edit_text(text, reply_markup=reply_markup)
                logger.info(f"[SAFE_SEND] edit_text took {(time.time() - before_api)*1000:.0f}ms")
                message_sent = True
            else:
                # It's media message, try to edit caption
                try:
                    logger.debug(f"[SAFE_SEND] Editing caption")
                    before_api = time.time()
                    await callback.message.edit_caption(caption=text, reply_markup=reply_markup)
                    logger.info(f"[SAFE_SEND] edit_caption took {(time.time() - before_api)*1000:.0f}ms")
                    message_sent = True
                except TelegramBadRequest:
                    # If editing caption fails, send new message
                    logger.debug(f"[SAFE_SEND] Caption edit failed, sending new message")
                    before_api = time.time()
                    if bot:
                        await bot.send_message(callback.message.chat.id, text, reply_markup=reply_markup)
                    else:
                        await callback.message.answer(text, reply_markup=reply_markup)
                    logger.info(f"[SAFE_SEND] New message took {(time.time() - before_api)*1000:.0f}ms")
                    message_sent = True
        else:
            # It's a Message, just send new message
            logger.debug(f"[SAFE_SEND] Sending via message.answer (Message type)")
            before_api = time.time()
            if bot:
                await bot.send_message(message_or_callback.chat.id, text, reply_markup=reply_markup)
            else:
                await message_or_callback.answer(text, reply_markup=reply_markup)
            logger.info(f"[SAFE_SEND] message.answer took {(time.time() - before_api)*1000:.0f}ms")
            message_sent = True

    except TelegramBadRequest as e:
        if "message is not modified" in str(e):
            # Message content is the same, just return
            pass
        elif not message_sent:  # Только если сообщение еще не было отправлено
            # Send new message if editing fails
            if isinstance(message_or_callback, int):
                # User ID
                if bot:
                    await bot.send_message(message_or_callback, text, reply_markup=reply_markup)
                else:
                    raise ValueError("Bot instance required when sending message by user_id")
            elif hasattr(message_or_callback, 'message'):
                # CallbackQuery
                if bot:
                    await bot.send_message(message_or_callback.message.chat.id, text, reply_markup=reply_markup)
                else:
                    await message_or_callback.message.answer(text, reply_markup=reply_markup)
            else:
                # Message
                if bot:
                    await bot.send_message(message_or_callback.chat.id, text, reply_markup=reply_markup)
                else:
                    await message_or_callback.answer(text, reply_markup=reply_markup)
    except Exception as e:
        if not message_sent:  # Только если сообщение еще не было отправлено
            logger.error(f"Error in safe_send_message, trying fallback: {e}")
            # Fallback to regular message sending
            try:
                before_fallback = time.time()
                if isinstance(message_or_callback, int):
                    # User ID - require bot instance
                    if bot:
                        await bot.send_message(message_or_callback, text, reply_markup=reply_markup)
                    else:
                        raise ValueError(f"Bot instance required when sending message by user_id: {e}")
                elif hasattr(message_or_callback, 'message'):
                    # CallbackQuery
                    if bot:
                        await bot.send_message(message_or_callback.message.chat.id, text, reply_markup=reply_markup)
                    else:
                        await message_or_callback.message.answer(text, reply_markup=reply_markup)
                else:
                    # Message
                    if bot:
                        await bot.send_message(message_or_callback.chat.id, text, reply_markup=reply_markup)
                    else:
                        await message_or_callback.answer(text, reply_markup=reply_markup)
                logger.info(f"[SAFE_SEND] Fallback took {(time.time() - before_fallback)*1000:.0f}ms")
            except Exception as fallback_error:
                logger.error(f"Failed to send message even with fallback: {fallback_error}")
        else:
            logger.error(f"Error occurred after message was sent: {e}")
    finally:
        logger.info(f"[SAFE_SEND] Total time: {(time.time() - start_time)*1000:.0f}ms")

def format_price(price, lang: str = 'ru') -> str:
    """
    Format price correctly, handling decimal.Decimal objects
    
    Args:
        price: Price value (can be string, int, float, or decimal.Decimal)
        lang: Language code ('ru' or 'en')
    
    Returns:
        Formatted price string with currency symbol
    """
    try:
        # Handle decimal.Decimal objects
        if hasattr(price, 'as_tuple'):  # Check if it's a Decimal
            price_num = float(price)
        else:
            # Try to convert to float
            price_str = str(price)
            # Remove currency symbols if present
            import re
            numbers = re.findall(r'\d+(?:\.\d+)?', price_str)
            if numbers:
                price_num = float(numbers[0])
            else:
                # If no numbers found, return original
                return str(price)
        
        # Format with currency symbol
        if lang == 'ru':
            return f"{price_num:.0f}₽"
        else:
            return f"${price_num:.0f}"
            
    except (ValueError, TypeError):
        # If conversion fails, return original string
        return str(price)


async def safe_edit_message(message, text: str, reply_markup=None, parse_mode='HTML'):
    """
    Safely edit message with error handling for "message is not modified"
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
        if "message is not modified" in str(e):
            # Message content is the same, just return success
            return True
        else:
            # Re-raise other Telegram errors
            raise
    except Exception as e:
        # Log other errors but don't crash
        logger.error(f"Error editing message: {e}")
        return False


async def safe_delete_message(message):
    """Safely delete a message"""
    try:
        if hasattr(message, 'message'):
            # It's a CallbackQuery
            await message.message.delete()
        else:
            # It's a Message
            await message.delete()
        return True
    except TelegramBadRequest as e:
        if "message to delete not found" in str(e).lower():
            return True  # Message was already deleted
        else:
            logger.error(f"Error deleting message: {e}")
            return False
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
        return False


async def delete_previous_messages(chat_id, bot, message_ids: list):
    """Delete multiple messages by their IDs"""
    for message_id in message_ids:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except TelegramBadRequest:
            pass  # Message might already be deleted
        except Exception as e:
            logger.error(f"Error deleting message {message_id}: {e}")


class MessageTracker:
    """Track user messages for cleanup"""
    user_messages = {}
    
    @classmethod
    def add_message(cls, user_id: int, message_id: int):
        """Add message to tracking"""
        if user_id not in cls.user_messages:
            cls.user_messages[user_id] = []
        cls.user_messages[user_id].append(message_id)
        
        # Keep only last 10 messages per user to avoid memory bloat
        if len(cls.user_messages[user_id]) > 10:
            cls.user_messages[user_id] = cls.user_messages[user_id][-10:]
    
    @classmethod
    def get_messages(cls, user_id: int) -> list:
        """Get tracked messages for user"""
        return cls.user_messages.get(user_id, [])
    
    @classmethod
    async def cleanup_user_messages(cls, user_id: int, bot, chat_id: int, keep_last: int = 1):
        """Clean up user messages, keeping only the last N messages"""
        messages = cls.get_messages(user_id)
        if len(messages) > keep_last:
            to_delete = messages[:-keep_last] if keep_last > 0 else messages
            await delete_previous_messages(chat_id, bot, to_delete)
            cls.user_messages[user_id] = messages[-keep_last:] if keep_last > 0 else []


def is_user_partner(user: dict) -> bool:
    """
    Safely check if user is a partner.
    Handles various data types for partner_payment_split (str, int, float, Decimal).

    Args:
        user: User dictionary from database

    Returns:
        True if user is a partner, False otherwise
    """
    if not user:
        return False

    if user.get('role') == 'partner':
        return True

    partner_split = user.get('partner_payment_split')
    if partner_split is None:
        return False

    try:
        return float(partner_split) > 0
    except (ValueError, TypeError):
        return False
