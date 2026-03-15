#!/usr/bin/env python3
"""
Subscription management admin handlers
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
    admin_subscriptions_keyboard,
    admin_panel_keyboard,
    main_menu_keyboard,
    confirm_keyboard
)
from texts import Texts, get_text
from security_validator import SecurityValidator
from utils import safe_send_message

logger = logging.getLogger(__name__)

class SubscriptionManagementHandler(AdminBaseHandler):
    """Handler for subscription management operations"""
    
    def _setup_handlers(self):
        """Setup subscription management handlers"""
        
        @self.router.callback_query(F.data == "admin_subscriptions")
        async def admin_subscriptions(callback: CallbackQuery):
            """Show subscription management menu"""
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_subscriptions_keyboard(user['lang'], user_role)
                
                current_text = "💎 Управление подписками\n\nВыберите действие:" if user['lang'] == 'ru' else "💎 Subscription Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления подписками")
        
        @self.router.callback_query(F.data == "admin_assign_subscription")
        async def admin_assign_subscription(callback: CallbackQuery, state: FSMContext):
            """Show subscription assignment form"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                current_text = "💎 Назначение подписки\n\nВведите Telegram ID пользователя:" if user['lang'] == 'ru' else "💎 Assign Subscription\n\nEnter user's Telegram ID:"

                # Добавляем кнопку Назад к подпискам
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                back_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(
                        text="◀️ Назад" if user['lang'] == 'ru' else "◀️ Back",
                        callback_data="admin_subscriptions"
                    )
                ]])

                await self.safe_edit_message(callback, current_text, reply_markup=back_keyboard)
                await state.set_state(AdminForm.assign_subscription_user_id)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии формы назначения подписки")
        
        @self.router.message(AdminForm.assign_subscription_user_id)
        async def assign_subscription_user_id(message: Message, state: FSMContext):
            """Process user ID for subscription assignment"""
            if not await self.check_admin_access(message.from_user.id, "moderator"):
                return
            
            try:
                # Validate telegram ID
                is_valid, telegram_id, error_msg = await self.validate_telegram_id_input(message.text)
                
                if not is_valid:
                    await safe_send_message(message, error_msg)
                    return
                
                # Check if user exists
                db = await get_database()
                target_user = await db.get_user(telegram_id)
                
                if not target_user:
                    await safe_send_message(message, "❌ Пользователь не найден")
                    return
                
                # Store user ID in state
                await state.update_data(target_user_id=telegram_id)
                
                # Get available subscriptions
                subscriptions = await db.get_subscriptions()
                
                text = f"👤 Пользователь: @{target_user.get('username', 'N/A')} ({target_user.get('nickname', 'N/A')})\n\n"
                text += "💎 Доступные подписки:\n"
                
                for sub in subscriptions:
                    if isinstance(sub, dict):
                        text += f"{sub['id']}. {sub['name_ru']} / {sub['name_en']}\n"
                
                text += "\nВведите ID подписки для назначения:"
                
                await safe_send_message(message, text)
                await state.set_state(AdminForm.assign_subscription_id)
                
            except Exception as e:
                logger.error(f"Error processing subscription assignment user ID: {e}")
                await safe_send_message(message, "❌ Произошла ошибка при обработке данных")
        
        @self.router.message(AdminForm.assign_subscription_id)
        async def assign_subscription_id(message: Message, state: FSMContext):
            """Process subscription ID for assignment"""
            if not await self.check_admin_access(message.from_user.id, "moderator"):
                return
            
            try:
                # Validate subscription ID
                sanitized_text = SecurityValidator.sanitize_input(message.text.strip())
                try:
                    subscription_id = int(sanitized_text)
                except (ValueError, TypeError):
                    subscription_id = -1
                
                if subscription_id <= 0:
                    await safe_send_message(message, "❌ Неверный ID подписки")
                    return
                
                # Get data from state
                data = await state.get_data()
                target_user_id = data.get('target_user_id')
                
                if not target_user_id:
                    await safe_send_message(message, "❌ Данные пользователя не найдены")
                    return
                
                # Check if subscription exists
                db = await get_database()
                subscription = await db.get_subscription(subscription_id)
                
                if not subscription:
                    await safe_send_message(message, "❌ Подписка не найдена")
                    return
                
                # Assign subscription
                success = await db.assign_subscription(target_user_id, subscription_id)
                
                if success:
                    target_user = await db.get_user(target_user_id)
                    text = f"✅ Подписка '{subscription['name_ru']}' успешно назначена пользователю @{target_user.get('username', 'N/A')}"
                else:
                    text = "❌ Ошибка при назначении подписки"
                
                await safe_send_message(message, text)
                await state.clear()
                
            except Exception as e:
                logger.error(f"Error processing subscription assignment: {e}")
                await safe_send_message(message, "❌ Произошла ошибка при назначении подписки")
                await state.clear()
        
        @self.router.callback_query(F.data == "admin_edit_subscriptions")
        async def admin_edit_subscriptions(callback: CallbackQuery, state: FSMContext):
            """Show subscription editing menu"""
            if not await self.check_admin_access(callback.from_user.id, "admin"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                # Get all subscriptions
                db = await get_database()
                subscriptions = await db.get_subscriptions()
                
                text = "📝 Редактирование подписок\n\n" if user['lang'] == 'ru' else "📝 Edit Subscriptions\n\n"
                
                for sub in subscriptions:
                    if isinstance(sub, dict):
                        text += f"{sub['id']}. {sub['name_ru']} / {sub['name_en']}\n"
                
                text += "\nВведите ID подписки для редактирования:" if user['lang'] == 'ru' else "\nEnter subscription ID to edit:"
                
                # Create inline keyboard with back button to subscriptions menu
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(
                        text="◀️ Назад" if user['lang'] == 'ru' else "◀️ Back",
                        callback_data="admin_subscriptions"
                    )
                ]])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await state.set_state(AdminForm.edit_subscription_id)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии редактирования подписок")
        
        @self.router.message(AdminForm.edit_subscription_id)
        async def edit_subscription_id_received(message: Message, state: FSMContext):
            """Process subscription ID for editing"""
            if not await self.check_admin_access(message.from_user.id, "admin"):
                return
            
            try:
                # Validate subscription ID
                sanitized_text = SecurityValidator.sanitize_input(message.text.strip())
                try:
                    subscription_id = int(sanitized_text)
                except (ValueError, TypeError):
                    subscription_id = -1
                
                if subscription_id <= 0:
                    await safe_send_message(message, "❌ Неверный ID подписки")
                    return
                
                # Check if subscription exists
                db = await get_database()
                subscription = await db.get_subscription(subscription_id)
                
                if not subscription:
                    await safe_send_message(message, "❌ Подписка не найдена")
                    return
                
                # Store subscription ID in state
                await state.update_data(subscription_id=subscription_id)
                
                # Show subscription details and editing options
                text = f"📝 Редактирование подписки: {subscription['name_ru']}\n\n"
                text += f"🆔 ID: {subscription['id']}\n"
                text += f"🇷🇺 Название (RU): {subscription['name_ru']}\n"
                text += f"🇺🇸 Название (EN): {subscription['name_en']}\n"
                text += f"💰 Цена (RU): {subscription['price_ru']}\n"
                text += f"💰 Цена (EN): {subscription['price_en']}\n"
                text += f"🎵 Лимит битов: {subscription['beats_limit']}\n"
                text += f"🎶 Лимит лупов: {subscription['loops_limit']}\n\n"
                text += "Выберите поле для редактирования:\n"
                text += "1 - Название (RU)\n"
                text += "2 - Название (EN)\n"
                text += "3 - Цена (RU)\n"
                text += "4 - Цена (EN)\n"
                text += "5 - Лимит битов\n"
                text += "6 - Лимит лупов"
                
                await safe_send_message(message, text)
                await state.set_state(AdminForm.edit_subscription_field)
                
            except Exception as e:
                logger.error(f"Error processing subscription edit ID: {e}")
                await safe_send_message(message, "❌ Произошла ошибка при обработке данных")
        
        @self.router.message(AdminForm.edit_subscription_field)
        async def edit_subscription_field_received(message: Message, state: FSMContext):
            """Process field selection for subscription editing"""
            if not await self.check_admin_access(message.from_user.id, "admin"):
                return
            
            try:
                # Validate field selection
                sanitized_text = SecurityValidator.sanitize_input(message.text.strip())
                try:
                    field_choice = int(sanitized_text)
                except (ValueError, TypeError):
                    field_choice = -1
                
                if field_choice < 1 or field_choice > 6:
                    await safe_send_message(message, "❌ Неверный выбор поля")
                    return
                
                # Map field choice to field name
                field_map = {
                    1: "name_ru",
                    2: "name_en", 
                    3: "price_ru",
                    4: "price_en",
                    5: "beats_limit",
                    6: "loops_limit"
                }
                
                field_name = field_map[field_choice]
                
                # Store field name in state
                await state.update_data(field_name=field_name)
                
                # Get current value
                data = await state.get_data()
                subscription_id = data.get('subscription_id')
                
                db = await get_database()
                subscription = await db.get_subscription(subscription_id)
                
                current_value = subscription.get(field_name, "")
                
                text = f"Текущее значение поля '{field_name}': {current_value}\n\n"
                text += "Введите новое значение:"
                
                await safe_send_message(message, text)
                
                # Set appropriate state based on field
                if field_name in ["name_ru", "name_en"]:
                    if field_name == "name_ru":
                        await state.set_state(AdminForm.edit_subscription_name_ru)
                    else:
                        await state.set_state(AdminForm.edit_subscription_name_en)
                elif field_name in ["price_ru", "price_en"]:
                    if field_name == "price_ru":
                        await state.set_state(AdminForm.edit_subscription_price_ru)
                    else:
                        await state.set_state(AdminForm.edit_subscription_price_en)
                elif field_name in ["beats_limit", "loops_limit"]:
                    await state.set_state(AdminForm.edit_subscription_limits_values)
                
            except Exception as e:
                logger.error(f"Error processing subscription field selection: {e}")
                await safe_send_message(message, "❌ Произошла ошибка при обработке данных")
