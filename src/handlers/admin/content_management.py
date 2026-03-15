#!/usr/bin/env python3
"""
Content management admin handlers (artists, producers)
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
    admin_content_keyboard,
    admin_artists_keyboard,
    admin_producers_keyboard,
    artists_list_keyboard,
    producers_list_keyboard,
    confirm_keyboard,
    admin_panel_keyboard
)
from texts import Texts, get_text
from security_validator import SecurityValidator
from utils import safe_send_message

logger = logging.getLogger(__name__)

class ContentManagementHandler(AdminBaseHandler):
    """Handler for content management operations (artists, producers)"""
    
    def _setup_handlers(self):
        """Setup content management handlers"""
        
        @self.router.callback_query(F.data == "admin_content")
        async def admin_content(callback: CallbackQuery):
            """Show content management menu"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_content_keyboard(user['lang'], user_role)
                
                current_text = "📁 Управление контентом\n\nВыберите действие:" if user['lang'] == 'ru' else "📁 Content Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления контентом")
        
        # Artists management
        @self.router.callback_query(F.data == "admin_artists")
        async def admin_artists_menu(callback: CallbackQuery):
            """Show artists management menu"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_artists_keyboard(user['lang'], user_role)
                
                current_text = "🎤 Управление артистами\n\nВыберите действие:" if user['lang'] == 'ru' else "🎤 Artists Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления артистами")
        
        @self.router.callback_query(F.data == "admin_list_artists")
        async def list_artists(callback: CallbackQuery):
            """List all artists"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get all artists
                artists = await db.get_all_artists()
                
                text = "🎤 Список артистов:\n\n" if user['lang'] == 'ru' else "🎤 Artists List:\n\n"
                
                if artists:
                    for i, artist in enumerate(artists, 1):
                        text += f"{i}. {artist['name']}\n"
                else:
                    text += "❌ Артисты не найдены" if user['lang'] == 'ru' else "❌ No artists found"
                
                # Create keyboard with actions
                keyboard = artists_list_keyboard(artists, user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "получении списка артистов")
        
        @self.router.callback_query(F.data == "admin_add_artist")
        async def add_artist(callback: CallbackQuery, state: FSMContext):
            """Show add artist form"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                current_text = "🎤 Добавление артиста\n\nВведите имя артиста:" if user['lang'] == 'ru' else "🎤 Add Artist\n\nEnter artist name:"
                
                await self.safe_edit_message(callback, current_text, reply_markup=None)
                await state.set_state(AdminForm.add_artist_name)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии формы добавления артиста")
        
        @self.router.message(AdminForm.add_artist_name)
        async def artist_name_received(message: Message, state: FSMContext):
            """Process artist name"""
            if not await self.check_admin_access(message.from_user.id, "moderator"):
                return
            
            try:
                # Sanitize input
                artist_name = SecurityValidator.sanitize_input(message.text.strip())
                
                if not artist_name or len(artist_name) < 2:
                    await safe_send_message(message, "❌ Имя артиста должно содержать минимум 2 символа")
                    return
                
                if len(artist_name) > 100:
                    await safe_send_message(message, "❌ Имя артиста не может содержать более 100 символов")
                    return
                
                # Add artist to database
                db = await get_database()
                user = await self.get_user_info(message.from_user.id)
                artist_id = await db.add_artist(artist_name)
                
                if artist_id:
                    text = f"✅ Артист '{artist_name}' успешно добавлен"
                    # Create keyboard with back button to content management
                    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                    keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(
                            text="← Назад" if user['lang'] == 'ru' else "← Back",
                            callback_data="admin_content"
                        )]
                    ])
                    await safe_send_message(message, text, reply_markup=keyboard)
                else:
                    text = "❌ Ошибка при добавлении артиста"
                    await safe_send_message(message, text)
                await state.clear()
                
            except Exception as e:
                logger.error(f"Error processing artist name: {e}")
                await safe_send_message(message, "❌ Произошла ошибка при добавлении артиста")
                await state.clear()
        
        @self.router.callback_query(F.data.startswith("delete_artist_"))
        async def delete_artist(callback: CallbackQuery):
            """Delete artist"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract artist ID from callback data
                artist_id_str = callback.data.split("_")[-1]
                artist_id = int(artist_id_str)
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get artist info
                artists = await db.get_all_artists()
                artist = next((a for a in artists if a['id'] == artist_id), None)
                
                if not artist:
                    await safe_answer_callback(callback, "❌ Артист не найден")
                    return
                
                # Show confirmation
                text = f"⚠️ Удаление артиста\n\n"
                text += f"Имя: {artist['name']}\n\n"
                text += "Вы уверены, что хотите удалить этого артиста?"
                
                keyboard = confirm_keyboard(f"delete_artist_{artist_id}", user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "удалении артиста")
        
        @self.router.callback_query(F.data.startswith("confirm_delete_artist_"))
        async def confirm_delete_artist(callback: CallbackQuery):
            """Confirm artist deletion"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract artist ID from callback data
                artist_id_str = callback.data.split("_")[-1]
                artist_id = int(artist_id_str)
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Delete artist from database
                success = await db.remove_artist(artist_id)
                
                if success:
                    text = "✅ Артист успешно удален" if user['lang'] == 'ru' else "✅ Artist deleted successfully"
                else:
                    text = "❌ Ошибка при удалении артиста" if user['lang'] == 'ru' else "❌ Error deleting artist"
                
                # Return to artists list
                artists = await db.get_all_artists()
                list_text = "🎤 Список артистов:\n\n" if user['lang'] == 'ru' else "🎤 Artists List:\n\n"
                
                if artists:
                    for i, artist in enumerate(artists, 1):
                        list_text += f"{i}. {artist['name']}\n"
                else:
                    list_text += "❌ Артисты не найдены" if user['lang'] == 'ru' else "❌ No artists found"
                
                list_text = f"{text}\n\n{list_text}"
                keyboard = artists_list_keyboard(artists, user['lang'])
                
                await self.safe_edit_message(callback, list_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "подтверждении удаления артиста")
        
        @self.router.callback_query(F.data.startswith("cancel_delete_artist_"))
        async def cancel_delete_artist(callback: CallbackQuery):
            """Cancel artist deletion"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Return to artists list
                artists = await db.get_all_artists()
                text = "🎤 Список артистов:\n\n" if user['lang'] == 'ru' else "🎤 Artists List:\n\n"
                
                if artists:
                    for i, artist in enumerate(artists, 1):
                        text += f"{i}. {artist['name']}\n"
                else:
                    text += "❌ Артисты не найдены" if user['lang'] == 'ru' else "❌ No artists found"
                
                keyboard = artists_list_keyboard(artists, user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "отмене удаления артиста")
        
        # Producers management
        @self.router.callback_query(F.data == "admin_producers")
        async def admin_producers_menu(callback: CallbackQuery):
            """Show producers management menu"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                user_role = await self.get_user_role(callback.from_user.id)
                
                keyboard = admin_producers_keyboard(user['lang'], user_role)
                
                current_text = "🎵 Управление продюсерами\n\nВыберите действие:" if user['lang'] == 'ru' else "🎵 Producers Management\n\nChoose an action:"
                await self.safe_edit_message(callback, current_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии управления продюсерами")
        
        @self.router.callback_query(F.data == "admin_list_producers")
        async def list_producers(callback: CallbackQuery):
            """List all producers"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get all producers
                producers = await db.get_all_producers()
                
                text = "🎵 Список продюсеров:\n\n" if user['lang'] == 'ru' else "🎵 Producers List:\n\n"
                
                if producers:
                    for i, producer in enumerate(producers, 1):
                        text += f"{i}. {producer['name']}\n"
                else:
                    text += "❌ Продюсеры не найдены" if user['lang'] == 'ru' else "❌ No producers found"
                
                # Create keyboard with actions
                keyboard = producers_list_keyboard(producers, user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "получении списка продюсеров")
        
        @self.router.callback_query(F.data == "admin_add_producer")
        async def add_producer(callback: CallbackQuery, state: FSMContext):
            """Show add producer form"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                user = await self.get_user_info(callback.from_user.id)
                
                current_text = "🎵 Добавление продюсера\n\nВведите имя продюсера:" if user['lang'] == 'ru' else "🎵 Add Producer\n\nEnter producer name:"
                
                await self.safe_edit_message(callback, current_text, reply_markup=None)
                await state.set_state(AdminForm.add_producer_name)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "открытии формы добавления продюсера")
        
        @self.router.message(AdminForm.add_producer_name)
        async def producer_name_received(message: Message, state: FSMContext):
            """Process producer name"""
            if not await self.check_admin_access(message.from_user.id, "moderator"):
                return
            
            try:
                # Sanitize input
                producer_name = SecurityValidator.sanitize_input(message.text.strip())
                
                if not producer_name or len(producer_name) < 2:
                    await safe_send_message(message, "❌ Имя продюсера должно содержать минимум 2 символа")
                    return
                
                if len(producer_name) > 100:
                    await safe_send_message(message, "❌ Имя продюсера не может содержать более 100 символов")
                    return
                
                # Add producer to database
                db = await get_database()
                user = await self.get_user_info(message.from_user.id)
                producer_id = await db.add_producer(producer_name)
                
                if producer_id:
                    text = f"✅ Продюсер '{producer_name}' успешно добавлен"
                    # Create keyboard with back button to content management
                    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                    keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(
                            text="← Назад" if user['lang'] == 'ru' else "← Back",
                            callback_data="admin_content"
                        )]
                    ])
                    await safe_send_message(message, text, reply_markup=keyboard)
                else:
                    text = "❌ Ошибка при добавлении продюсера"
                    await safe_send_message(message, text)
                await state.clear()
                
            except Exception as e:
                logger.error(f"Error processing producer name: {e}")
                await safe_send_message(message, "❌ Произошла ошибка при добавлении продюсера")
                await state.clear()
        
        @self.router.callback_query(F.data.startswith("delete_producer_"))
        async def delete_producer(callback: CallbackQuery):
            """Delete producer"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract producer ID from callback data
                producer_id_str = callback.data.split("_")[-1]
                producer_id = int(producer_id_str)
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Get producer info
                producers = await db.get_all_producers()
                producer = next((p for p in producers if p['id'] == producer_id), None)
                
                if not producer:
                    await safe_answer_callback(callback, "❌ Продюсер не найден")
                    return
                
                # Show confirmation
                text = f"⚠️ Удаление продюсера\n\n"
                text += f"Имя: {producer['name']}\n\n"
                text += "Вы уверены, что хотите удалить этого продюсера?"
                
                keyboard = confirm_keyboard(f"delete_producer_{producer_id}", user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "удалении продюсера")
        
        @self.router.callback_query(F.data.startswith("confirm_delete_producer_"))
        async def confirm_delete_producer(callback: CallbackQuery):
            """Confirm producer deletion"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                # Extract producer ID from callback data
                producer_id_str = callback.data.split("_")[-1]
                producer_id = int(producer_id_str)
                
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Delete producer from database
                success = await db.remove_producer(producer_id)
                
                if success:
                    text = "✅ Продюсер успешно удален" if user['lang'] == 'ru' else "✅ Producer deleted successfully"
                else:
                    text = "❌ Ошибка при удалении продюсера" if user['lang'] == 'ru' else "❌ Error deleting producer"
                
                # Return to producers list
                producers = await db.get_all_producers()
                list_text = "🎵 Список продюсеров:\n\n" if user['lang'] == 'ru' else "🎵 Producers List:\n\n"
                
                if producers:
                    for i, producer in enumerate(producers, 1):
                        list_text += f"{i}. {producer['name']}\n"
                else:
                    list_text += "❌ Продюсеры не найдены" if user['lang'] == 'ru' else "❌ No producers found"
                
                list_text = f"{text}\n\n{list_text}"
                keyboard = producers_list_keyboard(producers, user['lang'])
                
                await self.safe_edit_message(callback, list_text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "подтверждении удаления продюсера")
        
        @self.router.callback_query(F.data.startswith("cancel_delete_producer_"))
        async def cancel_delete_producer(callback: CallbackQuery):
            """Cancel producer deletion"""
            if not await self.check_admin_access(callback.from_user.id, "moderator"):
                await self.handle_access_denied(callback)
                return
            
            try:
                db = await get_database()
                user = await self.get_user_info(callback.from_user.id)
                
                # Return to producers list
                producers = await db.get_all_producers()
                text = "🎵 Список продюсеров:\n\n" if user['lang'] == 'ru' else "🎵 Producers List:\n\n"
                
                if producers:
                    for i, producer in enumerate(producers, 1):
                        text += f"{i}. {producer['name']}\n"
                else:
                    text += "❌ Продюсеры не найдены" if user['lang'] == 'ru' else "❌ No producers found"
                
                keyboard = producers_list_keyboard(producers, user['lang'])
                
                await self.safe_edit_message(callback, text, reply_markup=keyboard)
                await safe_answer_callback(callback)
                
            except Exception as e:
                await self.handle_error(callback, e, "отмене удаления продюсера")
