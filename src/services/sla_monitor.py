#!/usr/bin/env python3
"""
SLA monitoring service for submissions.
Periodically checks for submissions that have breached their SLA deadlines.
"""

import asyncio
import logging
from datetime import datetime
from aiogram import Bot
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from database_postgresql_pgbouncer import get_database

logger = logging.getLogger(__name__)


class SLAMonitor:
    """Background service for monitoring SLA breaches"""

    def __init__(self, bot: Bot, check_interval: int = 300):
        """
        Initialize SLA monitor.

        Args:
            bot: Telegram bot instance for sending notifications
            check_interval: How often to check for SLA breaches (in seconds, default 5 minutes)
        """
        self.bot = bot
        self.check_interval = check_interval
        self._running = False
        self._task = None

    async def start(self):
        """Start the SLA monitoring task"""
        if self._running:
            logger.warning("SLA monitor already running")
            return

        self._running = True
        self._task = asyncio.create_task(self._monitor_loop())
        logger.info(f"SLA monitor started (interval: {self.check_interval}s)")

    async def stop(self):
        """Stop the SLA monitoring task"""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("SLA monitor stopped")

    async def _monitor_loop(self):
        """Main monitoring loop"""
        while self._running:
            try:
                await self._check_sla_breaches()
            except Exception as e:
                logger.error(f"Error in SLA monitor loop: {e}")

            await asyncio.sleep(self.check_interval)

    async def _check_sla_breaches(self):
        """Check for and mark SLA breaches"""
        try:
            db = await get_database()

            # Skip if database not ready
            if db is None or db.pool is None:
                logger.debug("Database not ready, skipping SLA check")
                return

            # Find submissions that have breached SLA but not yet marked
            breached = await db.fetch("""
                UPDATE submissions
                SET sla_breached = true
                WHERE sla_deadline < NOW()
                  AND sla_breached = false
                  AND status IN ('pending', 'assigned', 'reviewing')
                RETURNING id, priority, file_name, assigned_moderator_id
            """)

            if not breached:
                return

            logger.warning(f"Found {len(breached)} new SLA breaches")

            # Count by priority
            vip_count = sum(1 for s in breached if s['priority'] >= 90)
            pro_count = sum(1 for s in breached if 50 <= s['priority'] < 90)
            regular_count = sum(1 for s in breached if s['priority'] < 50)

            # Notify admins about new breaches
            await self._notify_admins_about_breaches(
                db, len(breached), vip_count, pro_count, regular_count
            )

            # Notify assigned moderators about their breached submissions
            for sub in breached:
                if sub.get('assigned_moderator_id'):
                    await self._notify_moderator_breach(db, sub)

        except Exception as e:
            logger.error(f"Error checking SLA breaches: {e}")

    async def _notify_admins_about_breaches(
        self, db, total: int, vip: int, pro: int, regular: int
    ):
        """Notify admins about new SLA breaches"""
        try:
            # Get admin users
            admins = await db.fetch("""
                SELECT telegram_id FROM users
                WHERE role IN ('admin', 'super_admin')
                AND is_active = true
            """)

            if not admins:
                return

            text = (
                f"<b>SLA Alert</b>\n\n"
                f"Обнаружены новые просроченные заявки:\n\n"
            )

            if vip > 0:
                text += f"🔴 VIP: {vip}\n"
            if pro > 0:
                text += f"🟡 PRO: {pro}\n"
            if regular > 0:
                text += f"🟢 Обычные: {regular}\n"

            text += f"\n📊 Всего: {total}"

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🔴 Просроченные",
                    callback_data="mod_sla_breached"
                )]
            ])

            for admin in admins:
                try:
                    await self.bot.send_message(
                        chat_id=admin['telegram_id'],
                        text=text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                except Exception as e:
                    logger.warning(f"Failed to notify admin {admin['telegram_id']}: {e}")

        except Exception as e:
            logger.error(f"Error notifying admins about breaches: {e}")

    async def _notify_moderator_breach(self, db, submission: dict):
        """Notify assigned moderator about their breached submission"""
        try:
            moderator = await db.fetchrow(
                "SELECT telegram_id FROM users WHERE id = $1",
                submission['assigned_moderator_id']
            )

            if not moderator:
                return

            file_name = submission.get('file_name', 'file')[:20]
            priority_text = "VIP" if submission['priority'] >= 90 else "PRO" if submission['priority'] >= 50 else "Обычный"

            text = (
                f"⚠️ <b>SLA просрочен!</b>\n\n"
                f"📁 {file_name}\n"
                f"⭐ {priority_text}\n\n"
                f"Пожалуйста, обработайте заявку как можно скорее."
            )

            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="📋 Открыть заявку",
                    callback_data=f"mod_view_{submission['id']}"
                )]
            ])

            await self.bot.send_message(
                chat_id=moderator['telegram_id'],
                text=text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )

        except Exception as e:
            logger.warning(f"Failed to notify moderator about breach: {e}")


# Global instance (will be initialized in main.py)
sla_monitor = None


async def init_sla_monitor(bot: Bot, check_interval: int = 300):
    """Initialize and start the SLA monitor"""
    global sla_monitor
    sla_monitor = SLAMonitor(bot, check_interval)
    await sla_monitor.start()
    return sla_monitor


async def stop_sla_monitor():
    """Stop the SLA monitor"""
    global sla_monitor
    if sla_monitor:
        await sla_monitor.stop()
        sla_monitor = None
