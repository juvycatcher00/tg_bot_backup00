"""
Bot Settings Admin Handlers
Handlers for managing bot-wide settings (channel subscription, etc.)
"""

import logging
from typing import List

from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from .base import AdminBaseHandler
from database_postgresql_pgbouncer import get_database
from callback_utils import safe_answer_callback, safe_edit_message_text

logger = logging.getLogger(__name__)


class BotSettingsStates(StatesGroup):
    """FSM states for bot settings"""
    waiting_channel_input = State()


class BotSettingsHandler(AdminBaseHandler):
    """Handler for bot settings management"""

    def _setup_handlers(self):
        """Setup bot settings handlers"""
        # Main settings menu
        self.router.callback_query.register(
            self.show_bot_settings_menu,
            F.data == "admin_bot_settings"
        )

        # Channel subscription settings
        self.router.callback_query.register(
            self.show_channel_subscription_settings,
            F.data == "admin_channel_sub_settings"
        )

        # Toggle channel subscription requirement
        self.router.callback_query.register(
            self.toggle_channel_subscription,
            F.data == "admin_toggle_channel_sub"
        )

        # Manage channels list
        self.router.callback_query.register(
            self.show_channels_list,
            F.data == "admin_channels_list"
        )

        # Add channel
        self.router.callback_query.register(
            self.start_add_channel,
            F.data == "admin_add_channel"
        )

        # Remove channel
        self.router.callback_query.register(
            self.remove_channel,
            F.data.startswith("admin_remove_channel_")
        )

        # Message handler for channel input
        self.router.message.register(
            self.process_channel_input,
            BotSettingsStates.waiting_channel_input
        )

        # Toggle partner button
        self.router.callback_query.register(
            self.toggle_partner_button,
            F.data == "admin_toggle_partner_btn"
        )

        # Toggle ads after submission
        self.router.callback_query.register(
            self.toggle_ads_after_submission,
            F.data == "admin_toggle_ads"
        )

    async def show_bot_settings_menu(self, callback: CallbackQuery):
        """Show main bot settings menu"""
        await safe_answer_callback(callback)

        # Check admin access
        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        # Get current settings
        is_sub_required = await db.is_channel_subscription_required()
        channels = await db.get_required_channels()
        show_partner = await db.get_bot_setting('show_partner_button', 'true') == 'true'
        show_ads = await db.get_bot_setting('show_ads_after_submission', 'true') == 'true'

        sub_emoji = "✅" if is_sub_required else "❌"
        partner_emoji = "✅" if show_partner else "❌"
        ads_emoji = "✅" if show_ads else "❌"

        text = (
            "<b>⚙️ Настройки бота</b>\n\n"
            f"📢 Подписка на каналы: {sub_emoji}\n"
            f"🤝 Кнопка «Партнер Проекта»: {partner_emoji}\n"
            f"📣 Реклама после отправки: {ads_emoji}\n"
        )

        partner_btn_text = f"{'🔴' if show_partner else '🟢'} Партнер Проекта"
        ads_btn_text = f"{'🔴' if show_ads else '🟢'} Реклама"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📢 Подписка на каналы",
                callback_data="admin_channel_sub_settings"
            )],
            [InlineKeyboardButton(
                text=partner_btn_text,
                callback_data="admin_toggle_partner_btn"
            )],
            [InlineKeyboardButton(
                text=ads_btn_text,
                callback_data="admin_toggle_ads"
            )],
            [InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data="moderation_panel"
            )]
        ])

        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode="HTML")

    async def show_channel_subscription_settings(self, callback: CallbackQuery):
        """Show channel subscription settings"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        is_sub_required = await db.is_channel_subscription_required()
        channels = await db.get_required_channels()

        status_emoji = "✅" if is_sub_required else "❌"
        toggle_text = "🔴 Выключить" if is_sub_required else "🟢 Включить"

        text = (
            "<b>📢 Обязательная подписка на каналы</b>\n\n"
            f"<b>Статус:</b> {status_emoji} {'Включено' if is_sub_required else 'Выключено'}\n\n"
            "При включении этой функции новые пользователи должны подписаться "
            "на указанные каналы перед использованием бота.\n\n"
            f"<b>Обязательные каналы ({len(channels)}):</b>\n"
        )

        if channels:
            for ch in channels:
                text += f"• {ch}\n"
        else:
            text += "<i>Каналы не добавлены</i>\n"

        buttons = [
            [InlineKeyboardButton(
                text=toggle_text,
                callback_data="admin_toggle_channel_sub"
            )],
            [InlineKeyboardButton(
                text="📋 Управление каналами",
                callback_data="admin_channels_list"
            )],
            [InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data="admin_bot_settings"
            )]
        ]

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode="HTML")

    async def toggle_channel_subscription(self, callback: CallbackQuery):
        """Toggle channel subscription requirement on/off"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        # Get current state and toggle
        is_currently_required = await db.is_channel_subscription_required()
        new_state = not is_currently_required

        # Check if there are channels configured when enabling
        if new_state:
            channels = await db.get_required_channels()
            if not channels:
                await callback.answer(
                    "❌ Сначала добавьте хотя бы один канал!",
                    show_alert=True
                )
                return

        # Update setting
        success = await db.set_channel_subscription_required(new_state)

        if success:
            status = "включена" if new_state else "выключена"
            await callback.answer(f"✅ Обязательная подписка {status}", show_alert=True)
            logger.info(f"Channel subscription requirement toggled to {new_state} by admin {callback.from_user.id}")
        else:
            await callback.answer("❌ Ошибка при сохранении", show_alert=True)

        # Refresh the settings page
        await self.show_channel_subscription_settings(callback)

    async def show_channels_list(self, callback: CallbackQuery):
        """Show list of required channels with management options"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()
        channels = await db.get_required_channels()

        text = (
            "<b>📋 Управление каналами</b>\n\n"
            "Список каналов для обязательной подписки:\n\n"
        )

        buttons = []

        if channels:
            for i, ch in enumerate(channels, 1):
                text += f"{i}. {ch}\n"
                # Add remove button for each channel
                buttons.append([InlineKeyboardButton(
                    text=f"❌ Удалить {ch}",
                    callback_data=f"admin_remove_channel_{i-1}"
                )])
        else:
            text += "<i>Каналы не добавлены</i>\n"

        text += "\n<b>Формат:</b> @channelname или -100xxxxxxxxxx"

        buttons.append([InlineKeyboardButton(
            text="➕ Добавить канал",
            callback_data="admin_add_channel"
        )])

        buttons.append([InlineKeyboardButton(
            text="⬅️ Назад",
            callback_data="admin_channel_sub_settings"
        )])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode="HTML")

    async def start_add_channel(self, callback: CallbackQuery, state: FSMContext):
        """Start adding a new channel"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        text = (
            "<b>➕ Добавление канала</b>\n\n"
            "Отправьте username канала в формате:\n"
            "• <code>@channelname</code>\n"
            "• или ID канала: <code>-100xxxxxxxxxx</code>\n\n"
            "Бот должен быть администратором канала для проверки подписки.\n\n"
            "<i>Отправьте /cancel для отмены</i>"
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="❌ Отмена",
                callback_data="admin_channels_list"
            )]
        ])

        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode="HTML")
        await state.set_state(BotSettingsStates.waiting_channel_input)

    async def process_channel_input(self, message: Message, state: FSMContext):
        """Process channel input from admin"""
        # Check for cancel
        if message.text and message.text.lower() == '/cancel':
            await state.clear()
            await message.answer("❌ Отменено")
            return

        channel = message.text.strip() if message.text else ""

        # Validate channel format
        if not channel:
            await message.answer("❌ Пустой ввод. Попробуйте снова.")
            return

        # Ensure channel starts with @ or is a numeric ID
        if not channel.startswith('@') and not channel.startswith('-100'):
            # Try to add @ prefix
            if channel.replace('-', '').isdigit():
                pass  # It's a numeric ID, keep as is
            else:
                channel = '@' + channel

        db = await get_database()

        # Get current channels
        channels = await db.get_required_channels()

        # Check if already exists
        if channel in channels:
            await message.answer("⚠️ Этот канал уже добавлен.")
            await state.clear()
            return

        # Add new channel
        channels.append(channel)
        success = await db.set_required_channels(channels)

        if success:
            await message.answer(
                f"✅ Канал {channel} добавлен!\n\n"
                f"Всего каналов: {len(channels)}"
            )
            logger.info(f"Channel {channel} added by admin {message.from_user.id}")
        else:
            await message.answer("❌ Ошибка при сохранении канала")

        await state.clear()

    async def remove_channel(self, callback: CallbackQuery):
        """Remove a channel from the list"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        # Get channel index from callback data
        try:
            index = int(callback.data.replace("admin_remove_channel_", ""))
        except ValueError:
            await callback.answer("❌ Неверный индекс", show_alert=True)
            return

        db = await get_database()
        channels = await db.get_required_channels()

        if index < 0 or index >= len(channels):
            await callback.answer("❌ Канал не найден", show_alert=True)
            return

        removed_channel = channels.pop(index)
        success = await db.set_required_channels(channels)

        if success:
            await callback.answer(f"✅ Канал {removed_channel} удален", show_alert=True)
            logger.info(f"Channel {removed_channel} removed by admin {callback.from_user.id}")
        else:
            await callback.answer("❌ Ошибка при удалении", show_alert=True)

        # Refresh the channels list
        await self.show_channels_list(callback)

    async def toggle_partner_button(self, callback: CallbackQuery):
        """Toggle partner button visibility in main menu"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        # Get current state and toggle
        current = await db.get_bot_setting('show_partner_button', 'true') == 'true'
        new_state = not current

        # Update setting
        success = await db.set_bot_setting(
            'show_partner_button',
            'true' if new_state else 'false',
            'Показывать кнопку Партнер Проекта в главном меню'
        )

        if success:
            status = "включена" if new_state else "выключена"
            await callback.answer(f"✅ Кнопка «Партнер Проекта» {status}", show_alert=True)
            logger.info(f"Partner button toggled to {new_state} by admin {callback.from_user.id}")
        else:
            await callback.answer("❌ Ошибка при сохранении", show_alert=True)

        # Refresh settings menu
        await self.show_bot_settings_menu(callback)

    async def toggle_ads_after_submission(self, callback: CallbackQuery):
        """Toggle ads after file submission"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "admin"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        # Get current state and toggle
        current = await db.get_bot_setting('show_ads_after_submission', 'true') == 'true'
        new_state = not current

        # Update setting
        success = await db.set_bot_setting(
            'show_ads_after_submission',
            'true' if new_state else 'false',
            'Показывать рекламу после отправки файлов'
        )

        if success:
            status = "включена" if new_state else "выключена"
            await callback.answer(f"✅ Реклама после отправки {status}", show_alert=True)
            logger.info(f"Ads after submission toggled to {new_state} by admin {callback.from_user.id}")
        else:
            await callback.answer("❌ Ошибка при сохранении", show_alert=True)

        # Refresh settings menu
        await self.show_bot_settings_menu(callback)


# Create router instance
router = Router(name="bot_settings_admin")
bot_settings_handler = BotSettingsHandler(router)


def get_bot_settings_router() -> Router:
    """Get the bot settings router"""
    return router
