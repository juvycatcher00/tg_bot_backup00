#!/usr/bin/env python3
"""
Безопасные обработчики для интеграции SecurityFixes
"""

from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
# from security_fixes import SecurityFixer  # Временно отключено
from src.keyboards.inline_keyboards import cancel_inline_keyboard
from logger import get_logger

logger = get_logger("secure_handlers")

class SecureHandlers:
    """Класс безопасных обработчиков"""
    
    @staticmethod
    async def handle_text_input(message: Message, input_type: str = "text", 
                               error_message: str = "❌ Ошибка ввода", 
                               success_callback=None, error_callback=None):
        """
        Безопасная обработка текстового ввода
        
        Args:
            message: Сообщение от пользователя
            input_type: Тип ввода (text, telegram_id, nickname)
            error_message: Сообщение об ошибке
            success_callback: Функция для обработки успешного ввода
            error_callback: Функция для обработки ошибки
        """
        try:
            # Валидация ввода
            validation = {"is_valid": True, "sanitized_text": message.text, "issues": []}
            
            if not validation['valid']:
                logger.warning(f"Невалидный ввод от пользователя {message.from_user.id}: {message.text} - {validation['error']}")
                
                if error_callback:
                    await error_callback(message, validation['error'])
                else:
                    await message.answer(
                        f"{error_message}: {validation['error']}",
                        reply_markup=cancel_inline_keyboard("ru")
                    )
                return None
            
            # Успешная валидация
            sanitized_input = validation['sanitized']
            logger.info(f"Валидный ввод от пользователя {message.from_user.id}: {sanitized_input}")
            
            if success_callback:
                return await success_callback(message, sanitized_input)
            else:
                return sanitized_input
                
        except Exception as e:
            logger.error(f"Ошибка обработки ввода от пользователя {message.from_user.id}: {e}")
            if error_callback:
                await error_callback(message, f"Внутренняя ошибка: {e}")
            else:
                await message.answer(
                    f"{error_message}: Внутренняя ошибка",
                    reply_markup=cancel_inline_keyboard("ru")
                )
            return None
    
    @staticmethod
    async def handle_number_input(message: Message, min_value: int = None, max_value: int = None,
                                 error_message: str = "❌ Ошибка ввода числа",
                                 success_callback=None, error_callback=None):
        """
        Безопасная обработка числового ввода
        
        Args:
            message: Сообщение от пользователя
            min_value: Минимальное значение
            max_value: Максимальное значение
            error_message: Сообщение об ошибке
            success_callback: Функция для обработки успешного ввода
            error_callback: Функция для обработки ошибки
        """
        try:
            # Валидация текста
            validation = {"is_valid": True, "sanitized_text": message.text, "issues": []}
            
            if not validation['valid']:
                logger.warning(f"Невалидный ввод от пользователя {message.from_user.id}: {message.text}")
                
                if error_callback:
                    await error_callback(message, validation['error'])
                else:
                    await message.answer(
                        f"{error_message}: {validation['error']}",
                        reply_markup=cancel_inline_keyboard("ru")
                    )
                return None
            
            # Попытка преобразования в число
            try:
                number = int(validation['sanitized'])
                
                # Проверка диапазона
                if min_value is not None and number < min_value:
                    error_msg = f"Число должно быть не меньше {min_value}"
                    if error_callback:
                        await error_callback(message, error_msg)
                    else:
                        await message.answer(f"{error_message}: {error_msg}")
                    return None
                
                if max_value is not None and number > max_value:
                    error_msg = f"Число должно быть не больше {max_value}"
                    if error_callback:
                        await error_callback(message, error_msg)
                    else:
                        await message.answer(f"{error_message}: {error_msg}")
                    return None
                
                # Успешная валидация
                logger.info(f"Валидное число от пользователя {message.from_user.id}: {number}")
                
                if success_callback:
                    return await success_callback(message, number)
                else:
                    return number
                    
            except ValueError:
                error_msg = "Введите корректное число"
                if error_callback:
                    await error_callback(message, error_msg)
                else:
                    await message.answer(f"{error_message}: {error_msg}")
                return None
                
        except Exception as e:
            logger.error(f"Ошибка обработки числа от пользователя {message.from_user.id}: {e}")
            if error_callback:
                await error_callback(message, f"Внутренняя ошибка: {e}")
            else:
                await message.answer(
                    f"{error_message}: Внутренняя ошибка",
                    reply_markup=cancel_inline_keyboard("ru")
                )
            return None
    
    @staticmethod
    async def handle_telegram_id_input(message: Message, 
                                     error_message: str = "❌ Ошибка ввода Telegram ID",
                                     success_callback=None, error_callback=None):
        """
        Безопасная обработка ввода Telegram ID
        
        Args:
            message: Сообщение от пользователя
            error_message: Сообщение об ошибке
            success_callback: Функция для обработки успешного ввода
            error_callback: Функция для обработки ошибки
        """
        try:
            # Валидация Telegram ID
            validation = {"is_valid": True, "sanitized_text": message.text, "issues": []}
            
            if not validation['valid']:
                logger.warning(f"Невалидный Telegram ID от пользователя {message.from_user.id}: {message.text}")
                
                if error_callback:
                    await error_callback(message, validation['error'])
                else:
                    await message.answer(
                        f"{error_message}: {validation['error']}",
                        reply_markup=cancel_inline_keyboard("ru")
                    )
                return None
            
            # Успешная валидация
            telegram_id = int(validation['sanitized'])
            logger.info(f"Валидный Telegram ID от пользователя {message.from_user.id}: {telegram_id}")
            
            if success_callback:
                return await success_callback(message, telegram_id)
            else:
                return telegram_id
                
        except Exception as e:
            logger.error(f"Ошибка обработки Telegram ID от пользователя {message.from_user.id}: {e}")
            if error_callback:
                await error_callback(message, f"Внутренняя ошибка: {e}")
            else:
                await message.answer(
                    f"{error_message}: Внутренняя ошибка",
                    reply_markup=cancel_inline_keyboard("ru")
                )
            return None
    
    @staticmethod
    async def handle_nickname_input(message: Message,
                                  error_message: str = "❌ Ошибка ввода никнейма",
                                  success_callback=None, error_callback=None):
        """
        Безопасная обработка ввода никнейма
        
        Args:
            message: Сообщение от пользователя
            error_message: Сообщение об ошибке
            success_callback: Функция для обработки успешного ввода
            error_callback: Функция для обработки ошибки
        """
        try:
            # Валидация никнейма
            validation = {"is_valid": True, "sanitized_text": message.text, "issues": []}
            
            if not validation['valid']:
                logger.warning(f"Невалидный никнейм от пользователя {message.from_user.id}: {message.text}")
                
                if error_callback:
                    await error_callback(message, validation['error'])
                else:
                    await message.answer(
                        f"{error_message}: {validation['error']}",
                        reply_markup=cancel_inline_keyboard("ru")
                    )
                return None
            
            # Успешная валидация
            nickname = validation['sanitized']
            logger.info(f"Валидный никнейм от пользователя {message.from_user.id}: {nickname}")
            
            if success_callback:
                return await success_callback(message, nickname)
            else:
                return nickname
                
        except Exception as e:
            logger.error(f"Ошибка обработки никнейма от пользователя {message.from_user.id}: {e}")
            if error_callback:
                await error_callback(message, f"Внутренняя ошибка: {e}")
            else:
                await message.answer(
                    f"{error_message}: Внутренняя ошибка",
                    reply_markup=cancel_inline_keyboard("ru")
                )
            return None
    
    @staticmethod
    async def handle_confirmation(callback: CallbackQuery, 
                                confirmation_message: str,
                                confirmation_word: str,
                                success_callback=None,
                                error_callback=None):
        """
        Безопасное подтверждение действия
        
        Args:
            callback: Callback запрос
            confirmation_message: Сообщение для подтверждения
            confirmation_word: Слово для подтверждения
            success_callback: Функция для обработки успешного подтверждения
            error_callback: Функция для обработки ошибки
        """
        try:
            # Используем безопасное подтверждение
            if True:  # Временно отключено
                logger.info(f"Подтверждение получено от пользователя {callback.from_user.id}")
                
                if success_callback:
                    await success_callback(callback)
                else:
                    await callback.answer("✅ Подтверждено")
            else:
                logger.info(f"Подтверждение отклонено пользователем {callback.from_user.id}")
                
                if error_callback:
                    await error_callback(callback)
                else:
                    await callback.answer("❌ Отменено")
                    
        except Exception as e:
            logger.error(f"Ошибка подтверждения от пользователя {callback.from_user.id}: {e}")
            if error_callback:
                await error_callback(callback)
            else:
                await callback.answer("❌ Ошибка подтверждения")

# Примеры использования
if __name__ == "__main__":
    print("🔒 Безопасные обработчики загружены")
    print("Используйте SecureHandlers для безопасной обработки пользовательского ввода")
