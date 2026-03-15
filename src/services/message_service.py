"""
Сервис для безопасной работы с сообщениями Telegram
Обеспечивает единообразную обработку ошибок и логику отправки/редактирования
"""

import asyncio
from typing import Union, Optional
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
import logging

logger = logging.getLogger(__name__)


class MessageService:
    """Сервис для безопасной работы с сообщениями"""
    
    async def safe_send_message(
        self, 
        target: Union[Message, CallbackQuery], 
        text: str, 
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        parse_mode: str = None
    ) -> bool:
        """
        Безопасная отправка сообщения с обработкой ошибок
        
        Args:
            target: Message или CallbackQuery
            text: Текст сообщения
            reply_markup: Клавиатура
            parse_mode: Режим парсинга (HTML, Markdown)
            
        Returns:
            bool: True если сообщение отправлено успешно
        """
        try:
            if hasattr(target, 'message'):
                # Это CallbackQuery
                await target.message.answer(
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode
                )
            else:
                # Это Message
                await target.answer(
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode
                )
            return True
            
        except TelegramRetryAfter as e:
            logger.warning(f"Rate limit exceeded, waiting {e.retry_after} seconds")
            await asyncio.sleep(e.retry_after)
            return await self.safe_send_message(target, text, reply_markup, parse_mode)
            
        except TelegramBadRequest as e:
            logger.error(f"Telegram error when sending message: {e}")
            return False
            
        except Exception as e:
            logger.error(f"Unexpected error when sending message: {e}")
            return False
    
    async def safe_edit_message(
        self,
        message: Message,
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None,
        parse_mode: str = None
    ) -> bool:
        """
        Безопасное редактирование сообщения с обработкой ошибок
        
        Args:
            message: Сообщение для редактирования
            text: Новый текст
            reply_markup: Новая клавиатура
            parse_mode: Режим парсинга
            
        Returns:
            bool: True если сообщение отредактировано успешно
        """
        try:
            await message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
            return True
            
        except TelegramBadRequest as e:
            if "message is not modified" in str(e).lower():
                # Сообщение не изменилось - это нормально
                return True
            elif "message to edit not found" in str(e).lower():
                logger.warning("Message to edit not found")
                return False
            else:
                logger.error(f"Telegram error when editing message: {e}")
                return False
                
        except TelegramRetryAfter as e:
            logger.warning(f"Rate limit exceeded, waiting {e.retry_after} seconds")
            await asyncio.sleep(e.retry_after)
            return await self.safe_edit_message(message, text, reply_markup, parse_mode)
            
        except Exception as e:
            logger.error(f"Unexpected error when editing message: {e}")
            return False
    
    async def safe_delete_message(self, target: Union[Message, CallbackQuery]) -> bool:
        """
        Безопасное удаление сообщения
        
        Args:
            target: Message или CallbackQuery
            
        Returns:
            bool: True если сообщение удалено успешно
        """
        try:
            if hasattr(target, 'message'):
                # Это CallbackQuery
                await target.message.delete()
            else:
                # Это Message
                await target.delete()
            return True
            
        except TelegramBadRequest as e:
            if "message to delete not found" in str(e).lower():
                # Сообщение уже удалено - это нормально
                return True
            else:
                logger.error(f"Telegram error when deleting message: {e}")
                return False
                
        except Exception as e:
            logger.error(f"Unexpected error when deleting message: {e}")
            return False
    
    async def safe_answer_callback(
        self, 
        callback: CallbackQuery, 
        text: str = None,
        show_alert: bool = False
    ) -> bool:
        """
        Безопасный ответ на callback query
        
        Args:
            callback: CallbackQuery
            text: Текст уведомления
            show_alert: Показать как алерт
            
        Returns:
            bool: True если ответ отправлен успешно
        """
        try:
            await callback.answer(text=text, show_alert=show_alert)
            return True
            
        except TelegramBadRequest as e:
            if "query is too old" in str(e).lower():
                # Запрос устарел - игнорируем
                return True
            else:
                logger.error(f"Telegram error when answering callback: {e}")
                return False
                
        except Exception as e:
            logger.error(f"Unexpected error when answering callback: {e}")
            return False
    
    async def send_notification(
        self,
        bot,
        chat_id: int,
        text: str,
        reply_markup: Optional[InlineKeyboardMarkup] = None
    ) -> bool:
        """
        Отправка уведомления пользователю
        
        Args:
            bot: Экземпляр бота
            chat_id: ID чата
            text: Текст уведомления
            reply_markup: Клавиатура
            
        Returns:
            bool: True если уведомление отправлено успешно
        """
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=text,
                reply_markup=reply_markup
            )
            return True
            
        except TelegramBadRequest as e:
            if "chat not found" in str(e).lower():
                logger.warning(f"Chat {chat_id} not found")
                return False
            elif "bot was blocked" in str(e).lower():
                logger.warning(f"Bot was blocked by user {chat_id}")
                return False
            else:
                logger.error(f"Telegram error when sending notification: {e}")
                return False
                
        except Exception as e:
            logger.error(f"Unexpected error when sending notification: {e}")
            return False
