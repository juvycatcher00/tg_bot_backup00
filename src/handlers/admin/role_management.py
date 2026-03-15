#!/usr/bin/env python3
"""
Role management admin handlers
"""

import logging
from typing import Optional, Dict, Any
from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from .base import AdminBaseHandler
from database_init import get_database
from callback_utils import safe_answer_callback
from forms import AdminForm
from src.keyboards.inline_keyboards import (
    admin_roles_keyboard,
    admin_role_selection_keyboard,
    admin_add_method_keyboard,
    admin_remove_method_keyboard,
    admin_list_keyboard,
    admin_actions_keyboard,
    admin_confirmation_keyboard,
    admin_panel_keyboard
)
from texts import Texts, get_text
from security_validator import SecurityValidator

logger = logging.getLogger(__name__)

class RoleManagementHandler(AdminBaseHandler):
    """Handler for role management operations"""
    
    def _setup_handlers(self):
        """Setup role management handlers"""
        
        @self.router.callback_query(F.data == "admin_roles")
        async def admin_roles(callback: CallbackQuery):
            """Show role management menu"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_roles_keyboard(user['lang'])
                
                current_text = "👥 Управление ролями\n\nВыберите действие:" if user['lang'] == 'ru' else "👥 Role Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления ролями")
        
        @self.router.callback_query(F.data == "admin_add_role")
        async def admin_add_role(callback: CallbackQuery):
            """Show add role menu"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                keyboard = admin_add_method_keyboard(user['lang'])
                
                current_text = "➕ Добавление роли\n\nВыберите способ поиска пользователя:" if user['lang'] == 'ru' else "➕ Add Role\n\nChoose user search method:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии добавления роли")
        
        @self.router.callback_query(F.data == "add_by_telegram_id")
        async def add_by_telegram_id(callback: CallbackQuery, state: FSMContext):
            """Show add role by telegram ID form"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                current_text = "➕ Добавление роли по Telegram ID\n\nВведите Telegram ID пользователя:" if user['lang'] == 'ru' else "➕ Add Role by Telegram ID\n\nEnter user's Telegram ID:"
                
                await self.safe_edit_message(callback, current_text, reply_markup=None)
                await state.set_state(AdminForm.add_by_telegram_id)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии формы добавления роли по Telegram ID")
        
        @self.router.message(AdminForm.add_by_telegram_id)
        async def process_admin_telegram_id(message: Message, state: FSMContext):
            """Process telegram ID for role addition"""
            if not await self.check_admin_access(message.from_user.id, "super_admin"):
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
                
                # Check if user already has admin role
                existing_role = await db.get_user_role(telegram_id)
                if existing_role in ['admin', 'moderator', 'super_admin']:
                    await message.answer(f"❌ Пользователь уже имеет роль: {existing_role}")
                    return
                
                # Store user ID in state
                await state.update_data(target_user_id=telegram_id)
                
                # Show role selection
                text = f"👤 Пользователь: @{target_user.get('username', 'N/A')} ({target_user.get('nickname', 'N/A')})\n\n"
                text += "Выберите роль для назначения:"
                
                keyboard = admin_role_selection_keyboard()
                
                await message.answer(text, reply_markup=keyboard)
                
            except Exception as e:
                logger.error(f"Error processing admin telegram ID: {e}")
                await message.answer("❌ Произошла ошибка при обработке данных")
        
        @self.router.callback_query(F.data.startswith("role_"))
        async def process_admin_role_selection(callback: CallbackQuery, state: FSMContext):
            """Process role selection"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract role from callback data
                role = callback.data.split("_")[-1]
                
                # Validate role
                if role not in ['admin', 'moderator']:
                    await safe_answer_callback(callback, "❌ Неверная роль")
                    return
                
                # Get data from state
                data = await state.get_data()
                target_user_id = data.get('target_user_id')
                
                if not target_user_id:
                    await safe_answer_callback(callback, "❌ Данные пользователя не найдены")
                    return
                
                # Get target user info
                db = await get_database()
                target_user = await db.get_user(target_user_id)
                
                if not target_user:
                    await safe_answer_callback(callback, "❌ Пользователь не найден")
                    return
                
                # Add admin role
                success = await db.add_admin_role(
                    telegram_id=target_user_id,
                    username=target_user.get('username'),
                    nickname=target_user.get('nickname'),
                    role=role,
                    added_by=callback.from_user.id
                )
                
                if success:
                    text = f"✅ Роль '{role}' успешно назначена пользователю @{target_user.get('username', 'N/A')}"
                else:
                    text = "❌ Ошибка при назначении роли"
                
                await safe_answer_callback(callback, text)
                await state.clear()
                
            except Exception as e:
                logger.error(f"Error processing role selection: {e}")
                await safe_answer_callback(callback, "❌ Произошла ошибка при назначении роли")
                await state.clear()
        
        @self.router.callback_query(F.data == "admin_remove_role")
        async def admin_remove_role(callback: CallbackQuery):
            """Show remove role menu"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                keyboard = admin_remove_method_keyboard(user['lang'])
                
                current_text = "➖ Удаление роли\n\nВыберите способ поиска пользователя:" if user['lang'] == 'ru' else "➖ Remove Role\n\nChoose user search method:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии удаления роли")
        
        @self.router.callback_query(F.data == "remove_by_telegram_id")
        async def remove_by_telegram_id(callback: CallbackQuery, state: FSMContext):
            """Show remove role by telegram ID form"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                current_text = "➖ Удаление роли по Telegram ID\n\nВведите Telegram ID пользователя:" if user['lang'] == 'ru' else "➖ Remove Role by Telegram ID\n\nEnter user's Telegram ID:"
                
                await self.safe_edit_message(callback, current_text, reply_markup=None)
                await state.set_state(AdminForm.remove_by_telegram_id)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии формы удаления роли по Telegram ID")
        
        @self.router.message(AdminForm.remove_by_telegram_id)
        async def process_admin_removal_telegram_id(message: Message, state: FSMContext):
            """Process telegram ID for role removal"""
            if not await self.check_admin_access(message.from_user.id, "super_admin"):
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
                
                # Check if user has admin role
                existing_role = await db.get_user_role(telegram_id)
                if existing_role not in ['admin', 'moderator', 'super_admin']:
                    await message.answer("❌ Пользователь не имеет административных прав")
                    return
                
                # Prevent self-removal
                if telegram_id == message.from_user.id:
                    await message.answer("❌ Нельзя удалить собственную роль")
                    return
                
                # Show confirmation
                text = f"⚠️ Удаление роли\n\n"
                text += f"👤 Пользователь: @{target_user.get('username', 'N/A')} ({target_user.get('nickname', 'N/A')})\n"
                text += f"👥 Текущая роль: {existing_role}\n\n"
                text += "Вы уверены, что хотите удалить роль этого пользователя?"
                
                keyboard = admin_confirmation_keyboard("remove_role", telegram_id, message.from_user.id)
                
                await message.answer(text, reply_markup=keyboard)
                await state.clear()
                
            except Exception as e:
                logger.error(f"Error processing admin removal telegram ID: {e}")
                await message.answer("❌ Произошла ошибка при обработке данных")
        
        @self.router.callback_query(F.data == "admin_list_roles")
        async def admin_list_roles(callback: CallbackQuery):
            """List all admin roles"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get all admin roles
                admin_roles = await db.get_all_admin_roles()
                
                text = "👥 Список администраторов:\n\n" if user['lang'] == 'ru' else "👥 Administrators List:\n\n"
                
                if admin_roles:
                    for i, role_data in enumerate(admin_roles, 1):
                        username = role_data.get('username', 'N/A')
                        nickname = role_data.get('nickname', 'N/A')
                        role = role_data.get('role', 'N/A')
                        added_by = role_data.get('added_by_nickname', 'N/A')
                        
                        text += f"{i}. @{username} ({nickname})\n"
                        text += f"   Роль: {role}\n"
                        text += f"   Добавлен: {added_by}\n\n"
                else:
                    text += "❌ Администраторы не найдены" if user['lang'] == 'ru' else "❌ No administrators found"
                
                # Create keyboard with actions
                keyboard = admin_list_keyboard(user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "получении списка ролей")
        
        @self.router.callback_query(F.data.startswith("admin_select_"))
        async def admin_select(callback: CallbackQuery):
            """Select admin for management"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract admin ID from callback data
                admin_id_str = callback.data.split("_")[-1]
                admin_id = int(admin_id_str)
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get admin info
                admin_role = await db.get_admin_role_by_telegram_id(admin_id)
                
                if not admin_role:
                    await safe_answer_callback(callback, "❌ Администратор не найден")
                    return
                
                # Show admin details and actions
                text = f"👤 Администратор: @{admin_role.get('username', 'N/A')} ({admin_role.get('nickname', 'N/A')})\n"
                text += f"👥 Роль: {admin_role.get('role', 'N/A')}\n"
                text += f"📅 Добавлен: {admin_role.get('added_at', 'N/A')}\n\n"
                text += "Выберите действие:"
                
                keyboard = admin_actions_keyboard(admin_id, user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "выборе администратора")
        
        @self.router.callback_query(F.data.startswith("admin_promote_"))
        async def admin_promote(callback: CallbackQuery):
            """Promote admin"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract admin ID from callback data
                admin_id_str = callback.data.split("_")[-1]
                admin_id = int(admin_id_str)
                
                db = await get_database()
                
                # Get current role
                current_role = await db.get_user_role(admin_id)
                
                if current_role == 'super_admin':
                    await safe_answer_callback(callback, "❌ Пользователь уже имеет максимальную роль")
                    return
                
                # Determine new role
                if current_role == 'moderator':
                    new_role = 'admin'
                elif current_role == 'admin':
                    new_role = 'super_admin'
                else:
                    await safe_answer_callback(callback, "❌ Неверная текущая роль")
                    return
                
                # Update role
                success = await db.update_admin_role(admin_id, new_role)
                
                if success:
                    text = f"✅ Роль пользователя повышена до '{new_role}'"
                else:
                    text = "❌ Ошибка при повышении роли"
                
                await safe_answer_callback(callback, text)
                
            except Exception as e:
                await self.handle_error(callback, e, "повышении роли")
        
        @self.router.callback_query(F.data.startswith("admin_demote_"))
        async def admin_demote(callback: CallbackQuery):
            """Demote admin"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract admin ID from callback data
                admin_id_str = callback.data.split("_")[-1]
                admin_id = int(admin_id_str)
                
                # Prevent self-demotion
                if admin_id == callback.from_user.id:
                    await safe_answer_callback(callback, "❌ Нельзя понизить собственную роль")
                    return
                
                db = await get_database()
                
                # Get current role
                current_role = await db.get_user_role(admin_id)
                
                if current_role == 'moderator':
                    await safe_answer_callback(callback, "❌ Пользователь уже имеет минимальную роль")
                    return
                
                # Determine new role
                if current_role == 'super_admin':
                    new_role = 'admin'
                elif current_role == 'admin':
                    new_role = 'moderator'
                else:
                    await safe_answer_callback(callback, "❌ Неверная текущая роль")
                    return
                
                # Update role
                success = await db.update_admin_role(admin_id, new_role)
                
                if success:
                    text = f"✅ Роль пользователя понижена до '{new_role}'"
                else:
                    text = "❌ Ошибка при понижении роли"
                
                await safe_answer_callback(callback, text)
                
            except Exception as e:
                await self.handle_error(callback, e, "понижении роли")
        
        @self.router.callback_query(F.data.startswith("admin_remove_"))
        async def admin_remove_from_list(callback: CallbackQuery):
            """Remove admin from list"""
            if not await self.check_admin_access(callback.from_user.id, "super_admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract admin ID from callback data
                admin_id_str = callback.data.split("_")[-1]
                admin_id = int(admin_id_str)
                
                # Prevent self-removal
                if admin_id == callback.from_user.id:
                    await safe_answer_callback(callback, "❌ Нельзя удалить собственную роль")
                    return
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get admin info
                admin_role = await db.get_admin_role_by_telegram_id(admin_id)
                
                if not admin_role:
                    await safe_answer_callback(callback, "❌ Администратор не найден")
                    return
                
                # Show confirmation
                text = f"⚠️ Удаление администратора\n\n"
                text += f"👤 Пользователь: @{admin_role.get('username', 'N/A')} ({admin_role.get('nickname', 'N/A')})\n"
                text += f"👥 Роль: {admin_role.get('role', 'N/A')}\n\n"
                text += "Вы уверены, что хотите удалить этого администратора?"
                
                keyboard = admin_confirmation_keyboard("remove_admin", admin_id, callback.from_user.id)
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "удалении администратора")
