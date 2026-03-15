#!/usr/bin/env python3
"""
Moderation panel handlers for reviewing user submissions
"""

import logging
from datetime import datetime
from typing import Optional, List, Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from .base import AdminBaseHandler
from database_postgresql_pgbouncer import get_database
from callback_utils import safe_answer_callback, safe_edit_message_text
from src.services.submission_notifications import notify_user_status_change
from input_validation import InputValidator  # VALIDATION FIX #13

logger = logging.getLogger(__name__)


class ModerationStates(StatesGroup):
    """FSM states for moderation"""
    entering_rejection_reason = State()
    entering_internal_note = State()
    waiting_proof_screenshot = State()


class ModerationHandler(AdminBaseHandler):
    """Handler for moderation operations"""

    def _setup_handlers(self):
        """Setup moderation handlers"""
        # Main moderation panel
        self.router.callback_query.register(
            self.show_moderation_panel,
            F.data == "admin_moderation"
        )

        # Queue views
        self.router.callback_query.register(
            self.show_moderation_queue,
            F.data == "mod_queue"
        )
        self.router.callback_query.register(
            self.show_my_assigned,
            F.data == "mod_my_assigned"
        )
        self.router.callback_query.register(
            self.show_sla_breached,
            F.data == "mod_sla_breached"
        )

        # Submission actions
        self.router.callback_query.register(
            self.take_submission,
            F.data.startswith("mod_take_")
        )
        self.router.callback_query.register(
            self.view_submission,
            F.data.startswith("mod_view_")
        )
        self.router.callback_query.register(
            self.start_review,
            F.data.startswith("mod_start_")
        )
        self.router.callback_query.register(
            self.approve_submission,
            F.data.startswith("mod_approve_")
        )
        self.router.callback_query.register(
            self.show_reject_templates,
            F.data.startswith("mod_reject_")
        )
        self.router.callback_query.register(
            self.reject_with_template,
            F.data.startswith("mod_reject_tpl_")
        )
        self.router.callback_query.register(
            self.release_submission,
            F.data.startswith("mod_release_")
        )

        # Statistics
        self.router.callback_query.register(
            self.show_moderation_stats,
            F.data == "mod_stats"
        )

        # Proof system
        self.router.callback_query.register(
            self.show_proof_menu,
            F.data == "mod_proof_menu"
        )
        # Separate artist/producer lists with pagination
        self.router.callback_query.register(
            self.show_artists_proofs,
            F.data.startswith("mod_proof_artists_")
        )
        self.router.callback_query.register(
            self.show_producers_proofs,
            F.data.startswith("mod_proof_producers_")
        )
        self.router.callback_query.register(
            self.select_artist_for_proof,
            F.data.startswith("mod_proof_artist_")
        )
        self.router.callback_query.register(
            self.select_producer_for_proof,
            F.data.startswith("mod_proof_producer_")
        )
        self.router.callback_query.register(
            self.show_proof_stats,
            F.data == "mod_proof_stats"
        )
        self.router.message.register(
            self.process_proof_screenshot,
            ModerationStates.waiting_proof_screenshot,
            F.photo
        )

    async def show_moderation_panel(self, callback: CallbackQuery, state: FSMContext):
        """Show main moderation panel"""
        await safe_answer_callback(callback)

        # DEBUG: Log access check
        db = await get_database()
        is_mod = await db.is_moderator(callback.from_user.id)
        logger.info(f"🔍 [MOD_ACCESS] User {callback.from_user.id}: is_moderator={is_mod}")

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            logger.warning(f"❌ [MOD_ACCESS] Access DENIED for user {callback.from_user.id}")
            await self.handle_access_denied(callback)
            return

        logger.info(f"✅ [MOD_ACCESS] Access GRANTED for user {callback.from_user.id}")

        db = await get_database()

        # Get queue statistics
        stats = await db.fetchrow("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'pending') as pending,
                COUNT(*) FILTER (WHERE status = 'assigned') as assigned,
                COUNT(*) FILTER (WHERE status = 'reviewing') as reviewing,
                COUNT(*) FILTER (WHERE sla_breached = true AND status IN ('pending', 'assigned', 'reviewing')) as breached
            FROM submissions
        """)

        # Get moderator's assigned count
        moderator = await db.get_user(callback.from_user.id)
        my_assigned = 0
        if moderator:
            my_count = await db.fetchrow("""
                SELECT COUNT(*) as cnt FROM submissions
                WHERE assigned_moderator_id = $1 AND status IN ('assigned', 'reviewing')
            """, moderator['id'])
            my_assigned = my_count['cnt'] if my_count else 0

        pending = stats['pending'] or 0
        assigned = stats['assigned'] or 0
        reviewing = stats['reviewing'] or 0
        breached = stats['breached'] or 0
        total_in_queue = pending + assigned + reviewing

        # Get pending proofs count
        pending_proofs = await db.fetchval("""
            SELECT COUNT(*) FROM submissions
            WHERE status = 'approved' AND proof_status = 'pending'
        """) or 0

        text = (
            f"<b>Панель модерации</b>\n\n"
            f"<b>Очередь:</b>\n"
            f"⏳ В ожидании: {pending}\n"
            f"👁 Назначено: {assigned}\n"
            f"🔍 На проверке: {reviewing}\n"
            f"━━━━━━━━━━━━━━━\n"
            f"📊 Всего в работе: {total_in_queue}\n"
            f"📸 Ожидают пруфов: {pending_proofs}\n"
        )

        if breached > 0:
            text += f"\n🔴 <b>Просрочено SLA: {breached}</b>\n"

        text += f"\n👤 Ваших заявок: {my_assigned}"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text=f"📥 Очередь ({pending})",
                callback_data="mod_queue"
            )],
            [InlineKeyboardButton(
                text=f"📋 Мои заявки ({my_assigned})",
                callback_data="mod_my_assigned"
            )] if my_assigned > 0 else [],
            [InlineKeyboardButton(
                text=f"🔴 Просроченные ({breached})",
                callback_data="mod_sla_breached"
            )] if breached > 0 else [],
            [InlineKeyboardButton(
                text=f"📸 Пруфы ({pending_proofs})",
                callback_data="mod_proof_menu"
            )],
            [InlineKeyboardButton(
                text="📊 Статистика",
                callback_data="mod_stats"
            )],
            [InlineKeyboardButton(
                text="📦 Управление AR",
                callback_data="ar_admin_menu"
            )],
            [InlineKeyboardButton(
                text="📢 Рассылка",
                callback_data="admin_broadcast"
            )],
            [InlineKeyboardButton(
                text="🔙 Назад",
                callback_data="admin_panel"
            )]
        ])
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[row for row in keyboard.inline_keyboard if row]
        )

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def show_moderation_queue(self, callback: CallbackQuery, state: FSMContext):
        """Show pending submissions queue"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        # Get pending submissions ordered by priority and SLA
        submissions = await db.fetch("""
            SELECT s.*, u.username, u.telegram_id,
                   COALESCE(a.name, p.name) as recipient_name
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.status = 'pending'
            ORDER BY s.priority DESC, s.sla_deadline ASC
            LIMIT 10
        """)

        if not submissions:
            text = "<b>Очередь модерации</b>\n\nОчередь пуста"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_moderation")]
            ])
        else:
            text = "<b>Очередь модерации</b>\n\n"

            buttons = []
            for i, sub in enumerate(submissions, 1):
                priority_emoji = "🔴" if sub['priority'] >= 90 else "🟡" if sub['priority'] >= 50 else "🟢"
                sla_warning = "⚠️" if sub.get('sla_breached') else ""

                file_name = (sub.get('file_name') or 'file')[:15]
                recipient = (sub.get('recipient_name') or 'Unknown')[:15]

                text += f"{i}. {priority_emoji} {file_name} → {recipient} {sla_warning}\n"

                buttons.append([InlineKeyboardButton(
                    text=f"{i}. {priority_emoji} {file_name[:12]}",
                    callback_data=f"mod_view_{sub['id']}"
                )])

            buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_moderation")])
            keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def show_my_assigned(self, callback: CallbackQuery, state: FSMContext):
        """Show submissions assigned to current moderator"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        if not moderator:
            await callback.message.answer("User not found")
            return

        submissions = await db.fetch("""
            SELECT s.*, u.username, u.telegram_id,
                   COALESCE(a.name, p.name) as recipient_name
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.assigned_moderator_id = $1 AND s.status IN ('assigned', 'reviewing')
            ORDER BY s.priority DESC, s.sla_deadline ASC
        """, moderator['id'])

        if not submissions:
            text = "<b>Мои заявки</b>\n\nУ вас нет назначенных заявок"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="admin_moderation")]
            ])
        else:
            text = "<b>Мои заявки</b>\n\n"

            buttons = []
            for i, sub in enumerate(submissions, 1):
                status_emoji = "👁️" if sub['status'] == 'assigned' else "🔍"
                sla_warning = "⚠️" if sub.get('sla_breached') else ""

                file_name = (sub.get('file_name') or 'file')[:15]
                text += f"{i}. {status_emoji} {file_name} {sla_warning}\n"

                buttons.append([InlineKeyboardButton(
                    text=f"{i}. {status_emoji} {file_name[:12]}",
                    callback_data=f"mod_view_{sub['id']}"
                )])

            buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_moderation")])
            keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def show_sla_breached(self, callback: CallbackQuery, state: FSMContext):
        """Show SLA breached submissions"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        submissions = await db.fetch("""
            SELECT s.*, u.username,
                   COALESCE(a.name, p.name) as recipient_name
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            WHERE s.sla_breached = true AND s.status IN ('pending', 'assigned', 'reviewing')
            ORDER BY s.sla_deadline ASC
        """)

        if not submissions:
            text = "<b>Просроченные заявки</b>\n\nНет просроченных заявок"
        else:
            text = f"<b>🔴 Просроченные заявки ({len(submissions)})</b>\n\n"

            buttons = []
            for i, sub in enumerate(submissions[:10], 1):
                file_name = (sub.get('file_name') or 'file')[:15]
                deadline = sub.get('sla_deadline')
                overdue = ""
                if deadline:
                    hours_overdue = (datetime.utcnow() - deadline).total_seconds() / 3600
                    overdue = f"({int(hours_overdue)}h)"

                text += f"{i}. 🔴 {file_name} {overdue}\n"

                buttons.append([InlineKeyboardButton(
                    text=f"{i}. 🔴 {file_name[:12]}",
                    callback_data=f"mod_view_{sub['id']}"
                )])

        buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="admin_moderation")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def view_submission(self, callback: CallbackQuery, state: FSMContext):
        """View submission details"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        submission_id = InputValidator.extract_id_from_callback(callback.data, "mod_view_")
        if submission_id is None:
            await safe_edit_message_text(callback, "Invalid submission ID")
            return

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        sub = await db.fetchrow("""
            SELECT s.*, u.username, u.telegram_id,
                   COALESCE(a.name, p.name) as recipient_name,
                   m.username as moderator_username
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            LEFT JOIN artists a ON s.artist_id = a.id
            LEFT JOIN producers p ON s.producer_id = p.id
            LEFT JOIN users m ON s.assigned_moderator_id = m.id
            WHERE s.id = $1
        """, submission_id)

        if not sub:
            await callback.message.answer("Заявка не найдена")
            return

        status_map = {
            'pending': 'В очереди',
            'assigned': 'Назначена',
            'reviewing': 'На проверке',
            'approved': 'Одобрена',
            'rejected': 'Отклонена'
        }

        priority_text = "VIP" if sub['priority'] >= 90 else "PRO" if sub['priority'] >= 50 else "Обычный"

        text = (
            f"<b>Заявка #{sub['id']}</b>\n\n"
            f"<b>Файл:</b> {sub.get('file_name', 'file')}\n"
            f"<b>Тип:</b> {sub.get('file_type', 'unknown')}\n"
            f"<b>Получатель:</b> {sub.get('recipient_name', 'Unknown')}\n"
            f"<b>Отправитель:</b> @{sub.get('username', 'unknown')}\n"
            f"<b>Статус:</b> {status_map.get(sub['status'], sub['status'])}\n"
            f"<b>Приоритет:</b> {priority_text} ({sub['priority']})\n"
        )

        if sub.get('sla_deadline'):
            deadline = sub['sla_deadline']
            now = datetime.utcnow()
            if deadline > now:
                remaining = deadline - now
                hours = int(remaining.total_seconds() / 3600)
                text += f"<b>SLA:</b> осталось {hours}ч\n"
            else:
                overdue = now - deadline
                hours = int(overdue.total_seconds() / 3600)
                text += f"<b>SLA:</b> просрочено на {hours}ч\n"

        if sub.get('moderator_username'):
            text += f"<b>Модератор:</b> @{sub['moderator_username']}\n"

        if sub.get('internal_notes'):
            text += f"\n<b>Заметки:</b> {sub['internal_notes']}\n"

        buttons = []

        if sub['status'] == 'pending':
            buttons.append([InlineKeyboardButton(
                text="Взять в работу",
                callback_data=f"mod_take_{sub['id']}"
            )])
        elif sub['status'] == 'assigned':
            if moderator and sub.get('assigned_moderator_id') == moderator['id']:
                buttons.append([InlineKeyboardButton(
                    text="Начать проверку",
                    callback_data=f"mod_start_{sub['id']}"
                )])
                buttons.append([InlineKeyboardButton(
                    text="Освободить",
                    callback_data=f"mod_release_{sub['id']}"
                )])
        elif sub['status'] == 'reviewing':
            if moderator and sub.get('assigned_moderator_id') == moderator['id']:
                buttons.append([
                    InlineKeyboardButton(
                        text="Одобрить",
                        callback_data=f"mod_approve_{sub['id']}"
                    ),
                    InlineKeyboardButton(
                        text="Отклонить",
                        callback_data=f"mod_reject_{sub['id']}"
                    )
                ])

        buttons.append([InlineKeyboardButton(text="Назад", callback_data="admin_moderation")])
        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def take_submission(self, callback: CallbackQuery, state: FSMContext):
        """Take a submission for review"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        submission_id = InputValidator.extract_id_from_callback(callback.data, "mod_take_")
        if submission_id is None:
            await safe_edit_message_text(callback, "Invalid submission ID")
            return

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        if not moderator:
            await callback.message.answer("User not found")
            return

        sub = await db.fetchrow(
            "SELECT * FROM submissions WHERE id = $1 AND status = 'pending'",
            submission_id
        )

        if not sub:
            await callback.answer("Заявка уже взята или не найдена", show_alert=True)
            return

        await db.execute("""
            UPDATE submissions
            SET status = 'assigned',
                assigned_moderator_id = $1,
                assigned_at = NOW()
            WHERE id = $2
        """, moderator['id'], submission_id)

        await db.execute("""
            INSERT INTO submission_history (submission_id, old_status, new_status, changed_by, created_at)
            VALUES ($1, 'pending', 'assigned', $2, NOW())
        """, submission_id, moderator['id'])

        await callback.answer("Заявка назначена вам", show_alert=True)
        await self.view_submission(callback, state)

    async def start_review(self, callback: CallbackQuery, state: FSMContext):
        """Start reviewing a submission"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        submission_id = InputValidator.extract_id_from_callback(callback.data, "mod_start_")
        if submission_id is None:
            await safe_edit_message_text(callback, "Invalid submission ID")
            return

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        if not moderator:
            return

        await db.execute("""
            UPDATE submissions
            SET status = 'reviewing',
                review_started_at = NOW()
            WHERE id = $1 AND assigned_moderator_id = $2
        """, submission_id, moderator['id'])

        await db.execute("""
            INSERT INTO submission_history (submission_id, old_status, new_status, changed_by, created_at)
            VALUES ($1, 'assigned', 'reviewing', $2, NOW())
        """, submission_id, moderator['id'])

        await callback.answer("Проверка начата", show_alert=True)
        await self.view_submission(callback, state)

    async def approve_submission(self, callback: CallbackQuery, state: FSMContext):
        """Approve a submission"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        submission_id = InputValidator.extract_id_from_callback(callback.data, "mod_approve_")
        if submission_id is None:
            await safe_edit_message_text(callback, "Invalid submission ID")
            return

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        if not moderator:
            return

        sub = await db.fetchrow(
            "SELECT * FROM submissions WHERE id = $1 AND assigned_moderator_id = $2",
            submission_id, moderator['id']
        )

        if not sub:
            await callback.answer("Заявка не найдена или не назначена вам", show_alert=True)
            return

        await db.execute("""
            UPDATE submissions
            SET status = 'approved',
                reviewed_by = $1,
                reviewed_at = NOW(),
                proof_status = 'pending'
            WHERE id = $2
        """, moderator['id'], submission_id)

        await db.execute("""
            INSERT INTO submission_history (submission_id, old_status, new_status, changed_by, created_at)
            VALUES ($1, $2, 'approved', $3, NOW())
        """, submission_id, sub['status'], moderator['id'])

        try:
            await notify_user_status_change(
                bot=callback.bot,
                submission_id=submission_id,
                old_status=sub['status'],
                new_status='approved'
            )
        except Exception as e:
            logger.error(f"Failed to send approval notification: {e}")

        await callback.answer("Заявка одобрена!", show_alert=True)
        await self.show_moderation_panel(callback, state)

    async def show_reject_templates(self, callback: CallbackQuery, state: FSMContext):
        """Show rejection reason templates"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        submission_id = InputValidator.extract_id_from_callback(callback.data, "mod_reject_")
        if submission_id is None:
            await safe_edit_message_text(callback, "Invalid submission ID")
            return

        db = await get_database()

        templates = await db.fetch("""
            SELECT * FROM rejection_templates
            WHERE is_active = true
            ORDER BY usage_count DESC, id
            LIMIT 6
        """)

        text = "<b>Выберите причину отклонения:</b>\n\n"

        buttons = []
        for tpl in templates:
            text += f"* {tpl['name']}\n"
            buttons.append([InlineKeyboardButton(
                text=tpl['name'],
                callback_data=f"mod_reject_tpl_{submission_id}_{tpl['id']}"
            )])

        buttons.append([InlineKeyboardButton(
            text="Назад",
            callback_data=f"mod_view_{submission_id}"
        )])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def reject_with_template(self, callback: CallbackQuery, state: FSMContext):
        """Reject submission with a template reason"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        parts = callback.data.split("_")
        submission_id = int(parts[3])
        template_id = int(parts[4])

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        if not moderator:
            return

        template = await db.fetchrow(
            "SELECT * FROM rejection_templates WHERE id = $1",
            template_id
        )

        if not template:
            await callback.answer("Шаблон не найден", show_alert=True)
            return

        sub = await db.fetchrow(
            "SELECT * FROM submissions WHERE id = $1 AND assigned_moderator_id = $2",
            submission_id, moderator['id']
        )

        if not sub:
            await callback.answer("Заявка не найдена или не назначена вам", show_alert=True)
            return

        await db.execute("""
            UPDATE submissions
            SET status = 'rejected',
                rejection_reason = $1,
                reviewed_by = $2,
                reviewed_at = NOW()
            WHERE id = $3
        """, template['text_ru'], moderator['id'], submission_id)

        await db.execute("""
            INSERT INTO submission_history (submission_id, old_status, new_status, changed_by, reason, created_at)
            VALUES ($1, $2, 'rejected', $3, $4, NOW())
        """, submission_id, sub['status'], moderator['id'], template['text_ru'])

        await db.execute(
            "UPDATE rejection_templates SET usage_count = usage_count + 1 WHERE id = $1",
            template_id
        )

        try:
            await notify_user_status_change(
                bot=callback.bot,
                submission_id=submission_id,
                old_status=sub['status'],
                new_status='rejected',
                rejection_reason=template['text_ru']
            )
        except Exception as e:
            logger.error(f"Failed to send rejection notification: {e}")

        await callback.answer("Заявка отклонена", show_alert=True)
        await self.show_moderation_panel(callback, state)

    async def release_submission(self, callback: CallbackQuery, state: FSMContext):
        """Release submission back to queue"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        submission_id = InputValidator.extract_id_from_callback(callback.data, "mod_release_")
        if submission_id is None:
            await safe_edit_message_text(callback, "Invalid submission ID")
            return

        db = await get_database()
        moderator = await db.get_user(callback.from_user.id)

        if not moderator:
            return

        sub = await db.fetchrow(
            "SELECT * FROM submissions WHERE id = $1 AND assigned_moderator_id = $2",
            submission_id, moderator['id']
        )

        if not sub:
            await callback.answer("Заявка не найдена или не назначена вам", show_alert=True)
            return

        await db.execute("""
            UPDATE submissions
            SET status = 'pending',
                assigned_moderator_id = NULL,
                assigned_at = NULL,
                review_started_at = NULL
            WHERE id = $1
        """, submission_id)

        await db.execute("""
            INSERT INTO submission_history (submission_id, old_status, new_status, changed_by, created_at)
            VALUES ($1, $2, 'pending', $3, NOW())
        """, submission_id, sub['status'], moderator['id'])

        await callback.answer("Заявка возвращена в очередь", show_alert=True)
        await self.show_moderation_panel(callback, state)

    async def show_moderation_stats(self, callback: CallbackQuery, state: FSMContext):
        """Show moderation statistics"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        overall = await db.fetchrow("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'approved') as approved,
                COUNT(*) FILTER (WHERE status = 'rejected') as rejected,
                COUNT(*) FILTER (WHERE status IN ('pending', 'assigned', 'reviewing')) as in_queue,
                COUNT(*) FILTER (WHERE sla_breached = true) as sla_breached,
                COUNT(*) as total
            FROM submissions
        """)

        today = await db.fetchrow("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'approved') as approved,
                COUNT(*) FILTER (WHERE status = 'rejected') as rejected,
                COUNT(*) as created
            FROM submissions
            WHERE DATE(created_at) = CURRENT_DATE
        """)

        top_mods = await db.fetch("""
            SELECT u.username, COUNT(*) as cnt
            FROM submissions s
            JOIN users u ON s.reviewed_by = u.id
            WHERE s.reviewed_at >= NOW() - INTERVAL '7 days'
            GROUP BY u.id, u.username
            ORDER BY cnt DESC
            LIMIT 5
        """)

        text = (
            f"<b>Статистика модерации</b>\n\n"
            f"<b>Всего:</b>\n"
            f"Одобрено: {overall['approved'] or 0}\n"
            f"Отклонено: {overall['rejected'] or 0}\n"
            f"В очереди: {overall['in_queue'] or 0}\n"
            f"Просрочено SLA: {overall['sla_breached'] or 0}\n"
            f"Всего заявок: {overall['total'] or 0}\n\n"
            f"<b>Сегодня:</b>\n"
            f"Создано: {today['created'] or 0}\n"
            f"Одобрено: {today['approved'] or 0}\n"
            f"Отклонено: {today['rejected'] or 0}\n"
        )

        if top_mods:
            text += "\n<b>Топ модераторов (7 дней):</b>\n"
            for i, mod in enumerate(top_mods, 1):
                text += f"{i}. @{mod['username']}: {mod['cnt']}\n"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="admin_moderation")]
        ])

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    # ============== PROOF SYSTEM METHODS ==============

    async def show_proof_menu(self, callback: CallbackQuery, state: FSMContext):
        """Show proof sending menu with separate artist/producer options"""
        await safe_answer_callback(callback)
        await state.clear()

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        # Get pending proofs count by type
        artists_count = await db.fetchval("""
            SELECT COUNT(DISTINCT a.id) FROM submissions s
            JOIN artists a ON s.artist_id = a.id
            WHERE s.status = 'approved' AND s.proof_status = 'pending'
        """) or 0

        producers_count = await db.fetchval("""
            SELECT COUNT(DISTINCT p.id) FROM submissions s
            JOIN producers p ON s.producer_id = p.id
            WHERE s.status = 'approved' AND s.proof_status = 'pending'
        """) or 0

        total_files = await db.fetchval("""
            SELECT COUNT(*) FROM submissions
            WHERE status = 'approved' AND proof_status = 'pending'
        """) or 0

        text = f"""<b>Система пруфов</b>

Ожидают отправки пруфов: <b>{total_files}</b> файлов

Артистов: <b>{artists_count}</b>
Продюсеров: <b>{producers_count}</b>

Выберите категорию:"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text=f"Артисты ({artists_count})",
                callback_data="mod_proof_artists_0"
            )],
            [InlineKeyboardButton(
                text=f"Продюсеры ({producers_count})",
                callback_data="mod_proof_producers_0"
            )],
            [InlineKeyboardButton(
                text="Статистика пруфов",
                callback_data="mod_proof_stats"
            )],
            [InlineKeyboardButton(
                text="Назад",
                callback_data="admin_moderation"
            )]
        ])

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def show_artists_proofs(self, callback: CallbackQuery, state: FSMContext):
        """Show list of artists with pending proofs with pagination"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        # Extract page number from callback data
        page = 0
        if "_" in callback.data:
            parts = callback.data.split("_")
            if len(parts) >= 4:
                try:
                    page = int(parts[3])
                except ValueError:
                    page = 0

        db = await get_database()
        items_per_page = 8

        # Get total count
        total_count = await db.fetchval("""
            SELECT COUNT(DISTINCT a.id) FROM submissions s
            JOIN artists a ON s.artist_id = a.id
            WHERE s.status = 'approved' AND s.proof_status = 'pending'
        """) or 0

        # Get artists with pending proofs
        artists_pending = await db.fetch("""
            SELECT
                a.id,
                a.name,
                COUNT(s.id) as pending_count,
                COUNT(DISTINCT s.user_id) as users_count
            FROM submissions s
            JOIN artists a ON s.artist_id = a.id
            WHERE s.status = 'approved' AND s.proof_status = 'pending'
            GROUP BY a.id, a.name
            ORDER BY pending_count DESC
            LIMIT $1 OFFSET $2
        """, items_per_page, page * items_per_page)

        if not artists_pending:
            text = "Нет артистов, ожидающих пруфов!"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Назад", callback_data="mod_proof_menu")]
            ])
            await self.safe_edit_message(callback, text, keyboard)
            return

        total_pages = (total_count + items_per_page - 1) // items_per_page

        text = f"""<b>Артисты - ожидают пруфов</b>

Страница {page + 1} из {total_pages}
Всего артистов: {total_count}

Выберите артиста:"""

        buttons = []
        for artist in artists_pending:
            buttons.append([InlineKeyboardButton(
                text=f"{artist['name']} - {artist['pending_count']} файлов ({artist['users_count']} юзеров)",
                callback_data=f"mod_proof_artist_{artist['id']}"
            )])

        # Pagination buttons
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(
                text="< Назад",
                callback_data=f"mod_proof_artists_{page - 1}"
            ))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(
                text="Вперед >",
                callback_data=f"mod_proof_artists_{page + 1}"
            ))
        if nav_buttons:
            buttons.append(nav_buttons)

        buttons.append([InlineKeyboardButton(text="Меню пруфов", callback_data="mod_proof_menu")])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def show_producers_proofs(self, callback: CallbackQuery, state: FSMContext):
        """Show list of producers with pending proofs with pagination"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        # Extract page number from callback data
        page = 0
        if "_" in callback.data:
            parts = callback.data.split("_")
            if len(parts) >= 4:
                try:
                    page = int(parts[3])
                except ValueError:
                    page = 0

        db = await get_database()
        items_per_page = 8

        # Get total count
        total_count = await db.fetchval("""
            SELECT COUNT(DISTINCT p.id) FROM submissions s
            JOIN producers p ON s.producer_id = p.id
            WHERE s.status = 'approved' AND s.proof_status = 'pending'
        """) or 0

        # Get producers with pending proofs
        producers_pending = await db.fetch("""
            SELECT
                p.id,
                p.name,
                COUNT(s.id) as pending_count,
                COUNT(DISTINCT s.user_id) as users_count
            FROM submissions s
            JOIN producers p ON s.producer_id = p.id
            WHERE s.status = 'approved' AND s.proof_status = 'pending'
            GROUP BY p.id, p.name
            ORDER BY pending_count DESC
            LIMIT $1 OFFSET $2
        """, items_per_page, page * items_per_page)

        if not producers_pending:
            text = "Нет продюсеров, ожидающих пруфов!"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Назад", callback_data="mod_proof_menu")]
            ])
            await self.safe_edit_message(callback, text, keyboard)
            return

        total_pages = (total_count + items_per_page - 1) // items_per_page

        text = f"""<b>Продюсеры - ожидают пруфов</b>

Страница {page + 1} из {total_pages}
Всего продюсеров: {total_count}

Выберите продюсера:"""

        buttons = []
        for producer in producers_pending:
            buttons.append([InlineKeyboardButton(
                text=f"{producer['name']} - {producer['pending_count']} файлов ({producer['users_count']} юзеров)",
                callback_data=f"mod_proof_producer_{producer['id']}"
            )])

        # Pagination buttons
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(
                text="< Назад",
                callback_data=f"mod_proof_producers_{page - 1}"
            ))
        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(
                text="Вперед >",
                callback_data=f"mod_proof_producers_{page + 1}"
            ))
        if nav_buttons:
            buttons.append(nav_buttons)

        buttons.append([InlineKeyboardButton(text="Меню пруфов", callback_data="mod_proof_menu")])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def select_artist_for_proof(self, callback: CallbackQuery, state: FSMContext):
        """Select artist and wait for screenshot"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        artist_id = InputValidator.extract_id_from_callback(callback.data, "mod_proof_artist_")
        if artist_id is None:
            await callback.answer("Ошибка", show_alert=True)
            return

        db = await get_database()

        artist = await db.fetchrow("SELECT id, name FROM artists WHERE id = $1", artist_id)
        if not artist:
            await callback.answer("Артист не найден", show_alert=True)
            return

        pending_info = await db.fetch("""
            SELECT s.id, s.file_name, u.username, u.telegram_id
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            WHERE s.artist_id = $1 AND s.status = 'approved' AND s.proof_status = 'pending'
            ORDER BY s.reviewed_at DESC
        """, artist_id)

        if not pending_info:
            await callback.answer("Нет файлов для этого артиста", show_alert=True)
            return

        await state.update_data(
            proof_type='artist',
            proof_recipient_id=artist_id,
            proof_recipient_name=artist['name'],
            pending_submissions=[dict(s) for s in pending_info]
        )
        await state.set_state(ModerationStates.waiting_proof_screenshot)

        users_list = "\n".join([f"* @{s['username'] or s['telegram_id']} - {s['file_name']}" for s in pending_info[:15]])
        if len(pending_info) > 15:
            users_list += f"\n... и ещё {len(pending_info) - 15}"

        text = f"""<b>Отправка пруфа для: {artist['name']}</b>

Получатели ({len(pending_info)}):
{users_list}

<b>Отправьте скриншот</b> с доказательством отправки материала артисту.

Или нажмите "Отмена" для возврата."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отмена", callback_data="mod_proof_artists_0")]
        ])

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def select_producer_for_proof(self, callback: CallbackQuery, state: FSMContext):
        """Select producer and wait for screenshot"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        producer_id = InputValidator.extract_id_from_callback(callback.data, "mod_proof_producer_")
        if producer_id is None:
            await callback.answer("Ошибка", show_alert=True)
            return

        db = await get_database()

        producer = await db.fetchrow("SELECT id, name FROM producers WHERE id = $1", producer_id)
        if not producer:
            await callback.answer("Продюсер не найден", show_alert=True)
            return

        pending_info = await db.fetch("""
            SELECT s.id, s.file_name, u.username, u.telegram_id
            FROM submissions s
            JOIN users u ON s.user_id = u.id
            WHERE s.producer_id = $1 AND s.status = 'approved' AND s.proof_status = 'pending'
            ORDER BY s.reviewed_at DESC
        """, producer_id)

        if not pending_info:
            await callback.answer("Нет файлов для этого продюсера", show_alert=True)
            return

        await state.update_data(
            proof_type='producer',
            proof_recipient_id=producer_id,
            proof_recipient_name=producer['name'],
            pending_submissions=[dict(s) for s in pending_info]
        )
        await state.set_state(ModerationStates.waiting_proof_screenshot)

        users_list = "\n".join([f"* @{s['username'] or s['telegram_id']} - {s['file_name']}" for s in pending_info[:15]])
        if len(pending_info) > 15:
            users_list += f"\n... и ещё {len(pending_info) - 15}"

        text = f"""<b>Отправка пруфа для: {producer['name']}</b>

Получатели ({len(pending_info)}):
{users_list}

<b>Отправьте скриншот</b> с доказательством отправки материала продюсеру.

Или нажмите "Отмена" для возврата."""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отмена", callback_data="mod_proof_producers_0")]
        ])

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")

    async def process_proof_screenshot(self, message, state: FSMContext):
        """Process uploaded proof screenshot and send to users"""
        if not await self.check_admin_access(message.from_user.id, "moderator"):
            await message.answer("Доступ запрещен")
            return

        db = await get_database()

        state_data = await state.get_data()
        proof_type = state_data.get('proof_type')
        recipient_id = state_data.get('proof_recipient_id')
        recipient_name = state_data.get('proof_recipient_name')
        pending_submissions = state_data.get('pending_submissions', [])

        if not pending_submissions:
            await message.answer("Нет файлов для отправки пруфа")
            await state.clear()
            return

        photo = message.photo[-1]
        file_id = photo.file_id

        sent_count = 0
        failed_count = 0

        users_submissions = {}
        for sub in pending_submissions:
            telegram_id = sub['telegram_id']
            if telegram_id not in users_submissions:
                users_submissions[telegram_id] = []
            users_submissions[telegram_id].append(sub)

        type_emoji = "🎤" if proof_type == 'artist' else "🎵"
        type_name = "Артист" if proof_type == 'artist' else "Продюсер"

        for telegram_id, subs in users_submissions.items():
            try:
                files_text = "\n".join([f"* {s['file_name']}" for s in subs])

                caption = f"""<b>Ваш материал отправлен!</b>

{type_emoji} <b>{type_name}:</b> {recipient_name}
<b>Файлы ({len(subs)}):</b>
{files_text}

Пруф отправки выше"""

                await message.bot.send_photo(
                    chat_id=telegram_id,
                    photo=file_id,
                    caption=caption,
                    parse_mode="HTML"
                )
                sent_count += 1
            except Exception as e:
                logger.error(f"Failed to send proof to {telegram_id}: {e}")
                failed_count += 1

        if proof_type == 'artist':
            await db.execute("""
                UPDATE submissions
                SET proof_status = 'proof_sent',
                    proof_file_id = $1,
                    proof_sent_at = NOW()
                WHERE artist_id = $2 AND status = 'approved' AND proof_status = 'pending'
            """, file_id, recipient_id)
        else:
            await db.execute("""
                UPDATE submissions
                SET proof_status = 'proof_sent',
                    proof_file_id = $1,
                    proof_sent_at = NOW()
                WHERE producer_id = $2 AND status = 'approved' AND proof_status = 'pending'
            """, file_id, recipient_id)

        await state.clear()

        result_text = f"""<b>Пруфы отправлены!</b>

{type_emoji} {type_name}: <b>{recipient_name}</b>
Отправлено: <b>{sent_count}</b> пользователям
Ошибок: <b>{failed_count}</b>
Файлов обработано: <b>{len(pending_submissions)}</b>"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Отправить ещё", callback_data="mod_proof_menu")],
            [InlineKeyboardButton(text="Меню пруфов", callback_data="mod_proof_menu")]
        ])

        await message.answer(result_text, reply_markup=keyboard, parse_mode="HTML")

    async def show_proof_stats(self, callback: CallbackQuery, state: FSMContext):
        """Show proof statistics"""
        await safe_answer_callback(callback)

        if not await self.check_admin_access(callback.from_user.id, "moderator"):
            await self.handle_access_denied(callback)
            return

        db = await get_database()

        stats = await db.fetchrow("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'approved' AND proof_status = 'pending') as pending,
                COUNT(*) FILTER (WHERE status = 'approved' AND proof_status = 'proof_sent') as sent,
                COUNT(*) FILTER (WHERE status = 'approved') as total_approved
            FROM submissions
        """)

        today_stats = await db.fetchrow("""
            SELECT
                COUNT(*) FILTER (WHERE proof_sent_at::date = CURRENT_DATE) as sent_today
            FROM submissions
            WHERE proof_status = 'proof_sent'
        """)

        text = f"""<b>Статистика пруфов</b>

Ожидают пруфов: <b>{stats['pending'] or 0}</b>
Пруфы отправлены: <b>{stats['sent'] or 0}</b>
Всего одобрено: <b>{stats['total_approved'] or 0}</b>

Отправлено сегодня: <b>{today_stats['sent_today'] or 0}</b>"""

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="mod_proof_menu")]
        ])

        await self.safe_edit_message(callback, text, keyboard, parse_mode="HTML")


# Create router instance
router = Router()
handler = ModerationHandler(router)
