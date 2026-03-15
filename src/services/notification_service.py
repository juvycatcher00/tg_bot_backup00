"""
Notification Service

Handles all notification logic:
- Daily "Limits Updated" notification (10:00 MSK)
- Unused limits reminder (3-4 hours after last file)
- Inactivity reminder (3 days, then weekly)
- Scheduled broadcasts processing
"""

import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import pytz
import asyncio

from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.exceptions import TelegramForbiddenError, TelegramBadRequest

from database_init import get_database

logger = logging.getLogger(__name__)

# Moscow timezone
MSK = pytz.timezone('Europe/Moscow')

# Constants
UNUSED_LIMITS_DELAY_HOURS = 3  # Send reminder 3 hours after last file
INACTIVITY_FIRST_REMINDER_DAYS = 3  # First reminder after 3 days
INACTIVITY_REPEAT_DAYS = 7  # Then repeat weekly
BROADCAST_BATCH_SIZE = 30  # Users per batch for broadcasts
BROADCAST_BATCH_DELAY = 1.0  # Seconds between batches


class NotificationService:
    """Service for sending notifications to users."""

    def __init__(self):
        self._initialized = False

    async def send_limits_updated_notifications(self, bot: Bot) -> int:
        """
        Send 'Limits Updated!' notification to all opted-in users.
        Called daily at 10:00 MSK.

        Returns:
            Number of successfully sent notifications
        """
        logger.info("📢 Starting limits_updated notifications...")
        sent_count = 0
        failed_count = 0

        try:
            db = await get_database()

            # Get users who have opt-in for limits_updated notifications
            # and have limited subscriptions (1, 2, 3 - not UNLIMITED)
            users = await db.fetch("""
                SELECT u.id, u.telegram_id, u.lang, u.subscription_id,
                       s.name_ru, s.name_en, s.beats_limit, s.loops_limit
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                LEFT JOIN user_notification_settings uns ON u.id = uns.user_id
                WHERE u.is_active = TRUE
                AND u.is_blocked = FALSE
                AND u.subscription_id IN (1, 2, 3)  -- Not UNLIMITED
                AND (uns.limits_updated IS NULL OR uns.limits_updated = TRUE)
            """)

            if not users:
                logger.info("No users to notify about limits update")
                return 0

            logger.info(f"Found {len(users)} users for limits_updated notification")

            for user in users:
                try:
                    lang = user.get('lang', 'ru')

                    # Create message
                    if lang == 'ru':
                        text = (
                            '<tg-emoji emoji-id="5328150786046175119">🔄</tg-emoji> <b>Лимиты обновлены!</b>\n\n'
                            "Ваши ежедневные лимиты восстановлены.\n"
                            'Удачных отправок! <tg-emoji emoji-id="5267093681290091220">🎵</tg-emoji>'
                        )
                    else:
                        text = (
                            '<tg-emoji emoji-id="5328150786046175119">🔄</tg-emoji> <b>Limits Updated!</b>\n\n'
                            "Your daily limits have been refreshed.\n"
                            'Good luck with your submissions! <tg-emoji emoji-id="5267093681290091220">🎵</tg-emoji>'
                        )

                    # Main menu button
                    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="🏠 Главное меню" if lang == 'ru' else "🏠 Main Menu",
                            callback_data="main_menu"
                        )
                    ]])

                    await bot.send_message(
                        chat_id=user['telegram_id'],
                        text=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )

                    # Log notification
                    await self._log_notification(db, user['id'], 'limits_updated')
                    sent_count += 1

                    # Small delay to avoid rate limits
                    if sent_count % 30 == 0:
                        await asyncio.sleep(1)

                except TelegramForbiddenError:
                    # User blocked the bot
                    await self._mark_user_blocked(db, user['telegram_id'])
                    failed_count += 1
                except Exception as e:
                    logger.error(f"Error sending limits_updated to {user['telegram_id']}: {e}")
                    failed_count += 1

            logger.info(f"✅ limits_updated notifications: sent={sent_count}, failed={failed_count}")
            return sent_count

        except Exception as e:
            logger.error(f"Error in send_limits_updated_notifications: {e}", exc_info=True)
            return sent_count

    async def send_unused_limits_reminders(self, bot: Bot) -> int:
        """
        Send reminder to users who have unused limits.
        Triggered 3 hours after their last file upload.

        Returns:
            Number of successfully sent reminders
        """
        logger.info("📢 Checking for unused limits reminders...")
        sent_count = 0

        try:
            db = await get_database()
            now = datetime.now(MSK)

            # Find users who:
            # 1. Sent a file 3-4 hours ago
            # 2. Still have remaining limits
            # 3. Haven't received this reminder today
            # 4. Have opt-in for this notification
            cutoff_start = now - timedelta(hours=UNUSED_LIMITS_DELAY_HOURS + 1)
            cutoff_end = now - timedelta(hours=UNUSED_LIMITS_DELAY_HOURS)
            today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

            users = await db.fetch("""
                SELECT u.id, u.telegram_id, u.lang,
                       u.last_file_sent_at,
                       s.beats_limit, s.loops_limit,
                       COALESCE((SELECT COUNT(*) FROM user_files uf
                                 WHERE uf.user_id = u.id
                                 AND uf.file_type = 'beats'
                                 AND uf.upload_date::date = CURRENT_DATE), 0) as beats_sent_today,
                       COALESCE((SELECT COUNT(*) FROM user_files uf
                                 WHERE uf.user_id = u.id
                                 AND uf.file_type = 'loops'
                                 AND uf.upload_date::date = CURRENT_DATE), 0) as loops_sent_today
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                LEFT JOIN user_notification_settings uns ON u.id = uns.user_id
                WHERE u.is_active = TRUE
                AND u.is_blocked = FALSE
                AND u.last_file_sent_at IS NOT NULL
                AND u.last_file_sent_at BETWEEN $1 AND $2
                AND u.subscription_id IN (1, 2, 3)  -- Not UNLIMITED
                AND (u.last_limits_reminder_at IS NULL OR u.last_limits_reminder_at < $3)
                AND (uns.limits_reminder IS NULL OR uns.limits_reminder = TRUE)
            """, cutoff_start.replace(tzinfo=None), cutoff_end.replace(tzinfo=None),
                today_start.replace(tzinfo=None))

            if not users:
                logger.info("No users for unused limits reminder")
                return 0

            logger.info(f"Found {len(users)} users for unused limits reminder")

            for user in users:
                try:
                    lang = user.get('lang', 'ru')
                    # Calculate actual remaining limits
                    beats_limit = user.get('beats_limit', 0) or 0
                    loops_limit = user.get('loops_limit', 0) or 0
                    beats_sent = user.get('beats_sent_today', 0) or 0
                    loops_sent = user.get('loops_sent_today', 0) or 0

                    beats = max(0, beats_limit - beats_sent)
                    loops = max(0, loops_limit - loops_sent)

                    # Skip if no remaining limits
                    if beats == 0 and loops == 0:
                        continue

                    # Build limits text
                    limits_parts = []
                    if beats > 0:
                        limits_parts.append(f"🎵 {beats} {'бит' if lang == 'ru' else 'beat'}{'ов' if lang == 'ru' and beats > 1 else 's' if lang != 'ru' and beats > 1 else ''}")
                    if loops > 0:
                        limits_parts.append(f"🔁 {loops} {'луп' if lang == 'ru' else 'loop'}{'ов' if lang == 'ru' and loops > 1 else 's' if lang != 'ru' and loops > 1 else ''}")

                    limits_text = ", ".join(limits_parts)

                    if lang == 'ru':
                        text = (
                            f'<tg-emoji emoji-id="5462932554921290978">⏰</tg-emoji> <b>Не забудьте использовать лимиты!</b>\n\n'
                            f"У вас осталось: {limits_text}\n\n"
                            f"Успейте отправить, пока они не сгорели!"
                        )
                    else:
                        text = (
                            f'<tg-emoji emoji-id="5462932554921290978">⏰</tg-emoji> <b>Don\'t forget to use your limits!</b>\n\n'
                            f"You still have: {limits_text}\n\n"
                            f"Send before they expire!"
                        )

                    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="🏠 Главное меню" if lang == 'ru' else "🏠 Main Menu",
                            callback_data="main_menu"
                        )
                    ]])

                    await bot.send_message(
                        chat_id=user['telegram_id'],
                        text=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )

                    # Update last reminder time
                    await db.execute("""
                        UPDATE users SET last_limits_reminder_at = $1 WHERE id = $2
                    """, now.replace(tzinfo=None), user['id'])

                    await self._log_notification(db, user['id'], 'limits_reminder')
                    sent_count += 1

                except TelegramForbiddenError:
                    await self._mark_user_blocked(db, user['telegram_id'])
                except Exception as e:
                    logger.error(f"Error sending unused limits reminder to {user['telegram_id']}: {e}")

            logger.info(f"✅ Unused limits reminders sent: {sent_count}")
            return sent_count

        except Exception as e:
            logger.error(f"Error in send_unused_limits_reminders: {e}", exc_info=True)
            return sent_count

    async def send_inactivity_reminders(self, bot: Bot) -> int:
        """
        Send reminder to inactive users.
        - First reminder after 3 days of inactivity
        - Then weekly reminders

        Returns:
            Number of successfully sent reminders
        """
        logger.info("📢 Checking for inactivity reminders...")
        sent_count = 0

        try:
            db = await get_database()
            now = datetime.now(MSK)

            # Users inactive for 3+ days who haven't received first reminder
            first_reminder_cutoff = now - timedelta(days=INACTIVITY_FIRST_REMINDER_DAYS)
            weekly_reminder_cutoff = now - timedelta(days=INACTIVITY_REPEAT_DAYS)

            users = await db.fetch("""
                SELECT u.id, u.telegram_id, u.lang, u.last_file_sent_at,
                       u.last_inactivity_reminder_at, u.subscription_id,
                       s.name_ru, s.name_en
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                LEFT JOIN user_notification_settings uns ON u.id = uns.user_id
                WHERE u.is_active = TRUE
                AND u.is_blocked = FALSE
                AND (uns.inactivity_reminder IS NULL OR uns.inactivity_reminder = TRUE)
                AND (
                    -- First reminder: inactive for 3+ days, no reminder sent yet
                    (
                        (u.last_file_sent_at IS NULL OR u.last_file_sent_at < $1)
                        AND u.last_inactivity_reminder_at IS NULL
                    )
                    OR
                    -- Weekly reminder: inactive and last reminder was 7+ days ago
                    (
                        (u.last_file_sent_at IS NULL OR u.last_file_sent_at < $1)
                        AND u.last_inactivity_reminder_at IS NOT NULL
                        AND u.last_inactivity_reminder_at < $2
                    )
                )
            """, first_reminder_cutoff.replace(tzinfo=None),
                weekly_reminder_cutoff.replace(tzinfo=None))

            if not users:
                logger.info("No users for inactivity reminder")
                return 0

            logger.info(f"Found {len(users)} users for inactivity reminder")

            for user in users:
                try:
                    lang = user.get('lang', 'ru')
                    sub_name = user.get('name_ru' if lang == 'ru' else 'name_en', '')

                    if lang == 'ru':
                        text = (
                            '<tg-emoji emoji-id="5267361545515440636">👋</tg-emoji> <b>Давно не виделись!</b>\n\n'
                            "Привет! Ты давно не отправлял новый материал!"
                        )
                    else:
                        text = (
                            '<tg-emoji emoji-id="5267361545515440636">👋</tg-emoji> <b>We miss you!</b>\n\n'
                            "Hey! You haven't sent any new material recently!"
                        )

                    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="🏠 Главное меню" if lang == 'ru' else "🏠 Main Menu",
                            callback_data="main_menu"
                        )
                    ]])

                    await bot.send_message(
                        chat_id=user['telegram_id'],
                        text=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )

                    # Update last reminder time
                    await db.execute("""
                        UPDATE users SET last_inactivity_reminder_at = $1 WHERE id = $2
                    """, now.replace(tzinfo=None), user['id'])

                    await self._log_notification(db, user['id'], 'inactivity')
                    sent_count += 1

                    if sent_count % 30 == 0:
                        await asyncio.sleep(1)

                except TelegramForbiddenError:
                    await self._mark_user_blocked(db, user['telegram_id'])
                except Exception as e:
                    logger.error(f"Error sending inactivity reminder to {user['telegram_id']}: {e}")

            logger.info(f"✅ Inactivity reminders sent: {sent_count}")
            return sent_count

        except Exception as e:
            logger.error(f"Error in send_inactivity_reminders: {e}", exc_info=True)
            return sent_count

    async def process_scheduled_broadcasts(self, bot: Bot) -> int:
        """
        Process and send scheduled broadcasts.
        Called every 5 minutes.

        Returns:
            Number of broadcasts processed
        """
        try:
            db = await get_database()
            now = datetime.now(MSK)

            # Get broadcasts that are due
            broadcasts = await db.fetch("""
                SELECT * FROM scheduled_broadcasts
                WHERE status = 'pending'
                AND (scheduled_at IS NULL OR scheduled_at <= $1)
                ORDER BY created_at
                LIMIT 5
            """, now.replace(tzinfo=None))

            if not broadcasts:
                return 0

            processed = 0
            for broadcast in broadcasts:
                try:
                    await self._send_broadcast(bot, db, broadcast)
                    processed += 1
                except Exception as e:
                    logger.error(f"Error processing broadcast {broadcast['id']}: {e}", exc_info=True)
                    await db.execute("""
                        UPDATE scheduled_broadcasts
                        SET status = 'failed', error_message = $1, completed_at = $2
                        WHERE id = $3
                    """, str(e), now.replace(tzinfo=None), broadcast['id'])

            return processed

        except Exception as e:
            logger.error(f"Error in process_scheduled_broadcasts: {e}", exc_info=True)
            return 0

    async def _send_broadcast(self, bot: Bot, db, broadcast: dict) -> None:
        """Send a single broadcast to all target users."""
        broadcast_id = broadcast['id']
        now = datetime.now(MSK)

        logger.info(f"📢 Starting broadcast {broadcast_id}...")

        # Mark as sending
        await db.execute("""
            UPDATE scheduled_broadcasts
            SET status = 'sending', started_at = $1
            WHERE id = $2
        """, now.replace(tzinfo=None), broadcast_id)

        # Get target users based on audience
        target = broadcast.get('target_audience', 'all')

        # Handle single user broadcast
        if target.startswith('single_'):
            single_telegram_id = int(target.replace('single_', ''))
            users = await db.fetch("""
                SELECT u.id, u.telegram_id, u.lang
                FROM users u
                WHERE u.telegram_id = $1
            """, single_telegram_id)
        else:
            query_conditions = ["u.is_active = TRUE", "u.is_blocked = FALSE"]
            # Broadcasts are always enabled - no opt-out check

            if target == 'free':
                query_conditions.append("u.subscription_id = 1")
            elif target == 'pro':
                query_conditions.append("u.subscription_id = 2")
            elif target == 'premium':
                query_conditions.append("u.subscription_id = 3")
            elif target == 'unlimited':
                query_conditions.append("u.subscription_id = 4")
            # 'all' - no filter

            where_clause = " AND ".join(query_conditions)

            users = await db.fetch(f"""
                SELECT u.id, u.telegram_id, u.lang
                FROM users u
                WHERE {where_clause}
            """)

        # Update recipients count
        await db.execute("""
            UPDATE scheduled_broadcasts SET recipients_count = $1 WHERE id = $2
        """, len(users), broadcast_id)

        logger.info(f"Broadcast {broadcast_id}: targeting {len(users)} users")

        sent_count = 0
        failed_count = 0

        # Build keyboard if buttons provided
        keyboard = None
        if broadcast.get('buttons'):
            buttons = broadcast['buttons']
            # Parse JSON if buttons is a string
            if isinstance(buttons, str):
                try:
                    import json
                    buttons = json.loads(buttons)
                except:
                    buttons = []
            if isinstance(buttons, list) and buttons:
                keyboard_rows = []
                for btn in buttons:
                    if btn.get('url'):
                        keyboard_rows.append([InlineKeyboardButton(
                            text=btn.get('text', 'Link'),
                            url=btn['url']
                        )])
                    elif btn.get('callback_data'):
                        keyboard_rows.append([InlineKeyboardButton(
                            text=btn.get('text', 'Button'),
                            callback_data=btn['callback_data']
                        )])
                if keyboard_rows:
                    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_rows)

        # Send to users in batches
        for i, user in enumerate(users):
            try:
                lang = user.get('lang', 'ru')

                # Use localized message if available
                text = broadcast.get('message_text_en') if lang == 'en' and broadcast.get('message_text_en') else broadcast['message_text']

                if broadcast.get('media_type') == 'photo' and broadcast.get('media_file_id'):
                    await bot.send_photo(
                        chat_id=user['telegram_id'],
                        photo=broadcast['media_file_id'],
                        caption=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )
                elif broadcast.get('media_type') == 'video' and broadcast.get('media_file_id'):
                    await bot.send_video(
                        chat_id=user['telegram_id'],
                        video=broadcast['media_file_id'],
                        caption=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )
                elif broadcast.get('media_type') == 'document' and broadcast.get('media_file_id'):
                    await bot.send_document(
                        chat_id=user['telegram_id'],
                        document=broadcast['media_file_id'],
                        caption=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )
                else:
                    await bot.send_message(
                        chat_id=user['telegram_id'],
                        text=text,
                        parse_mode='HTML',
                        reply_markup=keyboard
                    )

                sent_count += 1

                # Update progress periodically
                if sent_count % 100 == 0:
                    await db.execute("""
                        UPDATE scheduled_broadcasts
                        SET sent_count = $1, failed_count = $2
                        WHERE id = $3
                    """, sent_count, failed_count, broadcast_id)

                # Rate limiting
                if (i + 1) % BROADCAST_BATCH_SIZE == 0:
                    await asyncio.sleep(BROADCAST_BATCH_DELAY)

            except TelegramForbiddenError:
                await self._mark_user_blocked(db, user['telegram_id'])
                failed_count += 1
            except Exception as e:
                logger.error(f"Error sending broadcast to {user['telegram_id']}: {e}")
                failed_count += 1

        # Mark as completed
        await db.execute("""
            UPDATE scheduled_broadcasts
            SET status = 'completed',
                sent_count = $1,
                failed_count = $2,
                completed_at = $3
            WHERE id = $4
        """, sent_count, failed_count, datetime.now(MSK).replace(tzinfo=None), broadcast_id)

        logger.info(f"✅ Broadcast {broadcast_id} completed: sent={sent_count}, failed={failed_count}")

    async def _log_notification(self, db, user_id: int, notification_type: str,
                                metadata: dict = None) -> None:
        """Log sent notification to prevent spam."""
        try:
            await db.execute("""
                INSERT INTO notification_log (user_id, notification_type, metadata)
                VALUES ($1, $2, $3)
            """, user_id, notification_type,
                metadata if metadata else None)
        except Exception as e:
            logger.error(f"Error logging notification: {e}")

    async def _mark_user_blocked(self, db, telegram_id: int) -> None:
        """Mark user as blocked (they blocked the bot)."""
        try:
            await db.execute("""
                UPDATE users SET is_blocked = TRUE WHERE telegram_id = $1
            """, telegram_id)
            logger.info(f"Marked user {telegram_id} as blocked")
        except Exception as e:
            logger.error(f"Error marking user blocked: {e}")

    async def get_user_notification_settings(self, user_id: int) -> Dict[str, bool]:
        """Get notification settings for a user."""
        db = await get_database()
        result = await db.fetchrow("""
            SELECT limits_updated, limits_reminder, inactivity_reminder, broadcasts
            FROM user_notification_settings
            WHERE user_id = $1
        """, user_id)

        if result:
            return dict(result)

        # Default settings (all enabled)
        return {
            'limits_updated': True,
            'limits_reminder': True,
            'inactivity_reminder': True,
            'broadcasts': True
        }

    async def update_user_notification_settings(self, user_id: int,
                                                  setting: str, value: bool) -> bool:
        """Update a specific notification setting for a user."""
        if setting not in ['limits_updated', 'limits_reminder',
                           'inactivity_reminder', 'broadcasts']:
            return False

        db = await get_database()
        try:
            await db.execute(f"""
                INSERT INTO user_notification_settings (user_id, {setting})
                VALUES ($1, $2)
                ON CONFLICT (user_id) DO UPDATE SET {setting} = $2
            """, user_id, value)
            return True
        except Exception as e:
            logger.error(f"Error updating notification setting: {e}")
            return False


# Global singleton instance
notification_service = NotificationService()
