#!/usr/bin/env python3
"""
Base admin handler class with common functionality
"""

import logging
from typing import Optional, Dict, Any
from aiogram import Router
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from database_init import get_database
from callback_utils import safe_answer_callback, safe_edit_message_text
from utils import safe_send_message
from security_validator import (
    SecurityValidator,
    secure_sanitize_input as sanitize_input,
    secure_validate_telegram_id as validate_telegram_id
)
from enhanced_rate_limiter import enhanced_rate_limit
from texts import Texts, get_text

logger = logging.getLogger(__name__)

class AdminBaseHandler:
    """Base class for admin handlers with common functionality"""
    
    def __init__(self, router: Router):
        self.router = router
        self._setup_handlers()
    
    def _setup_handlers(self):
        """Setup common handlers - to be overridden by subclasses"""
        pass
    
    async def safe_edit_message(self, callback: CallbackQuery, text: str, reply_markup=None, parse_mode=None):
        """Safely edit message or send new one if edit fails"""
        try:
            # INPUT VALIDATION FIX #9: Sanitize text to prevent injection
            if text and isinstance(text, str):
                text = sanitize_input(text)

            await safe_edit_message_text(callback,
                text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
        except Exception:
            # If edit fails, send new message
            await callback.message.answer(
                text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
    
    async def check_admin_access(self, user_id: int, required_permission: str = "moderator") -> bool:
        """Check if user has required admin access"""
        try:
            # INPUT VALIDATION FIX #9: Validate user_id and permission
            if not isinstance(user_id, int) or user_id <= 0:
                logger.warning(f"Invalid user_id in check_admin_access: {user_id}")
                return False

            if required_permission not in ("super_admin", "admin", "moderator"):
                logger.warning(f"Invalid permission type: {required_permission}")
                return False

            db = await get_database()

            if required_permission == "super_admin":
                return await db.is_super_admin(user_id)
            elif required_permission == "admin":
                return await db.is_admin(user_id)
            elif required_permission == "moderator":
                return await db.is_moderator(user_id)
            else:
                return False

        except Exception as e:
            logger.error(f"Error checking admin access for user {user_id}: {e}")
            return False
    
    async def get_user_info(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Get user information"""
        try:
            # INPUT VALIDATION FIX #9: Validate user_id
            if not isinstance(user_id, int) or user_id <= 0:
                logger.warning(f"Invalid user_id in get_user_info: {user_id}")
                return None

            db = await get_database()
            return await db.get_user(user_id)
        except Exception as e:
            logger.error(f"Error getting user info for {user_id}: {e}")
            return None

    async def get_user_role(self, user_id: int) -> str:
        """Get user role"""
        try:
            # INPUT VALIDATION FIX #9: Validate user_id
            if not isinstance(user_id, int) or user_id <= 0:
                logger.warning(f"Invalid user_id in get_user_role: {user_id}")
                return 'user'

            db = await get_database()
            role = await db.get_user_role(user_id)
            return role or 'user'
        except Exception as e:
            logger.error(f"Error getting user role for {user_id}: {e}")
            return 'user'
    
    async def validate_telegram_id_input(self, text: str) -> tuple[bool, Optional[int], str]:
        """Validate telegram ID input"""
        try:
            # Sanitize input
            sanitized_text = sanitize_input(text.strip())
            
            # Validate telegram ID using the validator function
            is_valid, error_msg, telegram_id = validate_telegram_id(sanitized_text)
            
            if not is_valid:
                return False, None, f"❌ {error_msg}"
            
            if telegram_id and telegram_id <= 0:
                return False, None, "❌ Неверный Telegram ID"
            
            return True, telegram_id, ""
            
        except Exception as e:
            logger.error(f"Error validating telegram ID '{text}': {e}")
            return False, None, "❌ Ошибка валидации Telegram ID"
    
    async def handle_access_denied(self, callback: CallbackQuery, message: str = "❌ Access denied!"):
        """Handle access denied cases"""
        await safe_answer_callback(callback, message)
        logger.warning(f"Access denied for user {callback.from_user.id}")
    
    async def handle_error(self, callback: CallbackQuery, error: Exception, context: str = ""):
        """Handle errors in admin operations"""
        error_msg = f"❌ Произошла ошибка"
        if context:
            error_msg += f" при {context}"
        
        await safe_answer_callback(callback, error_msg)
        logger.error(f"Admin operation error for user {callback.from_user.id}: {error}")
    
    def admin_only_filter(self, required_permission: str = "moderator"):
        """Create filter for admin-only handlers"""
        async def filter_func(message_or_callback):
            user_id = message_or_callback.from_user.id
            return await self.check_admin_access(user_id, required_permission)
        return filter_func
