#!/usr/bin/env python3
"""
Additional admin handlers for managing limits, requisites, and promocodes.

This module provides handlers for administrative operations including:
- User limits management (adding/resetting beats and loops)
- Payment requisites configuration
- Promocode administration
"""

import logging
from typing import Optional, Dict, Any, Union
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from .base import AdminBaseHandler
from database_init import get_database
from callback_utils import safe_answer_callback
from forms import AdminForm
from src.keyboards.inline_keyboards import (
    admin_limits_keyboard,
    admin_requisites_keyboard,
    admin_promocodes_keyboard,
    confirm_keyboard,
    admin_panel_keyboard
)
from texts import Texts, get_text
from security_validator import SecurityValidator
from utils import safe_send_message

# Вспомогательные функции валидации
def sanitize_input(text: str) -> str:
    """
    Sanitize user input to prevent injection attacks.

    Args:
        text: Raw input text from user

    Returns:
        str: Sanitized text safe for database operations
    """
    return SecurityValidator.sanitize_input(text)

def validate_number(text: str) -> int:
    """
    Validate and convert text input to integer.

    Args:
        text: String representation of number

    Returns:
        int: Validated integer value

    Raises:
        ValueError: If text cannot be converted to integer
    """
    try:
        return int(text)
    except (ValueError, TypeError):
        raise ValueError("Неверный формат числа")

logger = logging.getLogger(__name__)

class AdditionalHandlers(AdminBaseHandler):
    """Handler for additional admin operations"""
    
    def _setup_handlers(self) -> None:
        """
        Setup all additional admin handlers.

        Registers callback and message handlers for:
        - Limits management
        - Requisites configuration
        - Promocode administration
        - Navigation (back buttons)
        """
        
        # Limits management
        @self.router.callback_query(F.data == "admin_limits")
        async def admin_limits(callback: CallbackQuery) -> None:
            """
            Display limits management menu.

            Args:
                callback: Callback query from inline keyboard

            Shows options for:
            - Resetting all user limits
            - Adding limits to specific user
            """
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_limits_keyboard(user['lang'], user_role)
                
                current_text = "🎯 Управление лимитами\n\nВыберите действие:" if user['lang'] == 'ru' else "🎯 Limits Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления лимитами")
        
        @self.router.callback_query(F.data == "admin_reset_limits")
        async def reset_all_limits(callback: CallbackQuery) -> None:
            """
            Show confirmation dialog for resetting all user limits.

            Args:
                callback: Callback query from admin panel

            Displays warning message and confirmation buttons.
            """
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                text = "⚠️ Сброс всех лимитов\n\n"
                text += "Это действие сбросит лимиты всех пользователей до значений их подписок.\n\n"
                text += "Вы уверены, что хотите продолжить?"
                
                keyboard = confirm_keyboard(user['lang'], "reset_limits")
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "подтверждении сброса лимитов")
        
        @self.router.callback_query(F.data == "confirm_reset_limits")
        async def confirm_reset_limits(callback: CallbackQuery) -> None:
            """
            Execute reset of all user limits after confirmation.

            Args:
                callback: Callback query with confirmation

            Resets beats and loops for all users to their subscription defaults.
            """
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                
                # Reset all limits
                success = await db.reset_all_limits()
                
                if success:
                    text = "✅ Лимиты всех пользователей успешно сброшены"
                else:
                    text = "❌ Ошибка при сбросе лимитов"
                
                await safe_answer_callback(callback, text)
                
            except Exception as e:
                await self.handle_error(callback, e, "сбросе лимитов")
        
        @self.router.callback_query(F.data == "admin_add_limits")
        async def add_limits_to_user(callback: CallbackQuery, state: FSMContext):
            """Show add limits form"""
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                current_text = "➕ Добавление лимитов\n\nВведите Telegram ID пользователя:" if user['lang'] == 'ru' else "➕ Add Limits\n\nEnter user's Telegram ID:"

                # Добавляем кнопку Назад к меню лимитов
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                back_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(
                        text="◀️ Назад" if user['lang'] == 'ru' else "◀️ Back",
                        callback_data="admin_limits"
                    )
                ]])

                await self.safe_edit_message(callback, current_text, reply_markup=back_keyboard)
                await state.set_state(AdminForm.add_limits_user_id)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии формы добавления лимитов")
        
        @self.router.message(AdminForm.add_limits_user_id)
        async def add_limits_user_id_received(message: Message, state: FSMContext):
            """Process user ID for adding limits"""
            if not await self.check_admin_access(message.from_user.id, "admin"):
                return
            
            try:
                # Validate telegram ID
                is_valid, telegram_id, error_msg = await self.validate_telegram_id_input(message.text)
                
                if not is_valid:
                    await message.answer(error_msg)
                    return
                
                # Check if user exists
                db = await get_database()
                target_user = await db.get_user(telegram_id)
                
                if not target_user:
                    await message.answer("❌ Пользователь не найден")
                    return
                
                # Store user ID in state
                await state.update_data(target_user_id=telegram_id)
                
                # Show current limits
                text = f"👤 Пользователь: @{target_user.get('username', 'N/A')} ({target_user.get('nickname', 'N/A')})\n\n"
                text += f"🎵 Текущие лимиты:\n"
                text += f"   Биты: {target_user.get('beats_left', 0)}\n"
                text += f"   Лупы: {target_user.get('loops_left', 0)}\n\n"
                text += "Введите количество битов для добавления:"
                
                await message.answer(text)
                await state.set_state(AdminForm.add_limits_beats)
                
            except Exception as e:
                logger.error(f"Error processing add limits user ID: {e}")
                await message.answer("❌ Произошла ошибка при обработке данных")
        
        @self.router.message(AdminForm.add_limits_beats)
        async def add_limits_beats_received(message: Message, state: FSMContext):
            """Process beats amount for adding limits"""
            if not await self.check_admin_access(message.from_user.id, "admin"):
                return
            
            try:
                # Validate beats amount
                sanitized_text = sanitize_input(message.text.strip())
                beats_amount = validate_number(sanitized_text)
                
                if beats_amount < 0:
                    await message.answer("❌ Количество битов не может быть отрицательным")
                    return
                
                if beats_amount > 1000:
                    await message.answer("❌ Слишком большое количество битов")
                    return
                
                # Store beats amount in state
                await state.update_data(beats_amount=beats_amount)
                
                text = f"🎵 Биты: {beats_amount}\n\n"
                text += "Введите количество лупов для добавления:"
                
                await message.answer(text)
                await state.set_state(AdminForm.add_limits_loops)
                
            except Exception as e:
                logger.error(f"Error processing beats amount: {e}")
                await message.answer("❌ Произошла ошибка при обработке данных")
        
        @self.router.message(AdminForm.add_limits_loops)
        async def add_limits_loops_received(message: Message, state: FSMContext):
            """Process loops amount for adding limits"""
            if not await self.check_admin_access(message.from_user.id, "admin"):
                return
            
            try:
                # Validate loops amount
                sanitized_text = sanitize_input(message.text.strip())
                loops_amount = validate_number(sanitized_text)
                
                if loops_amount < 0:
                    await message.answer("❌ Количество лупов не может быть отрицательным")
                    return
                
                if loops_amount > 1000:
                    await message.answer("❌ Слишком большое количество лупов")
                    return
                
                # Get data from state
                data = await state.get_data()
                target_user_id = data.get('target_user_id')
                beats_amount = data.get('beats_amount', 0)
                
                if not target_user_id:
                    await message.answer("❌ Данные пользователя не найдены")
                    return
                
                # Add limits to user
                db = await get_database()
                success = await db.add_limits_to_user(target_user_id, beats_amount, loops_amount)
                
                if success:
                    text = f"✅ Лимиты успешно добавлены:\n"
                    text += f"🎵 Биты: +{beats_amount}\n"
                    text += f"🎶 Лупы: +{loops_amount}"
                else:
                    text = "❌ Ошибка при добавлении лимитов"
                
                await message.answer(text)
                await state.clear()
                
            except Exception as e:
                logger.error(f"Error processing loops amount: {e}")
                await message.answer("❌ Произошла ошибка при добавлении лимитов")
                await state.clear()
        
        # Requisites management
        @self.router.callback_query(F.data == "admin_requisites")
        async def admin_requisites(callback: CallbackQuery):
            """Show requisites management menu"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_requisites_keyboard(user['lang'], user_role)
                
                current_text = "💳 Управление реквизитами\n\nВыберите действие:" if user['lang'] == 'ru' else "💳 Requisites Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления реквизитами")
        
        # Promocodes management
        @self.router.callback_query(F.data == "admin_promocodes")
        async def admin_promocodes(callback: CallbackQuery):
            """Show promocodes management menu"""
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_promocodes_keyboard(user['lang'], user_role)
                
                current_text = "🎫 Управление промокодами\n\nВыберите действие:" if user['lang'] == 'ru' else "🎫 Promocodes Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления промокодами")
        
        # DUPLICATE REMOVED: back_to_admin_panel handler already exists in admin_handlers.py
        # @self.router.callback_query(F.data == "back_to_admin_panel")
        # async def back_to_admin_panel(callback: CallbackQuery, state: FSMContext):
        #     """Back to admin panel"""
        #     if not await self.check_admin_access(callback.from_user.id, "moderator"):
        #         await self.handle_access_denied(callback)
        #         return
        #
        #     try:
        #         await state.clear()
        #
        #         user = await self.get_user_info(callback.from_user.id)
        #         user_role = await self.get_user_role(callback.from_user.id)
        #
        #         keyboard = admin_panel_keyboard(user['lang'], user_role)
        #
        #         await self.safe_edit_message(callback, get_text(Texts.ADMIN_PANEL, user['lang']), reply_markup=keyboard)
        #         await safe_answer_callback(callback)
        #
        #     except Exception as e:
        #         await self.handle_error(callback, e, "возврате в админ панель")
