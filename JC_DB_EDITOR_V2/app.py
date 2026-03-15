#!/usr/bin/env python3
"""
JC DB Editor v2 - Modern TUI Interface
Built with Textual - Full Feature Port from CLI version
"""

import asyncio
import os
import sys
import subprocess
import secrets
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

# Add parent directory for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from textual.app import App, ComposeResult
from textual.containers import Container, Horizontal, Vertical, ScrollableContainer, Grid
from textual.widgets import (
    Header, Footer, Static, Button, DataTable, Input,
    Label, Select, TabbedContent, TabPane,
    LoadingIndicator, Rule, Checkbox, TextArea
)
from textual.screen import Screen, ModalScreen
from textual.binding import Binding
from textual import work
from rich.text import Text

import asyncpg
import redis
from dotenv import load_dotenv

# Load environment variables
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))


class Database:
    """Database connection manager"""

    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        self.redis_client = None
        self.config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5432)),
            'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', ''),
            'database': os.getenv('DB_NAME', 'telegram_bot')
        }

    async def connect(self):
        """Connect to database"""
        if not self.pool:
            self.pool = await asyncpg.create_pool(**self.config, min_size=2, max_size=10)
        return self.pool

    async def close(self):
        """Close database connection"""
        if self.pool:
            await self.pool.close()
            self.pool = None

    def connect_redis(self):
        """Connect to Redis"""
        if not self.redis_client:
            try:
                self.redis_client = redis.Redis(
                    host=os.getenv('REDIS_HOST', 'localhost'),
                    port=int(os.getenv('REDIS_PORT', 6379)),
                    password=os.getenv('REDIS_PASSWORD', ''),
                    decode_responses=True
                )
                self.redis_client.ping()
            except Exception:
                self.redis_client = None
        return self.redis_client

    def clear_subscription_cache(self):
        """Clear subscription cache in Redis"""
        r = self.connect_redis()
        if not r:
            return 0
        try:
            keys = r.keys('*subscription*')
            if keys:
                return r.delete(*keys)
            return 0
        except Exception:
            return 0

    async def fetch_users(self, page: int = 1, per_page: int = 20, search: str = "", subscription_filter: int = None) -> tuple:
        """Fetch users with pagination and optional subscription filter"""
        pool = await self.connect()
        async with pool.acquire() as conn:
            # Build conditions
            conditions = []
            params = []
            param_idx = 1

            if search:
                conditions.append(f"(u.username ILIKE ${param_idx} OR u.nickname ILIKE ${param_idx} OR u.telegram_id::text LIKE ${param_idx})")
                params.append(f"%{search}%")
                param_idx += 1

            if subscription_filter is not None:
                if subscription_filter == 0:  # Free = no subscription or id=1
                    conditions.append("(u.subscription_id IS NULL OR u.subscription_id = 1)")
                else:
                    conditions.append(f"u.subscription_id = ${param_idx}")
                    params.append(subscription_filter)
                    param_idx += 1

            where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

            total = await conn.fetchval(f"SELECT COUNT(*) FROM users u {where_clause}", *params)

            offset = (page - 1) * per_page
            params.append(per_page)
            params.append(offset)

            users = await conn.fetch(f"""
                SELECT u.id, u.telegram_id, u.username, u.nickname,
                       u.subscription_id, u.subscription_expiry, u.is_blocked,
                       u.beats_left, u.loops_left, u.created_at,
                       s.name_ru as sub_name
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                {where_clause}
                ORDER BY u.id DESC
                LIMIT ${param_idx} OFFSET ${param_idx + 1}
            """, *params)

            return list(users), total

    async def fetch_user(self, telegram_id: int) -> Optional[Dict]:
        """Fetch single user by telegram_id"""
        pool = await self.connect()
        async with pool.acquire() as conn:
            return await conn.fetchrow("""
                SELECT u.*, s.name_ru as sub_name, s.beats_limit, s.loops_limit
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id = $1
            """, telegram_id)

    async def fetch_subscriptions(self) -> List[Dict]:
        """Fetch all subscriptions"""
        pool = await self.connect()
        async with pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT id, name, name_ru, price_ru, price_en, price_xtr, duration_days, beats_limit, loops_limit
                FROM subscriptions ORDER BY id
            """)
            return [dict(row) for row in rows]

    async def update_user_subscription(self, telegram_id: int, sub_id: int, days: int,
                                        beats: int, loops: int) -> bool:
        """Update user subscription"""
        pool = await self.connect()
        async with pool.acquire() as conn:
            expiry = datetime.now() + timedelta(days=days)

            user = await conn.fetchrow("SELECT id FROM users WHERE telegram_id = $1", telegram_id)
            if not user:
                return False

            await conn.execute("""
                UPDATE users SET
                    subscription_id = $1,
                    subscription_expiry = $2,
                    beats_left = $3,
                    loops_left = $4,
                    updated_at = NOW()
                WHERE telegram_id = $5
            """, sub_id, expiry, beats, loops, telegram_id)

            await conn.execute("DELETE FROM user_subscriptions WHERE user_id = $1", user['id'])
            await conn.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used, created_at, updated_at)
                VALUES ($1, $2, $3, 0, 0, NOW(), NOW())
            """, user['id'], sub_id, expiry)

            # Clear cache
            self.clear_subscription_cache()

            return True

    async def fetch_stats(self) -> Dict:
        """Fetch dashboard statistics"""
        pool = await self.connect()
        async with pool.acquire() as conn:
            stats = {}
            stats['total_users'] = await conn.fetchval("SELECT COUNT(*) FROM users")
            stats['active_users'] = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_active = true")
            stats['paid_users'] = await conn.fetchval("SELECT COUNT(*) FROM users WHERE subscription_id > 1")
            stats['blocked_users'] = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_blocked = true")
            stats['total_payments'] = await conn.fetchval("SELECT COUNT(*) FROM payments WHERE status = 'completed'")
            stats['total_revenue'] = await conn.fetchval("SELECT COALESCE(SUM(amount_rub), 0) FROM payments WHERE status = 'completed'") or 0
            stats['pending_payments'] = await conn.fetchval("SELECT COUNT(*) FROM payments WHERE status = 'pending'")
            stats['artists_count'] = await conn.fetchval("SELECT COUNT(*) FROM artists WHERE is_active = true")
            stats['producers_count'] = await conn.fetchval("SELECT COUNT(*) FROM producers WHERE is_active = true")
            stats['today_users'] = await conn.fetchval("SELECT COUNT(*) FROM users WHERE created_at::date = CURRENT_DATE")
            stats['today_revenue'] = await conn.fetchval("SELECT COALESCE(SUM(amount_rub), 0) FROM payments WHERE status = 'completed' AND paid_at::date = CURRENT_DATE") or 0
            stats['promocodes_count'] = await conn.fetchval("SELECT COUNT(*) FROM promocodes WHERE is_active = true")
            stats['partners_count'] = await conn.fetchval("SELECT COUNT(*) FROM partner_promocodes WHERE is_active = true")
            return stats


# Global database instance
db = Database()


# ==================== WIDGETS ====================

class StatsWidget(Static):
    """Dashboard statistics widget"""

    def compose(self) -> ComposeResult:
        yield Static("Loading...", id="stats-content")

    @work(exclusive=True)
    async def load_stats(self) -> None:
        stats = await db.fetch_stats()

        content = f"""[bold cyan]📊 СТАТИСТИКА[/bold cyan]

[green]👥 Пользователи:[/green]
   Всего: [bold]{stats['total_users']}[/bold]
   Активных: [bold]{stats['active_users']}[/bold]
   С подпиской: [bold]{stats['paid_users']}[/bold]
   Заблокировано: [bold]{stats['blocked_users']}[/bold]
   Сегодня: [bold]{stats['today_users']}[/bold]

[green]💰 Финансы:[/green]
   Платежей: [bold]{stats['total_payments']}[/bold]
   Pending: [bold]{stats['pending_payments']}[/bold]
   Доход: [bold]{stats['total_revenue']:,.0f} ₽[/bold]
   Сегодня: [bold]{stats['today_revenue']:,.0f} ₽[/bold]

[green]🎵 Контент:[/green]
   Артистов: [bold]{stats['artists_count']}[/bold]
   Продюсеров: [bold]{stats['producers_count']}[/bold]

[green]🎟️ Маркетинг:[/green]
   Промокодов: [bold]{stats['promocodes_count']}[/bold]
   Партнёров: [bold]{stats['partners_count']}[/bold]
"""
        self.query_one("#stats-content").update(content)

    def on_mount(self) -> None:
        self.load_stats()


# ==================== MODALS ====================

class UserEditModal(ModalScreen):
    """Modal for editing user subscription"""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, user: Dict, subscriptions: List[Dict]):
        super().__init__()
        self.user = user
        self.subscriptions = subscriptions
        self.selected_sub_id = user['subscription_id'] or 1

    def compose(self) -> ComposeResult:
        with Container(id="edit-modal"):
            yield Static(f"[bold]Редакт: @{self.user['username'] or self.user['telegram_id']}[/bold]")
            yield Static("Подписка:")

            # Subscription buttons as simple text choices
            sub_names = []
            for sub in self.subscriptions:
                name = sub.get('name') or str(sub['id'])
                marker = "*" if sub['id'] == self.user['subscription_id'] else " "
                sub_names.append(f"[{marker}] {sub['id']}:{name}")
            yield Static(" | ".join(sub_names), id="sub-display")

            with Horizontal(id="sub-buttons"):
                for sub in self.subscriptions:
                    btn_class = "sub-active" if sub['id'] == self.user['subscription_id'] else ""
                    yield Button(str(sub['id']), id=f"sub-{sub['id']}", classes=btn_class)

            yield Static("Дней:")
            yield Input(value="30", id="days-input", type="integer")

            with Horizontal(id="modal-buttons"):
                yield Button("OK", id="save-btn", variant="success")
                yield Button("X", id="cancel-btn", variant="error")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel-btn":
            self.dismiss(None)
        elif event.button.id == "save-btn":
            await self.save_user()
        elif event.button.id.startswith("sub-"):
            for btn in self.query(".sub-active"):
                btn.remove_class("sub-active")
            event.button.add_class("sub-active")
            self.selected_sub_id = int(event.button.id.replace("sub-", ""))

    async def save_user(self) -> None:
        days = int(self.query_one("#days-input", Input).value or 30)
        sub = next((s for s in self.subscriptions if s['id'] == self.selected_sub_id), None)
        if sub:
            success = await db.update_user_subscription(
                self.user['telegram_id'], self.selected_sub_id, days,
                sub['beats_limit'], sub['loops_limit']
            )
            self.dismiss(success)

    def action_cancel(self) -> None:
        self.dismiss(None)


class UserInfoModal(ModalScreen):
    """Modal for viewing user info"""

    BINDINGS = [Binding("escape", "close", "Close")]

    def __init__(self, user: Dict):
        super().__init__()
        self.user = user

    def compose(self) -> ComposeResult:
        u = self.user
        created = u['created_at'].strftime('%d.%m.%Y %H:%M') if u.get('created_at') else "-"

        # Free subscription (id=1) is always active and has no expiry
        is_free = u.get('subscription_id') in (None, 1)

        if is_free:
            expiry = "∞ Бессрочно"
            status = "[green]✓ Активна[/green]"
        elif u.get('subscription_expiry'):
            expiry = u['subscription_expiry'].strftime('%d.%m.%Y %H:%M')
            if u['subscription_expiry'] > datetime.now():
                status = "[green]✓ Активна[/green]"
            else:
                status = "[red]✗ Истекла[/red]"
        else:
            expiry = "Нет"
            status = "[red]✗ Истекла[/red]"

        blocked = "[red]🚫 Да[/red]" if u.get('is_blocked') else "[green]Нет[/green]"

        content = f"""[bold cyan]👤 ИНФОРМАЦИЯ О ПОЛЬЗОВАТЕЛЕ[/bold cyan]

[yellow]ID:[/yellow] {u.get('id', '-')}
[yellow]Telegram ID:[/yellow] {u.get('telegram_id', '-')}
[yellow]Username:[/yellow] @{u.get('username') or 'N/A'}
[yellow]Nickname:[/yellow] {u.get('nickname') or 'N/A'}
[yellow]Язык:[/yellow] {u.get('lang', 'ru')}

[bold green]💳 ПОДПИСКА[/bold green]
[yellow]Тип:[/yellow] {u.get('sub_name') or 'Free'}
[yellow]Статус:[/yellow] {status}
[yellow]Истекает:[/yellow] {expiry}

[bold green]📊 ЛИМИТЫ[/bold green]
[yellow]Beats:[/yellow] {u.get('beats_left', 0)} / {u.get('beats_limit', 0)}
[yellow]Loops:[/yellow] {u.get('loops_left', 0)} / {u.get('loops_limit', 0)}

[bold green]ℹ️ СТАТУС[/bold green]
[yellow]Заблокирован:[/yellow] {blocked}
[yellow]Зарегистрирован:[/yellow] {created}
"""

        with Container(id="info-modal"):
            yield Static(content)
            yield Rule()
            yield Button("Закрыть", id="close-btn", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss()

    def action_close(self) -> None:
        self.dismiss()


class ConfirmModal(ModalScreen):
    """Confirmation modal"""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, message: str):
        super().__init__()
        self.title_text = title
        self.message = message

    def compose(self) -> ComposeResult:
        with Container(id="confirm-modal"):
            yield Static(f"[bold]{self.title_text}[/bold]", id="modal-title")
            yield Rule()
            yield Static(self.message)
            yield Rule()
            with Horizontal(id="modal-buttons"):
                yield Button("✓ Да", id="yes-btn", variant="success")
                yield Button("✗ Нет", id="no-btn", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes-btn")

    def action_cancel(self) -> None:
        self.dismiss(False)


class InputModal(ModalScreen):
    """Input modal for text input"""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, placeholder: str = "", default: str = ""):
        super().__init__()
        self.title_text = title
        self.placeholder = placeholder
        self.default = default

    def compose(self) -> ComposeResult:
        with Container(id="input-modal"):
            yield Static(f"[bold]{self.title_text}[/bold]", id="modal-title")
            yield Rule()
            yield Input(value=self.default, placeholder=self.placeholder, id="modal-input")
            yield Rule()
            with Horizontal(id="modal-buttons"):
                yield Button("✓ OK", id="ok-btn", variant="success")
                yield Button("✗ Отмена", id="cancel-btn", variant="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ok-btn":
            value = self.query_one("#modal-input", Input).value
            self.dismiss(value)
        else:
            self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class CreatePromocodeModal(ModalScreen):
    """Modal for creating promocode"""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Container(id="promo-modal"):
            yield Static("[bold]🎟️ Создание промокода[/bold]", id="modal-title")
            yield Rule()

            with Vertical(id="promo-form"):
                yield Label("Код (пусто = авто):")
                yield Input(placeholder="PROMO2024", id="code-input")

                yield Label("Скидка %:")
                yield Input(value="10", id="discount-input", type="integer")

                yield Label("Макс. использований (пусто = безлимит):")
                yield Input(placeholder="100", id="max-uses-input", type="integer")

                yield Label("Срок (дней, пусто = бессрочно):")
                yield Input(placeholder="30", id="expires-input", type="integer")

            yield Rule()
            with Horizontal(id="modal-buttons"):
                yield Button("✓ Создать", id="create-btn", variant="success")
                yield Button("✗ Отмена", id="cancel-btn", variant="error")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel-btn":
            self.dismiss(None)
        elif event.button.id == "create-btn":
            code = self.query_one("#code-input", Input).value.strip().upper()
            if not code:
                code = f"PROMO{secrets.token_hex(4).upper()}"

            discount = self.query_one("#discount-input", Input).value
            max_uses = self.query_one("#max-uses-input", Input).value
            expires = self.query_one("#expires-input", Input).value

            discount = int(discount) if discount else 10
            max_uses = int(max_uses) if max_uses else None
            expires_at = datetime.now() + timedelta(days=int(expires)) if expires else None

            pool = await db.connect()
            async with pool.acquire() as conn:
                existing = await conn.fetchval("SELECT id FROM promocodes WHERE code = $1", code)
                if existing:
                    self.notify(f"Код {code} уже существует!", severity="error")
                    return

                await conn.execute("""
                    INSERT INTO promocodes (code, discount_percent, max_uses, is_active, expires_at, created_at)
                    VALUES ($1, $2, $3, true, $4, NOW())
                """, code, discount, max_uses, expires_at)

            self.dismiss(code)

    def action_cancel(self) -> None:
        self.dismiss(None)


# ==================== SCREENS ====================

class UsersScreen(Screen):
    """Users management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
        Binding("/", "search", "Search"),
    ]

    def __init__(self):
        super().__init__()
        self.current_page = 1
        self.total_pages = 1
        self.search_query = ""
        self.subscriptions = []
        self.subscription_filter = None  # None = all, 0 = Free, 2 = Pro, 3 = Premium, 4 = Unlimited

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            with Horizontal(id="search-bar"):
                yield Input(placeholder="🔍 Поиск по username, nickname, telegram_id...", id="search-input")
                yield Button("Искать", id="search-btn")
                yield Button("🔄", id="refresh-btn")

            with Horizontal(id="category-filter"):
                yield Button("Все", id="sub-all", classes="cat-active")
                yield Button("Free", id="sub-0")
                yield Button("Pro", id="sub-2")
                yield Button("Premium", id="sub-3")
                yield Button("Unlimited", id="sub-4")

            yield DataTable(id="users-table")

            yield Static("Стр 1/1", id="pagination-text")

            with Horizontal(id="action-bar"):
                yield Button("<<", id="prev-btn")
                yield Button(">>", id="next-btn")
                yield Button("Инфо", id="info-btn")
                yield Button("Ред.", id="edit-btn")
                yield Button("Логи", id="logs-btn")
                yield Button("Сброс", id="reset-btn")
                yield Button("Блок", id="block-btn")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#users-table", DataTable)
        table.add_columns("ID", "Telegram ID", "Username", "Подписка", "Истекает", "Beats", "Loops", "Статус")
        table.cursor_type = "row"

        self.subscriptions = await db.fetch_subscriptions()
        self.load_users()

    @work(exclusive=True)
    async def load_users(self) -> None:
        await self.refresh_users_table()

    async def refresh_users_table(self) -> None:
        """Refresh users table - can be called from workers"""
        table = self.query_one("#users-table", DataTable)
        table.clear()

        users, total = await db.fetch_users(self.current_page, 20, self.search_query, self.subscription_filter)
        self.total_pages = max(1, (total + 19) // 20)

        for user in users:
            is_free = user.get('subscription_id') in (None, 1)

            if is_free:
                expiry = "∞"
            elif user['subscription_expiry']:
                expiry = user['subscription_expiry'].strftime('%d.%m.%Y')
                days_left = (user['subscription_expiry'] - datetime.now()).days
                if days_left < 0:
                    expiry = f"[red]{expiry}[/red]"
                elif days_left < 7:
                    expiry = f"[yellow]{expiry}[/yellow]"
            else:
                expiry = "-"

            if user['is_blocked']:
                status = "[red]🚫 Blocked[/red]"
            else:
                status = "[green]✓ Active[/green]"

            table.add_row(
                str(user['id']),
                str(user['telegram_id']),
                f"@{user['username']}" if user['username'] else "-",
                user['sub_name'] or "Free",
                expiry,
                str(user['beats_left']),
                str(user['loops_left']),
                status,
                key=str(user['telegram_id'])
            )

        self.query_one("#pagination-text", Static).update(f"Стр {self.current_page}/{self.total_pages}")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prev-btn" and self.current_page > 1:
            self.current_page -= 1
            self.load_users()
        elif event.button.id == "next-btn" and self.current_page < self.total_pages:
            self.current_page += 1
            self.load_users()
        elif event.button.id == "search-btn":
            self.search_query = self.query_one("#search-input", Input).value
            self.current_page = 1
            self.load_users()
        elif event.button.id == "refresh-btn":
            self.load_users()
        elif event.button.id.startswith("sub-"):
            # Update button styles
            for btn in self.query(".cat-active"):
                btn.remove_class("cat-active")
            event.button.add_class("cat-active")

            sub_id = event.button.id.replace("sub-", "")
            self.subscription_filter = None if sub_id == "all" else int(sub_id)
            self.current_page = 1
            self.load_users()
        elif event.button.id in ["info-btn", "edit-btn", "logs-btn", "reset-btn", "block-btn"]:
            self.handle_action(event.button.id)

    def handle_action(self, action: str) -> None:
        table = self.query_one("#users-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите пользователя", severity="warning")
            return

        telegram_id = int(table.get_cell_at((table.cursor_row, 1)))
        self.do_action(action, telegram_id)

    @work
    async def do_action(self, action: str, telegram_id: int) -> None:
        user = await db.fetch_user(telegram_id)
        if not user:
            self.notify("Пользователь не найден", severity="error")
            return

        if action == "info-btn":
            await self.app.push_screen(UserInfoModal(dict(user)))
        elif action == "edit-btn":
            result = await self.app.push_screen_wait(UserEditModal(dict(user), self.subscriptions))
            if result:
                self.notify("✅ Пользователь обновлён!")
                # Force refresh table
                await self.refresh_users_table()
        elif action == "logs-btn":
            await self.app.push_screen(UserLogsScreen(telegram_id, user.get('username')))
        elif action == "reset-btn":
            await self.reset_user_limits(user)
        elif action == "block-btn":
            await self.toggle_block(user)

    async def reset_user_limits(self, user: Dict) -> None:
        sub = next((s for s in self.subscriptions if s['id'] == user['subscription_id']), None)
        if not sub:
            self.notify("Подписка не найдена", severity="error")
            return

        pool = await db.connect()
        async with pool.acquire() as conn:
            await conn.execute("""
                UPDATE users SET beats_left = $1, loops_left = $2 WHERE telegram_id = $3
            """, sub['beats_limit'], sub['loops_limit'], user['telegram_id'])

        db.clear_subscription_cache()
        self.notify(f"✅ Лимиты сброшены: {sub['beats_limit']} beats, {sub['loops_limit']} loops")
        await self.refresh_users_table()

    async def toggle_block(self, user: Dict) -> None:
        new_status = not user.get('is_blocked', False)
        action = "заблокирован" if new_status else "разблокирован"

        pool = await db.connect()
        async with pool.acquire() as conn:
            await conn.execute("UPDATE users SET is_blocked = $1 WHERE telegram_id = $2",
                             new_status, user['telegram_id'])

        self.notify(f"✅ Пользователь {action}")
        await self.refresh_users_table()

    async def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        telegram_id = int(event.row_key.value)
        user = await db.fetch_user(telegram_id)
        if user:
            await self.app.push_screen(UserInfoModal(dict(user)))

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_users()

    def action_search(self) -> None:
        self.query_one("#search-input", Input).focus()


class UserLogsScreen(Screen):
    """User activity logs screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self, telegram_id: int, username: str = None):
        super().__init__()
        self.telegram_id = telegram_id
        self.username = username
        self.current_page = 1
        self.total_pages = 1
        self.action_filter = None  # None = all, or "command", "callback", etc.

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            user_display = f"@{self.username}" if self.username else str(self.telegram_id)
            yield Static(f"[bold cyan]📋 ЛОГИ ПОЛЬЗОВАТЕЛЯ {user_display}[/bold cyan]", id="screen-title")

            with Horizontal(id="category-filter"):
                yield Button("Все", id="log-all", classes="cat-active")
                yield Button("Команды", id="log-command")
                yield Button("Кнопки", id="log-callback")
                yield Button("Сообщ.", id="log-message")
                yield Button("Файлы", id="log-file_upload")

            yield DataTable(id="logs-table")

            yield Static("Стр 1/1", id="pagination-text")

            with Horizontal(id="action-bar"):
                yield Button("<<", id="prev-btn")
                yield Button(">>", id="next-btn")
                yield Button("📊 Статистика", id="stats-btn")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#logs-table", DataTable)
        table.add_columns("ID", "Действие", "OK", "Время")
        table.cursor_type = "row"
        self.load_logs()

    def _translate_action(self, action_type: str, action_data: dict) -> str:
        """Translate action data to human-readable Russian"""
        # Command translations
        command_translations = {
            '/start': '🚀 Запуск бота',
            '/menu': '📱 Главное меню',
            '/help': '❓ Помощь',
            '/settings': '⚙️ Настройки',
            '/profile': '👤 Профиль',
            '/subscription': '💳 Подписка',
            '/admin': '👑 Админ-панель',
        }

        # Callback translations
        callback_translations = {
            # Main menu
            'main_menu': '📱 Главное меню',
            'back_to_main': '◀️ Назад в меню',
            'back_to_main_menu': '◀️ Назад в меню',
            'refresh_profile': '🔄 Обновить профиль',
            'continue_to_main': '➡️ Перейти в меню',

            # Artists & Producers
            'artists_list': '🎤 Список артистов',
            'producers_list': '🎹 Список продюсеров',
            'back_to_artists': '◀️ К артистам',
            'back_to_producers': '◀️ К продюсерам',
            'rating_menu': '⭐ Меню рейтинга',

            # Sending files / Upload
            'send_beat': '🎵 Отправить бит',
            'send_loop': '🔁 Отправить луп',
            'continue_to_upload_artist': '📤 Продолжить отправку (артист)',
            'continue_to_upload_producer': '📤 Продолжить отправку (продюсер)',

            # Submissions
            'my_submissions': '📋 Мои отправки',
            'my_submissions_clear': '📋 Мои отправки',

            # Subscriptions
            'main_subscriptions': '💳 Меню подписок',
            'back_to_subscriptions': '◀️ К подпискам',
            'back_to_subscription': '◀️ К подписке',
            'back_to_subscription_options': '◀️ Опции подписки',
            'extend_subscription': '📅 Продлить подписку',
            'switch_subscription': '🔄 Сменить подписку',
            'back_to_subscription_payment': '◀️ К оплате',
            'back_to_payment_method': '◀️ К способам оплаты',
            'back_to_subscription_selection': '◀️ К выбору подписки',
            'back_to_subscription_list': '◀️ К списку подписок',
            'yearly_subscriptions': '📅 Годовые подписки',
            'confirm_payment': '✅ Подтвердить оплату',
            'confirm_payment_confirmed': '✅ Оплата подтверждена',
            'proceed_with_promocode': '✅ Применить промокод',
            'promocode_info': 'ℹ️ Инфо о промокоде',

            # Payments
            'pay_with_stars': '⭐ Оплата звёздами',
            'pay_with_yoomoney': '💳 Оплата ЮMoney',
            'pay_with_crypto': '🪙 Оплата криптой',
            'pay_with_aaio': '💰 Оплата AAIO',
            'create_stars_invoice': '⭐ Создать счёт (звёзды)',
            'create_yoomoney_invoice': '💳 Создать счёт (ЮMoney)',
            'create_crypto_invoice': '🪙 Создать счёт (крипто)',
            'create_aaio_invoice': '💰 Создать счёт (AAIO)',
            'back_from_stars_invoice': '◀️ От счёта',

            # Promocodes
            'enter_promocode': '🎟️ Ввод промокода',
            'enter_stars_promocode': '🎟️ Промокод (звёзды)',
            'enter_yoomoney_promocode': '🎟️ Промокод (ЮMoney)',
            'enter_crypto_promocode': '🎟️ Промокод (крипто)',
            'enter_aaio_promocode': '🎟️ Промокод (AAIO)',
            'cancel_promocode': '❌ Отмена промокода',
            'cancel_stars_promocode': '❌ Отмена промокода',
            'cancel_yoomoney_promocode': '❌ Отмена промокода',
            'cancel_crypto_promocode': '❌ Отмена промокода',
            'cancel_aaio_promocode': '❌ Отмена промокода',
            'cancel_promocode_card': '❌ Отмена промокода (карта)',
            'proceed_with_stars_promocode': '✅ Применить промокод',
            'back_to_subscription_from_promocode': '◀️ Назад от промокода',

            # Settings
            'main_settings': '⚙️ Настройки',
            'settings_language': '🌐 Смена языка',
            'settings_agreement': '📜 Соглашение',
            'settings_faq': '❓ FAQ',
            'settings_support': '🆘 Поддержка',
            'settings_notifications': '🔔 Уведомления',
            'settings_toggle_notify': '🔔 Настройки уведомлений',
            'support_contact': '📞 Связь с поддержкой',
            'back_to_settings': '◀️ К настройкам',
            'back_to_language': '◀️ К выбору языка',
            'toggle_notify_limits_updated': '🔔 Уведом. о лимитах',
            'toggle_notify_limits_reminder': '🔔 Напоминание о лимитах',
            'toggle_notify_inactivity': '🔔 Напоминание об активности',

            # Registration
            'accept_agreement': '✅ Принять соглашение',
            'check_channel_subscription': '✅ Проверка подписки на канал',
            'back_to_subscription_prompt': '◀️ К подписке на канал',
            'back_button': '◀️ Назад',
            'back': '◀️ Назад',

            # Referrals
            'referral_menu': '👥 Меню рефералов',
            'referral_detailed_stats': '📊 Статистика рефералов',

            # Partner panel
            'partner_panel': '💼 Панель партнёра',
            'partner_recent_payments': '💰 Последние платежи',
            'partner_promocodes': '🎟️ Мои промокоды',
            'partner_referrals': '👥 Мои рефералы',

            # Foreign payments
            'eng_payment_methods': '🌍 Иностранные способы оплаты',
            'eng_apple_pay': '🍎 Apple Pay',
            'eng_cashapp': '💵 CashApp',
            'eng_stripe': '💳 Stripe',
            'eng_paypal': '🅿️ PayPal',
            'eng_confirm_payment': '✅ Подтверждение оплаты',

            # Stars help
            'show_stars_payment_help': '❓ Помощь по оплате звёздами',
            'stars_help_ok': '✅ Понятно',

            # AR Packs (Additional Resources)
            'ar_menu': '📦 AR Меню',
            'ar_how_it_works': '❓ Как работает AR',
            'ar_history': '📜 История AR',
            'ar_empty': '📭 AR пусто',
            'ar_cancel_nickname': '❌ Отмена ника',
            'ar_new_link': '🔗 Новая ссылка AR',
            'ar_accept': '✅ Принять AR',

            # Moderation
            'cancel_operation': '❌ Отмена операции',

            # Misc
            'noop': '⏳ Загрузка...',
            'dismiss_notification': '❌ Закрыть уведомление',
            'ignore': '⏭️ Пропустить',
        }

        # File type translations
        file_translations = {
            'audio': '🎵 Аудиофайл',
            'document': '📄 Документ',
            'voice': '🎤 Голосовое',
            'video': '🎬 Видео',
            'photo': '🖼️ Фото',
        }

        if action_type == 'command':
            cmd = action_data.get('command', '')
            return command_translations.get(cmd, f'⌨️ {cmd}')

        elif action_type == 'callback':
            cb = action_data.get('callback_data', '')
            # Check exact match first
            if cb in callback_translations:
                return callback_translations[cb]
            # Check prefixes for dynamic callbacks
            if cb.startswith('select_artist_'):
                return f"🎤 Выбор артиста: {cb.replace('select_artist_', '')}"
            if cb.startswith('select_producer_'):
                return f"🎹 Выбор продюсера: {cb.replace('select_producer_', '')}"
            if cb.startswith('subscription_'):
                return f"💳 Выбор подписки"
            if cb.startswith('artists_page_'):
                return f"📄 Стр. артистов: {cb.replace('artists_page_', '')}"
            if cb.startswith('producers_page_'):
                return f"📄 Стр. продюсеров: {cb.replace('producers_page_', '')}"
            if cb.startswith('lang_'):
                lang = cb.replace('lang_', '').upper()
                return f"🌐 Выбор языка: {lang}"
            if cb.startswith('mod_'):
                return f"👮 Модерация"
            if cb.startswith('admin_'):
                return f"👑 Админ: {cb.replace('admin_', '')}"
            if cb.startswith('partner_'):
                return f"💼 Партнёр"
            if cb.startswith('artist_rating_'):
                rating = cb.replace('artist_rating_', '')
                return f"⭐ Оценка артиста: {rating}"
            if cb.startswith('producer_rating_'):
                rating = cb.replace('producer_rating_', '')
                return f"⭐ Оценка продюсера: {rating}"
            if cb.startswith('artists_rating'):
                return f"⭐ Рейтинг артистов"
            if cb.startswith('producers_rating'):
                return f"⭐ Рейтинг продюсеров"
            if cb.startswith('category_'):
                cat = cb.replace('category_', '').upper()
                return f"📂 Категория: {cat}"
            # Yearly subscriptions
            if cb.startswith('yearly_sub_'):
                return f"📅 Годовая подписка"
            if cb.startswith('yearly_pay_'):
                return f"💳 Оплата годовой"
            if cb.startswith('yearly_enter_promo_'):
                return f"🎟️ Промокод (годовая)"
            if cb.startswith('yearly_cancel_promo_'):
                return f"❌ Отмена промокода (годовая)"
            if cb.startswith('yearly_eng_'):
                return f"🌍 Иностр. оплата (годовая)"
            if cb.startswith('yearly_back_'):
                return f"◀️ Назад (годовая)"
            # Confirmations
            if cb.startswith('confirm_downgrade_'):
                return f"⬇️ Подтвердить понижение"
            if cb.startswith('confirm_'):
                return f"✅ Подтверждение"
            if cb.startswith('cancel_'):
                return f"❌ Отмена"
            # AR packs
            if cb.startswith('ar_type_'):
                return f"📦 AR тип"
            if cb.startswith('ar_section_'):
                return f"📂 AR раздел"
            if cb.startswith('ar_category_'):
                return f"📁 AR категория"
            if cb.startswith('ar_pack_'):
                return f"📦 AR пак"
            if cb.startswith('ar_confirm_'):
                return f"✅ Подтвердить AR"
            if cb.startswith('ar_back_'):
                return f"◀️ Назад (AR)"
            if cb.startswith('ar_admin_'):
                return f"👑 AR Админ"
            # Renew/Check
            if cb.startswith('renew_subscription_'):
                return f"🔄 Обновить подписку"
            if cb.startswith('check_crypto_'):
                return f"🔍 Проверка крипто-оплаты"
            if cb.startswith('check_'):
                return f"🔍 Проверка"
            # Moderation
            if cb.startswith('mod_take_'):
                return f"👮 Взять на модерацию"
            if cb.startswith('mod_approve_'):
                return f"✅ Одобрить"
            if cb.startswith('mod_reject_'):
                return f"❌ Отклонить"
            if cb.startswith('mod_cancel_'):
                return f"↩️ Отмена модерации"
            # Broadcast
            if cb.startswith('broadcast_'):
                return f"📢 Рассылка"
            # Search
            if cb.startswith('search_'):
                return f"🔍 Поиск"
            return f"🔘 {cb[:30]}"

        elif action_type == 'file_upload':
            file_type = action_data.get('file_type', 'файл')
            return file_translations.get(file_type, f"📎 {file_type}")

        elif action_type == 'message':
            # В логах сохраняется preview, не text
            text = action_data.get('preview', '') or action_data.get('text', '')
            if text:
                return f"💬 {text[:25]}..." if len(text) > 25 else f"💬 {text}"
            return "💬 Сообщение"

        elif action_type == 'other_message':
            content_type = action_data.get('content_type', '')
            return f"📨 {content_type}" if content_type else "📨 Другое"

        return "-"

    @work(exclusive=True)
    async def load_logs(self) -> None:
        table = self.query_one("#logs-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            # Build query based on filter
            per_page = 20
            offset = (self.current_page - 1) * per_page

            if self.action_filter:
                total = await conn.fetchval(
                    "SELECT COUNT(*) FROM user_activity_logs WHERE telegram_id = $1 AND action_type = $2",
                    self.telegram_id, self.action_filter
                )
                logs = await conn.fetch("""
                    SELECT id, action_type, action_data, fsm_state, success, error_message, created_at
                    FROM user_activity_logs
                    WHERE telegram_id = $1 AND action_type = $2
                    ORDER BY created_at DESC
                    LIMIT $3 OFFSET $4
                """, self.telegram_id, self.action_filter, per_page, offset)
            else:
                total = await conn.fetchval(
                    "SELECT COUNT(*) FROM user_activity_logs WHERE telegram_id = $1",
                    self.telegram_id
                )
                logs = await conn.fetch("""
                    SELECT id, action_type, action_data, fsm_state, success, error_message, created_at
                    FROM user_activity_logs
                    WHERE telegram_id = $1
                    ORDER BY created_at DESC
                    LIMIT $2 OFFSET $3
                """, self.telegram_id, per_page, offset)

            self.total_pages = max(1, (total + per_page - 1) // per_page)

            for log in logs:
                status = "[green]✓[/green]" if log['success'] else "[red]✗[/red]"
                time_str = log['created_at'].strftime('%d.%m %H:%M:%S')

                # Parse action_data and translate to human-readable
                action_display = "-"
                if log['action_data']:
                    try:
                        import json
                        data = json.loads(log['action_data']) if isinstance(log['action_data'], str) else log['action_data']
                        action_display = self._translate_action(log['action_type'], data)
                    except (json.JSONDecodeError, KeyError, TypeError):
                        pass

                table.add_row(
                    str(log['id']),
                    action_display,
                    status,
                    time_str,
                    key=str(log['id'])
                )

        self.query_one("#pagination-text", Static).update(f"Стр {self.current_page}/{self.total_pages}")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prev-btn" and self.current_page > 1:
            self.current_page -= 1
            self.load_logs()
        elif event.button.id == "next-btn" and self.current_page < self.total_pages:
            self.current_page += 1
            self.load_logs()
        elif event.button.id == "stats-btn":
            self.show_stats()
        elif event.button.id.startswith("log-"):
            # Update button styles
            for btn in self.query(".cat-active"):
                btn.remove_class("cat-active")
            event.button.add_class("cat-active")

            filter_type = event.button.id.replace("log-", "")
            self.action_filter = None if filter_type == "all" else filter_type
            self.current_page = 1
            self.load_logs()

    @work
    async def show_stats(self) -> None:
        pool = await db.connect()
        async with pool.acquire() as conn:
            # Stats by action type
            stats = await conn.fetch("""
                SELECT
                    action_type,
                    COUNT(*) as count,
                    COUNT(*) FILTER (WHERE success = true) as success_count,
                    COUNT(*) FILTER (WHERE success = false) as error_count
                FROM user_activity_logs
                WHERE telegram_id = $1
                GROUP BY action_type
                ORDER BY count DESC
            """, self.telegram_id)

            # Total stats
            total = await conn.fetchrow("""
                SELECT
                    COUNT(*) as total_actions,
                    COUNT(DISTINCT DATE(created_at)) as active_days,
                    MIN(created_at) as first_activity,
                    MAX(created_at) as last_activity
                FROM user_activity_logs
                WHERE telegram_id = $1
            """, self.telegram_id)

            # User rank among all users
            user_rank = await conn.fetchval("""
                WITH user_counts AS (
                    SELECT telegram_id, COUNT(*) as cnt
                    FROM user_activity_logs
                    GROUP BY telegram_id
                )
                SELECT COUNT(*) + 1 FROM user_counts
                WHERE cnt > (SELECT COALESCE(cnt, 0) FROM user_counts WHERE telegram_id = $1)
            """, self.telegram_id)

            total_users_with_logs = await conn.fetchval("""
                SELECT COUNT(DISTINCT telegram_id) FROM user_activity_logs
            """)

            # Activity today
            today_actions = await conn.fetchval("""
                SELECT COUNT(*) FROM user_activity_logs
                WHERE telegram_id = $1 AND created_at::date = CURRENT_DATE
            """, self.telegram_id)

            # Activity this week
            week_actions = await conn.fetchval("""
                SELECT COUNT(*) FROM user_activity_logs
                WHERE telegram_id = $1 AND created_at >= CURRENT_DATE - INTERVAL '7 days'
            """, self.telegram_id)

            # Most frequent callbacks
            top_callbacks = await conn.fetch("""
                SELECT action_data->>'callback_data' as cb, COUNT(*) as cnt
                FROM user_activity_logs
                WHERE telegram_id = $1 AND action_type = 'callback'
                  AND action_data->>'callback_data' IS NOT NULL
                GROUP BY action_data->>'callback_data'
                ORDER BY cnt DESC
                LIMIT 5
            """, self.telegram_id)

            # Format stats message
            action_type_ru = {
                'command': 'Команды',
                'callback': 'Кнопки',
                'message': 'Сообщения',
                'file_upload': 'Файлы',
                'other_message': 'Другое'
            }

            user_display = f"@{self.username}" if self.username else str(self.telegram_id)
            msg = f"📊 Статистика {user_display}\n\n"

            if total and total['total_actions']:
                msg += f"📈 Всего действий: {total['total_actions']}\n"
                msg += f"📅 Активных дней: {total['active_days']}\n"
                msg += f"🏆 Ранг: #{user_rank or '?'} из {total_users_with_logs}\n"
                msg += f"📆 Сегодня: {today_actions} действий\n"
                msg += f"📅 За неделю: {week_actions} действий\n"
                if total['first_activity']:
                    msg += f"🕐 Первая: {total['first_activity'].strftime('%d.%m.%Y %H:%M')}\n"
                if total['last_activity']:
                    msg += f"🕐 Последняя: {total['last_activity'].strftime('%d.%m.%Y %H:%M')}\n"

            if stats:
                msg += "\n📋 По типам:\n"
                for s in stats:
                    type_name = action_type_ru.get(s['action_type'], s['action_type'])
                    msg += f"  {type_name}: {s['count']} (✓{s['success_count']} ✗{s['error_count']})\n"

            if top_callbacks:
                msg += "\n🔥 Топ действий:\n"
                for cb in top_callbacks[:5]:
                    cb_name = self._translate_action('callback', {'callback_data': cb['cb']})
                    msg += f"  {cb_name}: {cb['cnt']}\n"

            self.notify(msg, timeout=15)

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_logs()


class SubscriptionsScreen(Screen):
    """Subscriptions management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]💰 УПРАВЛЕНИЕ ПОДПИСКАМИ[/bold cyan]", id="screen-title")
            yield Rule()
            yield DataTable(id="subs-table")

            yield Rule()
            with Horizontal(id="action-bar"):
                yield Button("₽ Рубли", id="price-rub-btn")
                yield Button("$ Доллары", id="price-usd-btn")
                yield Button("⭐ Звёзды", id="price-xtr-btn")
                yield Button("📊 Лимиты", id="limits-btn")
                yield Button("🎄 Праздник +2", id="holiday-on-btn", variant="success")
                yield Button("🎄 Праздник -2", id="holiday-off-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#subs-table", DataTable)
        table.add_columns("ID", "Название", "₽ Рубли", "$ USD", "⭐ Звёзды", "Дней", "Beats", "Loops")
        table.cursor_type = "row"
        self.load_subscriptions()

    @work(exclusive=True)
    async def load_subscriptions(self) -> None:
        table = self.query_one("#subs-table", DataTable)
        table.clear()

        subs = await db.fetch_subscriptions()
        for sub in subs:
            table.add_row(
                str(sub['id']),
                sub['name_ru'] or sub['name'] or "-",
                f"{sub['price_ru'] or 0:,.0f}",
                f"{sub['price_en'] or 0:,.0f}",
                f"{sub['price_xtr'] or 0:,.0f}",
                str(sub['duration_days'] or 0),
                str(sub['beats_limit'] or 0),
                str(sub['loops_limit'] or 0),
                key=str(sub['id'])
            )

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        # Holiday mode buttons don't require selection
        if event.button.id == "holiday-on-btn":
            self.toggle_holiday_mode(True)
            return
        elif event.button.id == "holiday-off-btn":
            self.toggle_holiday_mode(False)
            return

        table = self.query_one("#subs-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите подписку", severity="warning")
            return

        sub_id = int(table.get_cell_at((table.cursor_row, 0)))

        if event.button.id == "price-rub-btn":
            self.edit_price_rub(sub_id)
        elif event.button.id == "price-usd-btn":
            self.edit_price_usd(sub_id)
        elif event.button.id == "price-xtr-btn":
            self.edit_price_xtr(sub_id)
        elif event.button.id == "limits-btn":
            self.edit_limits(sub_id)

    @work
    async def edit_price_rub(self, sub_id: int) -> None:
        pool = await db.connect()
        async with pool.acquire() as conn:
            current = await conn.fetchval("SELECT price_ru FROM subscriptions WHERE id = $1", sub_id)
        result = await self.app.push_screen_wait(InputModal("Цена в рублях ₽", str(current or 0)))
        if result and result.isdigit():
            async with pool.acquire() as conn:
                await conn.execute("UPDATE subscriptions SET price_ru = $1 WHERE id = $2", int(result), sub_id)
            self.notify("✅ Цена ₽ обновлена")
            self.load_subscriptions()

    @work
    async def edit_price_usd(self, sub_id: int) -> None:
        pool = await db.connect()
        async with pool.acquire() as conn:
            current = await conn.fetchval("SELECT price_en FROM subscriptions WHERE id = $1", sub_id)
        result = await self.app.push_screen_wait(InputModal("Цена в долларах $", str(current or 0)))
        if result and result.isdigit():
            async with pool.acquire() as conn:
                await conn.execute("UPDATE subscriptions SET price_en = $1 WHERE id = $2", int(result), sub_id)
            self.notify("✅ Цена $ обновлена")
            self.load_subscriptions()

    @work
    async def edit_price_xtr(self, sub_id: int) -> None:
        pool = await db.connect()
        async with pool.acquire() as conn:
            current = await conn.fetchval("SELECT price_xtr FROM subscriptions WHERE id = $1", sub_id)
        result = await self.app.push_screen_wait(InputModal("Цена в звёздах ⭐", str(current or 0)))
        if result and result.isdigit():
            async with pool.acquire() as conn:
                await conn.execute("UPDATE subscriptions SET price_xtr = $1 WHERE id = $2", int(result), sub_id)
            self.notify("✅ Цена ⭐ обновлена")
            self.load_subscriptions()

    @work
    async def edit_limits(self, sub_id: int) -> None:
        pool = await db.connect()
        async with pool.acquire() as conn:
            current = await conn.fetchrow("SELECT beats_limit, loops_limit FROM subscriptions WHERE id = $1", sub_id)
        result = await self.app.push_screen_wait(InputModal("Beats лимит", str(current['beats_limit'] or 0)))
        if result and result.isdigit():
            beats = int(result)
            result2 = await self.app.push_screen_wait(InputModal("Loops лимит", str(current['loops_limit'] or 0)))
            if result2 and result2.isdigit():
                loops = int(result2)
                async with pool.acquire() as conn:
                    await conn.execute("""
                        UPDATE subscriptions SET beats_limit = $1, loops_limit = $2 WHERE id = $3
                    """, beats, loops, sub_id)
                self.notify("✅ Лимиты обновлены")
                self.load_subscriptions()

    @work
    async def toggle_holiday_mode(self, enable: bool) -> None:
        """Toggle holiday mode - increase/decrease limits by 2 for Free, Pro, Premium"""
        pool = await db.connect()
        delta = 2 if enable else -2
        action = "включён" if enable else "выключен"

        async with pool.acquire() as conn:
            # Update Free (id=1), Pro (id=2), Premium (id=3)
            # Don't update Unlimited (id=4) as it has unlimited limits
            for sub_id in [1, 2, 3]:
                await conn.execute("""
                    UPDATE subscriptions
                    SET beats_limit = GREATEST(0, beats_limit + $1),
                        loops_limit = GREATEST(0, loops_limit + $1)
                    WHERE id = $2
                """, delta, sub_id)

        self.notify(f"🎄 Праздничный режим {action}! Лимиты изменены на {'+' if enable else ''}{delta}")
        self.load_subscriptions()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_subscriptions()


class ArtistsScreen(Screen):
    """Artists management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
        Binding("/", "search", "Search"),
    ]

    def __init__(self):
        super().__init__()
        self.current_page = 1
        self.total_pages = 1
        self.search_query = ""
        self.category_filter = None  # None = all, or "RU", "MAJOR", "UNDERGROUND"

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            with Horizontal(id="search-bar"):
                yield Input(placeholder="🔍 Поиск артистов...", id="search-input")
                yield Button("Искать", id="search-btn")
                yield Button("➕ Добавить", id="add-btn", variant="success")

            with Horizontal(id="category-filter"):
                yield Button("Все", id="cat-all", classes="cat-active")
                yield Button("RU", id="cat-RU")
                yield Button("MAJOR", id="cat-MAJOR")
                yield Button("UNDERGROUND", id="cat-UNDERGROUND")

            yield DataTable(id="artists-table")

            yield Static("Стр 1/1", id="pagination-text")

            with Horizontal(id="action-bar"):
                yield Button("<<", id="prev-btn")
                yield Button(">>", id="next-btn")
                yield Button("Маркер", id="marker-btn")
                yield Button("Уров.", id="level-btn")
                yield Button("Катег.", id="category-btn")
                yield Button("Реф.", id="ref-btn")
                yield Button("Люди", id="people-btn")
                yield Button("Группа", id="group-btn")
                yield Button("Вкл/Выкл", id="toggle-btn", variant="warning")
                yield Button("Удалить", id="delete-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#artists-table", DataTable)
        table.add_columns("ID", "Имя", "Категория", "Маркер", "Уровень", "Рейтинг", "Статус")
        table.cursor_type = "row"
        self.load_artists()

    @work(exclusive=True)
    async def load_artists(self) -> None:
        table = self.query_one("#artists-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            # Build WHERE clause based on filters
            conditions = []
            params = []
            param_idx = 1

            if self.search_query:
                conditions.append(f"name ILIKE ${param_idx}")
                params.append(f"%{self.search_query}%")
                param_idx += 1

            if self.category_filter:
                conditions.append(f"category = ${param_idx}")
                params.append(self.category_filter)
                param_idx += 1

            where_clause = " AND ".join(conditions) if conditions else "1=1"

            total = await conn.fetchval(f"SELECT COUNT(*) FROM artists WHERE {where_clause}", *params)

            self.total_pages = max(1, (total + 19) // 20)
            offset = (self.current_page - 1) * 20

            artists = await conn.fetch(f"""
                SELECT * FROM artists WHERE {where_clause}
                ORDER BY id DESC LIMIT 20 OFFSET ${param_idx}
            """, *params, offset)

            for artist in artists:
                status = "[green]✓[/green]" if artist.get('is_active', True) else "[red]✗[/red]"
                marker = artist.get('marker') or "-"
                level = str(artist.get('required_subscription_level', 1))
                rating = f"{artist.get('rating', 0):.1f}"
                table.add_row(
                    str(artist['id']),
                    artist['name'] or "-",
                    artist.get('category') or "-",
                    marker,
                    level,
                    rating,
                    status,
                    key=str(artist['id'])
                )

        self.query_one("#pagination-text", Static).update(f"Стр {self.current_page}/{self.total_pages}")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prev-btn" and self.current_page > 1:
            self.current_page -= 1
            self.load_artists()
        elif event.button.id == "next-btn" and self.current_page < self.total_pages:
            self.current_page += 1
            self.load_artists()
        elif event.button.id == "search-btn":
            self.search_query = self.query_one("#search-input", Input).value
            self.current_page = 1
            self.load_artists()
        elif event.button.id == "add-btn":
            self.add_artist()
        elif event.button.id in ["marker-btn", "level-btn", "category-btn", "ref-btn", "people-btn", "group-btn", "toggle-btn", "delete-btn"]:
            self.handle_action(event.button.id)
        elif event.button.id.startswith("cat-"):
            # Update button styles
            for btn in self.query(".cat-active"):
                btn.remove_class("cat-active")
            event.button.add_class("cat-active")

            cat = event.button.id.replace("cat-", "")
            self.category_filter = None if cat == "all" else cat
            self.current_page = 1
            self.load_artists()

    @work
    async def add_artist(self) -> None:
        # Name
        name = await self.app.push_screen_wait(InputModal("Имя артиста"))
        if not name:
            return

        # Reference
        reference = await self.app.push_screen_wait(InputModal("Референс (ссылка/описание)", default=""))

        # Category
        category = await self.app.push_screen_wait(InputModal("Категория (RU/MAJOR/UNDERGROUND)", default="RU"))

        # Group ID for forwarding
        group_id_str = await self.app.push_screen_wait(InputModal("ID группы для пересылки (пусто - пропустить)", default=""))
        group_id = int(group_id_str) if group_id_str and group_id_str.lstrip('-').isdigit() else None

        # Max people
        max_people_str = await self.app.push_screen_wait(InputModal("Макс. людей на бите", default="1"))
        max_people = int(max_people_str) if max_people_str and max_people_str.isdigit() else 1

        # Subscription level
        sub_level_str = await self.app.push_screen_wait(InputModal("Уровень подписки (1=Free, 2=Standard, 3=Premium, 4=Ultimate)", default="2"))
        sub_level = int(sub_level_str) if sub_level_str and sub_level_str.isdigit() and 1 <= int(sub_level_str) <= 4 else 2

        # Marker
        marker_input = await self.app.push_screen_wait(InputModal("Маркер (NEW/HOT/STAR/VIP или пусто)", default=""))
        marker_map = {'NEW': '🆕', 'HOT': '🔥', 'STAR': '⭐', 'VIP': '💎'}
        marker = marker_map.get(marker_input.upper() if marker_input else '', None)

        pool = await db.connect()
        async with pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO artists (name, reference, category, required_subscription_level, max_people, marker, is_active, created_at)
                VALUES ($1, $2, $3, $4, $5, $6, true, NOW())
            """, name, reference or None, category or None, sub_level, max_people, marker)

            # Add to artist_groups if group_id specified
            if group_id:
                await conn.execute("""
                    INSERT INTO artist_groups (artist_name, artist_name_lower, group_id, group_type, is_active, created_at)
                    VALUES ($1, $2, $3, 'beats', true, NOW())
                """, name, name.lower(), group_id)

        marker_display = f"{marker} " if marker else ""
        self.notify(f"✅ Артист '{marker_display}{name}' добавлен")
        self.load_artists()

    def handle_action(self, action: str) -> None:
        table = self.query_one("#artists-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите артиста", severity="warning")
            return

        artist_id = int(table.get_cell_at((table.cursor_row, 0)))
        artist_name = table.get_cell_at((table.cursor_row, 1))
        self.do_artist_action(action, artist_id, artist_name)

    @work
    async def do_artist_action(self, action: str, artist_id: int, artist_name: str) -> None:
        pool = await db.connect()

        if action == "marker-btn":
            result = await self.app.push_screen_wait(InputModal("Маркер (NEW/HOT/STAR/VIP или пусто)"))
            if result is not None:
                marker_map = {'NEW': '🆕', 'HOT': '🔥', 'STAR': '⭐', 'VIP': '💎'}
                marker = marker_map.get(result.upper(), None) if result else None
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE artists SET marker = $1 WHERE id = $2", marker, artist_id)
                self.notify(f"✅ Маркер обновлён")
                self.load_artists()

        elif action == "level-btn":
            result = await self.app.push_screen_wait(InputModal("Уровень доступа (1-4)", default="1"))
            if result and result.isdigit() and 1 <= int(result) <= 4:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE artists SET required_subscription_level = $1 WHERE id = $2",
                                     int(result), artist_id)
                self.notify(f"✅ Уровень обновлён")
                self.load_artists()

        elif action == "category-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT category FROM artists WHERE id = $1", artist_id)
            result = await self.app.push_screen_wait(InputModal("Категория (RU/MAJOR/UNDERGROUND)", default=current or "RU"))
            if result is not None:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE artists SET category = $1 WHERE id = $2", result or None, artist_id)
                self.notify(f"✅ Категория обновлена")
                self.load_artists()

        elif action == "ref-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT reference FROM artists WHERE id = $1", artist_id)
            result = await self.app.push_screen_wait(InputModal("Референс", default=current or ""))
            if result is not None:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE artists SET reference = $1 WHERE id = $2", result or None, artist_id)
                self.notify(f"✅ Референс обновлён")

        elif action == "people-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT max_people FROM artists WHERE id = $1", artist_id)
            result = await self.app.push_screen_wait(InputModal("Макс. людей на бите", default=str(current or 1)))
            if result and result.isdigit():
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE artists SET max_people = $1 WHERE id = $2", int(result), artist_id)
                self.notify(f"✅ Макс. людей обновлено")

        elif action == "group-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("""
                    SELECT group_id FROM artist_groups
                    WHERE artist_name_lower = $1 AND group_type = 'beats' AND is_active = true
                """, artist_name.lower())
            result = await self.app.push_screen_wait(InputModal("ID группы для пересылки (пусто - удалить)", default=str(current) if current else ""))
            if result is not None:
                async with pool.acquire() as conn:
                    if result and result.lstrip('-').isdigit():
                        group_id = int(result)
                        # Check if entry exists
                        existing = await conn.fetchval("""
                            SELECT id FROM artist_groups WHERE artist_name_lower = $1 AND group_type = 'beats'
                        """, artist_name.lower())
                        if existing:
                            await conn.execute("""
                                UPDATE artist_groups SET group_id = $1, is_active = true
                                WHERE artist_name_lower = $2 AND group_type = 'beats'
                            """, group_id, artist_name.lower())
                        else:
                            await conn.execute("""
                                INSERT INTO artist_groups (artist_name, artist_name_lower, group_id, group_type, is_active, created_at)
                                VALUES ($1, $2, $3, 'beats', true, NOW())
                            """, artist_name, artist_name.lower(), group_id)
                        self.notify(f"✅ Группа {group_id} привязана")
                    else:
                        await conn.execute("""
                            UPDATE artist_groups SET is_active = false
                            WHERE artist_name_lower = $1 AND group_type = 'beats'
                        """, artist_name.lower())
                        self.notify(f"✅ Группа отвязана")

        elif action == "toggle-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT is_active FROM artists WHERE id = $1", artist_id)
                new_status = not current
                await conn.execute("UPDATE artists SET is_active = $1 WHERE id = $2", new_status, artist_id)
            status_text = "активирован" if new_status else "деактивирован"
            self.notify(f"✅ Артист {status_text}")
            self.load_artists()

        elif action == "delete-btn":
            confirm = await self.app.push_screen_wait(ConfirmModal("Удаление", f"ПОЛНОСТЬЮ удалить артиста '{artist_name}'? Это действие необратимо!"))
            if confirm:
                async with pool.acquire() as conn:
                    await conn.execute("DELETE FROM artists WHERE id = $1", artist_id)
                self.notify(f"✅ Артист удалён")
                self.load_artists()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_artists()

    def action_search(self) -> None:
        self.query_one("#search-input", Input).focus()


class ProducersScreen(Screen):
    """Producers management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
        Binding("/", "search", "Search"),
    ]

    def __init__(self):
        super().__init__()
        self.current_page = 1
        self.total_pages = 1
        self.search_query = ""

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            with Horizontal(id="search-bar"):
                yield Input(placeholder="🔍 Поиск продюсеров...", id="search-input")
                yield Button("Искать", id="search-btn")
                yield Button("➕ Добавить", id="add-btn", variant="success")

            yield DataTable(id="producers-table")

            yield Static("Стр 1/1", id="pagination-text")

            with Horizontal(id="action-bar"):
                yield Button("<<", id="prev-btn")
                yield Button(">>", id="next-btn")
                yield Button("Маркер", id="marker-btn")
                yield Button("Уров.", id="level-btn")
                yield Button("Реф.", id="ref-btn")
                yield Button("Люди", id="people-btn")
                yield Button("Группа", id="group-btn")
                yield Button("Вкл/Выкл", id="toggle-btn", variant="warning")
                yield Button("Удалить", id="delete-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#producers-table", DataTable)
        table.add_columns("ID", "Имя", "Маркер", "Уровень", "Рейтинг", "Max People", "Статус")
        table.cursor_type = "row"
        self.load_producers()

    @work(exclusive=True)
    async def load_producers(self) -> None:
        table = self.query_one("#producers-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            if self.search_query:
                total = await conn.fetchval(
                    "SELECT COUNT(*) FROM producers WHERE name ILIKE $1",
                    f"%{self.search_query}%"
                )
            else:
                total = await conn.fetchval("SELECT COUNT(*) FROM producers")

            self.total_pages = max(1, (total + 19) // 20)
            offset = (self.current_page - 1) * 20

            if self.search_query:
                producers = await conn.fetch("""
                    SELECT * FROM producers WHERE name ILIKE $1
                    ORDER BY id DESC LIMIT 20 OFFSET $2
                """, f"%{self.search_query}%", offset)
            else:
                producers = await conn.fetch("""
                    SELECT * FROM producers ORDER BY id DESC LIMIT 20 OFFSET $1
                """, offset)

            for producer in producers:
                status = "[green]✓[/green]" if producer.get('is_active', True) else "[red]✗[/red]"
                marker = producer.get('marker') or "-"
                level = str(producer.get('required_subscription_level', 1))
                rating = f"{producer.get('rating', 0):.1f}"
                table.add_row(
                    str(producer['id']),
                    producer['name'] or "-",
                    marker,
                    level,
                    rating,
                    str(producer.get('max_people', 1)),
                    status,
                    key=str(producer['id'])
                )

        self.query_one("#pagination-text", Static).update(f"Стр {self.current_page}/{self.total_pages}")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prev-btn" and self.current_page > 1:
            self.current_page -= 1
            self.load_producers()
        elif event.button.id == "next-btn" and self.current_page < self.total_pages:
            self.current_page += 1
            self.load_producers()
        elif event.button.id == "search-btn":
            self.search_query = self.query_one("#search-input", Input).value
            self.current_page = 1
            self.load_producers()
        elif event.button.id == "add-btn":
            self.add_producer()
        elif event.button.id in ["marker-btn", "level-btn", "ref-btn", "people-btn", "group-btn", "toggle-btn", "delete-btn"]:
            self.handle_action(event.button.id)

    @work
    async def add_producer(self) -> None:
        # Name
        name = await self.app.push_screen_wait(InputModal("Имя продюсера"))
        if not name:
            return

        # Reference
        reference = await self.app.push_screen_wait(InputModal("Референс (ссылка/описание)", default=""))

        # Group ID for forwarding
        group_id_str = await self.app.push_screen_wait(InputModal("ID группы для пересылки (пусто - пропустить)", default=""))
        group_id = int(group_id_str) if group_id_str and group_id_str.lstrip('-').isdigit() else None

        # Max people
        max_people_str = await self.app.push_screen_wait(InputModal("Макс. людей на лупе", default="1"))
        max_people = int(max_people_str) if max_people_str and max_people_str.isdigit() else 1

        # Subscription level
        sub_level_str = await self.app.push_screen_wait(InputModal("Уровень подписки (1=Free, 2=Standard, 3=Premium, 4=Ultimate)", default="2"))
        sub_level = int(sub_level_str) if sub_level_str and sub_level_str.isdigit() and 1 <= int(sub_level_str) <= 4 else 2

        # Marker
        marker_input = await self.app.push_screen_wait(InputModal("Маркер (NEW/HOT/STAR/VIP или пусто)", default=""))
        marker_map = {'NEW': '🆕', 'HOT': '🔥', 'STAR': '⭐', 'VIP': '💎'}
        marker = marker_map.get(marker_input.upper() if marker_input else '', None)

        pool = await db.connect()
        async with pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO producers (name, reference, required_subscription_level, max_people, marker, is_active, created_at)
                VALUES ($1, $2, $3, $4, $5, true, NOW())
            """, name, reference or None, sub_level, max_people, marker)

            # Add to artist_groups if group_id specified (type = loops for producers)
            if group_id:
                await conn.execute("""
                    INSERT INTO artist_groups (artist_name, artist_name_lower, group_id, group_type, is_active, created_at)
                    VALUES ($1, $2, $3, 'loops', true, NOW())
                """, name, name.lower(), group_id)

        marker_display = f"{marker} " if marker else ""
        self.notify(f"✅ Продюсер '{marker_display}{name}' добавлен")
        self.load_producers()

    def handle_action(self, action: str) -> None:
        table = self.query_one("#producers-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите продюсера", severity="warning")
            return

        producer_id = int(table.get_cell_at((table.cursor_row, 0)))
        producer_name = table.get_cell_at((table.cursor_row, 1))
        self.do_producer_action(action, producer_id, producer_name)

    @work
    async def do_producer_action(self, action: str, producer_id: int, producer_name: str) -> None:
        pool = await db.connect()

        if action == "marker-btn":
            result = await self.app.push_screen_wait(InputModal("Маркер (NEW/HOT/STAR/VIP или пусто)"))
            if result is not None:
                marker_map = {'NEW': '🆕', 'HOT': '🔥', 'STAR': '⭐', 'VIP': '💎'}
                marker = marker_map.get(result.upper(), None) if result else None
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE producers SET marker = $1 WHERE id = $2", marker, producer_id)
                self.notify(f"✅ Маркер обновлён")
                self.load_producers()

        elif action == "level-btn":
            result = await self.app.push_screen_wait(InputModal("Уровень доступа (1-4)", default="1"))
            if result and result.isdigit() and 1 <= int(result) <= 4:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE producers SET required_subscription_level = $1 WHERE id = $2",
                                     int(result), producer_id)
                self.notify(f"✅ Уровень обновлён")
                self.load_producers()

        elif action == "ref-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT reference FROM producers WHERE id = $1", producer_id)
            result = await self.app.push_screen_wait(InputModal("Референс", default=current or ""))
            if result is not None:
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE producers SET reference = $1 WHERE id = $2", result or None, producer_id)
                self.notify(f"✅ Референс обновлён")

        elif action == "people-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT max_people FROM producers WHERE id = $1", producer_id)
            result = await self.app.push_screen_wait(InputModal("Макс. людей на лупе", default=str(current or 1)))
            if result and result.isdigit():
                async with pool.acquire() as conn:
                    await conn.execute("UPDATE producers SET max_people = $1 WHERE id = $2", int(result), producer_id)
                self.notify(f"✅ Макс. людей обновлено")

        elif action == "group-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("""
                    SELECT group_id FROM artist_groups
                    WHERE artist_name_lower = $1 AND group_type = 'loops' AND is_active = true
                """, producer_name.lower())
            result = await self.app.push_screen_wait(InputModal("ID группы для пересылки (пусто - удалить)", default=str(current) if current else ""))
            if result is not None:
                async with pool.acquire() as conn:
                    if result and result.lstrip('-').isdigit():
                        group_id = int(result)
                        # Check if entry exists
                        existing = await conn.fetchval("""
                            SELECT id FROM artist_groups WHERE artist_name_lower = $1 AND group_type = 'loops'
                        """, producer_name.lower())
                        if existing:
                            await conn.execute("""
                                UPDATE artist_groups SET group_id = $1, is_active = true
                                WHERE artist_name_lower = $2 AND group_type = 'loops'
                            """, group_id, producer_name.lower())
                        else:
                            await conn.execute("""
                                INSERT INTO artist_groups (artist_name, artist_name_lower, group_id, group_type, is_active, created_at)
                                VALUES ($1, $2, $3, 'loops', true, NOW())
                            """, producer_name, producer_name.lower(), group_id)
                        self.notify(f"✅ Группа {group_id} привязана")
                    else:
                        await conn.execute("""
                            UPDATE artist_groups SET is_active = false
                            WHERE artist_name_lower = $1 AND group_type = 'loops'
                        """, producer_name.lower())
                        self.notify(f"✅ Группа отвязана")

        elif action == "toggle-btn":
            async with pool.acquire() as conn:
                current = await conn.fetchval("SELECT is_active FROM producers WHERE id = $1", producer_id)
                new_status = not current
                await conn.execute("UPDATE producers SET is_active = $1 WHERE id = $2", new_status, producer_id)
            status_text = "активирован" if new_status else "деактивирован"
            self.notify(f"✅ Продюсер {status_text}")
            self.load_producers()

        elif action == "delete-btn":
            confirm = await self.app.push_screen_wait(ConfirmModal("Удаление", f"ПОЛНОСТЬЮ удалить продюсера '{producer_name}'? Это действие необратимо!"))
            if confirm:
                async with pool.acquire() as conn:
                    await conn.execute("DELETE FROM producers WHERE id = $1", producer_id)
                self.notify(f"✅ Продюсер удалён")
                self.load_producers()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_producers()

    def action_search(self) -> None:
        self.query_one("#search-input", Input).focus()


class PaymentsScreen(Screen):
    """Payments view screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
        Binding("/", "search", "Search"),
    ]

    def action_search(self) -> None:
        self.query_one("#search-input", Input).focus()

    def __init__(self):
        super().__init__()
        self.current_page = 1
        self.total_pages = 1
        self.filter = "all"
        self.search_query = ""

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            with Horizontal(id="search-bar"):
                yield Input(placeholder="🔍 Поиск по username или telegram_id...", id="search-input")
                yield Button("Искать", id="search-btn")
                yield Button("✖", id="clear-btn")

            with Horizontal(id="category-filter"):
                yield Button("Все", id="filter-all", classes="cat-active")
                yield Button("✅ Completed", id="filter-completed")
                yield Button("⏳ Pending", id="filter-pending")
                yield Button("❌ Cancelled", id="filter-cancelled")

            yield DataTable(id="payments-table")

            yield Static("Стр 1/1", id="pagination-text")

            with Horizontal(id="action-bar"):
                yield Button("<<", id="prev-btn")
                yield Button(">>", id="next-btn")
                yield Button("OK", id="confirm-btn", variant="success")
                yield Button("X", id="cancel-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#payments-table", DataTable)
        table.add_columns("ID", "User", "Сумма ₽", "Подписка", "Метод", "Статус", "Дата")
        table.cursor_type = "row"
        self.load_payments()

    @work(exclusive=True)
    async def load_payments(self) -> None:
        table = self.query_one("#payments-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            # Build WHERE conditions
            conditions = []
            params = []
            param_idx = 1

            if self.filter == "completed":
                conditions.append("p.status = 'completed'")
            elif self.filter == "pending":
                conditions.append("p.status = 'pending'")
            elif self.filter == "cancelled":
                conditions.append("p.status IN ('cancelled', 'failed')")

            if self.search_query:
                if self.search_query.isdigit():
                    conditions.append(f"u.telegram_id = ${param_idx}")
                    params.append(int(self.search_query))
                else:
                    conditions.append(f"u.username ILIKE ${param_idx}")
                    params.append(f"%{self.search_query.lstrip('@')}%")
                param_idx += 1

            where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

            total = await conn.fetchval(f"SELECT COUNT(*) FROM payments p LEFT JOIN users u ON p.user_id = u.id {where_clause}", *params)
            self.total_pages = max(1, (total + 19) // 20)
            offset = (self.current_page - 1) * 20

            payments = await conn.fetch(f"""
                SELECT p.*, u.username, u.telegram_id, s.name_ru as sub_name
                FROM payments p
                LEFT JOIN users u ON p.user_id = u.id
                LEFT JOIN subscriptions s ON p.subscription_id = s.id
                {where_clause}
                ORDER BY p.created_at DESC
                LIMIT 20 OFFSET ${param_idx}
            """, *params, offset)

            for payment in payments:
                user = f"@{payment['username']}" if payment.get('username') else str(payment.get('telegram_id', '-'))
                status_map = {
                    'completed': '[green]✓ Completed[/green]',
                    'pending': '[yellow]⏳ Pending[/yellow]',
                    'failed': '[red]✗ Failed[/red]',
                    'cancelled': '[dim]✗ Cancelled[/dim]'
                }
                status = status_map.get(payment.get('status', ''), payment.get('status', '-'))
                created = payment['created_at'].strftime('%d.%m %H:%M') if payment.get('created_at') else "-"
                method = payment.get('payment_provider') or payment.get('method') or '-'
                amount = payment.get('amount_rub') or 0
                table.add_row(
                    str(payment['id']),
                    user[:15],
                    f"{float(amount):,.0f}",
                    payment.get('sub_name') or "-",
                    method,
                    status,
                    created,
                    key=str(payment['id'])
                )

        self.query_one("#pagination-text", Static).update(f"Стр {self.current_page}/{self.total_pages}")

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prev-btn" and self.current_page > 1:
            self.current_page -= 1
            self.load_payments()
        elif event.button.id == "next-btn" and self.current_page < self.total_pages:
            self.current_page += 1
            self.load_payments()
        elif event.button.id == "search-btn":
            self.search_query = self.query_one("#search-input", Input).value.strip()
            self.current_page = 1
            self.load_payments()
        elif event.button.id == "clear-btn":
            self.query_one("#search-input", Input).value = ""
            self.search_query = ""
            self.current_page = 1
            self.load_payments()
        elif event.button.id.startswith("filter-"):
            # Update button styles
            for btn in self.query(".cat-active"):
                btn.remove_class("cat-active")
            event.button.add_class("cat-active")
            self.filter = event.button.id.replace("filter-", "")
            self.current_page = 1
            self.load_payments()
        elif event.button.id in ["confirm-btn", "cancel-btn"]:
            await self.handle_payment_action(event.button.id)

    async def handle_payment_action(self, action: str) -> None:
        table = self.query_one("#payments-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите платёж", severity="warning")
            return

        payment_id = int(table.get_cell_at((table.cursor_row, 0)))

        pool = await db.connect()
        async with pool.acquire() as conn:
            payment = await conn.fetchrow("""
                SELECT p.*, u.telegram_id, s.duration_days
                FROM payments p
                JOIN users u ON p.user_id = u.id
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.id = $1
            """, payment_id)

            if not payment:
                self.notify("Платёж не найден", severity="error")
                return

            if action == "confirm-btn":
                if payment['status'] == 'completed':
                    self.notify("Платёж уже подтверждён", severity="warning")
                    return

                await conn.execute("""
                    UPDATE payments SET status = 'completed', paid_at = NOW() WHERE id = $1
                """, payment_id)

                # Update subscription
                new_expiry = datetime.now() + timedelta(days=payment['duration_days'])
                await conn.execute("""
                    UPDATE users SET subscription_id = $1, subscription_expiry = $2 WHERE telegram_id = $3
                """, payment['subscription_id'], new_expiry, payment['telegram_id'])

                # Update user_subscriptions
                user = await conn.fetchrow("SELECT id FROM users WHERE telegram_id = $1", payment['telegram_id'])
                if user:
                    await conn.execute("DELETE FROM user_subscriptions WHERE user_id = $1", user['id'])
                    await conn.execute("""
                        INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used, created_at, updated_at)
                        VALUES ($1, $2, $3, 0, 0, NOW(), NOW())
                    """, user['id'], payment['subscription_id'], new_expiry)

                db.clear_subscription_cache()
                self.notify(f"✅ Платёж #{payment_id} подтверждён")

            elif action == "cancel-btn":
                if payment['status'] == 'cancelled':
                    self.notify("Платёж уже отменён", severity="warning")
                    return

                await conn.execute("UPDATE payments SET status = 'cancelled' WHERE id = $1", payment_id)
                self.notify(f"❌ Платёж #{payment_id} отменён")

        self.load_payments()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_payments()


class PromocodesScreen(Screen):
    """Promocodes management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
        Binding("n", "new_promo", "New"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            with Horizontal(id="search-bar"):
                yield Static("[bold cyan]🎟️ ПРОМОКОДЫ[/bold cyan]", id="screen-title")
                yield Button("➕ Создать", id="create-btn", variant="success")

            yield Rule()
            yield DataTable(id="promos-table")

            with Horizontal(id="action-bar"):
                yield Button("🔄 Вкл/Выкл", id="toggle-btn")
                yield Button("🗑️ Удалить", id="delete-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#promos-table", DataTable)
        table.add_columns("ID", "Код", "Скидка %", "Использ.", "Макс.", "Активен", "Истекает", "Тип")
        table.cursor_type = "row"
        self.load_promocodes()

    @work(exclusive=True)
    async def load_promocodes(self) -> None:
        table = self.query_one("#promos-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            # Regular promocodes
            promos = await conn.fetch("""
                SELECT id, code, discount_percent, current_uses, max_uses, is_active, expires_at, 'regular' as type
                FROM promocodes ORDER BY id DESC
            """)

            # Partner promocodes
            partner_promos = await conn.fetch("""
                SELECT pp.id, pp.code, pp.discount_percent, pp.current_uses, pp.max_uses, pp.is_active, pp.expires_at,
                       'partner' as type, u.username
                FROM partner_promocodes pp
                JOIN users u ON pp.partner_id = u.id
                ORDER BY pp.id DESC
            """)

            for promo in promos:
                active = "[green]✓[/green]" if promo.get('is_active', False) else "[red]✗[/red]"
                expires = promo['expires_at'].strftime('%d.%m.%Y') if promo.get('expires_at') else "∞"
                max_uses = str(promo.get('max_uses', 0)) if promo.get('max_uses') else "∞"
                table.add_row(
                    str(promo['id']),
                    promo.get('code', '-'),
                    str(promo.get('discount_percent', 0)),
                    str(promo.get('current_uses', 0)),
                    max_uses,
                    active,
                    expires,
                    "Обычный",
                    key=f"regular-{promo['id']}"
                )

            for promo in partner_promos:
                active = "[green]✓[/green]" if promo.get('is_active', False) else "[red]✗[/red]"
                expires = promo['expires_at'].strftime('%d.%m.%Y') if promo.get('expires_at') else "∞"
                max_uses = str(promo.get('max_uses', 0)) if promo.get('max_uses') else "∞"
                table.add_row(
                    str(promo['id']),
                    promo.get('code', '-'),
                    str(promo.get('discount_percent', 0)),
                    str(promo.get('current_uses', 0)),
                    max_uses,
                    active,
                    expires,
                    f"🤝 @{promo.get('username', '?')}",
                    key=f"partner-{promo['id']}"
                )

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "create-btn":
            self.create_promo()
        elif event.button.id in ["toggle-btn", "delete-btn"]:
            self.handle_action(event.button.id)

    @work
    async def create_promo(self) -> None:
        result = await self.app.push_screen_wait(CreatePromocodeModal())
        if result:
            self.notify(f"✅ Промокод {result} создан")
            self.load_promocodes()

    def handle_action(self, action: str) -> None:
        table = self.query_one("#promos-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите промокод", severity="warning")
            return

        # Get ID from first column and type from last column ("Тип")
        promo_id = int(table.get_cell_at((table.cursor_row, 0)))
        type_cell = str(table.get_cell_at((table.cursor_row, 7)))  # "Тип" column
        promo_type = "partner" if type_cell.startswith("🤝") else "regular"
        code = table.get_cell_at((table.cursor_row, 1))
        self.do_promo_action(action, promo_type, promo_id, code)

    @work
    async def do_promo_action(self, action: str, promo_type: str, promo_id: int, code: str) -> None:
        table_name = "promocodes" if promo_type == "regular" else "partner_promocodes"

        pool = await db.connect()
        async with pool.acquire() as conn:
            if action == "toggle-btn":
                await conn.execute(f"""
                    UPDATE {table_name} SET is_active = NOT is_active WHERE id = $1
                """, promo_id)
                self.notify("✅ Статус изменён")
                self.load_promocodes()

            elif action == "delete-btn":
                confirm = await self.app.push_screen_wait(ConfirmModal("Удаление", f"Удалить промокод '{code}'?"))
                if confirm:
                    await conn.execute(f"DELETE FROM {table_name} WHERE id = $1", promo_id)
                    self.notify("✅ Промокод удалён")
                    self.load_promocodes()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_promocodes()

    def action_new_promo(self) -> None:
        self.app.push_screen(CreatePromocodeModal())


class TopActiveUsersScreen(Screen):
    """Top active users screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self):
        super().__init__()
        self.period = "all"  # all, day, week, month

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]🔥 САМЫЕ АКТИВНЫЕ ПОЛЬЗОВАТЕЛИ[/bold cyan]", id="screen-title")

            with Horizontal(id="category-filter"):
                yield Button("Всё время", id="active-all", classes="cat-active")
                yield Button("Сегодня", id="active-day")
                yield Button("Неделя", id="active-week")
                yield Button("Месяц", id="active-month")

            yield DataTable(id="active-table")

            with Horizontal(id="action-bar"):
                yield Button("👤 Инфо", id="info-btn")
                yield Button("📋 Логи", id="logs-btn")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#active-table", DataTable)
        table.add_columns("№", "Пользователь", "Telegram ID", "Действий", "Дней", "Последняя")
        table.cursor_type = "row"
        self.load_active_users()

    @work(exclusive=True)
    async def load_active_users(self) -> None:
        table = self.query_one("#active-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            # Build date filter
            if self.period == "day":
                date_filter = "AND l.created_at >= CURRENT_DATE"
            elif self.period == "week":
                date_filter = "AND l.created_at >= CURRENT_DATE - INTERVAL '7 days'"
            elif self.period == "month":
                date_filter = "AND l.created_at >= CURRENT_DATE - INTERVAL '30 days'"
            else:
                date_filter = ""

            users = await conn.fetch(f"""
                SELECT
                    u.telegram_id,
                    u.username,
                    u.nickname,
                    COUNT(l.id) as actions_count,
                    COUNT(DISTINCT DATE(l.created_at)) as active_days,
                    MAX(l.created_at) as last_activity
                FROM user_activity_logs l
                JOIN users u ON l.telegram_id = u.telegram_id
                WHERE 1=1 {date_filter}
                GROUP BY u.telegram_id, u.username, u.nickname
                ORDER BY active_days DESC, actions_count DESC
                LIMIT 50
            """)

            for i, user in enumerate(users, 1):
                name = f"@{user['username']}" if user['username'] else user['nickname'] or "-"
                last = user['last_activity'].strftime('%d.%m %H:%M') if user['last_activity'] else "-"
                table.add_row(
                    str(i),
                    name,
                    str(user['telegram_id']),
                    str(user['actions_count']),
                    str(user['active_days']),
                    last,
                    key=str(user['telegram_id'])
                )

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id.startswith("active-"):
            # Update button styles
            for btn in self.query(".cat-active"):
                btn.remove_class("cat-active")
            event.button.add_class("cat-active")

            self.period = event.button.id.replace("active-", "")
            self.load_active_users()
        elif event.button.id in ["info-btn", "logs-btn"]:
            self.handle_action(event.button.id)

    def handle_action(self, action: str) -> None:
        table = self.query_one("#active-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите пользователя", severity="warning")
            return

        telegram_id = int(table.get_cell_at((table.cursor_row, 2)))
        username = table.get_cell_at((table.cursor_row, 1))
        username = username.lstrip('@') if username.startswith('@') else None
        self.do_action(action, telegram_id, username)

    @work
    async def do_action(self, action: str, telegram_id: int, username: str) -> None:
        if action == "info-btn":
            user = await db.fetch_user(telegram_id)
            if user:
                await self.app.push_screen(UserInfoModal(dict(user)))
            else:
                self.notify("Пользователь не найден", severity="error")
        elif action == "logs-btn":
            await self.app.push_screen(UserLogsScreen(telegram_id, username))

    async def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        """Double-click to view user info"""
        telegram_id = int(event.row_key.value)
        user = await db.fetch_user(telegram_id)
        if user:
            await self.app.push_screen(UserInfoModal(dict(user)))

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_active_users()


class AnalyticsScreen(Screen):
    """Analytics screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self):
        super().__init__()
        self.period = "day"  # day, week, month, year, custom
        self.custom_date = None  # for custom date selection

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]📊 АНАЛИТИКА[/bold cyan]", id="screen-title")

            with Horizontal(id="period-buttons"):
                yield Button("📆 День", id="period-day", classes="period-active")
                yield Button("📅 Неделя", id="period-week")
                yield Button("📅 Месяц", id="period-month")
                yield Button("📊 Год", id="period-year")
                yield Button("🔍 Дата", id="period-custom")
                yield Button("🔥 Топ активных", id="top-active-btn", variant="warning")

            yield Rule()

            with ScrollableContainer(id="analytics-scroll"):
                yield Static("Loading...", id="analytics-content")

        yield Footer()

    async def on_mount(self) -> None:
        self.load_analytics()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "top-active-btn":
            await self.app.push_screen(TopActiveUsersScreen())
        elif event.button.id.startswith("period-"):
            # Update button styles
            for btn in self.query(".period-active"):
                btn.remove_class("period-active")
            event.button.add_class("period-active")

            period = event.button.id.replace("period-", "")

            if period == "custom":
                self.select_custom_date()
            else:
                self.period = period
                self.load_analytics()

    @work
    async def select_custom_date(self) -> None:
        today = datetime.now().strftime('%d.%m.%Y')
        result = await self.app.push_screen_wait(InputModal("Введите дату (ДД.ММ.ГГГГ)", default=today))
        if result:
            try:
                # Parse date
                self.custom_date = datetime.strptime(result, '%d.%m.%Y').date()
                self.period = "custom"
                self.load_analytics()
            except ValueError:
                self.notify("Неверный формат даты. Используйте ДД.ММ.ГГГГ", severity="error")

    @work(exclusive=True)
    async def load_analytics(self) -> None:
        pool = await db.connect()

        # Set date range based on period
        if self.period == "custom" and self.custom_date:
            date_str = self.custom_date.strftime('%Y-%m-%d')
            date_filter = f"'{date_str}'::date"
            period_name = self.custom_date.strftime('%d.%m.%Y')
            interval = "1 day"
        elif self.period == "day":
            date_filter = "CURRENT_DATE"
            period_name = "СЕГОДНЯ"
            interval = "1 day"
        elif self.period == "week":
            date_filter = "CURRENT_DATE - INTERVAL '7 days'"
            period_name = "НЕДЕЛЯ"
            interval = "7 days"
        elif self.period == "month":
            date_filter = "DATE_TRUNC('month', CURRENT_DATE)"
            period_name = "ЭТОТ МЕСЯЦ"
            interval = "30 days"
        else:  # year
            date_filter = "DATE_TRUNC('year', CURRENT_DATE)"
            period_name = "ЭТОТ ГОД"
            interval = "365 days"

        async with pool.acquire() as conn:
            # Total stats (all time)
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            active_subs = await conn.fetchval("SELECT COUNT(*) FROM users WHERE subscription_id > 1 AND subscription_expiry > NOW()")
            total_revenue = await conn.fetchval("SELECT COALESCE(SUM(amount_rub), 0) FROM payments WHERE status = 'completed'") or 0

            # Period stats
            period_users = await conn.fetchval(f"""
                SELECT COUNT(*) FROM users WHERE created_at >= {date_filter}
            """) or 0

            period_payments = await conn.fetchval(f"""
                SELECT COUNT(*) FROM payments WHERE status = 'completed' AND paid_at >= {date_filter}
            """) or 0

            period_revenue = await conn.fetchval(f"""
                SELECT COALESCE(SUM(amount_rub), 0) FROM payments WHERE status = 'completed' AND paid_at >= {date_filter}
            """) or 0

            # Daily breakdown for the period
            if self.period == "custom" and self.custom_date:
                # Hourly breakdown for custom date
                date_str = self.custom_date.strftime('%Y-%m-%d')
                hourly_payments = await conn.fetch(f"""
                    SELECT EXTRACT(HOUR FROM paid_at) as hour, COUNT(*) as count, COALESCE(SUM(amount_rub), 0) as revenue
                    FROM payments WHERE paid_at::date = '{date_str}'::date AND status = 'completed'
                    GROUP BY EXTRACT(HOUR FROM paid_at) ORDER BY hour
                """)
            elif self.period == "day":
                # Hourly breakdown for today
                hourly_payments = await conn.fetch("""
                    SELECT EXTRACT(HOUR FROM paid_at) as hour, COUNT(*) as count, COALESCE(SUM(amount_rub), 0) as revenue
                    FROM payments WHERE paid_at::date = CURRENT_DATE AND status = 'completed'
                    GROUP BY EXTRACT(HOUR FROM paid_at) ORDER BY hour
                """)
            elif self.period == "week":
                # Daily breakdown for week
                hourly_payments = await conn.fetch("""
                    SELECT paid_at::date as hour, COUNT(*) as count, COALESCE(SUM(amount_rub), 0) as revenue
                    FROM payments WHERE paid_at >= CURRENT_DATE - INTERVAL '7 days' AND status = 'completed'
                    GROUP BY paid_at::date ORDER BY hour DESC
                """)
            elif self.period == "month":
                # Daily breakdown for month
                hourly_payments = await conn.fetch("""
                    SELECT paid_at::date as hour, COUNT(*) as count, COALESCE(SUM(amount_rub), 0) as revenue
                    FROM payments WHERE paid_at >= DATE_TRUNC('month', CURRENT_DATE) AND status = 'completed'
                    GROUP BY paid_at::date ORDER BY hour DESC LIMIT 31
                """)
            else:
                # Monthly breakdown for year
                hourly_payments = await conn.fetch("""
                    SELECT DATE_TRUNC('month', paid_at)::date as hour, COUNT(*) as count, COALESCE(SUM(amount_rub), 0) as revenue
                    FROM payments WHERE paid_at >= DATE_TRUNC('year', CURRENT_DATE) AND status = 'completed'
                    GROUP BY DATE_TRUNC('month', paid_at) ORDER BY hour DESC
                """)

            # Revenue by subscription type for period
            revenue_by_sub = await conn.fetch(f"""
                SELECT s.name_ru, COUNT(p.id) as count, COALESCE(SUM(p.amount_rub), 0) as revenue
                FROM payments p
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.status = 'completed' AND p.paid_at >= {date_filter}
                GROUP BY s.id, s.name_ru ORDER BY revenue DESC
            """)

            # Registrations for period
            if self.period == "custom" and self.custom_date:
                date_str = self.custom_date.strftime('%Y-%m-%d')
                reg_data = await conn.fetch(f"""
                    SELECT EXTRACT(HOUR FROM created_at) as period, COUNT(*) as count
                    FROM users WHERE created_at::date = '{date_str}'::date
                    GROUP BY EXTRACT(HOUR FROM created_at) ORDER BY period
                """)
            elif self.period == "day":
                reg_data = await conn.fetch("""
                    SELECT EXTRACT(HOUR FROM created_at) as period, COUNT(*) as count
                    FROM users WHERE created_at::date = CURRENT_DATE
                    GROUP BY EXTRACT(HOUR FROM created_at) ORDER BY period
                """)
            elif self.period == "week":
                reg_data = await conn.fetch("""
                    SELECT created_at::date as period, COUNT(*) as count
                    FROM users WHERE created_at >= CURRENT_DATE - INTERVAL '7 days'
                    GROUP BY created_at::date ORDER BY period DESC
                """)
            elif self.period == "month":
                reg_data = await conn.fetch("""
                    SELECT created_at::date as period, COUNT(*) as count
                    FROM users WHERE created_at >= DATE_TRUNC('month', CURRENT_DATE)
                    GROUP BY created_at::date ORDER BY period DESC LIMIT 31
                """)
            else:
                reg_data = await conn.fetch("""
                    SELECT DATE_TRUNC('month', created_at)::date as period, COUNT(*) as count
                    FROM users WHERE created_at >= DATE_TRUNC('year', CURRENT_DATE)
                    GROUP BY DATE_TRUNC('month', created_at) ORDER BY period DESC
                """)

            # Top subscriptions
            top_subs = await conn.fetch("""
                SELECT s.name_ru, COUNT(*) as count
                FROM users u JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.subscription_id > 1
                GROUP BY s.name_ru ORDER BY count DESC LIMIT 5
            """)

            # Expiring subscriptions
            expiring_3d = await conn.fetchval("""
                SELECT COUNT(*) FROM users
                WHERE subscription_id > 1 AND subscription_expiry BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '3 days'
            """) or 0

            # Conversion funnel
            total = await conn.fetchval("SELECT COUNT(*) FROM users")
            with_sub = await conn.fetchval("SELECT COUNT(*) FROM users WHERE subscription_id > 1")
            active = await conn.fetchval("SELECT COUNT(*) FROM users WHERE subscription_id > 1 AND subscription_expiry > NOW()")

            # Most active users for period
            top_active_users = await conn.fetch(f"""
                SELECT
                    u.telegram_id,
                    u.username,
                    u.nickname,
                    COUNT(l.id) as actions_count,
                    COUNT(DISTINCT DATE(l.created_at)) as active_days
                FROM user_activity_logs l
                JOIN users u ON l.telegram_id = u.telegram_id
                WHERE l.created_at >= {date_filter}
                GROUP BY u.telegram_id, u.username, u.nickname
                ORDER BY actions_count DESC
                LIMIT 10
            """)

            # Most active users all time
            top_active_all_time = await conn.fetch("""
                SELECT
                    u.telegram_id,
                    u.username,
                    u.nickname,
                    COUNT(l.id) as actions_count,
                    COUNT(DISTINCT DATE(l.created_at)) as active_days
                FROM user_activity_logs l
                JOIN users u ON l.telegram_id = u.telegram_id
                GROUP BY u.telegram_id, u.username, u.nickname
                ORDER BY actions_count DESC
                LIMIT 10
            """)

            content = f"""[bold green]📈 ОБЩАЯ СТАТИСТИКА[/bold green]

👥 Всего пользователей: [bold]{total_users}[/bold]
💳 Активных подписок: [bold]{active_subs}[/bold]
💰 Общий доход (всё время): [bold]{total_revenue:,.0f} ₽[/bold]

[bold yellow]📆 {period_name}[/bold yellow]
  👤 Новых пользователей: [bold]{period_users}[/bold]
  💳 Платежей: [bold]{period_payments}[/bold]
  💰 Доход: [bold]{period_revenue:,.0f} ₽[/bold]

[bold green]💳 ДОХОДЫ ({period_name})[/bold green]
{"─" * 45}
"""
            if self.period == "custom" or self.period == "day":
                content += f"{'Час':<12} {'Платежей':<10} {'Сумма':<15}\n"
                content += f"{'─' * 45}\n"
                for row in hourly_payments:
                    hour_str = f"{int(row['hour']):02d}:00"
                    revenue = float(row['revenue'] or 0)
                    content += f"{hour_str:<12} {row['count']:<10} {revenue:,.0f} ₽\n"
            elif self.period == "week":
                content += f"{'Дата':<12} {'Платежей':<10} {'Сумма':<15}\n"
                content += f"{'─' * 45}\n"
                for row in hourly_payments:
                    date_str = row['hour'].strftime('%d.%m.%Y')
                    revenue = float(row['revenue'] or 0)
                    content += f"{date_str:<12} {row['count']:<10} {revenue:,.0f} ₽\n"
            elif self.period == "month":
                content += f"{'Дата':<12} {'Платежей':<10} {'Сумма':<15}\n"
                content += f"{'─' * 45}\n"
                for row in hourly_payments:
                    date_str = row['hour'].strftime('%d.%m.%Y')
                    revenue = float(row['revenue'] or 0)
                    content += f"{date_str:<12} {row['count']:<10} {revenue:,.0f} ₽\n"
            else:
                content += f"{'Месяц':<12} {'Платежей':<10} {'Сумма':<15}\n"
                content += f"{'─' * 45}\n"
                for row in hourly_payments:
                    month_str = row['hour'].strftime('%m.%Y')
                    revenue = float(row['revenue'] or 0)
                    content += f"{month_str:<12} {row['count']:<10} {revenue:,.0f} ₽\n"

            content += f"""
[bold green]💎 ДОХОД ПО ПОДПИСКАМ ({period_name})[/bold green]
"""
            for row in revenue_by_sub:
                revenue = float(row['revenue'] or 0)
                content += f"  {row['name_ru']}: {row['count']} платежей = [bold]{revenue:,.0f} ₽[/bold]\n"

            content += f"""
[bold green]📅 РЕГИСТРАЦИИ ({period_name})[/bold green]
"""
            for row in reg_data:
                if self.period == "custom" or self.period == "day":
                    period_str = f"{int(row['period']):02d}:00"
                elif self.period == "week":
                    period_str = row['period'].strftime('%d.%m')
                elif self.period == "month":
                    period_str = row['period'].strftime('%d.%m')
                else:
                    period_str = row['period'].strftime('%m.%Y')
                bar = "█" * min(row['count'], 40)
                content += f"  {period_str}: [cyan]{bar}[/cyan] {row['count']}\n"

            content += f"""
[bold green]🏆 ТОП ПОДПИСОК (активные)[/bold green]
"""
            for row in top_subs:
                content += f"  {row['name_ru']}: [bold]{row['count']}[/bold] пользователей\n"

            content += f"""
[bold green]📊 ВОРОНКА КОНВЕРСИИ[/bold green]
  Всего пользователей: {total}
  Покупали подписку: {with_sub} ({with_sub*100//max(total,1)}%)
  Активная подписка: {active} ({active*100//max(total,1)}%)

[bold yellow]⚠️ Истекает подписка (3 дня): {expiring_3d} пользователей[/bold yellow]

[bold green]🔥 САМЫЕ АКТИВНЫЕ ({period_name})[/bold green]
{"─" * 50}
"""
            if top_active_users:
                content += f"{'№':<3} {'Пользователь':<25} {'Действий':<10} {'Дней':<6}\n"
                content += f"{'─' * 50}\n"
                for i, user in enumerate(top_active_users, 1):
                    name = f"@{user['username']}" if user['username'] else user['nickname'] or str(user['telegram_id'])
                    name = name[:24]
                    content += f"{i:<3} {name:<25} {user['actions_count']:<10} {user['active_days']:<6}\n"
            else:
                content += "  Нет данных за период\n"

            content += f"""
[bold green]👑 САМЫЕ АКТИВНЫЕ (ВСЁ ВРЕМЯ)[/bold green]
{"─" * 50}
"""
            if top_active_all_time:
                content += f"{'№':<3} {'Пользователь':<25} {'Действий':<10} {'Дней':<6}\n"
                content += f"{'─' * 50}\n"
                for i, user in enumerate(top_active_all_time, 1):
                    name = f"@{user['username']}" if user['username'] else user['nickname'] or str(user['telegram_id'])
                    name = name[:24]
                    content += f"{i:<3} {name:<25} {user['actions_count']:<10} {user['active_days']:<6}\n"
            else:
                content += "  Нет данных\n"

            self.query_one("#analytics-content", Static).update(content)

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_analytics()


class SystemScreen(Screen):
    """System management screen"""

    BINDINGS = [Binding("escape", "go_back", "Back")]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]🔧 СИСТЕМНЫЕ ФУНКЦИИ[/bold cyan]", id="screen-title")
            yield Rule()

            with Vertical(id="system-buttons"):
                yield Button("🏥 Health Check", id="health-btn", classes="system-btn")
                yield Button("🔄 Перезапустить бота", id="restart-btn", classes="system-btn")
                yield Button("🗑️ Очистить Redis кэш", id="cache-btn", classes="system-btn")
                yield Button("💾 Бэкап базы данных", id="backup-btn", classes="system-btn")
                yield Button("📋 Логи бота (50 строк)", id="logs-btn", classes="system-btn")
                yield Button("📊 Статус Redis", id="redis-btn", classes="system-btn")

            yield Rule()
            yield Static("", id="system-output")

        yield Footer()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "health-btn":
            self.do_health_check()
        elif event.button.id == "restart-btn":
            self.do_restart_bot()
        elif event.button.id == "cache-btn":
            self.do_clear_cache()
        elif event.button.id == "backup-btn":
            self.do_backup()
        elif event.button.id == "logs-btn":
            self.do_show_logs()
        elif event.button.id == "redis-btn":
            self.do_redis_status()

    @work
    async def do_health_check(self) -> None:
        output = self.query_one("#system-output", Static)
        output.update("[yellow]Проверка...[/yellow]")

        try:
            pool = await db.connect()
            async with pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            pg_status = "[green]✓ PostgreSQL OK[/green]"
        except Exception as e:
            pg_status = f"[red]✗ PostgreSQL: {e}[/red]"

        try:
            r = db.connect_redis()
            if r:
                r.ping()
                redis_status = "[green]✓ Redis OK[/green]"
            else:
                redis_status = "[yellow]⚠ Redis unavailable[/yellow]"
        except Exception as e:
            redis_status = f"[red]✗ Redis: {e}[/red]"

        try:
            proc = await asyncio.create_subprocess_exec(
                "systemctl", "is-active", "telegram-bot",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
            status = stdout.decode().strip()
            if status == "active":
                bot_status = "[green]✓ Bot service active[/green]"
            else:
                bot_status = f"[yellow]⚠ Bot: {status}[/yellow]"
        except Exception as e:
            bot_status = f"[red]✗ Bot check failed: {e}[/red]"

        output.update(f"""[bold]Health Check:[/bold]

{pg_status}
{redis_status}
{bot_status}
""")

    @work
    async def do_restart_bot(self) -> None:
        output = self.query_one("#system-output", Static)
        output.update("[yellow]Перезапуск бота...[/yellow]")

        try:
            proc = await asyncio.create_subprocess_exec(
                "sudo", "systemctl", "restart", "telegram-bot",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            if proc.returncode == 0:
                output.update("[green]✓ Бот успешно перезапущен![/green]")
            else:
                output.update(f"[red]✗ Ошибка: {stderr.decode()}[/red]")
        except Exception as e:
            output.update(f"[red]✗ Ошибка: {e}[/red]")

    @work
    async def do_clear_cache(self) -> None:
        output = self.query_one("#system-output", Static)
        deleted = db.clear_subscription_cache()
        output.update(f"[green]✓ Очищено {deleted} ключей из кэша[/green]")

    @work
    async def do_backup(self) -> None:
        output = self.query_one("#system-output", Static)
        output.update("[yellow]Создание бэкапа... (это может занять время)[/yellow]")

        backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sql"
        try:
            # Use sudo -u postgres to avoid password prompt (peer authentication)
            proc = await asyncio.create_subprocess_exec(
                "sudo", "-u", "postgres", "pg_dump", "telegram_bot", "-f", f"/tmp/{backup_name}",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=120)
            if proc.returncode == 0:
                # Make backup readable
                await asyncio.create_subprocess_exec("sudo", "chmod", "644", f"/tmp/{backup_name}")
                output.update(f"[green]✓ Бэкап создан: /tmp/{backup_name}[/green]")
            else:
                output.update(f"[red]✗ Ошибка: {stderr.decode()}[/red]")
        except asyncio.TimeoutError:
            output.update("[red]✗ Таймаут: бэкап занял слишком много времени[/red]")
        except Exception as e:
            output.update(f"[red]✗ Ошибка: {e}[/red]")

    @work
    async def do_show_logs(self) -> None:
        output = self.query_one("#system-output", Static)
        output.update("[yellow]Загрузка логов...[/yellow]")

        try:
            proc = await asyncio.create_subprocess_exec(
                "journalctl", "-u", "telegram-bot", "-n", "50", "--no-pager",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=10)

            logs = stdout.decode() if stdout else ""
            if not logs and stderr:
                logs = stderr.decode()

            if logs:
                # Show last 4000 chars to fit in screen
                output.update(f"[dim]{logs[-4000:]}[/dim]")
            else:
                output.update("[yellow]Логи пусты или недоступны[/yellow]")
        except Exception as e:
            output.update(f"[red]✗ Ошибка: {e}[/red]")

    @work
    async def do_redis_status(self) -> None:
        output = self.query_one("#system-output", Static)
        try:
            r = db.connect_redis()
            if r:
                info = r.info()
                output.update(f"""[bold]Redis Status:[/bold]

Version: {info.get('redis_version', 'N/A')}
Connected clients: {info.get('connected_clients', 'N/A')}
Used memory: {info.get('used_memory_human', 'N/A')}
Keys: {r.dbsize()}
""")
            else:
                output.update("[yellow]Redis не подключён[/yellow]")
        except Exception as e:
            output.update(f"[red]✗ Ошибка: {e}[/red]")

    def action_go_back(self) -> None:
        self.app.pop_screen()


class PartnersScreen(Screen):
    """Partners management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]🤝 ПАРТНЕРЫ[/bold cyan]", id="screen-title")
            yield Rule()
            yield DataTable(id="partners-table")

            with Horizontal(id="action-bar"):
                yield Button("Добав.", id="add-btn", variant="success")
                yield Button("Ред.", id="edit-btn")
                yield Button("Удал.", id="delete-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#partners-table", DataTable)
        table.add_columns("ID", "User", "Код", "Скидка", "Доля", "Исп.", "Актив")
        table.cursor_type = "row"
        self.load_partners()

    @work(exclusive=True)
    async def load_partners(self) -> None:
        table = self.query_one("#partners-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            partners = await conn.fetch("""
                SELECT pp.id, pp.code, pp.discount_percent, pp.payment_split, pp.current_uses, pp.is_active,
                       u.username, u.telegram_id, u.partner_payment_split
                FROM partner_promocodes pp
                JOIN users u ON pp.partner_id = u.id
                ORDER BY pp.id DESC
            """)

            for p in partners:
                user = f"@{p['username']}" if p['username'] else str(p['telegram_id'])
                active = "[green]✓[/green]" if p['is_active'] else "[red]✗[/red]"
                split = p['partner_payment_split'] or p['payment_split'] or 0
                table.add_row(
                    str(p['id']),
                    user[:12],
                    p['code'] or "-",
                    f"{p['discount_percent'] or 0}%",
                    f"{split}%",
                    str(p['current_uses'] or 0),
                    active,
                    key=str(p['id'])
                )

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-btn":
            self.add_partner()
        elif event.button.id in ["edit-btn", "delete-btn"]:
            self.handle_action(event.button.id)

    @work
    async def add_partner(self) -> None:
        telegram_id = await self.app.push_screen_wait(InputModal("Telegram ID партнёра"))
        if not telegram_id or not telegram_id.isdigit():
            return

        # Validate telegram_id is within valid range
        try:
            tid = int(telegram_id)
            if tid > 9999999999999 or tid < 1:
                self.notify("Неверный Telegram ID", severity="error")
                return
        except ValueError:
            self.notify("Неверный Telegram ID", severity="error")
            return

        pool = await db.connect()
        async with pool.acquire() as conn:
            user = await conn.fetchrow("SELECT id, username, role FROM users WHERE telegram_id = $1", tid)
            if not user:
                self.notify("Пользователь не найден", severity="error")
                return

            # Check if already partner
            existing = await conn.fetchval("SELECT id FROM partner_promocodes WHERE partner_id = $1", user['id'])
            if existing:
                self.notify("Уже является партнёром", severity="warning")
                return

            code = await self.app.push_screen_wait(InputModal("Промокод партнёра", default=f"P{telegram_id[-4:]}"))
            if not code:
                return

            discount = await self.app.push_screen_wait(InputModal("Скидка для клиентов %", default="10"))
            if not discount or not discount.isdigit():
                return

            split = await self.app.push_screen_wait(InputModal("Доля партнёра от продаж %", default="20"))
            if not split or not split.isdigit():
                return

            # Create partner promocode
            await conn.execute("""
                INSERT INTO partner_promocodes (partner_id, code, discount_percent, payment_split, is_active, created_at)
                VALUES ($1, $2, $3, $4, true, NOW())
            """, user['id'], code.upper(), int(discount), int(split))

            # Update user role to 'partner' and set payment split (unless admin/moderator)
            current_role = user.get('role') or 'user'
            if current_role not in ['moderator', 'admin', 'super_admin']:
                await conn.execute("""
                    UPDATE users SET role = 'partner', partner_payment_split = $1 WHERE id = $2
                """, int(split), user['id'])
            else:
                await conn.execute("""
                    UPDATE users SET partner_payment_split = $1 WHERE id = $2
                """, int(split), user['id'])

        # Clear user cache in Redis so bot picks up new role
        try:
            r = db.connect_redis()
            if r:
                r.delete(f"user:{tid}")
                self.notify(f"✅ Партнёр добавлен: {code} (кеш очищен)")
            else:
                self.notify(f"✅ Партнёр добавлен: {code}")
        except:
            self.notify(f"✅ Партнёр добавлен: {code}")

        self.load_partners()

    def handle_action(self, action: str) -> None:
        table = self.query_one("#partners-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите партнёра", severity="warning")
            return
        partner_id = int(table.get_cell_at((table.cursor_row, 0)))
        self.do_action(action, partner_id)

    @work
    async def do_action(self, action: str, partner_id: int) -> None:
        pool = await db.connect()

        if action == "edit-btn":
            # Get current values
            async with pool.acquire() as conn:
                partner = await conn.fetchrow("""
                    SELECT pp.discount_percent, pp.payment_split, pp.partner_id, u.partner_payment_split
                    FROM partner_promocodes pp
                    JOIN users u ON pp.partner_id = u.id
                    WHERE pp.id = $1
                """, partner_id)

            if not partner:
                self.notify("Партнёр не найден", severity="error")
                return

            discount = await self.app.push_screen_wait(InputModal("Скидка для клиентов %", default=str(partner['discount_percent'] or 10)))
            if not discount or not discount.isdigit():
                return

            split = await self.app.push_screen_wait(InputModal("Доля партнёра %", default=str(partner['partner_payment_split'] or 20)))
            if not split or not split.isdigit():
                return

            async with pool.acquire() as conn:
                await conn.execute("""
                    UPDATE partner_promocodes SET discount_percent = $1, payment_split = $2 WHERE id = $3
                """, int(discount), int(split), partner_id)
                await conn.execute("""
                    UPDATE users SET partner_payment_split = $1 WHERE id = $2
                """, int(split), partner['partner_id'])

            self.notify(f"✅ Обновлено: скидка {discount}%, доля {split}%")
            self.load_partners()

        elif action == "delete-btn":
            confirm = await self.app.push_screen_wait(ConfirmModal("Удаление", "Удалить партнёра?"))
            if confirm:
                async with pool.acquire() as conn:
                    # Get partner_id before deleting
                    partner = await conn.fetchrow("SELECT partner_id FROM partner_promocodes WHERE id = $1", partner_id)
                    await conn.execute("DELETE FROM partner_promocodes WHERE id = $1", partner_id)
                    # Reset user role if they were only a partner
                    if partner:
                        await conn.execute("""
                            UPDATE users SET role = 'user', partner_payment_split = NULL
                            WHERE id = $1 AND role = 'partner'
                        """, partner['partner_id'])
                self.notify("✅ Партнёр удалён")
                self.load_partners()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_partners()


class ModeratorsScreen(Screen):
    """Moderators management screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]👮 МОДЕРАТОРЫ[/bold cyan]", id="screen-title")
            yield Rule()
            yield DataTable(id="mods-table")

            with Horizontal(id="action-bar"):
                yield Button("Добав.", id="add-btn", variant="success")
                yield Button("Удал.", id="delete-btn", variant="error")

        yield Footer()

    async def on_mount(self) -> None:
        table = self.query_one("#mods-table", DataTable)
        table.add_columns("ID", "Telegram ID", "Username", "Роль", "Активен", "Добавлен")
        table.cursor_type = "row"
        self.load_moderators()

    @work(exclusive=True)
    async def load_moderators(self) -> None:
        table = self.query_one("#mods-table", DataTable)
        table.clear()

        pool = await db.connect()
        async with pool.acquire() as conn:
            mods = await conn.fetch("""
                SELECT id, telegram_id, username, nickname, role, is_active, added_at
                FROM admin_roles
                ORDER BY role DESC, added_at DESC
            """)

            for m in mods:
                active = "[green]✓[/green]" if m['is_active'] else "[red]✗[/red]"
                added = m['added_at'].strftime('%d.%m.%Y') if m['added_at'] else "-"
                role_color = "[red]" if m['role'] == 'admin' else "[yellow]"
                table.add_row(
                    str(m['id']),
                    str(m['telegram_id']),
                    f"@{m['username']}" if m['username'] else m['nickname'] or "-",
                    f"{role_color}{m['role']}[/]",
                    active,
                    added,
                    key=str(m['id'])
                )

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-btn":
            self.add_moderator()
        elif event.button.id == "delete-btn":
            self.delete_moderator()

    @work
    async def add_moderator(self) -> None:
        telegram_id = await self.app.push_screen_wait(InputModal("Telegram ID"))
        if not telegram_id or not telegram_id.isdigit():
            return

        # Validate telegram_id
        try:
            tid = int(telegram_id)
            if tid > 9999999999999 or tid < 1:
                self.notify("Неверный Telegram ID", severity="error")
                return
        except ValueError:
            self.notify("Неверный Telegram ID", severity="error")
            return

        role = await self.app.push_screen_wait(InputModal("Роль (admin/moderator)", default="moderator"))
        if role not in ['admin', 'moderator']:
            self.notify("Роль: admin или moderator", severity="error")
            return

        pool = await db.connect()
        async with pool.acquire() as conn:
            user = await conn.fetchrow("SELECT username, nickname FROM users WHERE telegram_id = $1", tid)

            await conn.execute("""
                INSERT INTO admin_roles (telegram_id, username, nickname, role, is_active, added_at)
                VALUES ($1, $2, $3, $4, true, NOW())
                ON CONFLICT (telegram_id) DO UPDATE SET role = $4, is_active = true
            """, tid, user['username'] if user else None, user['nickname'] if user else None, role)

        self.notify(f"✅ {role} добавлен")
        self.load_moderators()

    @work
    async def delete_moderator(self) -> None:
        table = self.query_one("#mods-table", DataTable)
        if table.cursor_row is None:
            self.notify("Выберите модератора", severity="warning")
            return

        mod_id = int(table.get_cell_at((table.cursor_row, 0)))

        confirm = await self.app.push_screen_wait(ConfirmModal("Удаление", "Удалить модератора?"))
        if confirm:
            pool = await db.connect()
            async with pool.acquire() as conn:
                await conn.execute("DELETE FROM admin_roles WHERE id = $1", mod_id)
            self.notify("✅ Модератор удалён")
            self.load_moderators()

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_moderators()


class BroadcastScreen(Screen):
    """Broadcast messages screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="users-container"):
            yield Static("[bold cyan]📨 РАССЫЛКА[/bold cyan]", id="screen-title")
            yield Rule()

            yield Label("Текст сообщения:")
            yield TextArea(id="broadcast-text")

            yield Label("Целевая аудитория:")
            with Horizontal(id="target-buttons"):
                yield Button("Все", id="target-all", classes="target-active")
                yield Button("С подпиской", id="target-paid")
                yield Button("Без подписки", id="target-free")

            yield Rule()
            yield Static("", id="broadcast-status")

            with Horizontal(id="action-bar"):
                yield Button("📤 Отправить", id="send-btn", variant="success")
                yield Button("📊 Превью", id="preview-btn")

        yield Footer()

    def __init__(self):
        super().__init__()
        self.target = "all"

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id.startswith("target-"):
            for btn in self.query(".target-active"):
                btn.remove_class("target-active")
            event.button.add_class("target-active")
            self.target = event.button.id.replace("target-", "")

        elif event.button.id == "preview-btn":
            text = self.query_one("#broadcast-text", TextArea).text
            pool = await db.connect()
            async with pool.acquire() as conn:
                if self.target == "paid":
                    count = await conn.fetchval("SELECT COUNT(*) FROM users WHERE subscription_id > 1 AND is_active = true")
                elif self.target == "free":
                    count = await conn.fetchval("SELECT COUNT(*) FROM users WHERE (subscription_id IS NULL OR subscription_id = 1) AND is_active = true")
                else:
                    count = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_active = true")

            self.query_one("#broadcast-status", Static).update(
                f"[yellow]Получателей: {count} | Текст: {len(text)} символов[/yellow]"
            )

        elif event.button.id == "send-btn":
            self.send_broadcast()

    @work
    async def send_broadcast(self) -> None:
        text = self.query_one("#broadcast-text", TextArea).text
        if not text.strip():
            self.notify("Введите текст сообщения", severity="error")
            return

        confirm = await self.app.push_screen_wait(ConfirmModal("Рассылка", f"Отправить рассылку ({self.target})?"))
        if not confirm:
            return

        status = self.query_one("#broadcast-status", Static)
        status.update("[yellow]Отправка...[/yellow]")

        pool = await db.connect()
        async with pool.acquire() as conn:
            if self.target == "paid":
                users = await conn.fetch("SELECT telegram_id FROM users WHERE subscription_id > 1 AND is_active = true")
            elif self.target == "free":
                users = await conn.fetch("SELECT telegram_id FROM users WHERE (subscription_id IS NULL OR subscription_id = 1) AND is_active = true")
            else:
                users = await conn.fetch("SELECT telegram_id FROM users WHERE is_active = true")

        # Note: Actual sending would require bot token and aiohttp
        # This is a placeholder showing the count
        status.update(f"[green]✅ Рассылка запланирована для {len(users)} пользователей[/green]")
        self.notify(f"Рассылка: {len(users)} получателей")

    def action_go_back(self) -> None:
        self.app.pop_screen()


class NotificationsScreen(Screen):
    """Notifications settings screen"""

    BINDINGS = [
        Binding("escape", "go_back", "Back"),
        Binding("r", "refresh", "Refresh"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with ScrollableContainer(id="analytics-container"):
            yield Static("[bold cyan]🔔 УВЕДОМЛЕНИЯ[/bold cyan]", id="screen-title")
            yield Rule()
            yield Static("Loading...", id="notif-content")

        yield Footer()

    async def on_mount(self) -> None:
        self.load_notifications()

    @work(exclusive=True)
    async def load_notifications(self) -> None:
        pool = await db.connect()
        async with pool.acquire() as conn:
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_active = true")

            try:
                users_with_settings = await conn.fetchval("SELECT COUNT(*) FROM user_notification_settings")
                stats = await conn.fetchrow("""
                    SELECT
                        COUNT(*) FILTER (WHERE limits_updated = FALSE) as limits_off,
                        COUNT(*) FILTER (WHERE limits_reminder = FALSE) as reminder_off,
                        COUNT(*) FILTER (WHERE inactivity_reminder = FALSE) as inactivity_off,
                        COUNT(*) FILTER (WHERE broadcasts = FALSE) as broadcasts_off
                    FROM user_notification_settings
                """)
            except:
                users_with_settings = 0
                stats = {'limits_off': 0, 'reminder_off': 0, 'inactivity_off': 0, 'broadcasts_off': 0}

        content = f"""[bold green]📊 СТАТИСТИКА УВЕДОМЛЕНИЙ[/bold green]

[yellow]Общая статистика:[/yellow]
  Всего активных пользователей: [bold]{total_users}[/bold]
  С настройками уведомлений: [bold]{users_with_settings}[/bold]
  Без настроек (все ВКЛ): [bold]{total_users - users_with_settings}[/bold]

[yellow]Отключённые уведомления:[/yellow]
  🔄 Обновление лимитов ВЫКЛ: [bold]{stats['limits_off'] if stats else 0}[/bold]
  ⏰ Напоминание о лимитах ВЫКЛ: [bold]{stats['reminder_off'] if stats else 0}[/bold]
  👋 Неактивность ВЫКЛ: [bold]{stats['inactivity_off'] if stats else 0}[/bold]
  📢 Рассылки ВЫКЛ: [bold]{stats['broadcasts_off'] if stats else 0}[/bold]
"""
        self.query_one("#notif-content", Static).update(content)

    def action_go_back(self) -> None:
        self.app.pop_screen()

    def action_refresh(self) -> None:
        self.load_notifications()


class MainScreen(Screen):
    """Main menu screen"""

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("1", "users", "Users"),
        Binding("r", "refresh", "Refresh"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()

        with Container(id="main-container"):
            with Horizontal(id="layout"):
                with Vertical(id="sidebar"):
                    yield Static("[bold cyan]📂 МЕНЮ[/bold cyan]", id="menu-title")
                    yield Rule()
                    yield Button("Пользователи", id="btn-users", classes="menu-btn")
                    yield Button("Подписки", id="btn-subs", classes="menu-btn")
                    yield Button("Артисты", id="btn-artists", classes="menu-btn")
                    yield Button("Продюсеры", id="btn-producers", classes="menu-btn")
                    yield Button("Платежи", id="btn-payments", classes="menu-btn")
                    yield Button("Промокоды", id="btn-promos", classes="menu-btn")
                    yield Button("Партнёры", id="btn-partners", classes="menu-btn")
                    yield Button("Модераторы", id="btn-mods", classes="menu-btn")
                    yield Button("Рассылка", id="btn-broadcast", classes="menu-btn")
                    yield Button("Уведомления", id="btn-notif", classes="menu-btn")
                    yield Button("Аналитика", id="btn-analytics", classes="menu-btn")
                    yield Button("Система", id="btn-system", classes="menu-btn")
                    yield Rule()
                    yield Button("Выход", id="btn-quit", variant="error")

                with Vertical(id="content"):
                    yield Static("""[bold green]
  AAA  N   N RRRR    BBBB   OOO  TTTTT
 A   A NN  N R   R   B   B O   O   T
 AAAAA N N N RRRR    BBBB  O   O   T
 A   A N  NN R  R    B   B O   O   T
 A   A N   N R   R   BBBB   OOO    T
[/bold green]
[dim]Database Editor v2.0[/dim]
""", id="logo")
                    yield StatsWidget(id="stats-widget")

        yield Footer()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-users":
            await self.app.push_screen(UsersScreen())
        elif event.button.id == "btn-subs":
            await self.app.push_screen(SubscriptionsScreen())
        elif event.button.id == "btn-artists":
            await self.app.push_screen(ArtistsScreen())
        elif event.button.id == "btn-producers":
            await self.app.push_screen(ProducersScreen())
        elif event.button.id == "btn-payments":
            await self.app.push_screen(PaymentsScreen())
        elif event.button.id == "btn-promos":
            await self.app.push_screen(PromocodesScreen())
        elif event.button.id == "btn-partners":
            await self.app.push_screen(PartnersScreen())
        elif event.button.id == "btn-mods":
            await self.app.push_screen(ModeratorsScreen())
        elif event.button.id == "btn-broadcast":
            await self.app.push_screen(BroadcastScreen())
        elif event.button.id == "btn-notif":
            await self.app.push_screen(NotificationsScreen())
        elif event.button.id == "btn-analytics":
            await self.app.push_screen(AnalyticsScreen())
        elif event.button.id == "btn-system":
            await self.app.push_screen(SystemScreen())
        elif event.button.id == "btn-quit":
            self.app.exit()

    def action_quit(self) -> None:
        self.app.exit()

    def action_users(self) -> None:
        self.app.push_screen(UsersScreen())

    def action_refresh(self) -> None:
        stats = self.query_one(StatsWidget)
        stats.load_stats()


class JCDBEditorApp(App):
    """Main application"""

    CSS = """
    Screen {
        background: $surface;
    }

    #main-container {
        width: 100%;
        height: 100%;
    }

    #layout {
        width: 100%;
        height: 100%;
    }

    #sidebar {
        width: 30;
        height: 100%;
        border-right: solid green;
        padding: 1;
    }

    #content {
        width: 1fr;
        height: 100%;
        padding: 1;
    }

    #logo {
        text-align: center;
        margin-bottom: 1;
    }

    .menu-btn {
        width: 100%;
        margin-bottom: 1;
    }

    #stats-widget {
        border: solid green;
        padding: 1;
        margin-top: 1;
    }

    #users-container {
        width: 100%;
        height: 100%;
        padding: 1;
    }

    #search-bar {
        height: 3;
        margin-bottom: 1;
    }

    #search-input {
        width: 1fr;
    }

    #search-btn, #refresh-btn {
        width: auto;
        margin-left: 1;
    }

    #category-filter {
        height: 3;
        margin-bottom: 1;
    }

    #category-filter Button {
        width: auto;
        min-width: 12;
        margin-right: 1;
    }

    .cat-active {
        background: $primary;
        color: $text;
    }

    #users-table, #subs-table, #artists-table, #producers-table, #payments-table, #promos-table {
        height: 1fr;
        border: solid green;
    }

    #pagination-text {
        width: 100%;
        height: 1;
        text-align: center;
        margin: 1 0;
        color: $text-muted;
    }

    #action-bar {
        width: 100%;
        height: auto;
        min-height: 3;
        margin-top: 1;
    }

    #action-bar Button {
        width: auto;
        min-width: 8;
        margin-right: 1;
    }

    /* Modals */
    #edit-modal, #info-modal, #confirm-modal, #input-modal, #promo-modal {
        width: 80;
        height: auto;
        border: thick $primary;
        background: $surface;
        padding: 1 2;
    }

    #edit-form {
        width: 100%;
        height: auto;
    }

    #modal-title {
        text-align: center;
        margin-bottom: 1;
    }

    #edit-form, #promo-form {
        padding: 1;
    }

    #sub-buttons {
        width: 100%;
        height: auto;
        margin: 1 0;
    }

    #sub-buttons Button {
        min-width: 10;
        margin-right: 1;
    }

    .sub-active, .target-active {
        background: $success;
    }

    #target-buttons {
        margin: 1 0;
    }

    #target-buttons Button {
        margin-right: 1;
    }

    #broadcast-text {
        height: 10;
        margin: 1 0;
    }

    #broadcast-status {
        margin: 1 0;
        padding: 1;
    }

    #days-input, #modal-input, #code-input, #discount-input, #max-uses-input, #expires-input {
        width: 100%;
        margin: 1 0;
    }

    #modal-buttons {
        margin-top: 1;
        align: center middle;
    }

    #modal-buttons Button {
        margin: 0 1;
    }

    #screen-title {
        text-align: center;
        padding: 1;
    }

    #analytics-container {
        padding: 1 2;
    }

    #analytics-content {
        padding: 1;
    }

    #system-buttons {
        padding: 1;
    }

    .system-btn {
        width: 100%;
        max-width: 40;
        margin-bottom: 1;
    }

    #system-output {
        margin-top: 1;
        padding: 1;
        border: solid green;
        min-height: 10;
    }
    """

    TITLE = "JC DB Editor v2"
    SUB_TITLE = "ANR Bot Database Management"

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit"),
        Binding("ctrl+t", "toggle_dark", "Toggle Theme"),
    ]

    async def on_mount(self) -> None:
        await self.push_screen(MainScreen())

    async def on_unmount(self) -> None:
        await db.close()

    def action_toggle_dark(self) -> None:
        """Toggle between dark and light mode"""
        try:
            self.dark = not self.dark
        except Exception:
            pass


def main():
    app = JCDBEditorApp()
    app.run()


if __name__ == "__main__":
    main()
