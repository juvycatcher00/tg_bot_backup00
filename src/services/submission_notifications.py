#!/usr/bin/env python3
"""
Notification service for submission status changes
"""

import logging
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database_postgresql_pgbouncer import get_database

logger = logging.getLogger(__name__)


def get_status_emoji(status: str) -> str:
    """Get emoji for submission status"""
    status_emojis = {
        'pending': '⏳',
        'assigned': '👁️',
        'reviewing': '🔍',
        'approved': '✅',
        'rejected': '❌',
        'revision': '📝',
        'published': '🎉'
    }
    return status_emojis.get(status, '❓')


def get_status_text(status: str, lang: str) -> str:
    """Get localized status text"""
    status_texts = {
        'pending': {'ru': 'В очереди', 'en': 'In queue'},
        'assigned': {'ru': 'Назначено модератору', 'en': 'Assigned to moderator'},
        'reviewing': {'ru': 'На проверке', 'en': 'Under review'},
        'approved': {'ru': 'Одобрено', 'en': 'Approved'},
        'rejected': {'ru': 'Отклонено', 'en': 'Rejected'},
        'revision': {'ru': 'На доработке', 'en': 'Needs revision'},
        'published': {'ru': 'Опубликовано', 'en': 'Published'}
    }
    return status_texts.get(status, {}).get(lang, status)


async def notify_user_status_change(
    bot: Bot,
    submission_id: int,
    old_status: str,
    new_status: str,
    rejection_reason: str = None
):
    """
    Send notification to user about submission status change.

    Args:
        bot: Telegram bot instance
        submission_id: ID of the submission
        old_status: Previous status
        new_status: New status
        rejection_reason: Optional rejection reason (for rejected status)
    """
    try:
        db = await get_database()

        # Get submission and user info
        submission = await db.fetchrow("""
            SELECT s.*, u.telegram_id, u.lang,
                   COALESCE(a.name, p.name) as recipient_name
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.id = $1
        """, submission_id)

        if not submission:
            logger.warning(f"Submission {submission_id} not found for notification")
            return

        telegram_id = submission['telegram_id']
        lang = submission.get('lang', 'ru')
        file_name = submission.get('file_name', 'file')
        recipient = submission.get('recipient_name', 'Unknown')

        status_emoji = get_status_emoji(new_status)
        status_text = get_status_text(new_status, lang)

        # Build notification message based on status
        if new_status == 'approved':
            if lang == 'ru':
                text = (
                    f"🎉 <b>Ваш материал одобрен!</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}\n\n"
                    f"{status_emoji} {status_text}\n\n"
                    f"Ваш файл будет отправлен получателю."
                )
            else:
                text = (
                    f"🎉 <b>Your submission was approved!</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}\n\n"
                    f"{status_emoji} {status_text}\n\n"
                    f"Your file will be sent to the recipient."
                )

        elif new_status == 'rejected':
            if lang == 'ru':
                text = (
                    f"❌ <b>Ваш материал отклонён</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}"
                )
                if rejection_reason:
                    text += f"\n\n💬 <b>Причина:</b> {rejection_reason}"
                text += "\n\nВы можете отправить материал повторно."
            else:
                text = (
                    f"❌ <b>Your submission was rejected</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}"
                )
                if rejection_reason:
                    text += f"\n\n💬 <b>Reason:</b> {rejection_reason}"
                text += "\n\nYou can resubmit your material."

        elif new_status == 'reviewing':
            if lang == 'ru':
                text = (
                    f"🔍 <b>Ваш материал проверяется</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}\n\n"
                    f"{status_emoji} {status_text}\n\n"
                    f"Модератор начал проверку вашего материала."
                )
            else:
                text = (
                    f"🔍 <b>Your submission is being reviewed</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}\n\n"
                    f"{status_emoji} {status_text}\n\n"
                    f"A moderator has started reviewing your material."
                )
        else:
            # Generic status change notification
            if lang == 'ru':
                text = (
                    f"📋 <b>Статус вашей заявки изменён</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}\n\n"
                    f"{status_emoji} {status_text}"
                )
            else:
                text = (
                    f"📋 <b>Your submission status has changed</b>\n\n"
                    f"📁 {file_name}\n"
                    f"🎤 → {recipient}\n\n"
                    f"{status_emoji} {status_text}"
                )

        # Create keyboard with action buttons
        # For approved status, use special callback that clears notifications
        if new_status == 'approved':
            callback_data = "my_submissions_clear"
        else:
            callback_data = "my_submissions"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📋 Мои отправки" if lang == 'ru' else "📋 My Submissions",
                callback_data=callback_data
            )]
        ])

        # Send notification
        sent_message = await bot.send_message(
            chat_id=telegram_id,
            text=text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )

        # Save message_id for approved notifications (to delete later)
        if new_status == 'approved' and sent_message:
            try:
                await db.execute(
                    "UPDATE submissions SET notification_message_id = $1 WHERE id = $2",
                    sent_message.message_id, submission_id
                )
            except Exception as e:
                logger.warning(f"Failed to save notification message_id: {e}")

        logger.info(f"Sent notification to user {telegram_id} about submission {submission_id} status change to {new_status}")

    except Exception as e:
        logger.error(f"Failed to send notification for submission {submission_id}: {e}")


async def notify_moderators_new_submission(bot: Bot, submission_id: int):
    """
    Notify moderators about a new high-priority submission.
    Only notifies for VIP submissions (priority >= 90).
    """
    try:
        db = await get_database()

        # Check if submission is high priority
        submission = await db.fetchrow("""
            SELECT s.*, COALESCE(a.name, p.name) as recipient_name
            FROM submissions s
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.id = $1 AND s.priority >= 90
        """, submission_id)

        if not submission:
            return  # Not a VIP submission

        # Get all active moderators
        moderators = await db.fetch("""
            SELECT telegram_id FROM users
            WHERE role IN ('moderator', 'admin', 'super_admin')
            AND is_active = true
        """)

        if not moderators:
            return

        file_name = submission.get('file_name', 'file')[:20]
        recipient = submission.get('recipient_name', 'Unknown')[:20]

        text = (
            f"🔴 <b>VIP заявка!</b>\n\n"
            f"📁 {file_name}\n"
            f"🎤 → {recipient}\n"
            f"⭐ Приоритет: {submission['priority']}\n\n"
            f"Требуется срочная обработка."
        )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="📥 Взять в работу",
                callback_data=f"mod_take_{submission_id}"
            )]
        ])

        for mod in moderators:
            try:
                await bot.send_message(
                    chat_id=mod['telegram_id'],
                    text=text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.warning(f"Failed to notify moderator {mod['telegram_id']}: {e}")

    except Exception as e:
        logger.error(f"Failed to notify moderators about submission {submission_id}: {e}")
