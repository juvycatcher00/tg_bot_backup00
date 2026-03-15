#!/usr/bin/env python3
"""
Base classes and common functionality for handlers to reduce code duplication.

This module provides reusable components for all handlers including:
- Base handler class with common methods
- Error handling utilities
- User validation helpers
- Message sending wrappers
"""

import logging
from typing import Optional, Dict, Any, Union, Tuple
from aiogram import Router
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest

from database_postgresql import Database, get_database
from callback_utils import safe_answer_callback
from utils import safe_send_message, safe_edit_message
from security_validator import SecurityValidator

logger = logging.getLogger(__name__)


class BaseHandler:
    """
    Base class for all handlers providing common functionality.

    Attributes:
        router: Aiogram router for registering handlers
        db: Database instance for data operations
    """

    def __init__(self, router: Router):
        """
        Initialize base handler.

        Args:
            router: Aiogram router instance
        """
        self.router = router
        self.db: Optional[Database] = None
        self._setup_handlers()

    def _setup_handlers(self) -> None:
        """
        Abstract method to setup handlers in derived classes.

        Should be overridden in child classes to register specific handlers.
        """
        pass

    async def get_database(self) -> Database:
        """
        Get or create database connection.

        Returns:
            Database: Active database instance

        Raises:
            Exception: If database connection fails
        """
        if not self.db:
            self.db = await get_database()
        return self.db

    async def get_user_info(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        Retrieve user information from database.

        Args:
            user_id: Telegram user ID

        Returns:
            Dict containing user information or None if not found
        """
        try:
            db = await self.get_database()
            user = await db.get_user(user_id)
            return user
        except Exception as e:
            logger.error(f"Error getting user info for {user_id}: {e}")
            return None

    async def get_user_role(self, user_id: int) -> Optional[str]:
        """
        Get user's administrative role.

        Args:
            user_id: Telegram user ID

        Returns:
            str: Role name ('super_admin', 'admin', 'moderator') or None
        """
        try:
            db = await self.get_database()
            admin = await db.get_admin_by_telegram_id(user_id)
            return admin.get('role') if admin else None
        except Exception as e:
            logger.error(f"Error getting user role for {user_id}: {e}")
            return None

    async def check_admin_access(self, user_id: int,
                                 required_role: str = "moderator") -> bool:
        """
        Verify if user has required admin access level.

        Args:
            user_id: Telegram user ID
            required_role: Minimum required role

        Returns:
            bool: True if user has sufficient access
        """
        role_hierarchy = {
            'moderator': 1,
            'admin': 2,
            'super_admin': 3
        }

        user_role = await self.get_user_role(user_id)
        if not user_role:
            return False

        user_level = role_hierarchy.get(user_role, 0)
        required_level = role_hierarchy.get(required_role, 999)

        return user_level >= required_level

    async def safe_edit_message(self, callback: CallbackQuery,
                               text: str,
                               reply_markup: Optional[InlineKeyboardMarkup] = None,
                               parse_mode: Optional[str] = None) -> bool:
        """
        Safely edit message with error handling.

        Args:
            callback: Callback query containing message to edit
            text: New message text
            reply_markup: Optional inline keyboard
            parse_mode: Optional parse mode for text

        Returns:
            bool: True if successful
        """
        try:
            await callback.message.edit_text(
                text,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )
            return True
        except TelegramBadRequest as e:
            if "message is not modified" in str(e):
                return True  # Not an error, message is already as requested
            logger.error(f"Error editing message: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error editing message: {e}")
            return False

    async def handle_error(self, callback_or_message: Union[CallbackQuery, Message],
                          error: Exception,
                          operation: str) -> None:
        """
        Centralized error handling with user notification.

        Args:
            callback_or_message: Source of the error (callback or message)
            error: Exception that occurred
            operation: Description of operation that failed
        """
        logger.error(f"Error during {operation}: {error}", exc_info=True)

        error_text = f"❌ Произошла ошибка при {operation}"

        try:
            if isinstance(callback_or_message, CallbackQuery):
                await safe_answer_callback(callback_or_message, error_text)
            else:
                await safe_send_message(callback_or_message, error_text)
        except Exception as e:
            logger.error(f"Failed to send error message: {e}")

    async def handle_access_denied(self, callback: CallbackQuery) -> None:
        """
        Handle access denied scenarios.

        Args:
            callback: Callback query from unauthorized user
        """
        await safe_answer_callback(
            callback,
            "⛔ У вас нет доступа к этой функции"
        )

    async def validate_telegram_id_input(self, text: str) -> Tuple[bool, Optional[int], str]:
        """
        Validate and parse Telegram ID from text input.

        Args:
            text: User input containing Telegram ID

        Returns:
            Tuple of (is_valid, telegram_id, error_message)
        """
        if not text:
            return False, None, "❌ Telegram ID не может быть пустым"

        # Sanitize input
        sanitized = SecurityValidator.sanitize_input(text.strip())

        # Validate Telegram ID
        is_valid, error_msg, telegram_id = SecurityValidator.validate_telegram_id(sanitized)

        if not is_valid:
            return False, None, f"❌ {error_msg}"

        return True, telegram_id, ""

    async def validate_numeric_input(self, text: str,
                                    min_value: int = 0,
                                    max_value: int = 999999) -> Tuple[bool, Optional[int], str]:
        """
        Validate numeric input within specified range.

        Args:
            text: User input
            min_value: Minimum allowed value
            max_value: Maximum allowed value

        Returns:
            Tuple of (is_valid, number, error_message)
        """
        if not text:
            return False, None, "❌ Значение не может быть пустым"

        try:
            sanitized = SecurityValidator.sanitize_input(text.strip())
            number = int(sanitized)

            if number < min_value:
                return False, None, f"❌ Значение не может быть меньше {min_value}"

            if number > max_value:
                return False, None, f"❌ Значение не может быть больше {max_value}"

            return True, number, ""

        except (ValueError, TypeError):
            return False, None, "❌ Введите корректное число"


class AdminBaseHandler(BaseHandler):
    """
    Extended base handler for admin-specific operations.

    Provides additional admin-related utilities on top of BaseHandler.
    """

    async def log_admin_action(self, admin_id: int, action: str,
                              target_id: Optional[int] = None,
                              details: Optional[str] = None) -> None:
        """
        Log administrative action for audit purposes.

        Args:
            admin_id: ID of admin performing action
            action: Description of action
            target_id: Optional ID of affected user
            details: Optional additional details
        """
        try:
            db = await self.get_database()
            await db.log_admin_action(
                admin_id=admin_id,
                action=action,
                target_id=target_id,
                details=details
            )
        except Exception as e:
            logger.error(f"Failed to log admin action: {e}")

    async def notify_user(self, user_id: int, message: str,
                         keyboard: Optional[InlineKeyboardMarkup] = None) -> bool:
        """
        Send notification to user.

        Args:
            user_id: Target user's Telegram ID
            message: Notification text
            keyboard: Optional inline keyboard

        Returns:
            bool: True if notification sent successfully
        """
        try:
            # This should use the bot instance to send message
            # For now, we'll return True as placeholder
            # In real implementation, use: await bot.send_message(user_id, message, reply_markup=keyboard)
            logger.info(f"Would send notification to {user_id}: {message}")
            return True
        except Exception as e:
            logger.error(f"Failed to send notification to {user_id}: {e}")
            return False


class MessageProcessor:
    """
    Utility class for processing and validating messages.

    Provides reusable message processing functionality to avoid duplication.
    """

    @staticmethod
    def extract_command_args(text: str) -> Tuple[str, str]:
        """
        Extract command and arguments from message text.

        Args:
            text: Message text containing command

        Returns:
            Tuple of (command, arguments)
        """
        parts = text.strip().split(maxsplit=1)
        command = parts[0] if parts else ""
        args = parts[1] if len(parts) > 1 else ""
        return command, args

    @staticmethod
    def format_user_info(user: Dict[str, Any]) -> str:
        """
        Format user information for display.

        Args:
            user: User dictionary from database

        Returns:
            str: Formatted user information string
        """
        username = user.get('username', 'N/A')
        nickname = user.get('nickname', 'N/A')
        telegram_id = user.get('telegram_id')
        subscription = user.get('subscription_name', 'Без подписки')

        return (
            f"👤 Пользователь: @{username}\n"
            f"📝 Никнейм: {nickname}\n"
            f"🆔 ID: {telegram_id}\n"
            f"💎 Подписка: {subscription}"
        )

    @staticmethod
    def format_error_message(error: Exception, context: str = "") -> str:
        """
        Format error message for user display.

        Args:
            error: Exception that occurred
            context: Optional context description

        Returns:
            str: User-friendly error message
        """
        base_message = "❌ Произошла ошибка"

        if context:
            base_message += f" при {context}"

        # Don't expose internal error details to users
        if isinstance(error, ValueError):
            return f"{base_message}: неверный формат данных"
        elif isinstance(error, PermissionError):
            return f"{base_message}: недостаточно прав"
        else:
            return f"{base_message}. Попробуйте позже."