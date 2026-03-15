#!/usr/bin/env python3
"""
User management admin handlers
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
    admin_users_list_keyboard,
    admin_user_card_keyboard,
    admin_panel_keyboard,
    main_menu_keyboard
)
from texts import Texts, get_text

logger = logging.getLogger(__name__)

class UserManagementHandler(AdminBaseHandler):
    """Handler for user management operations"""
    
    def _setup_handlers(self):
        """Setup user management handlers"""
        
        @self.router.callback_query(F.data == "admin_users")
        async def admin_users_list(callback: CallbackQuery):
            """Show users list with pagination"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get total users count
                total_users = await db.get_users_count()
                
                # Create pagination keyboard - get actual users for display
                users = await db.get_users_page(1, limit=25)
                keyboard = admin_users_list_keyboard(users, 1, max(1, (total_users + 24) // 25), user['lang'])
                
                text = get_text(Texts.ADMIN_USERS_LIST, user['lang']).format(
                    total=total_users,
                    page=1
                )
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "получении списка пользователей")
        
        @self.router.callback_query(F.data.startswith("admin_users_page_"))
        async def admin_users_page(callback: CallbackQuery):
            """Show users page"""
            from input_validation import InputValidator

            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return

            try:
                # SECURITY FIX #5: Safe callback parsing
                parts = InputValidator.parse_callback_safe(callback.data, 4, ['str', 'str', 'str', 'int'])
                if not parts:
                    await safe_answer_callback(callback, "❌ Invalid page callback!")
                    return

                page = int(parts[-1])
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get users for this page
                users = await db.get_users_page(page, limit=25)
                total_users = await db.get_users_count()
                
                # Create pagination keyboard
                total_pages = max(1, (total_users + 24) // 25)
                keyboard = admin_users_list_keyboard(users, page, total_pages, user['lang'])
                
                # Format users list
                text = get_text(Texts.ADMIN_USERS_LIST, user['lang']).format(
                    total=total_users,
                    page=page
                )
                
                if users:
                    text += "\n\n👥 Пользователи:\n" if user['lang'] == 'ru' else "\n\n👥 Users:\n"
                    for i, user_data in enumerate(users, 1):
                        username = user_data.get('username', 'N/A')
                        nickname = user_data.get('nickname', 'N/A')
                        subscription_id = user_data.get('subscription_id', 0)
                        
                        text += f"{i}. @{username} ({nickname}) - Подписка {subscription_id}\n"
                else:
                    text += "\n\n❌ Пользователи не найдены" if user['lang'] == 'ru' else "\n\n❌ No users found"
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "получении страницы пользователей")
        
        @self.router.callback_query(F.data.startswith("admin_user_"))
        async def admin_user_card(callback: CallbackQuery):
            """Show detailed user card"""
            from input_validation import InputValidator

            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return

            try:
                # SECURITY FIX #5: Safe callback parsing
                parts = InputValidator.parse_callback_safe(callback.data, 3, ['str', 'str', 'int'])
                if not parts:
                    await safe_answer_callback(callback, "❌ Invalid user callback!")
                    return

                user_id = int(parts[-1])
                if user_id <= 0:
                    logger.error(f"Invalid user ID in callback: {user_id}")
                    await safe_answer_callback(callback, "❌ Неверный ID пользователя")
                    return

                db = await get_database()
                admin_user = await self.get_user_info(callback.from_user.id)

                # Get target user info
                target_user = await db.get_user(user_id)
                if not target_user:
                    await safe_answer_callback(callback, "❌ Пользователь не найден")
                    return
                
                # Get subscription info
                subscription = await db.get_subscription(target_user['subscription_id'])
                
                # Format user card
                text = f"👤 Карточка пользователя\n\n"
                text += f"🆔 ID: {target_user['telegram_id']}\n"
                text += f"👤 Username: @{target_user.get('username', 'N/A')}\n"
                text += f"📝 Никнейм: {target_user.get('nickname', 'N/A')}\n"
                text += f"🌐 Язык: {target_user.get('lang', 'ru')}\n"
                text += f"💎 Подписка: {subscription['name_ru'] if subscription else 'N/A'}\n"
                text += f"🎵 Биты осталось: {target_user.get('beats_left', 0)}\n"
                text += f"🎶 Лупы осталось: {target_user.get('loops_left', 0)}\n"
                text += f"📅 Создан: {target_user.get('created_at', 'N/A')}\n"
                
                # Create keyboard with actions
                keyboard = admin_user_card_keyboard(target_user, 1, admin_user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "получении карточки пользователя")
        
        # DUPLICATE REMOVED: admin_panel handler already exists in admin_handlers.py
        # @self.router.callback_query(F.data == "admin_panel")
        # async def admin_panel(callback: CallbackQuery):
        #     """Show admin panel"""
        #     if not await self.check_admin_access(callback.from_user.id, "moderator"):
        #         await self.handle_access_denied(callback)
        #         return
        #
        #     try:
        #         user = await self.get_user_info(callback.from_user.id)
        #         user_role = await self.get_user_role(callback.from_user.id)
        #
        #         keyboard = admin_panel_keyboard(user['lang'], user_role)
        #
        #         await self.safe_edit_message(callback, get_text(Texts.ADMIN_PANEL, user['lang']), reply_markup=keyboard)
        #         await safe_answer_callback(callback)
        #
        #     except Exception as e:
        #         await self.handle_error(callback, e, "открытии админ панели")
