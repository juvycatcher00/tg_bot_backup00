"""
A&R Access handlers - channel access, invite links generation.
"""
from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.methods import GetChatMember, CreateChatInviteLink
from datetime import datetime, timedelta
import time
import logging

from .common import (
    get_database, safe_answer_callback, safe_edit_message,
    safe_edit_message_text, back_button
)

logger = logging.getLogger(__name__)
router = Router()

# A&R channel ID
AR_CHANNEL_ID = -1002848799118


@router.callback_query(F.data == "main_ar")
async def ar_access(callback: CallbackQuery):
    """Handle A&R access button"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Check if user has A&R access (Premium subscription - id 3)
    has_ar_access = await db.get_user_ar_access(callback.from_user.id)

    # Check if user is already in A&R group first
    is_member = False
    try:
        member_info = await callback.bot(GetChatMember(
            chat_id=AR_CHANNEL_ID,
            user_id=callback.from_user.id
        ))
        if member_info.status in ['member', 'administrator', 'creator']:
            is_member = True
    except Exception as e:
        logger.debug(f"Error checking A&R group membership: {e}")

    # If user is already in A&R group
    if is_member:
        message_text = "✅ Вы уже состоите в A&R группе!" if user['lang'] == 'ru' else "✅ You are already a member of the A&R group!"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[back_button(user['lang'])]])
        await safe_edit_message(callback.message, message_text, keyboard)
        await safe_answer_callback(callback)
        return

    # If user is not in group and doesn't have access
    if not has_ar_access:
        if user['lang'] == 'ru':
            message_text = """
🎧 A&R: канал с битами/лупами

❌ Доступ ограничен

Для доступа к A&R каналу необходимо иметь подписку Premium.

Перейдите в раздел "Подписки" для обновления.
            """.strip()
        else:
            message_text = """
🎧 A&R: channel with beats/loops

❌ Access restricted

To access the A&R channel, you need a Premium subscription.

Go to "Subscriptions" section to upgrade.
            """.strip()

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="💎 Подписки" if user['lang'] == 'ru' else "💎 Subscriptions",
                callback_data="main_subscriptions"
            )],
            [back_button(user['lang'])]
        ])

        await safe_edit_message(callback.message, message_text, keyboard)
        await safe_answer_callback(callback)
        return

    # Check if user can generate new link (once per day from FIRST request)
    first_link_time = await db.get_first_ar_invite_time(callback.from_user.id)
    if first_link_time:
        time_diff = datetime.now() - first_link_time
        if time_diff < timedelta(hours=24):
            remaining = timedelta(hours=24) - time_diff
            hours = int(remaining.total_seconds() // 3600)
            minutes = int((remaining.total_seconds() % 3600) // 60)
            if hours > 0:
                time_text = f"{hours}ч {minutes}м" if user['lang'] == 'ru' else f"{hours}h {minutes}m"
            else:
                time_text = f"{minutes}м" if user['lang'] == 'ru' else f"{minutes}m"
            await safe_answer_callback(callback,
                f"⏰ Новая ссылка будет доступна через {time_text}" if user['lang'] == 'ru'
                else f"⏰ New link available in {time_text}",
                show_alert=True
            )
            return

    # User has A&R access and is not in group - generate invite link
    try:
        invite_link_result = await callback.bot(CreateChatInviteLink(
            chat_id=AR_CHANNEL_ID,
            expire_date=int(time.time() + 86400),  # 24 hours from now
            creates_join_request=False
        ))

        if not invite_link_result or not invite_link_result.invite_link:
            raise Exception("Failed to create invite link")

        invite_link = invite_link_result.invite_link

    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"❌ Error generating A&R invite link for user {callback.from_user.id}: {e}")
        logger.error(f"Detailed traceback: {error_details}")

        error_str = str(e).lower()
        if "chat not found" in error_str or "channel not found" in error_str:
            error_msg = "Канал не найден." if user['lang'] == 'ru' else "Channel not found."
        elif "admin" in error_str or "rights" in error_str or "forbidden" in error_str:
            error_msg = "Бот должен быть администратором канала." if user['lang'] == 'ru' else "Bot needs admin rights."
        elif "member_no_longer_participant" in error_str:
            error_msg = "Бот не является участником канала." if user['lang'] == 'ru' else "Bot is not a member."
        else:
            error_msg = str(e)

        message_text = f"❌ Не удалось создать ссылку.\n\n{error_msg}" if user['lang'] == 'ru' else f"❌ Failed to create link.\n\n{error_msg}"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[back_button(user['lang'])]])
        await safe_edit_message(callback.message, message_text, keyboard)
        await safe_answer_callback(callback)
        return

    # Show invite link
    message_text = f"🎧 A&R: канал с битами/лупами - {invite_link}" if user['lang'] == 'ru' else f"🎧 A&R: channel with beats/loops - {invite_link}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🔗 Сгенерировать новую ссылку" if user['lang'] == 'ru' else "🔗 Generate new link",
            callback_data="ar_new_link"
        )],
        [back_button(user['lang'])]
    ])

    await safe_edit_message(callback.message, message_text, keyboard)
    await safe_answer_callback(callback)


@router.callback_query(F.data == "ar_new_link")
async def ar_new_link(callback: CallbackQuery):
    """Generate new A&R invite link"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Check if user still has A&R access
    has_ar_access = await db.get_user_ar_access(callback.from_user.id)
    if not has_ar_access:
        await safe_answer_callback(callback, "❌ Доступ к A&R отозван!" if user['lang'] == 'ru' else "❌ A&R access revoked!")
        return

    # Check if user is already in A&R group
    try:
        member_info = await callback.bot(GetChatMember(
            chat_id=AR_CHANNEL_ID,
            user_id=callback.from_user.id
        ))
        if member_info.status in ['member', 'administrator', 'creator']:
            message_text = "✅ Вы уже состоите в A&R группе!" if user['lang'] == 'ru' else "✅ You are already a member of the A&R group!"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[back_button(user['lang'])]])
            await safe_edit_message(callback.message, message_text, keyboard)
            await safe_answer_callback(callback)
            return
    except Exception as e:
        logger.debug(f"Error checking A&R group membership: {e}")

    # Check if user can generate new link (once per day from FIRST request)
    first_link_time = await db.get_first_ar_invite_time(callback.from_user.id)
    if first_link_time:
        time_diff = datetime.now() - first_link_time
        if time_diff < timedelta(hours=24):
            remaining = timedelta(hours=24) - time_diff
            hours = int(remaining.total_seconds() // 3600)
            minutes = int((remaining.total_seconds() % 3600) // 60)
            if hours > 0:
                time_text = f"{hours}ч {minutes}м" if user['lang'] == 'ru' else f"{hours}h {minutes}m"
            else:
                time_text = f"{minutes}м" if user['lang'] == 'ru' else f"{minutes}m"
            await safe_answer_callback(callback,
                f"⏰ Новая ссылка будет доступна через {time_text}" if user['lang'] == 'ru'
                else f"⏰ New link available in {time_text}",
                show_alert=True
            )
            return

    # Generate new invite link
    try:
        await db.create_ar_invite_link(callback.from_user.id, expires_in_hours=24)

        invite_link_result = await callback.bot(CreateChatInviteLink(
            chat_id=AR_CHANNEL_ID,
            expire_date=int(time.time() + 86400),
            creates_join_request=False
        ))

        if not invite_link_result or not invite_link_result.invite_link:
            raise Exception("Failed to create invite link")

        invite_link = invite_link_result.invite_link

    except Exception as e:
        import traceback
        logger.error(f"❌ Error generating new A&R invite link: {e}")
        logger.error(f"Traceback: {traceback.format_exc()}")

        error_str = str(e).lower()
        if "chat not found" in error_str:
            error_msg = "Канал не найден." if user['lang'] == 'ru' else "Channel not found."
        elif "admin" in error_str or "rights" in error_str:
            error_msg = "Бот должен быть администратором." if user['lang'] == 'ru' else "Bot needs admin rights."
        else:
            error_msg = str(e)

        await safe_answer_callback(callback,
            f"❌ Не удалось создать ссылку: {error_msg}" if user['lang'] == 'ru' else f"❌ Failed to create link: {error_msg}"
        )
        return

    # Update message with new link
    message_text = f"🎧 A&R: канал с битами/лупами - {invite_link}" if user['lang'] == 'ru' else f"🎧 A&R: channel with beats/loops - {invite_link}"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🔗 Сгенерировать новую ссылку" if user['lang'] == 'ru' else "🔗 Generate new link",
            callback_data="ar_new_link"
        )],
        [back_button(user['lang'])]
    ])

    await safe_edit_message(callback.message, message_text, keyboard)
    await safe_answer_callback(callback, "✅ Новая ссылка создана!" if user['lang'] == 'ru' else "✅ New link created!")


@router.callback_query(F.data == "ar_accept")
async def ar_accept(callback: CallbackQuery):
    """Provide invite link if not already a member"""
    db = await get_database()
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    group_id = -1002683541762
    try:
        member = await callback.bot.get_chat_member(chat_id=group_id, user_id=callback.from_user.id)
        if member and member.status not in ("left", "kicked"):
            await safe_answer_callback(callback,
                "Вы уже состоите в A&R-группе" if user['lang'] == 'ru' else "You are already in the A&R group",
                show_alert=True
            )
            return
    except Exception:
        pass

    link = "https://t.me/+D-UiHa8zs145ODZi"
    await safe_edit_message_text(callback, link)
    await safe_answer_callback(callback)
