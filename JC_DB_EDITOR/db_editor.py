#!/usr/bin/env python3
"""
ANR Bot Database Editor
Полноценный инструмент для управления базой данных бота
"""

import asyncio
import os
import sys
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from decimal import Decimal

# Добавляем родительскую директорию в путь для импортов
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import asyncpg
import aiohttp
import redis
from redis.cluster import RedisCluster, ClusterNode
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))

# SECURITY: Whitelist of allowed tables for dynamic queries
# This prevents SQL injection even though the admin menu controls table selection
ALLOWED_TABLES = frozenset({
    'artists',
    'producers',
    'favorite_artists',
    'favorite_producers',
    'artist_groups',
    'users',
    'subscriptions',
    'payments',
})

def validate_table_name(table: str) -> str:
    """
    Validate table name against whitelist.
    Returns the table name if valid, raises ValueError otherwise.
    """
    if table not in ALLOWED_TABLES:
        raise ValueError(f"Invalid table name: {table}")
    return table

LOGO = """
\033[38;5;46m
  █████╗ ███╗   ██╗██████╗     ██████╗  ██████╗ ████████╗
 ██╔══██╗████╗  ██║██╔══██╗    ██╔══██╗██╔═══██╗╚══██╔══╝
 ███████║██╔██╗ ██║██████╔╝    ██████╔╝██║   ██║   ██║
 ██╔══██║██║╚██╗██║██╔══██╗    ██╔══██╗██║   ██║   ██║
 ██║  ██║██║ ╚████║██║  ██║    ██████╔╝╚██████╔╝   ██║
 ╚═╝  ╚═╝╚═╝  ╚═══╝╚═╝  ╚═╝    ╚═════╝  ╚═════╝    ╚═╝
\033[0m
\033[38;5;34m       ░▒▓█ DATABASE EDITOR v1.0 █▓▒░\033[0m
\033[38;5;28m       [ by JuvyCatcher | ANR Project ]\033[0m
"""

# Matrix-стиль цвета для терминала
class Colors:
    # Оттенки зеленого в стиле Matrix
    MATRIX_BRIGHT = '\033[38;5;46m'   # Яркий зеленый
    MATRIX_GREEN = '\033[38;5;40m'    # Основной зеленый
    MATRIX_DARK = '\033[38;5;34m'     # Тёмный зеленый
    MATRIX_DARKER = '\033[38;5;28m'   # Ещё темнее
    MATRIX_DARKEST = '\033[38;5;22m'  # Самый тёмный

    # Совместимость со старым кодом
    HEADER = '\033[38;5;46m'
    BLUE = '\033[38;5;34m'
    CYAN = '\033[38;5;40m'
    GREEN = '\033[38;5;46m'
    WARNING = '\033[38;5;118m'  # Светло-зеленый для предупреждений
    FAIL = '\033[38;5;196m'     # Красный для ошибок
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    DIM = '\033[2m'

    # Специальные Matrix-эффекты
    BG_BLACK = '\033[40m'
    MATRIX_DIM = '\033[2;38;5;34m'  # Тусклый зелёный


def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')


def print_header(text: str):
    print(f"\n{Colors.MATRIX_GREEN}{'░▒▓█' + '═' * 52 + '█▓▒░'}{Colors.ENDC}")
    print(f"{Colors.BOLD}{Colors.MATRIX_BRIGHT}  >>> {text} <<<{Colors.ENDC}")
    print(f"{Colors.MATRIX_GREEN}{'░▒▓█' + '═' * 52 + '█▓▒░'}{Colors.ENDC}\n")


def print_success(text: str):
    print(f"{Colors.MATRIX_BRIGHT}[+] {text}{Colors.ENDC}")


def print_error(text: str):
    print(f"{Colors.FAIL}[!] {text}{Colors.ENDC}")


def print_warning(text: str):
    print(f"{Colors.WARNING}[*] {text}{Colors.ENDC}")


def print_info(text: str):
    print(f"{Colors.MATRIX_DARK}[i] {text}{Colors.ENDC}")


def input_styled(prompt: str) -> str:
    return input(f"{Colors.MATRIX_BRIGHT}>>> {Colors.MATRIX_GREEN}{prompt}{Colors.ENDC}")


class DatabaseEditor:
    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        self.redis_client = None
        self.db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5432)),
            'user': os.getenv('DB_USER', 'postgres'),
            'password': os.getenv('DB_PASSWORD', ''),
            'database': os.getenv('DB_NAME', 'telegram_bot')
        }
        # Redis config
        self.redis_cluster_enabled = os.getenv('REDIS_CLUSTER_ENABLED', 'false').lower() == 'true'
        self.redis_password = os.getenv('REDIS_CLUSTER_PASSWORD') or os.getenv('REDIS_PASSWORD', '')
        self.redis_cluster_nodes = os.getenv('REDIS_CLUSTER_NODES', '127.0.0.1:7000')
        # Telegram Bot token
        self.bot_token = os.getenv('BOT_TOKEN', '')

    async def connect(self):
        """Подключение к базе данных"""
        try:
            self.pool = await asyncpg.create_pool(
                **self.db_config,
                min_size=1,
                max_size=5
            )
            print_success("Подключение к базе данных установлено")

            # Подключение к Redis
            try:
                if self.redis_cluster_enabled:
                    # Парсим ноды кластера
                    startup_nodes = []
                    for node_str in self.redis_cluster_nodes.split(','):
                        host, port = node_str.strip().split(':')
                        startup_nodes.append(ClusterNode(host, int(port)))

                    self.redis_client = RedisCluster(
                        startup_nodes=startup_nodes,
                        password=self.redis_password,
                        decode_responses=True,
                        skip_full_coverage_check=True
                    )
                else:
                    self.redis_client = redis.Redis(
                        host=os.getenv('REDIS_HOST', '127.0.0.1'),
                        port=int(os.getenv('REDIS_PORT', 6379)),
                        password=self.redis_password,
                        decode_responses=True
                    )
                self.redis_client.ping()
                cluster_info = " (Cluster)" if self.redis_cluster_enabled else ""
                print_success(f"Подключение к Redis{cluster_info} установлено")
            except Exception as re:
                print_warning(f"Redis недоступен: {re}")
                self.redis_client = None

            return True
        except Exception as e:
            print_error(f"Ошибка подключения: {e}")
            return False

    async def close(self):
        """Закрытие соединения"""
        if self.pool:
            await self.pool.close()

    def clear_subscription_cache(self, restart_bot: bool = False):
        """Очистка кэша подписок в Redis"""
        if not self.redis_client:
            print_warning("Redis недоступен - кэш не очищен")
            return 0

        try:
            # Удаляем ВСЕ ключи, связанные с подписками (широкий паттерн)
            deleted = 0
            # Паттерн *subscription* поймает все варианты:
            # - subscription:4
            # - general:subscription:4:inactive_False
            # - cache:subscription:*
            patterns = ['*subscription*']
            for pattern in patterns:
                try:
                    if self.redis_cluster_enabled:
                        # Для кластера нужно искать по каждой ноде
                        for key in self.redis_client.scan_iter(match=pattern):
                            self.redis_client.delete(key)
                            deleted += 1
                    else:
                        keys = self.redis_client.keys(pattern)
                        if keys:
                            deleted += self.redis_client.delete(*keys)
                except Exception as e:
                    print_warning(f"Ошибка при очистке паттерна {pattern}: {e}")

            if deleted > 0:
                print_success(f"Redis кэш подписок очищен ({deleted} ключей)")
            else:
                print_info("Redis кэш подписок пуст")

            # Перезапуск бота для очистки memory cache
            if restart_bot:
                self._restart_bot()
            else:
                print_warning("Memory cache бота не очищен! Для полной очистки перезапустите бота.")

            return deleted
        except Exception as e:
            print_error(f"Ошибка очистки кэша: {e}")
            return 0

    def _restart_bot(self):
        """Перезапуск бота через systemctl"""
        import subprocess
        import time
        import os
        try:
            print_info("Перезапуск бота через systemctl...")

            # Удаляем lock файл если существует (через sudo, т.к. файл принадлежит root)
            lock_file = "/opt/telegram_bot/bot.lock"
            if os.path.exists(lock_file):
                subprocess.run(["sudo", "rm", "-f", lock_file], capture_output=True)
                print_info("Lock файл удалён")

            result = subprocess.run(
                ["sudo", "systemctl", "restart", "telegram-bot"],
                capture_output=True,
                text=True,
                timeout=30
            )
            time.sleep(3)
            if result.returncode == 0:
                print_success("✅ Бот успешно перезапущен")
            else:
                print_error(f"Ошибка: {result.stderr}")
        except Exception as e:
            print_error(f"Ошибка перезапуска: {e}")

    # ==================== 1. РЕДАКТИРОВАНИЕ ЦЕН ПОДПИСОК ====================

    async def show_subscriptions(self):
        """Показать все подписки с ценами"""
        async with self.pool.acquire() as conn:
            subs = await conn.fetch("""
                SELECT id, name, name_ru, name_en, price_ru, price_en, price_xtr,
                       duration_days, beats_limit, loops_limit, is_active
                FROM subscriptions ORDER BY id
            """)

            print_header("ПОДПИСКИ")
            print(f"{'ID':<4} {'Название':<20} {'RUB':<10} {'USD':<10} {'XTR':<8} {'Дней':<6} {'Beats':<8} {'Loops':<8} {'Активна':<8}")
            print("-" * 90)

            for sub in subs:
                status = "✅" if sub['is_active'] else "❌"
                name = sub['name_ru'] or sub['name'] or '-'
                print(f"{sub['id']:<4} {name[:20]:<20} {sub['price_ru'] or 0:<10} {sub['price_en'] or 0:<10} {sub['price_xtr'] or 0:<8} {sub['duration_days']:<6} {sub['beats_limit']:<8} {sub['loops_limit']:<8} {status:<8}")

    async def edit_subscription_price(self):
        """Редактирование цен подписки"""
        await self.show_subscriptions()

        sub_id = input_styled("Введите ID подписки для редактирования: ")
        if not sub_id.isdigit():
            print_error("Некорректный ID")
            return

        async with self.pool.acquire() as conn:
            sub = await conn.fetchrow("SELECT * FROM subscriptions WHERE id = $1", int(sub_id))
            if not sub:
                print_error("Подписка не найдена")
                return

            print(f"\nТекущие цены для '{sub['name_ru'] or sub['name']}':")
            print(f"  RUB: {sub['price_ru']}")
            print(f"  USD: {sub['price_en']}")
            print(f"  XTR (Stars): {sub['price_xtr']}")

            new_rub = input_styled("Новая цена в RUB (Enter - оставить): ")
            new_usd = input_styled("Новая цена в USD (Enter - оставить): ")
            new_xtr = input_styled("Новая цена в Stars (Enter - оставить): ")

            updates = []
            params = []
            param_idx = 1

            if new_rub:
                updates.append(f"price_ru = ${param_idx}")
                params.append(Decimal(new_rub))
                param_idx += 1
            if new_usd:
                updates.append(f"price_en = ${param_idx}")
                params.append(Decimal(new_usd))
                param_idx += 1
            if new_xtr:
                updates.append(f"price_xtr = ${param_idx}")
                params.append(int(new_xtr))
                param_idx += 1

            if updates:
                params.append(int(sub_id))
                query = f"UPDATE subscriptions SET {', '.join(updates)} WHERE id = ${param_idx}"
                await conn.execute(query, *params)
                print_success("Цены обновлены в базе данных!")

                # Очищаем кэш подписок
                print_info("\nДля применения изменений необходимо очистить кэш.")
                restart = input_styled("Перезапустить бота для полной очистки кэша? (y/n): ")
                self.clear_subscription_cache(restart_bot=(restart.lower() == 'y'))
            else:
                print_info("Изменений не было")

    async def edit_subscription_description(self):
        """Редактирование описания подписки"""
        await self.show_subscriptions()

        sub_id = input_styled("Введите ID подписки для редактирования описания: ")
        if not sub_id.isdigit():
            print_error("Некорректный ID")
            return

        async with self.pool.acquire() as conn:
            sub = await conn.fetchrow("""
                SELECT id, name, name_ru, name_en, description_ru, description_en,
                       features_ru, features_en
                FROM subscriptions WHERE id = $1
            """, int(sub_id))

            if not sub:
                print_error("Подписка не найдена")
                return

            print(f"\n{Colors.MATRIX_BRIGHT}Подписка: {sub['name_ru'] or sub['name']}{Colors.ENDC}")
            print(f"\n{Colors.MATRIX_GREEN}Текущее описание (RU):{Colors.ENDC}")
            print(f"  {sub['description_ru'] or '(не задано)'}")
            print(f"\n{Colors.MATRIX_GREEN}Текущее описание (EN):{Colors.ENDC}")
            print(f"  {sub['description_en'] or '(не задано)'}")
            print(f"\n{Colors.MATRIX_GREEN}Текущие фичи (RU):{Colors.ENDC}")
            if sub['features_ru']:
                for i, f in enumerate(sub['features_ru'], 1):
                    print(f"  {i}. {f}")
            else:
                print("  (не заданы)")
            print(f"\n{Colors.MATRIX_GREEN}Текущие фичи (EN):{Colors.ENDC}")
            if sub['features_en']:
                for i, f in enumerate(sub['features_en'], 1):
                    print(f"  {i}. {f}")
            else:
                print("  (не заданы)")

            print(f"\n{Colors.MATRIX_GREEN}Что редактировать?{Colors.ENDC}")
            print("  1. Описание (RU)")
            print("  2. Описание (EN)")
            print("  3. Фичи (RU)")
            print("  4. Фичи (EN)")
            print("  5. Всё сразу")
            print("  0. Отмена")

            choice = input_styled("Выбор: ")

            if choice == '0':
                return

            updates = []
            params = []
            param_idx = 1

            # Описание RU
            if choice in ['1', '5']:
                print_info("\nВведите новое описание (RU) или Enter чтобы оставить:")
                new_desc_ru = input_styled("Описание RU: ")
                if new_desc_ru:
                    updates.append(f"description_ru = ${param_idx}")
                    params.append(new_desc_ru)
                    param_idx += 1

            # Описание EN
            if choice in ['2', '5']:
                print_info("\nВведите новое описание (EN) или Enter чтобы оставить:")
                new_desc_en = input_styled("Описание EN: ")
                if new_desc_en:
                    updates.append(f"description_en = ${param_idx}")
                    params.append(new_desc_en)
                    param_idx += 1

            # Фичи RU
            if choice in ['3', '5']:
                print_info("\nВведите фичи (RU), по одной на строку. Пустая строка - завершить:")
                features_ru = []
                while True:
                    feature = input_styled(f"  Фича {len(features_ru)+1}: ")
                    if not feature:
                        break
                    features_ru.append(feature)
                if features_ru:
                    updates.append(f"features_ru = ${param_idx}")
                    params.append(features_ru)
                    param_idx += 1

            # Фичи EN
            if choice in ['4', '5']:
                print_info("\nВведите фичи (EN), по одной на строку. Пустая строка - завершить:")
                features_en = []
                while True:
                    feature = input_styled(f"  Feature {len(features_en)+1}: ")
                    if not feature:
                        break
                    features_en.append(feature)
                if features_en:
                    updates.append(f"features_en = ${param_idx}")
                    params.append(features_en)
                    param_idx += 1

            if updates:
                params.append(int(sub_id))
                query = f"UPDATE subscriptions SET {', '.join(updates)} WHERE id = ${param_idx}"
                await conn.execute(query, *params)
                print_success("Описание подписки обновлено!")

                # Очищаем кэш подписок
                print_info("\nДля применения изменений необходимо очистить кэш.")
                restart = input_styled("Перезапустить бота для полной очистки кэша? (y/n): ")
                self.clear_subscription_cache(restart_bot=(restart.lower() == 'y'))
            else:
                print_info("Изменений не было")

    async def edit_subscription_limits(self):
        """Редактирование лимитов подписок (beats/loops)"""
        print_header("РЕДАКТИРОВАНИЕ ЛИМИТОВ ПОДПИСОК")

        async with self.pool.acquire() as conn:
            # Показываем текущие лимиты
            subs = await conn.fetch("""
                SELECT id, name_ru, beats_limit, loops_limit, duration_days
                FROM subscriptions ORDER BY id
            """)

            print(f"\n{Colors.MATRIX_BRIGHT}Текущие лимиты подписок:{Colors.ENDC}")
            print(f"\n{'ID':<4} {'Подписка':<12} {'Beats':<10} {'Loops':<10} {'Дней':<8}")
            print("-" * 50)

            for s in subs:
                beats = "∞" if s['beats_limit'] >= 999999 else str(s['beats_limit'])
                loops = "∞" if s['loops_limit'] >= 999999 else str(s['loops_limit'])
                print(f"{s['id']:<4} {s['name_ru']:<12} {beats:<10} {loops:<10} {s['duration_days']:<8}")

            print(f"\n{Colors.WARNING}Выберите действие:{Colors.ENDC}")
            print("1. Изменить лимиты конкретной подписки")
            print("2. 🎉 Праздничный режим (временно увеличить лимиты Free)")
            print("3. Сбросить лимиты к стандартным")
            print("0. Отмена")

            choice = input_styled("Выбор: ")

            if choice == '0':
                return

            elif choice == '1':
                # Редактирование конкретной подписки
                sub_id = input_styled("ID подписки для редактирования: ")
                if not sub_id.isdigit():
                    print_error("Некорректный ID")
                    return

                sub = await conn.fetchrow(
                    "SELECT * FROM subscriptions WHERE id = $1", int(sub_id)
                )
                if not sub:
                    print_error("Подписка не найдена")
                    return

                print(f"\n{Colors.MATRIX_BRIGHT}Редактирование: {sub['name_ru']}{Colors.ENDC}")
                print(f"Текущие лимиты: Beats={sub['beats_limit']}, Loops={sub['loops_limit']}")

                new_beats = input_styled(f"Новый лимит Beats (Enter - оставить {sub['beats_limit']}): ")
                new_loops = input_styled(f"Новый лимит Loops (Enter - оставить {sub['loops_limit']}): ")

                beats_limit = int(new_beats) if new_beats.isdigit() else sub['beats_limit']
                loops_limit = int(new_loops) if new_loops.isdigit() else sub['loops_limit']

                if beats_limit == sub['beats_limit'] and loops_limit == sub['loops_limit']:
                    print_info("Лимиты не изменены")
                    return

                await conn.execute("""
                    UPDATE subscriptions SET beats_limit = $1, loops_limit = $2 WHERE id = $3
                """, beats_limit, loops_limit, int(sub_id))

                print_success(f"Лимиты обновлены!")
                print(f"  {sub['name_ru']}: Beats {sub['beats_limit']}→{beats_limit}, Loops {sub['loops_limit']}→{loops_limit}")

            elif choice == '2':
                # Праздничный режим для Free
                print(f"\n{Colors.MATRIX_BRIGHT}🎉 ПРАЗДНИЧНЫЙ РЕЖИМ{Colors.ENDC}")
                print("Временно увеличить лимиты для Free подписки")

                free_sub = await conn.fetchrow("SELECT * FROM subscriptions WHERE id = 1")
                print(f"\nТекущие лимиты Free: Beats={free_sub['beats_limit']}, Loops={free_sub['loops_limit']}")

                print("\nВыберите вариант:")
                print("  1. Лёгкое увеличение (3 beats / 2 loops)")
                print("  2. Среднее увеличение (5 beats / 3 loops)")
                print("  3. Щедрое увеличение (10 beats / 5 loops)")
                print("  4. Своё значение")
                print("  0. Отмена")

                preset = input_styled("Выбор: ")

                if preset == '0':
                    return
                elif preset == '1':
                    new_beats, new_loops = 3, 2
                elif preset == '2':
                    new_beats, new_loops = 5, 3
                elif preset == '3':
                    new_beats, new_loops = 10, 5
                elif preset == '4':
                    new_beats = input_styled("Beats лимит: ")
                    new_loops = input_styled("Loops лимит: ")
                    if not new_beats.isdigit() or not new_loops.isdigit():
                        print_error("Некорректные значения")
                        return
                    new_beats, new_loops = int(new_beats), int(new_loops)
                else:
                    print_error("Неверный выбор")
                    return

                await conn.execute("""
                    UPDATE subscriptions SET beats_limit = $1, loops_limit = $2 WHERE id = 1
                """, new_beats, new_loops)

                print_success(f"🎉 Праздничный режим активирован!")
                print(f"  Free: Beats {free_sub['beats_limit']}→{new_beats}, Loops {free_sub['loops_limit']}→{new_loops}")
                print_warning("\n⚠️ Не забудьте вернуть лимиты после праздника!")

            elif choice == '3':
                # Сброс к стандартным
                print(f"\n{Colors.WARNING}Стандартные лимиты:{Colors.ENDC}")
                print("  Free:      Beats=2,  Loops=1")
                print("  PRO:       Beats=5,  Loops=4")
                print("  PREMIUM:   Beats=10, Loops=10")
                print("  UNLIMITED: Beats=∞,  Loops=∞")

                confirm = input_styled("\nСбросить все лимиты к стандартным? (да/нет): ")
                if confirm.lower() != 'да':
                    print_info("Отменено")
                    return

                await conn.execute("UPDATE subscriptions SET beats_limit = 2, loops_limit = 1 WHERE id = 1")
                await conn.execute("UPDATE subscriptions SET beats_limit = 5, loops_limit = 4 WHERE id = 2")
                await conn.execute("UPDATE subscriptions SET beats_limit = 10, loops_limit = 10 WHERE id = 3")
                await conn.execute("UPDATE subscriptions SET beats_limit = 999999, loops_limit = 999999 WHERE id = 4")

                print_success("Лимиты сброшены к стандартным значениям!")

            # Очистка кэша
            print_info("\nДля применения изменений необходимо очистить кэш.")
            restart = input_styled("Перезапустить бота? (y/n): ")
            self.clear_subscription_cache(restart_bot=(restart.lower() == 'y'))

    # ==================== 2. СОЗДАНИЕ ПРОМОКОДОВ ====================

    async def show_promocodes(self):
        """Показать все промокоды"""
        async with self.pool.acquire() as conn:
            promos = await conn.fetch("""
                SELECT id, code, discount_percent, max_uses, current_uses,
                       is_active, expires_at, created_at
                FROM promocodes ORDER BY created_at DESC LIMIT 20
            """)

            print_header("ПРОМОКОДЫ (последние 20)")
            print(f"{'ID':<4} {'Код':<20} {'Скидка %':<10} {'Исп.':<8} {'Макс.':<8} {'Активен':<8} {'Истекает':<20}")
            print("-" * 90)

            for promo in promos:
                status = "✅" if promo['is_active'] else "❌"
                expires = promo['expires_at'].strftime('%d.%m.%Y') if promo['expires_at'] else 'Бессрочно'
                print(f"{promo['id']:<4} {promo['code'][:20]:<20} {promo['discount_percent']:<10} {promo['current_uses'] or 0:<8} {promo['max_uses'] or '∞':<8} {status:<8} {expires:<20}")

    async def create_promocode(self):
        """Создание нового промокода"""
        print_header("СОЗДАНИЕ ПРОМОКОДА")

        code = input_styled("Код промокода: ").upper()
        if not code:
            print_error("Код не может быть пустым")
            return

        discount = input_styled("Скидка в % (1-100): ")
        if not discount.isdigit() or not (1 <= int(discount) <= 100):
            print_error("Некорректный процент скидки")
            return

        max_uses = input_styled("Максимум использований (Enter - безлимит): ")
        max_uses = int(max_uses) if max_uses.isdigit() else None

        expires_days = input_styled("Срок действия в днях (Enter - бессрочно): ")
        expires_at = None
        if expires_days.isdigit():
            expires_at = datetime.now() + timedelta(days=int(expires_days))

        async with self.pool.acquire() as conn:
            # Проверяем уникальность
            existing = await conn.fetchval("SELECT id FROM promocodes WHERE code = $1", code)
            if existing:
                print_error(f"Промокод '{code}' уже существует")
                return

            await conn.execute("""
                INSERT INTO promocodes (code, discount_percent, max_uses, expires_at, is_active, created_at)
                VALUES ($1, $2, $3, $4, true, NOW())
            """, code, int(discount), max_uses, expires_at)

            print_success(f"Промокод '{code}' создан!")
            print_info(f"  Скидка: {discount}%")
            print_info(f"  Максимум использований: {max_uses or 'Безлимит'}")
            print_info(f"  Истекает: {expires_at.strftime('%d.%m.%Y') if expires_at else 'Бессрочно'}")

    # ==================== 3. ВЫДАЧА ПОДПИСОК ====================

    async def grant_subscription(self):
        """Выдача подписки пользователю"""
        print_header("ВЫДАЧА ПОДПИСКИ")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            # Поиск пользователя
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)

            if not user:
                print_error("Пользователь не найден")
                return

            print_info(f"Найден: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")
            print_info(f"Текущая подписка: ID {user['subscription_id']}, до {user['subscription_expiry']}")

            # Показать подписки
            await self.show_subscriptions()

            sub_id = input_styled("ID подписки для выдачи: ")
            if not sub_id.isdigit():
                print_error("Некорректный ID")
                return

            sub = await conn.fetchrow("SELECT * FROM subscriptions WHERE id = $1", int(sub_id))
            if not sub:
                print_error("Подписка не найдена")
                return

            days = input_styled(f"Количество дней (Enter = {sub['duration_days']}): ")
            days = int(days) if days.isdigit() else sub['duration_days']

            # Вычисляем новую дату окончания
            current_expiry = user['subscription_expiry']
            if current_expiry and current_expiry > datetime.now():
                new_expiry = current_expiry + timedelta(days=days)
            else:
                new_expiry = datetime.now() + timedelta(days=days)

            # 1. Обновляем таблицу users
            await conn.execute("""
                UPDATE users
                SET subscription_id = $1,
                    subscription_expiry = $2,
                    beats_left = $3,
                    loops_left = $4
                WHERE id = $5
            """, int(sub_id), new_expiry, sub['beats_limit'], sub['loops_limit'], user['id'])

            # 2. Удаляем старые записи из user_subscriptions
            await conn.execute("""
                DELETE FROM user_subscriptions WHERE user_id = $1
            """, user['id'])

            # 3. Создаём новую запись в user_subscriptions
            await conn.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, expires_at, created_at, updated_at)
                VALUES ($1, $2, 0, 0, $3, NOW(), NOW())
            """, user['id'], int(sub_id), new_expiry)

            print_success(f"Подписка '{sub['name_ru'] or sub['name']}' выдана на {days} дней!")
            print_info(f"Действует до: {new_expiry.strftime('%d.%m.%Y %H:%M')}")

            # Очищаем кэш подписок для применения изменений
            print_info("\nОчистка кэша для применения изменений...")
            restart = input_styled("Перезапустить бота для полной очистки кэша? (y/n): ")
            self.clear_subscription_cache(restart_bot=(restart.lower() == 'y'))

    # ==================== 4. СБРОС ЛИМИТОВ ====================

    async def reset_user_limits(self):
        """Сброс лимитов пользователя"""
        print_header("СБРОС ЛИМИТОВ")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)

            if not user:
                print_error("Пользователь не найден")
                return

            print_info(f"Пользователь: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")
            print_info(f"Текущие лимиты: Beats={user['beats_left']}, Loops={user['loops_left']}")

            # Получаем лимиты подписки
            if user['subscription_id']:
                sub = await conn.fetchrow("SELECT * FROM subscriptions WHERE id = $1", user['subscription_id'])
                default_beats = sub['beats_limit'] if sub else 0
                default_loops = sub['loops_limit'] if sub else 0
            else:
                default_beats = 0
                default_loops = 0

            beats = input_styled(f"Новый лимит Beats (Enter = {default_beats}): ")
            loops = input_styled(f"Новый лимит Loops (Enter = {default_loops}): ")

            beats = int(beats) if beats.isdigit() else default_beats
            loops = int(loops) if loops.isdigit() else default_loops

            await conn.execute("""
                UPDATE users SET beats_left = $1, loops_left = $2 WHERE id = $3
            """, beats, loops, user['id'])

            print_success(f"Лимиты сброшены: Beats={beats}, Loops={loops}")

    async def reset_all_users_limits(self):
        """Сброс лимитов для всех пользователей"""
        print_header("СБРОС ЛИМИТОВ ВСЕХ ПОЛЬЗОВАТЕЛЕЙ")

        print_warning("⚠️  ВНИМАНИЕ! Эта операция сбросит лимиты для ВСЕХ пользователей в базе данных.")
        print_info("Лимиты будут установлены согласно их текущей подписке.")

        confirm = input_styled("Вы уверены? Введите YES для подтверждения: ")

        if confirm != "YES":
            print_error("Операция отменена")
            return

        async with self.pool.acquire() as conn:
            # Получаем всех пользователей с их подписками
            result = await conn.fetch("""
                SELECT
                    u.id,
                    u.telegram_id,
                    u.username,
                    u.subscription_id,
                    COALESCE(s.beats_limit, 0) as beats_limit,
                    COALESCE(s.loops_limit, 0) as loops_limit
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
            """)

            if not result:
                print_error("Пользователи не найдены")
                return

            total_users = len(result)
            print_info(f"Найдено пользователей: {total_users}")

            # Сбрасываем лимиты для всех пользователей
            updated_count = 0
            for user in result:
                await conn.execute("""
                    UPDATE users
                    SET beats_left = $1, loops_left = $2
                    WHERE id = $3
                """, user["beats_limit"], user["loops_limit"], user["id"])
                updated_count += 1

            print_success(f"✅ Лимиты успешно сброшены для {updated_count} пользователей")
            print_info(f"Каждому пользователю установлены лимиты согласно его подписке")

    # ==================== 5. ДОБАВЛЕНИЕ АРТИСТОВ/ПРОДЮСЕРОВ ====================

    async def add_artist_or_producer(self):
        """Добавление артиста или продюсера"""
        print_header("ДОБАВЛЕНИЕ АРТИСТА/ПРОДЮСЕРА")

        print("1. Артист")
        print("2. Продюсер")
        choice = input_styled("Выберите тип: ")

        is_artist = choice == "1"
        table = "artists" if is_artist else "producers"
        type_name = "артиста" if is_artist else "продюсера"

        name = input_styled(f"Имя {type_name}: ")
        if not name:
            print_error("Имя не может быть пустым")
            return

        reference = input_styled("Ссылка (YouTube/описание): ")

        if is_artist:
            print("\nКатегории: RU, US, GLOBAL, EUROPEAN, ASIAN, OTHER")
            category = input_styled("Категория: ").upper() or "OTHER"

        group_id = input_styled("ID группы для пересылки (Enter - пропустить): ")
        group_id = int(group_id) if group_id.lstrip('-').isdigit() else None

        print("\nУровни подписки: 1=Free, 2=Standard, 3=Premium, 4=Ultimate")
        sub_level = input_styled("Минимальный уровень подписки (1-4): ")
        sub_level = int(sub_level) if sub_level.isdigit() and 1 <= int(sub_level) <= 4 else 2

        max_people = input_styled("Максимум загрузок в день (Enter = 1): ")
        max_people = int(max_people) if max_people.isdigit() else 1

        # Маркеры
        print("\nДоступные маркеры:")
        print("  🆕 NEW - Новый артист")
        print("  🔥 HOT - Популярный")
        print("  ⭐ STAR - Рекомендуем")
        print("  💎 VIP - Эксклюзив")
        marker = input_styled("Маркер (NEW/HOT/STAR/VIP/Enter-без маркера): ").upper()

        marker_emoji = {
            'NEW': '🆕',
            'HOT': '🔥',
            'STAR': '⭐',
            'VIP': '💎'
        }.get(marker, '')

        async with self.pool.acquire() as conn:
            # Проверяем наличие колонки marker
            has_marker = await conn.fetchval("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = $1 AND column_name = 'marker'
                )
            """, table)

            if not has_marker:
                # Добавляем колонку marker
                await conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS marker TEXT DEFAULT ''")

            if is_artist:
                await conn.execute("""
                    INSERT INTO artists (name, reference, category, required_subscription_level, max_people, marker, is_active, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, true, NOW())
                """, name, reference, category, sub_level, max_people, marker_emoji)
            else:
                await conn.execute("""
                    INSERT INTO producers (name, reference, required_subscription_level, max_people, marker, is_active, created_at)
                    VALUES ($1, $2, $3, $4, $5, true, NOW())
                """, name, reference, sub_level, max_people, marker_emoji)

            # Добавляем в artist_groups если указан group_id
            if group_id:
                await conn.execute("""
                    INSERT INTO artist_groups (artist_name, artist_name_lower, group_id, group_type, is_active, created_at)
                    VALUES ($1, $2, $3, $4, true, NOW())
                """, name, name.lower(), group_id, 'beats' if is_artist else 'loops')
                print_info(f"Группа {group_id} привязана к {type_name}")

            print_success(f"{type_name.capitalize()} '{marker_emoji} {name}' добавлен!")

    async def delete_artist_or_producer(self):
        """Удаление артиста или продюсера"""
        print_header("УДАЛЕНИЕ АРТИСТА/ПРОДЮСЕРА")

        print("1. Артисты")
        print("2. Продюсеры")
        choice = input_styled("Выберите: ")

        table = validate_table_name("artists" if choice == "1" else "producers")
        type_name = "артист" if choice == "1" else "продюсер"

        async with self.pool.acquire() as conn:
            items = await conn.fetch(f"SELECT id, name, marker FROM {table} WHERE is_active = true ORDER BY name")

            if not items:
                print_warning(f"Нет активных {type_name}ов")
                return

            print(f"\n{'ID':<4} {'Маркер':<6} {'Имя':<30}")
            print("-" * 42)
            for item in items:
                marker = item['marker'] or ''
                print(f"{item['id']:<4} {marker:<6} {item['name']:<30}")

            item_id = input_styled(f"\nВведите ID для удаления (0 - отмена): ")
            if item_id == '0':
                return

            try:
                item_id = int(item_id)
            except ValueError:
                print_error("Неверный ID")
                return

            # Находим элемент
            item = await conn.fetchrow(f"SELECT id, name FROM {table} WHERE id = $1", item_id)
            if not item:
                print_error(f"{type_name.capitalize()} не найден")
                return

            print_warning(f"Вы уверены, что хотите удалить '{item['name']}'?")
            confirm = input_styled("Введите 'да' для подтверждения: ")

            if confirm.lower() == 'да':
                # Удаляем из favorite_artists/favorite_producers
                # SECURITY: Validate tables before use
                fav_table = validate_table_name("favorite_artists" if choice == "1" else "favorite_producers")
                id_col = "artist_id" if choice == "1" else "producer_id"
                await conn.execute(f"DELETE FROM {fav_table} WHERE {id_col} = $1", item_id)

                # Удаляем из artist_groups
                await conn.execute("DELETE FROM artist_groups WHERE artist_name_lower = $1", item['name'].lower())

                # Удаляем сам элемент (или деактивируем)
                await conn.execute(f"UPDATE {table} SET is_active = false WHERE id = $1", item_id)

                print_success(f"{type_name.capitalize()} '{item['name']}' удалён!")
            else:
                print_info("Удаление отменено")

    async def edit_artist_marker(self):
        """Редактирование маркера артиста/продюсера"""
        print_header("РЕДАКТИРОВАНИЕ МАРКЕРА")

        print("1. Артисты")
        print("2. Продюсеры")
        choice = input_styled("Выберите: ")

        # SECURITY: Validate table name before use
        table = validate_table_name("artists" if choice == "1" else "producers")

        async with self.pool.acquire() as conn:
            # Проверяем наличие колонки marker
            has_marker = await conn.fetchval("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = $1 AND column_name = 'marker'
                )
            """, table)

            if not has_marker:
                await conn.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS marker TEXT DEFAULT ''")

            items = await conn.fetch(f"SELECT id, name, marker FROM {table} WHERE is_active = true ORDER BY name")

            print(f"\n{'ID':<4} {'Маркер':<6} {'Имя':<30}")
            print("-" * 45)
            for item in items:
                print(f"{item['id']:<4} {item['marker'] or '-':<6} {item['name']:<30}")

            item_id = input_styled("\nID для редактирования: ")
            if not item_id.isdigit():
                print_error("Некорректный ID")
                return

            print("\nДоступные маркеры:")
            print("  🆕 NEW - Новый")
            print("  🔥 HOT - Популярный")
            print("  ⭐ STAR - Рекомендуем")
            print("  💎 VIP - Эксклюзив")
            print("  (пусто) - Убрать маркер")
            marker = input_styled("Маркер (NEW/HOT/STAR/VIP/Enter-убрать): ").upper()

            marker_emoji = {
                'NEW': '🆕',
                'HOT': '🔥',
                'STAR': '⭐',
                'VIP': '💎'
            }.get(marker, '')

            await conn.execute(f"UPDATE {table} SET marker = $1 WHERE id = $2", marker_emoji, int(item_id))
            print_success("Маркер обновлен!")

    async def edit_artist_or_producer_details(self):
        """Редактирование референса и кол-ва людей для артиста/продюсера"""
        print_header("РЕДАКТИРОВАНИЕ РЕФЕРЕНСА / КОЛ-ВА ЛЮДЕЙ")

        print("1. Артисты")
        print("2. Продюсеры")
        choice = input_styled("Выберите: ")

        if choice not in ['1', '2']:
            print_error("Неверный выбор")
            return

        # SECURITY: Validate table name before use
        table = validate_table_name("artists" if choice == "1" else "producers")
        entity_name = "артиста" if choice == "1" else "продюсера"

        async with self.pool.acquire() as conn:
            # Показываем список с текущими значениями
            items = await conn.fetch(f"""
                SELECT id, name, reference, max_people
                FROM {table}
                WHERE is_active = true
                ORDER BY name
            """)

            if not items:
                print_warning(f"Нет активных {'артистов' if choice == '1' else 'продюсеров'}")
                return

            print(f"\n{'ID':<4} {'Имя':<25} {'Референс':<30} {'Люди':<5}")
            print("-" * 70)
            for item in items:
                ref = (item['reference'] or '-')[:28]
                print(f"{item['id']:<4} {item['name'][:23]:<25} {ref:<30} {item['max_people'] or 1:<5}")

            item_id = input_styled(f"\nID {entity_name} для редактирования: ")
            if not item_id.isdigit():
                print_error("Некорректный ID")
                return

            # Получаем текущие данные
            current = await conn.fetchrow(f"""
                SELECT id, name, reference, max_people
                FROM {table}
                WHERE id = $1
            """, int(item_id))

            if not current:
                print_error(f"{entity_name.capitalize()} не найден")
                return

            print(f"\n{Colors.WARNING}Текущие данные:{Colors.ENDC}")
            print(f"  Имя: {current['name']}")
            print(f"  Референс: {current['reference'] or '(не указан)'}")
            print(f"  Кол-во людей: {current['max_people'] or 1}")

            print(f"\n{Colors.MATRIX_BRIGHT}Что редактировать?{Colors.ENDC}")
            print("1. Референс")
            print("2. Кол-во людей")
            print("3. Оба параметра")
            print("0. Отмена")

            edit_choice = input_styled("Выбор: ")

            new_reference = current['reference']
            new_max_people = current['max_people'] or 1

            if edit_choice in ['1', '3']:
                print(f"\nТекущий референс: {current['reference'] or '(не указан)'}")
                new_ref_input = input_styled("Новый референс (Enter - оставить, '-' - очистить): ").strip()
                if new_ref_input == '-':
                    new_reference = None
                elif new_ref_input:
                    new_reference = new_ref_input

            if edit_choice in ['2', '3']:
                print(f"\nТекущее кол-во людей: {current['max_people'] or 1}")
                new_people_input = input_styled("Новое кол-во людей (1-10, Enter - оставить): ").strip()
                if new_people_input:
                    if new_people_input.isdigit() and 1 <= int(new_people_input) <= 10:
                        new_max_people = int(new_people_input)
                    else:
                        print_error("Кол-во должно быть от 1 до 10")
                        return

            if edit_choice == '0':
                print_info("Отменено")
                return

            if edit_choice not in ['1', '2', '3']:
                print_error("Неверный выбор")
                return

            # Обновляем данные
            await conn.execute(f"""
                UPDATE {table}
                SET reference = $1, max_people = $2
                WHERE id = $3
            """, new_reference, new_max_people, int(item_id))

            print_success(f"\n✅ {entity_name.capitalize()} обновлен!")
            print(f"  Референс: {new_reference or '(не указан)'}")
            print(f"  Кол-во людей: {new_max_people}")

    # ==================== 6. ПРОСМОТР ПОЛЬЗОВАТЕЛЕЙ ====================

    async def show_users(self):
        """Показать всех пользователей"""
        print_header("ПОЛЬЗОВАТЕЛИ")

        page = 1
        per_page = 20

        while True:
            async with self.pool.acquire() as conn:
                total = await conn.fetchval("SELECT COUNT(*) FROM users")
                users = await conn.fetch("""
                    SELECT u.id, u.telegram_id, u.username, u.nickname, u.subscription_id,
                           u.subscription_expiry, u.beats_left, u.loops_left, u.is_blocked,
                           u.created_at, s.name_ru as sub_name
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    ORDER BY u.created_at DESC
                    LIMIT $1 OFFSET $2
                """, per_page, (page - 1) * per_page)

                print(f"\nСтраница {page}/{(total + per_page - 1) // per_page} (всего {total} пользователей)\n")
                print(f"{'ID':<6} {'TG_ID':<12} {'Username':<18} {'Подписка':<15} {'Лимиты':<12} {'Блок':<5}")
                print("-" * 80)

                for user in users:
                    status = "🚫" if user['is_blocked'] else "✅"
                    sub = user['sub_name'][:15] if user['sub_name'] else 'Free'
                    limits = f"B:{user['beats_left']} L:{user['loops_left']}"
                    username = f"@{user['username']}" if user['username'] else '-'
                    print(f"{user['id']:<6} {user['telegram_id']:<12} {username[:18]:<18} {sub:<15} {limits:<12} {status:<5}")

                print("\n[N]ext [P]rev [S]earch [Q]uit")
                action = input_styled("Действие: ").lower()

                if action == 'n' and page * per_page < total:
                    page += 1
                elif action == 'p' and page > 1:
                    page -= 1
                elif action == 's':
                    await self.search_user()
                    return
                elif action == 'q':
                    return

    async def view_users_by_subscription(self):
        """Просмотр пользователей по подпискам"""
        print_header("ПОЛЬЗОВАТЕЛИ ПО ПОДПИСКАМ")

        async with self.pool.acquire() as conn:
            # Получаем все подписки
            subscriptions = await conn.fetch("""
                SELECT id, name_ru, name_en
                FROM subscriptions
                ORDER BY id
            """)

            if not subscriptions:
                print_error("Подписки не найдены")
                return

            # Показываем меню выбора подписки
            print(f"\n{Colors.MATRIX_GREEN}Выберите подписку:{Colors.ENDC}")
            print(f"  {Colors.MATRIX_BRIGHT}0.{Colors.ENDC}  Все подписки (сводка)")
            for sub in subscriptions:
                print(f"  {Colors.MATRIX_BRIGHT}{sub['id']}.{Colors.ENDC}  {sub['name_ru']} ({sub['name_en']})")

            choice = input_styled("\nВыберите подписку: ")

            if choice == '0':
                # Показываем сводку по всем подпискам
                print(f"\n{Colors.MATRIX_BRIGHT}═══ СВОДКА ПО ПОДПИСКАМ ═══{Colors.ENDC}\n")

                for sub in subscriptions:
                    # Получаем количество и статистику
                    stats = await conn.fetchrow("""
                        SELECT
                            COUNT(*) as total,
                            COUNT(*) FILTER (WHERE is_blocked = false) as active,
                            COUNT(*) FILTER (WHERE is_blocked = true) as blocked,
                            COUNT(*) FILTER (WHERE subscription_expiry > NOW()) as with_active_sub,
                            COUNT(*) FILTER (WHERE subscription_expiry <= NOW() OR subscription_expiry IS NULL) as expired
                        FROM users
                        WHERE subscription_id = $1
                    """, sub['id'])

                    print(f"{Colors.WARNING}📦 {sub['name_ru']} (ID: {sub['id']}){Colors.ENDC}")
                    print(f"   Всего: {stats['total']} | Активных: {stats['active']} | Заблокированных: {stats['blocked']}")
                    print(f"   С активной подпиской: {stats['with_active_sub']} | Истекла: {stats['expired']}")
                    print()

                # Общая статистика
                total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
                print(f"{Colors.MATRIX_BRIGHT}Всего пользователей в системе: {total_users}{Colors.ENDC}")

            elif choice.isdigit() and int(choice) in [s['id'] for s in subscriptions]:
                subscription_id = int(choice)
                sub_info = next(s for s in subscriptions if s['id'] == subscription_id)

                # Пагинация пользователей
                page = 1
                per_page = 20

                while True:
                    total = await conn.fetchval(
                        "SELECT COUNT(*) FROM users WHERE subscription_id = $1",
                        subscription_id
                    )

                    users = await conn.fetch("""
                        SELECT id, telegram_id, username, nickname, subscription_expiry,
                               beats_left, loops_left, is_blocked, created_at, last_activity_at
                        FROM users
                        WHERE subscription_id = $1
                        ORDER BY created_at DESC
                        LIMIT $2 OFFSET $3
                    """, subscription_id, per_page, (page - 1) * per_page)

                    print(f"\n{Colors.MATRIX_BRIGHT}═══ {sub_info['name_ru']} ({sub_info['name_en']}) ═══{Colors.ENDC}")
                    print(f"Страница {page}/{max(1, (total + per_page - 1) // per_page)} (всего {total} пользователей)\n")

                    if not users:
                        print_info("Нет пользователей с этой подпиской")
                        break

                    print(f"{'ID':<6} {'TG_ID':<12} {'Username':<16} {'Истекает':<12} {'Лимиты':<14} {'Статус':<6}")
                    print("-" * 80)

                    for user in users:
                        status = "🚫" if user['is_blocked'] else "✅"
                        username = f"@{user['username']}" if user['username'] else '-'
                        expiry = user['subscription_expiry'].strftime('%d.%m.%Y') if user['subscription_expiry'] else 'Нет'
                        limits = f"B:{user['beats_left'] or 0} L:{user['loops_left'] or 0}"
                        print(f"{user['id']:<6} {user['telegram_id']:<12} {username[:16]:<16} {expiry:<12} {limits:<14} {status:<6}")

                    print("\n[N]ext [P]rev [E]xport [Q]uit")
                    action = input_styled("Действие: ").lower()

                    if action == 'n' and page * per_page < total:
                        page += 1
                    elif action == 'p' and page > 1:
                        page -= 1
                    elif action == 'e':
                        # Экспорт в CSV
                        filename = f"users_sub_{subscription_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
                        all_users = await conn.fetch("""
                            SELECT id, telegram_id, username, nickname, subscription_expiry,
                                   beats_left, loops_left, is_blocked, created_at
                            FROM users
                            WHERE subscription_id = $1
                            ORDER BY created_at DESC
                        """, subscription_id)

                        with open(filename, 'w', encoding='utf-8') as f:
                            f.write("ID,Telegram_ID,Username,Nickname,Subscription_Expiry,Beats_Left,Loops_Left,Is_Blocked,Created_At\n")
                            for u in all_users:
                                expiry = u['subscription_expiry'].isoformat() if u['subscription_expiry'] else ''
                                created = u['created_at'].isoformat() if u['created_at'] else ''
                                f.write(f"{u['id']},{u['telegram_id']},{u['username'] or ''},{u['nickname'] or ''},{expiry},{u['beats_left'] or 0},{u['loops_left'] or 0},{u['is_blocked']},{created}\n")

                        print_success(f"Экспортировано {len(all_users)} пользователей в {filename}")
                    elif action == 'q':
                        break
            else:
                print_error("Неверный выбор")

    async def add_user(self):
        """Добавить нового пользователя с подпиской"""
        print_header("ДОБАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯ")

        # Получаем список подписок
        async with self.pool.acquire() as conn:
            subscriptions = await conn.fetch("""
                SELECT id, name, name_ru, price_ru, price_en
                FROM subscriptions
                ORDER BY id
            """)

        # Ввод данных пользователя
        telegram_id_input = input_styled("Telegram ID: ")
        if not telegram_id_input.isdigit():
            print_error("Telegram ID должен быть числом")
            return

        telegram_id = int(telegram_id_input)

        # Проверяем, существует ли пользователь
        async with self.pool.acquire() as conn:
            existing = await conn.fetchrow(
                "SELECT telegram_id, username FROM users WHERE telegram_id = $1",
                telegram_id
            )
            if existing:
                print_warning(f"Пользователь уже существует: @{existing['username'] or telegram_id}")
                update = input_styled("Обновить подписку? (y/n): ")
                if update.lower() != 'y':
                    return

        username = input_styled("Username (без @): ").lstrip('@').strip()
        if not username:
            print_error("Username обязателен")
            return

        nickname = input_styled(f"Nickname (Enter = {username}): ").strip()
        if not nickname:
            nickname = username

        # Выбор подписки
        print(f"\n{Colors.MATRIX_GREEN}Доступные подписки:{Colors.ENDC}")
        for sub in subscriptions:
            print(f"  {sub['id']}. {sub['name']} ({sub['name_ru']}) - {sub['price_ru']}₽ / ${sub['price_en']}")

        sub_id_input = input_styled("\nID подписки (1-4): ")
        if not sub_id_input.isdigit() or int(sub_id_input) not in [s['id'] for s in subscriptions]:
            print_error("Неверный ID подписки")
            return
        subscription_id = int(sub_id_input)

        # Длительность подписки
        days_input = input_styled("Количество дней подписки: ")
        if not days_input.isdigit() or int(days_input) <= 0:
            print_error("Количество дней должно быть положительным числом")
            return
        days = int(days_input)

        # Язык
        lang = input_styled("Язык (ru/en, Enter = en): ").strip().lower()
        if lang not in ['ru', 'en', '']:
            print_error("Язык должен быть 'ru' или 'en'")
            return
        if not lang:
            lang = 'en'

        # Подтверждение
        selected_sub = next(s for s in subscriptions if s['id'] == subscription_id)
        print(f"\n{Colors.MATRIX_BRIGHT}Проверьте данные:{Colors.ENDC}")
        print(f"  Telegram ID: {telegram_id}")
        print(f"  Username: @{username}")
        print(f"  Nickname: {nickname}")
        print(f"  Подписка: {selected_sub['name']} ({selected_sub['name_ru']})")
        print(f"  Длительность: {days} дней")
        print(f"  Язык: {lang}")

        confirm = input_styled("\nДобавить пользователя? (y/n): ")
        if confirm.lower() != 'y':
            print_info("Отменено")
            return

        # Добавляем/обновляем пользователя
        async with self.pool.acquire() as conn:
            try:
                await conn.execute("""
                    INSERT INTO users (
                        telegram_id, username, nickname, subscription_id,
                        subscription_expiry, lang, is_active, agreement_accepted
                    )
                    VALUES ($1, $2, $3, $4, NOW() + INTERVAL '1 day' * $5, $6, true, true)
                    ON CONFLICT (telegram_id) DO UPDATE SET
                        username = EXCLUDED.username,
                        nickname = EXCLUDED.nickname,
                        subscription_id = EXCLUDED.subscription_id,
                        subscription_expiry = NOW() + INTERVAL '1 day' * $5,
                        is_active = true
                """, telegram_id, username, nickname, subscription_id, days, lang)

                # Получаем id пользователя и дату истечения
                user_row = await conn.fetchrow(
                    "SELECT id, subscription_expiry FROM users WHERE telegram_id = $1",
                    telegram_id
                )
                user_id = user_row['id']
                expiry = user_row['subscription_expiry']

                # ВАЖНО: Создаём/обновляем запись в user_subscriptions
                # Бот использует эту таблицу для определения статуса подписки!
                await conn.execute("""
                    INSERT INTO user_subscriptions (
                        user_id, subscription_id, expires_at, bits_used, loops_used, created_at, updated_at
                    )
                    VALUES ($1, $2, $3, 0, 0, NOW(), NOW())
                    ON CONFLICT (user_id, subscription_id) DO UPDATE SET
                        expires_at = EXCLUDED.expires_at,
                        bits_used = 0,
                        loops_used = 0,
                        updated_at = NOW()
                """, user_id, subscription_id, expiry)

                print_success(f"Пользователь @{username} добавлен!")
                print_success(f"Подписка {selected_sub['name']} до {expiry.strftime('%d.%m.%Y')}")

                # Очищаем кэш Redis для этого пользователя
                if self.redis_client:
                    try:
                        deleted = 0
                        # Прямые ключи (без паттернов)
                        direct_keys = [
                            f"user:{telegram_id}",
                            f"subscription:{telegram_id}",
                            f"user_info:{telegram_id}",
                            f"user_subscription:{telegram_id}",
                            f"user_limits:{telegram_id}",
                            f"user_role:{telegram_id}",
                        ]
                        for key in direct_keys:
                            if self.redis_client.exists(key):
                                self.redis_client.delete(key)
                                deleted += 1

                        # Паттерны для поиска
                        patterns = [
                            f"user:{telegram_id}:*",
                            f"subscription:{telegram_id}:*",
                            f"*:{telegram_id}",
                            f"*:{telegram_id}:*",
                        ]
                        for pattern in patterns:
                            if self.redis_cluster_enabled:
                                for key in self.redis_client.scan_iter(match=pattern):
                                    self.redis_client.delete(key)
                                    deleted += 1
                            else:
                                keys = self.redis_client.keys(pattern)
                                if keys:
                                    deleted += self.redis_client.delete(*keys)
                        if deleted > 0:
                            print_info(f"Очищено {deleted} ключей кэша Redis")
                        else:
                            print_info("Ключи кэша Redis не найдены (возможно уже очищены)")
                    except Exception as cache_err:
                        print_warning(f"Не удалось очистить кэш: {cache_err}")

                # Проверяем данные в БД
                verify = await conn.fetchrow("""
                    SELECT telegram_id, subscription_id, subscription_expiry, is_active
                    FROM users WHERE telegram_id = $1
                """, telegram_id)
                if verify:
                    print_info(f"✓ Проверка БД: subscription_id={verify['subscription_id']}, "
                              f"expiry={verify['subscription_expiry']}, is_active={verify['is_active']}")

            except Exception as e:
                print_error(f"Ошибка при добавлении: {e}")

    async def show_user_activity_logs(self):
        """Просмотр логов активности пользователя"""
        print_header("ЛОГИ АКТИВНОСТИ ПОЛЬЗОВАТЕЛЯ")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            # Поиск пользователя
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
                telegram_id = int(user_input)
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)
                telegram_id = user['telegram_id'] if user else None

            if not user:
                print_error("Пользователь не найден")
                return

            print_info(f"Пользователь: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")

            # Фильтр по типу
            print("\nТипы действий: command, message, callback, file_upload, other_message")
            action_filter = input_styled("Фильтр по типу (Enter - все): ").strip() or None

            page = 1
            per_page = 20

            while True:
                # Получаем логи
                if action_filter:
                    logs = await conn.fetch("""
                        SELECT id, action_type, action_data, fsm_state, success, error_message, created_at
                        FROM user_activity_logs
                        WHERE telegram_id = $1 AND action_type = $2
                        ORDER BY created_at DESC
                        LIMIT $3 OFFSET $4
                    """, telegram_id, action_filter, per_page, (page - 1) * per_page)
                    total = await conn.fetchval(
                        "SELECT COUNT(*) FROM user_activity_logs WHERE telegram_id = $1 AND action_type = $2",
                        telegram_id, action_filter
                    )
                else:
                    logs = await conn.fetch("""
                        SELECT id, action_type, action_data, fsm_state, success, error_message, created_at
                        FROM user_activity_logs
                        WHERE telegram_id = $1
                        ORDER BY created_at DESC
                        LIMIT $2 OFFSET $3
                    """, telegram_id, per_page, (page - 1) * per_page)
                    total = await conn.fetchval(
                        "SELECT COUNT(*) FROM user_activity_logs WHERE telegram_id = $1",
                        telegram_id
                    )

                if not logs:
                    print_warning("Логи не найдены")
                    return

                print(f"\nСтраница {page}/{(total + per_page - 1) // per_page} (всего {total} записей)\n")
                print(f"{'ID':<8} {'Тип':<15} {'Состояние':<25} {'OK':<4} {'Время':<20}")
                print("-" * 80)

                # Словарь переводов типов действий
                action_type_ru = {
                    'command': 'команда',
                    'callback': 'кнопка',
                    'message': 'сообщение',
                    'file_upload': 'файл',
                    'other_message': 'другое'
                }

                for log in logs:
                    status = "✅" if log['success'] else "❌"
                    fsm = (log['fsm_state'] or '-')[:25]
                    time_str = log['created_at'].strftime('%d.%m %H:%M:%S')
                    action_ru = action_type_ru.get(log['action_type'], log['action_type'])[:15]
                    print(f"{log['id']:<8} {action_ru:<15} {fsm:<25} {status:<4} {time_str:<20}")

                    # Показываем action_data для команд и callback
                    if log['action_data']:
                        import json
                        try:
                            data = json.loads(log['action_data']) if isinstance(log['action_data'], str) else log['action_data']
                            if log['action_type'] == 'command' and 'command' in data:
                                print(f"         └─ {Colors.MATRIX_DARK}Команда: {data['command']}{Colors.ENDC}")
                            elif log['action_type'] == 'callback' and 'callback_data' in data:
                                print(f"         └─ {Colors.MATRIX_DARK}Кнопка: {data['callback_data'][:50]}{Colors.ENDC}")
                            elif log['action_type'] == 'file_upload' and 'file_type' in data:
                                print(f"         └─ {Colors.MATRIX_DARK}Файл: {data['file_type']}{Colors.ENDC}")
                        except (json.JSONDecodeError, KeyError, TypeError):
                            pass

                print("\n[N]ext [P]rev [S]tats [Q]uit")
                action = input_styled("Действие: ").lower()

                if action == 'n' and page * per_page < total:
                    page += 1
                elif action == 'p' and page > 1:
                    page -= 1
                elif action == 's':
                    await self._show_user_activity_stats_for_id(telegram_id)
                elif action == 'q':
                    return

    async def _show_user_activity_stats_for_id(self, telegram_id: int):
        """Показать статистику активности для конкретного пользователя"""
        async with self.pool.acquire() as conn:
            # Статистика по типам действий
            stats = await conn.fetch("""
                SELECT
                    action_type,
                    COUNT(*) as count,
                    COUNT(*) FILTER (WHERE success = true) as success_count,
                    COUNT(*) FILTER (WHERE success = false) as error_count,
                    MIN(created_at) as first_action,
                    MAX(created_at) as last_action
                FROM user_activity_logs
                WHERE telegram_id = $1
                GROUP BY action_type
                ORDER BY count DESC
            """, telegram_id)

            # Общая статистика
            total = await conn.fetchrow("""
                SELECT
                    COUNT(*) as total_actions,
                    COUNT(DISTINCT DATE(created_at)) as active_days,
                    MIN(created_at) as first_activity,
                    MAX(created_at) as last_activity
                FROM user_activity_logs
                WHERE telegram_id = $1
            """, telegram_id)

            print_header(f"СТАТИСТИКА АКТИВНОСТИ: {telegram_id}")

            if total and total['total_actions']:
                print(f"\n📊 Общая статистика:")
                print(f"   Всего действий: {total['total_actions']}")
                print(f"   Активных дней: {total['active_days']}")
                print(f"   Первая активность: {total['first_activity'].strftime('%d.%m.%Y %H:%M') if total['first_activity'] else 'N/A'}")
                print(f"   Последняя активность: {total['last_activity'].strftime('%d.%m.%Y %H:%M') if total['last_activity'] else 'N/A'}")

            if stats:
                print(f"\n📈 По типам действий:")
                print(f"{'Тип':<20} {'Всего':<10} {'Успешно':<10} {'Ошибки':<10}")
                print("-" * 55)
                for s in stats:
                    print(f"{s['action_type']:<20} {s['count']:<10} {s['success_count']:<10} {s['error_count']:<10}")
            else:
                print_warning("Статистика не найдена")

            input_styled("\nНажмите Enter для продолжения...")

    async def view_user_info(self):
        """Просмотр полной информации о пользователе"""
        print_header("ПРОСМОТР ИНФОРМАЦИИ О ПОЛЬЗОВАТЕЛЕ")

        query = input_styled("Введите Telegram ID или @username: ")

        async with self.pool.acquire() as conn:
            # Поиск пользователя
            if query.startswith('@'):
                user = await conn.fetchrow("""
                    SELECT u.*, s.name_ru as sub_name, s.name as sub_name_en,
                           s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit,
                           s.price_ru, s.price_en, s.duration_days
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.username ILIKE $1
                """, query[1:])
            elif query.isdigit():
                user = await conn.fetchrow("""
                    SELECT u.*, s.name_ru as sub_name, s.name as sub_name_en,
                           s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit,
                           s.price_ru, s.price_en, s.duration_days
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.telegram_id = $1
                """, int(query))
            else:
                user = await conn.fetchrow("""
                    SELECT u.*, s.name_ru as sub_name, s.name as sub_name_en,
                           s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit,
                           s.price_ru, s.price_en, s.duration_days
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.username ILIKE $1 OR u.nickname ILIKE $1
                """, f"%{query}%")

            if not user:
                print_error("Пользователь не найден")
                return

            # Получаем историю платежей
            payments = await conn.fetch("""
                SELECT p.id, p.amount_rub, p.status, p.payment_provider, p.paid_at, p.created_at,
                       s.name_ru as sub_name
                FROM payments p
                LEFT JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.user_id = $1
                ORDER BY p.created_at DESC
                LIMIT 10
            """, user['id'])

            # Получаем информацию о рефералах
            referrals_count = await conn.fetchval("""
                SELECT COUNT(*) FROM users WHERE referred_by = $1
            """, user['id'])

            referrals_paid = await conn.fetchval("""
                SELECT COUNT(*) FROM users u
                WHERE u.referred_by = $1
                AND EXISTS (SELECT 1 FROM payments p WHERE p.user_id = u.id AND p.status = 'completed')
            """, user['id'])

            # Получаем количество генераций
            generations = await conn.fetchrow("""
                SELECT
                    COUNT(*) FILTER (WHERE action_type = 'generate_beat') as beats_generated,
                    COUNT(*) FILTER (WHERE action_type = 'generate_loop') as loops_generated
                FROM user_activity_logs
                WHERE telegram_id = $1
            """, user['telegram_id'])

            # Получаем информацию о том, кто пригласил
            referrer = None
            if user.get('referred_by'):
                referrer = await conn.fetchrow(
                    "SELECT telegram_id, username FROM users WHERE id = $1",
                    user['referred_by']
                )

        # Вывод информации
        clear_screen()
        print(LOGO)

        print(f"\n{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
        print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}            ИНФОРМАЦИЯ О ПОЛЬЗОВАТЕЛЕ                      {Colors.MATRIX_GREEN}║{Colors.ENDC}")
        print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

        # Основная информация
        print(f"\n{Colors.MATRIX_BRIGHT}[ ОСНОВНЫЕ ДАННЫЕ ]{Colors.ENDC}")
        print(f"  {Colors.MATRIX_GREEN}ID в базе:{Colors.ENDC}       {user['id']}")
        print(f"  {Colors.MATRIX_GREEN}Telegram ID:{Colors.ENDC}     {user['telegram_id']}")
        print(f"  {Colors.MATRIX_GREEN}Username:{Colors.ENDC}        @{user['username'] or 'не указан'}")
        print(f"  {Colors.MATRIX_GREEN}Nickname:{Colors.ENDC}        {user['nickname'] or 'не указан'}")
        print(f"  {Colors.MATRIX_GREEN}Язык:{Colors.ENDC}            {user['lang'] or 'ru'}")
        print(f"  {Colors.MATRIX_GREEN}Регистрация:{Colors.ENDC}     {user['created_at'].strftime('%d.%m.%Y %H:%M') if user['created_at'] else 'N/A'}")

        # Подписка
        print(f"\n{Colors.MATRIX_BRIGHT}[ ПОДПИСКА ]{Colors.ENDC}")
        sub_name = user['sub_name'] or user['sub_name_en'] or 'Free'
        print(f"  {Colors.MATRIX_GREEN}Тип подписки:{Colors.ENDC}    {sub_name} (ID: {user['subscription_id'] or 1})")

        if user['subscription_expiry']:
            expiry_date = user['subscription_expiry']
            days_left = (expiry_date - datetime.now()).days
            if days_left > 0:
                status_color = Colors.MATRIX_BRIGHT if days_left > 7 else Colors.WARNING
                print(f"  {Colors.MATRIX_GREEN}Истекает:{Colors.ENDC}        {expiry_date.strftime('%d.%m.%Y %H:%M')} ({status_color}{days_left} дн.{Colors.ENDC})")
            else:
                print(f"  {Colors.MATRIX_GREEN}Истекает:{Colors.ENDC}        {expiry_date.strftime('%d.%m.%Y %H:%M')} ({Colors.FAIL}ИСТЕКЛА{Colors.ENDC})")
        else:
            print(f"  {Colors.MATRIX_GREEN}Истекает:{Colors.ENDC}        Бессрочно / Free")

        # Лимиты
        print(f"\n{Colors.MATRIX_BRIGHT}[ ЛИМИТЫ ]{Colors.ENDC}")
        print(f"  {Colors.MATRIX_GREEN}Beats осталось:{Colors.ENDC}  {user['beats_left']} / {user['sub_beats_limit'] or '~'}")
        print(f"  {Colors.MATRIX_GREEN}Loops осталось:{Colors.ENDC}  {user['loops_left']} / {user['sub_loops_limit'] or '~'}")

        # Статистика генераций
        if generations:
            print(f"\n{Colors.MATRIX_BRIGHT}[ СТАТИСТИКА ГЕНЕРАЦИЙ ]{Colors.ENDC}")
            print(f"  {Colors.MATRIX_GREEN}Beats сгенерировано:{Colors.ENDC}  {generations['beats_generated'] or 0}")
            print(f"  {Colors.MATRIX_GREEN}Loops сгенерировано:{Colors.ENDC}  {generations['loops_generated'] or 0}")

        # Статус
        print(f"\n{Colors.MATRIX_BRIGHT}[ СТАТУС ]{Colors.ENDC}")
        is_active = "Да" if user['is_active'] else "Нет"
        is_blocked = "ДА" if user['is_blocked'] else "Нет"
        print(f"  {Colors.MATRIX_GREEN}Активен:{Colors.ENDC}         {is_active}")
        if user['is_blocked']:
            print(f"  {Colors.FAIL}Заблокирован:{Colors.ENDC}    {is_blocked}")
            print(f"  {Colors.FAIL}Причина:{Colors.ENDC}          {user['blocked_reason'] or 'Не указана'}")
        else:
            print(f"  {Colors.MATRIX_GREEN}Заблокирован:{Colors.ENDC}    {is_blocked}")

        agreement = "Да" if user.get('agreement_accepted') else "Нет"
        print(f"  {Colors.MATRIX_GREEN}Согласие:{Colors.ENDC}        {agreement}")

        # Рефералы
        print(f"\n{Colors.MATRIX_BRIGHT}[ РЕФЕРАЛЫ ]{Colors.ENDC}")
        print(f"  {Colors.MATRIX_GREEN}Приглашено:{Colors.ENDC}      {referrals_count or 0} пользователей")
        print(f"  {Colors.MATRIX_GREEN}Оплатили:{Colors.ENDC}        {referrals_paid or 0} пользователей")

        if referrer:
            print(f"  {Colors.MATRIX_GREEN}Приглашён:{Colors.ENDC}       @{referrer['username'] or referrer['telegram_id']}")

        # История платежей
        print(f"\n{Colors.MATRIX_BRIGHT}[ ИСТОРИЯ ПЛАТЕЖЕЙ (последние 10) ]{Colors.ENDC}")
        if payments:
            print(f"  {'ID':<6} {'Сумма':<10} {'Подписка':<15} {'Статус':<12} {'Дата':<20}")
            print(f"  {'-'*65}")
            for p in payments:
                status_color = Colors.MATRIX_BRIGHT if p['status'] == 'completed' else (Colors.WARNING if p['status'] == 'pending' else Colors.FAIL)
                date = p['paid_at'] or p['created_at']
                date_str = date.strftime('%d.%m.%Y %H:%M') if date else 'N/A'
                print(f"  {p['id']:<6} {p['amount_rub'] or 0:<10} {(p['sub_name'] or '-')[:15]:<15} {status_color}{p['status']:<12}{Colors.ENDC} {date_str:<20}")
        else:
            print(f"  {Colors.MATRIX_DARK}Платежей не найдено{Colors.ENDC}")

        print(f"\n{Colors.MATRIX_GREEN}{'═'*60}{Colors.ENDC}")

    async def search_user(self):
        """Поиск пользователя"""
        query = input_styled("Поиск (ID/username/nickname): ")

        async with self.pool.acquire() as conn:
            users = await conn.fetch("""
                SELECT u.*, s.name_ru as sub_name
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id::text ILIKE $1
                   OR u.username ILIKE $1
                   OR u.nickname ILIKE $1
                LIMIT 10
            """, f"%{query}%")

            if not users:
                print_error("Пользователи не найдены")
                return

            for user in users:
                print(f"\n{'='*50}")
                print(f"ID: {user['id']} | Telegram ID: {user['telegram_id']}")
                print(f"Username: @{user['username'] or 'N/A'}")
                print(f"Nickname: {user['nickname'] or 'N/A'}")
                print(f"Подписка: {user['sub_name'] or 'Free'}")
                print(f"Истекает: {user['subscription_expiry'] or 'N/A'}")
                print(f"Лимиты: Beats={user['beats_left']}, Loops={user['loops_left']}")
                print(f"Заблокирован: {'Да' if user['is_blocked'] else 'Нет'}")
                print(f"Причина блокировки: {user['blocked_reason'] or 'N/A'}")
                print(f"Зарегистрирован: {user['created_at']}")

    # ==================== РЕДАКТИРОВАНИЕ ПОЛЬЗОВАТЕЛЯ ====================

    async def edit_user(self):
        """Полное редактирование пользователя"""
        print_header("✏️  РЕДАКТИРОВАНИЕ ПОЛЬЗОВАТЕЛЯ")

        query = input_styled("Введите Telegram ID или @username: ")

        async with self.pool.acquire() as conn:
            # Поиск пользователя
            if query.startswith('@'):
                user = await conn.fetchrow("""
                    SELECT u.*, s.name_ru as sub_name,
                           s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.username ILIKE $1
                """, query[1:])
            elif query.isdigit():
                user = await conn.fetchrow("""
                    SELECT u.*, s.name_ru as sub_name,
                           s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.telegram_id = $1
                """, int(query))
            else:
                user = await conn.fetchrow("""
                    SELECT u.*, s.name_ru as sub_name,
                           s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.username ILIKE $1 OR u.nickname ILIKE $1
                """, f"%{query}%")

            if not user:
                print_error("Пользователь не найден")
                return

            # Получаем список подписок
            subscriptions = await conn.fetch("""
                SELECT id, name_ru, price_ru, beats_limit, loops_limit, duration_days
                FROM subscriptions ORDER BY id
            """)

        # Показываем текущие данные пользователя
        while True:
            clear_screen()
            print(LOGO)
            print_header("✏️  РЕДАКТИРОВАНИЕ ПОЛЬЗОВАТЕЛЯ")

            print(f"\n{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
            print(f"{Colors.MATRIX_BRIGHT}📋 ТЕКУЩИЕ ДАННЫЕ{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
            print(f"  ID в БД:          {user['id']}")
            print(f"  Telegram ID:      {user['telegram_id']}")
            print(f"  Username:         @{user['username'] or 'N/A'}")
            print(f"  Nickname:         {user['nickname'] or 'N/A'}")
            print(f"  Язык:             {user['lang'] or 'ru'}")
            print(f"  Роль:             {user['role'] or 'user'}")
            print(f"  Подписка:         {user['sub_name'] or 'Free'} (ID: {user['subscription_id'] or 'N/A'})")
            print(f"  Срок подписки:    {user['subscription_expiry'] or 'Не установлен'}")
            print(f"  Лимит Beats:      {user['beats_left']} / {user.get('sub_beats_limit') or '∞'}")
            print(f"  Лимит Loops:      {user['loops_left']} / {user.get('sub_loops_limit') or '∞'}")
            print(f"  Заблокирован:     {'🚫 Да' if user['is_blocked'] else '✅ Нет'}")
            print(f"{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")

            print(f"\n{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}               ✏️  ЧТО РЕДАКТИРОВАТЬ?                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  👤 Username                                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  📝 Nickname                                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🌐 Язык (ru/en)                                   {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  👑 Роль (user/moderator/admin/super_admin)        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                  💰 ПОДПИСКА                              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  🔄 Изменить подписку                              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}6.{Colors.ENDC}  📅 Изменить срок действия подписки                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}7.{Colors.ENDC}  📊 Изменить лимиты (Beats/Loops)                  {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                  ⚡ СТАТУС                                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}8.{Colors.ENDC}  🚫 Заблокировать/Разблокировать                   {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите поле: ")

            try:
                if choice == '1':
                    # Редактирование username
                    new_value = input_styled(f"Новый username (текущий: @{user['username'] or 'N/A'}): ").lstrip('@').strip()
                    if new_value:
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET username = $1, updated_at = NOW() WHERE telegram_id = $2",
                                new_value, user['telegram_id']
                            )
                            user = dict(user)
                            user['username'] = new_value
                        print_success(f"Username обновлён: @{new_value}")
                    else:
                        print_warning("Значение не изменено")

                elif choice == '2':
                    # Редактирование nickname
                    new_value = input_styled(f"Новый nickname (текущий: {user['nickname'] or 'N/A'}): ").strip()
                    if new_value:
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET nickname = $1, updated_at = NOW() WHERE telegram_id = $2",
                                new_value, user['telegram_id']
                            )
                            user = dict(user)
                            user['nickname'] = new_value
                        print_success(f"Nickname обновлён: {new_value}")
                    else:
                        print_warning("Значение не изменено")

                elif choice == '3':
                    # Редактирование языка
                    new_value = input_styled(f"Новый язык (ru/en, текущий: {user['lang'] or 'ru'}): ").strip().lower()
                    if new_value in ['ru', 'en']:
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET lang = $1, updated_at = NOW() WHERE telegram_id = $2",
                                new_value, user['telegram_id']
                            )
                            user = dict(user)
                            user['lang'] = new_value
                        print_success(f"Язык обновлён: {new_value}")
                    else:
                        print_error("Допустимые значения: ru, en")

                elif choice == '4':
                    # Редактирование роли
                    print(f"\n{Colors.MATRIX_GREEN}Доступные роли:{Colors.ENDC}")
                    print("  1. user - обычный пользователь")
                    print("  2. moderator - модератор")
                    print("  3. admin - администратор")
                    print("  4. super_admin - суперадминистратор")
                    role_choice = input_styled(f"Выберите роль (1-4, текущая: {user['role'] or 'user'}): ")
                    role_map = {'1': 'user', '2': 'moderator', '3': 'admin', '4': 'super_admin'}
                    if role_choice in role_map:
                        new_role = role_map[role_choice]
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET role = $1, updated_at = NOW() WHERE telegram_id = $2",
                                new_role, user['telegram_id']
                            )
                            user = dict(user)
                            user['role'] = new_role
                        print_success(f"Роль обновлена: {new_role}")
                    else:
                        print_error("Неверный выбор")

                elif choice == '5':
                    # Изменение подписки
                    print(f"\n{Colors.MATRIX_GREEN}Доступные подписки:{Colors.ENDC}")
                    for sub in subscriptions:
                        print(f"  {sub['id']}. {sub['name_ru']} - {sub['price_ru']}₽ (B:{sub['beats_limit']}, L:{sub['loops_limit']}, {sub['duration_days']} дней)")

                    sub_id_input = input_styled(f"ID подписки (текущая ID: {user['subscription_id'] or 'N/A'}): ")
                    if sub_id_input.isdigit():
                        new_sub_id = int(sub_id_input)
                        sub_data = next((s for s in subscriptions if s['id'] == new_sub_id), None)
                        if sub_data:
                            # Спрашиваем про срок действия
                            days_input = input_styled(f"Количество дней ({sub_data['duration_days']} по умолчанию, Enter = по умолчанию): ").strip()
                            if days_input and days_input.isdigit():
                                days = int(days_input)
                            else:
                                days = sub_data['duration_days'] or 30

                            expiry = datetime.now() + timedelta(days=days)

                            async with self.pool.acquire() as conn:
                                # 1. Обновляем таблицу users
                                await conn.execute("""
                                    UPDATE users SET
                                        subscription_id = $1,
                                        subscription_expiry = $2,
                                        beats_left = $3,
                                        loops_left = $4,
                                        updated_at = NOW()
                                    WHERE telegram_id = $5
                                """, new_sub_id, expiry, sub_data['beats_limit'], sub_data['loops_limit'], user['telegram_id'])

                                # 2. Удаляем старые записи из user_subscriptions
                                await conn.execute("""
                                    DELETE FROM user_subscriptions WHERE user_id = $1
                                """, user['id'])

                                # 3. Создаём новую запись в user_subscriptions
                                await conn.execute("""
                                    INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, expires_at, created_at, updated_at)
                                    VALUES ($1, $2, 0, 0, $3, NOW(), NOW())
                                """, user['id'], new_sub_id, expiry)

                            print_success(f"Подписка обновлена: {sub_data['name_ru']} до {expiry.strftime('%d.%m.%Y %H:%M')}")

                            # Очищаем кэш подписок
                            print_info("\nОчистка кэша для применения изменений...")
                            restart = input_styled("Перезапустить бота для полной очистки кэша? (y/n): ")
                            self.clear_subscription_cache(restart_bot=(restart.lower() == 'y'))

                            # Обновляем локальные данные
                            user = dict(user)
                            user['subscription_id'] = new_sub_id
                            user['subscription_expiry'] = expiry
                            user['beats_left'] = sub_data['beats_limit']
                            user['loops_left'] = sub_data['loops_limit']
                            user['sub_name'] = sub_data['name_ru']
                        else:
                            print_error("Подписка с таким ID не найдена")
                    else:
                        print_warning("Значение не изменено")

                elif choice == '6':
                    await self.manage_wheel_crystals()
                elif choice == '7':
                    # Изменение срока действия подписки
                    print(f"\n{Colors.MATRIX_GREEN}Текущий срок: {user['subscription_expiry'] or 'Не установлен'}{Colors.ENDC}")
                    print("Форматы ввода:")
                    print("  +30  - добавить 30 дней к текущему сроку")
                    print("  -7   - убрать 7 дней")
                    print("  2025-12-31 - установить конкретную дату")
                    print("  clear - очистить срок действия")

                    new_value = input_styled("Новый срок: ").strip()
                    expiry_changed = False
                    new_expiry = None

                    if new_value.lower() == 'clear':
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET subscription_expiry = NULL, updated_at = NOW() WHERE telegram_id = $1",
                                user['telegram_id']
                            )
                            # Обновляем user_subscriptions
                            await conn.execute(
                                "UPDATE user_subscriptions SET expires_at = NULL, updated_at = NOW() WHERE user_id = $1",
                                user['id']
                            )
                            user = dict(user)
                            user['subscription_expiry'] = None
                        print_success("Срок действия очищен")
                        expiry_changed = True

                    elif new_value.startswith('+') or new_value.startswith('-'):
                        try:
                            days = int(new_value)
                            base_date = user['subscription_expiry'] or datetime.now()
                            new_expiry = base_date + timedelta(days=days)
                            async with self.pool.acquire() as conn:
                                await conn.execute(
                                    "UPDATE users SET subscription_expiry = $1, updated_at = NOW() WHERE telegram_id = $2",
                                    new_expiry, user['telegram_id']
                                )
                                # Обновляем user_subscriptions
                                await conn.execute(
                                    "UPDATE user_subscriptions SET expires_at = $1, updated_at = NOW() WHERE user_id = $2",
                                    new_expiry, user['id']
                                )
                                user = dict(user)
                                user['subscription_expiry'] = new_expiry
                            print_success(f"Срок обновлён: {new_expiry.strftime('%d.%m.%Y %H:%M')}")
                            expiry_changed = True
                        except ValueError:
                            print_error("Неверный формат")

                    elif new_value:
                        try:
                            new_expiry = datetime.strptime(new_value, '%Y-%m-%d')
                            async with self.pool.acquire() as conn:
                                await conn.execute(
                                    "UPDATE users SET subscription_expiry = $1, updated_at = NOW() WHERE telegram_id = $2",
                                    new_expiry, user['telegram_id']
                                )
                                # Обновляем user_subscriptions
                                await conn.execute(
                                    "UPDATE user_subscriptions SET expires_at = $1, updated_at = NOW() WHERE user_id = $2",
                                    new_expiry, user['id']
                                )
                                user = dict(user)
                                user['subscription_expiry'] = new_expiry
                            print_success(f"Срок установлен: {new_expiry.strftime('%d.%m.%Y')}")
                            expiry_changed = True
                        except ValueError:
                            print_error("Неверный формат даты (используйте YYYY-MM-DD)")

                    # Очищаем кэш если срок был изменён
                    if expiry_changed:
                        print_info("\nОчистка кэша для применения изменений...")
                        restart = input_styled("Перезапустить бота для полной очистки кэша? (y/n): ")
                        self.clear_subscription_cache(restart_bot=(restart.lower() == 'y'))

                elif choice == '7':
                    # Изменение лимитов
                    print(f"\n{Colors.MATRIX_GREEN}Текущие лимиты:{Colors.ENDC}")
                    print(f"  Beats: {user['beats_left']} / {user.get('sub_beats_limit') or '∞'}")
                    print(f"  Loops: {user['loops_left']} / {user.get('sub_loops_limit') or '∞'}")

                    beats_input = input_styled(f"Beats left (Enter = без изменений): ").strip()
                    loops_input = input_styled(f"Loops left (Enter = без изменений): ").strip()

                    updates = []
                    values = []
                    param_num = 1

                    if beats_input and beats_input.isdigit():
                        updates.append(f"beats_left = ${param_num}")
                        values.append(int(beats_input))
                        param_num += 1
                        user = dict(user)
                        user['beats_left'] = int(beats_input)

                    if loops_input and loops_input.isdigit():
                        updates.append(f"loops_left = ${param_num}")
                        values.append(int(loops_input))
                        param_num += 1
                        user = dict(user)
                        user['loops_left'] = int(loops_input)

                    if updates:
                        updates.append(f"updated_at = NOW()")
                        values.append(user['telegram_id'])
                        query = f"UPDATE users SET {', '.join(updates)} WHERE telegram_id = ${param_num}"
                        async with self.pool.acquire() as conn:
                            await conn.execute(query, *values)
                        print_success(f"Лимиты обновлены: Beats={user['beats_left']}, Loops={user['loops_left']}")
                    else:
                        print_warning("Лимиты не изменены")

                elif choice == '8':
                    # Блокировка/разблокировка
                    current = user['is_blocked']
                    if current:
                        # Разблокировка
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET is_blocked = FALSE, blocked_reason = NULL, updated_at = NOW() WHERE telegram_id = $1",
                                user['telegram_id']
                            )
                            user = dict(user)
                            user['is_blocked'] = False
                        print_success("Пользователь разблокирован")
                    else:
                        # Блокировка
                        reason = input_styled("Причина блокировки: ").strip()
                        async with self.pool.acquire() as conn:
                            await conn.execute(
                                "UPDATE users SET is_blocked = TRUE, blocked_reason = $1, updated_at = NOW() WHERE telegram_id = $2",
                                reason or None, user['telegram_id']
                            )
                            user = dict(user)
                            user['is_blocked'] = True
                        print_success(f"Пользователь заблокирован. Причина: {reason or 'не указана'}")

                elif choice == '0':
                    return

                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")

                # Обновляем данные пользователя после изменений
                async with self.pool.acquire() as conn:
                    user = await conn.fetchrow("""
                        SELECT u.*, s.name_ru as sub_name,
                               s.beats_limit as sub_beats_limit, s.loops_limit as sub_loops_limit
                        FROM users u
                        LEFT JOIN subscriptions s ON u.subscription_id = s.id
                        WHERE u.telegram_id = $1
                    """, user['telegram_id'])

            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    # ==================== РЕФЕРАЛЫ ПОЛЬЗОВАТЕЛЯ ====================

    async def show_user_referrals(self):
        """Просмотр рефералов пользователя"""
        print_header("🎁 РЕФЕРАЛЫ ПОЛЬЗОВАТЕЛЯ")

        query = input_styled("Введите Telegram ID или @username пользователя: ")

        async with self.pool.acquire() as conn:
            # Поиск пользователя
            if query.startswith('@'):
                user = await conn.fetchrow("""
                    SELECT id, telegram_id, username, nickname, referral_code, referred_by_user_id
                    FROM users WHERE username ILIKE $1
                """, query[1:])
            elif query.isdigit():
                user = await conn.fetchrow("""
                    SELECT id, telegram_id, username, nickname, referral_code, referred_by_user_id
                    FROM users WHERE telegram_id = $1
                """, int(query))
            else:
                user = await conn.fetchrow("""
                    SELECT id, telegram_id, username, nickname, referral_code, referred_by_user_id
                    FROM users WHERE username ILIKE $1 OR nickname ILIKE $1
                """, f"%{query}%")

            if not user:
                print_error("Пользователь не найден")
                return

            print(f"\n{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
            print(f"{Colors.MATRIX_BRIGHT}📋 ИНФОРМАЦИЯ О ПОЛЬЗОВАТЕЛЕ{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
            print(f"ID: {user['id']} | Telegram ID: {user['telegram_id']}")
            print(f"Username: @{user['username'] or 'N/A'}")
            print(f"Nickname: {user['nickname'] or 'N/A'}")
            print(f"Реферальный код: {user['referral_code'] or 'Не создан'}")

            # Кто пригласил этого пользователя
            if user['referred_by_user_id']:
                referrer = await conn.fetchrow("""
                    SELECT telegram_id, username, nickname
                    FROM users WHERE telegram_id = $1
                """, user['referred_by_user_id'])
                if referrer:
                    referrer_name = f"@{referrer['username']}" if referrer['username'] else referrer['nickname'] or str(referrer['telegram_id'])
                    print(f"\n{Colors.WARNING}👆 Приглашён пользователем: {referrer_name} (ID: {referrer['telegram_id']}){Colors.ENDC}")
            else:
                print(f"\n{Colors.MATRIX_DIM}👆 Не был приглашён (пришёл сам){Colors.ENDC}")

            # Статистика рефералов
            stats = await conn.fetchrow("""
                SELECT
                    COUNT(*) as total_referred,
                    COUNT(CASE WHEN used_referral_discount = true THEN 1 END) as paid_count
                FROM users
                WHERE referred_by_user_id = $1
            """, user['telegram_id'])

            # Получить награды
            rewards = await conn.fetchrow("""
                SELECT COUNT(*) as rewards_count
                FROM referral_rewards
                WHERE referrer_id = $1
            """, user['id'])

            print(f"\n{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
            print(f"{Colors.MATRIX_BRIGHT}📊 СТАТИСТИКА РЕФЕРАЛОВ{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
            print(f"👥 Всего приглашено: {stats['total_referred'] or 0}")
            print(f"💰 Оплатили подписку: {stats['paid_count'] or 0}")
            print(f"🎁 Получено наград: {rewards['rewards_count'] if rewards else 0}")

            # Список приглашённых
            referrals = await conn.fetch("""
                SELECT id, telegram_id, username, nickname, used_referral_discount, created_at
                FROM users
                WHERE referred_by_user_id = $1
                ORDER BY created_at DESC
                LIMIT 50
            """, user['telegram_id'])

            if referrals:
                print(f"\n{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
                print(f"{Colors.MATRIX_BRIGHT}👥 СПИСОК ПРИГЛАШЁННЫХ (до 50){Colors.ENDC}")
                print(f"{Colors.MATRIX_GREEN}{'='*60}{Colors.ENDC}")
                print(f"{'#':<4} {'Telegram ID':<15} {'Username':<20} {'Оплатил':<10} {'Дата':<12}")
                print("-" * 65)

                for i, ref in enumerate(referrals, 1):
                    username = f"@{ref['username']}" if ref['username'] else ref['nickname'] or 'N/A'
                    paid = "✅ Да" if ref['used_referral_discount'] else "❌ Нет"
                    date = ref['created_at'].strftime('%d.%m.%Y') if ref['created_at'] else 'N/A'
                    print(f"{i:<4} {ref['telegram_id']:<15} {username[:20]:<20} {paid:<10} {date:<12}")
            else:
                print(f"\n{Colors.MATRIX_DIM}Приглашённых пользователей нет{Colors.ENDC}")

    # ==================== 7. РЕЙТИНГ АРТИСТОВ/ПРОДЮСЕРОВ ====================

    async def show_artist_ratings(self):
        """Показать рейтинг артистов/продюсеров"""
        print_header("РЕЙТИНГ АРТИСТОВ/ПРОДЮСЕРОВ")

        print("1. Артисты")
        print("2. Продюсеры")
        print("3. Оба")
        choice = input_styled("Выберите: ")

        async with self.pool.acquire() as conn:
            if choice in ['1', '3']:
                print("\n--- АРТИСТЫ (Топ 30) ---")
                artists = await conn.fetch("""
                    SELECT id, name, category, rating, marker, required_subscription_level
                    FROM artists WHERE is_active = true
                    ORDER BY rating DESC LIMIT 30
                """)
                print(f"{'#':<4} {'Имя':<25} {'Категория':<10} {'Рейтинг':<10} {'Уровень':<8} {'Маркер':<6}")
                print("-" * 70)
                for i, a in enumerate(artists, 1):
                    print(f"{i:<4} {a['name'][:25]:<25} {a['category'] or '-':<10} {float(a['rating']):<10.2f} {a['required_subscription_level']:<8} {a['marker'] or '-':<6}")

            if choice in ['2', '3']:
                print("\n--- ПРОДЮСЕРЫ (Топ 30) ---")
                producers = await conn.fetch("""
                    SELECT id, name, rating, marker, required_subscription_level
                    FROM producers WHERE is_active = true
                    ORDER BY rating DESC LIMIT 30
                """)
                print(f"{'#':<4} {'Имя':<25} {'Рейтинг':<10} {'Уровень':<8} {'Маркер':<6}")
                print("-" * 60)
                for i, p in enumerate(producers, 1):
                    print(f"{i:<4} {p['name'][:25]:<25} {float(p['rating']):<10.2f} {p['required_subscription_level']:<8} {p['marker'] or '-':<6}")

    # ==================== УПРАВЛЕНИЕ УРОВНЯМИ ДОСТУПА ====================

    def _get_level_name(self, level: int) -> str:
        """Получить название уровня доступа"""
        level_names = {
            1: "🆓 Free (все пользователи)",
            2: "💎 PRO+ (PRO, Premium, Unlimited)",
            3: "👑 Premium+ (Premium, Unlimited)",
            4: "⭐ Unlimited Only"
        }
        return level_names.get(level, f"Уровень {level}")

    def _get_level_short(self, level: int) -> str:
        """Краткое название уровня"""
        level_short = {1: "Free", 2: "PRO+", 3: "Premium+", 4: "Unlimited"}
        return level_short.get(level, str(level))

    async def list_by_subscription_level(self):
        """Показать артистов/продюсеров по уровням доступа"""
        print_header("СПИСОК ПО УРОВНЯМ ДОСТУПА")

        print("1. Артисты")
        print("2. Продюсеры")
        print("3. Оба")
        choice = input_styled("Выберите: ")

        async with self.pool.acquire() as conn:
            if choice in ['1', '3']:
                print(f"\n{Colors.MATRIX_BRIGHT}═══ АРТИСТЫ ПО УРОВНЯМ ДОСТУПА ═══{Colors.ENDC}")

                for level in [1, 2, 3, 4]:
                    artists = await conn.fetch("""
                        SELECT id, name, category, marker
                        FROM artists
                        WHERE is_active = true AND required_subscription_level = $1
                        ORDER BY category, name
                    """, level)

                    level_name = self._get_level_name(level)
                    print(f"\n{Colors.WARNING}{level_name} ({len(artists)} артистов){Colors.ENDC}")

                    if artists:
                        print(f"  {'ID':<6} {'Имя':<30} {'Категория':<12} {'Маркер':<8}")
                        print(f"  {'-'*60}")
                        for a in artists:
                            marker = a['marker'] or '-'
                            cat = a['category'] or '-'
                            print(f"  {a['id']:<6} {a['name'][:30]:<30} {cat:<12} {marker:<8}")
                    else:
                        print(f"  {Colors.MATRIX_DARK}(нет артистов){Colors.ENDC}")

            if choice in ['2', '3']:
                print(f"\n{Colors.MATRIX_BRIGHT}═══ ПРОДЮСЕРЫ ПО УРОВНЯМ ДОСТУПА ═══{Colors.ENDC}")

                for level in [1, 2, 3, 4]:
                    producers = await conn.fetch("""
                        SELECT id, name, marker
                        FROM producers
                        WHERE is_active = true AND required_subscription_level = $1
                        ORDER BY name
                    """, level)

                    level_name = self._get_level_name(level)
                    print(f"\n{Colors.WARNING}{level_name} ({len(producers)} продюсеров){Colors.ENDC}")

                    if producers:
                        print(f"  {'ID':<6} {'Имя':<35} {'Маркер':<8}")
                        print(f"  {'-'*55}")
                        for p in producers:
                            marker = p['marker'] or '-'
                            print(f"  {p['id']:<6} {p['name'][:35]:<35} {marker:<8}")
                    else:
                        print(f"  {Colors.MATRIX_DARK}(нет продюсеров){Colors.ENDC}")

    async def change_subscription_level(self):
        """Изменить уровень доступа артиста/продюсера"""
        print_header("ИЗМЕНЕНИЕ УРОВНЯ ДОСТУПА")

        print("1. Артист")
        print("2. Продюсер")
        entity_type = input_styled("Выберите тип: ")

        if entity_type not in ['1', '2']:
            print_error("Неверный выбор")
            return

        table = "artists" if entity_type == '1' else "producers"
        type_name = "артиста" if entity_type == '1' else "продюсера"

        search = input_styled(f"Введите ID или имя {type_name}: ")

        async with self.pool.acquire() as conn:
            if search.isdigit():
                entity = await conn.fetchrow(f"""
                    SELECT id, name, required_subscription_level, is_active
                    FROM {table} WHERE id = $1
                """, int(search))
            else:
                entity = await conn.fetchrow(f"""
                    SELECT id, name, required_subscription_level, is_active
                    FROM {table} WHERE name ILIKE $1
                """, f"%{search}%")

            if not entity:
                print_error(f"{type_name.capitalize()} не найден")
                return

            current_level = entity['required_subscription_level']
            print(f"\n{Colors.MATRIX_BRIGHT}Найден: {entity['name']}{Colors.ENDC}")
            print(f"Текущий уровень: {self._get_level_name(current_level)}")
            print(f"Статус: {'✅ Активен' if entity['is_active'] else '❌ Неактивен'}")

            print(f"\n{Colors.WARNING}Выберите новый уровень доступа:{Colors.ENDC}")
            print("1. 🆓 Free (все пользователи)")
            print("2. 💎 PRO+ (PRO, Premium, Unlimited)")
            print("3. 👑 Premium+ (Premium, Unlimited)")
            print("4. ⭐ Unlimited Only")
            print("0. Отмена")

            new_level = input_styled("Новый уровень: ")

            if new_level == '0':
                print_info("Отменено")
                return

            if new_level not in ['1', '2', '3', '4']:
                print_error("Неверный уровень")
                return

            new_level = int(new_level)

            if new_level == current_level:
                print_warning("Уровень не изменился")
                return

            await conn.execute(f"""
                UPDATE {table}
                SET required_subscription_level = $1
                WHERE id = $2
            """, new_level, entity['id'])

            print_success(f"Уровень изменён!")
            print(f"  {entity['name']}: {self._get_level_short(current_level)} → {self._get_level_short(new_level)}")

    async def bulk_change_level(self):
        """Массовое изменение уровней доступа"""
        print_header("МАССОВОЕ ИЗМЕНЕНИЕ УРОВНЕЙ")

        print("1. Артисты по категории")
        print("2. Все артисты")
        print("3. Все продюсеры")
        print("4. Артисты с определённым маркером")
        print("5. Продюсеры с определённым маркером")
        choice = input_styled("Выберите: ")

        async with self.pool.acquire() as conn:
            if choice == '1':
                # Артисты по категории
                categories = await conn.fetch("""
                    SELECT DISTINCT category, COUNT(*) as cnt
                    FROM artists WHERE is_active = true
                    GROUP BY category ORDER BY category
                """)
                print(f"\n{Colors.MATRIX_BRIGHT}Категории артистов:{Colors.ENDC}")
                for c in categories:
                    print(f"  - {c['category'] or 'NULL'}: {c['cnt']} артистов")

                cat = input_styled("Введите категорию (UNDERGROUND/MAJOR/RU): ").strip().upper()
                if cat not in ['UNDERGROUND', 'MAJOR', 'RU']:
                    print_error("Неверная категория")
                    return

                count = await conn.fetchval("""
                    SELECT COUNT(*) FROM artists
                    WHERE is_active = true AND category = $1
                """, cat)
                print(f"\nБудет изменено: {count} артистов категории {cat}")

                table, where_clause, params = "artists", "category = $2", [cat]

            elif choice == '2':
                # Все артисты
                count = await conn.fetchval("SELECT COUNT(*) FROM artists WHERE is_active = true")
                print(f"\nБудет изменено: {count} артистов")
                table, where_clause, params = "artists", "1=1", []

            elif choice == '3':
                # Все продюсеры
                count = await conn.fetchval("SELECT COUNT(*) FROM producers WHERE is_active = true")
                print(f"\nБудет изменено: {count} продюсеров")
                table, where_clause, params = "producers", "1=1", []

            elif choice == '4':
                # Артисты с маркером
                markers = await conn.fetch("""
                    SELECT DISTINCT marker, COUNT(*) as cnt
                    FROM artists WHERE is_active = true AND marker IS NOT NULL
                    GROUP BY marker ORDER BY marker
                """)
                print(f"\n{Colors.MATRIX_BRIGHT}Маркеры артистов:{Colors.ENDC}")
                for m in markers:
                    print(f"  - {m['marker']}: {m['cnt']} артистов")

                marker = input_styled("Введите маркер (NEW/HOT/STAR/VIP): ").strip().upper()
                count = await conn.fetchval("""
                    SELECT COUNT(*) FROM artists
                    WHERE is_active = true AND marker = $1
                """, marker)
                print(f"\nБудет изменено: {count} артистов с маркером {marker}")
                table, where_clause, params = "artists", "marker = $2", [marker]

            elif choice == '5':
                # Продюсеры с маркером
                markers = await conn.fetch("""
                    SELECT DISTINCT marker, COUNT(*) as cnt
                    FROM producers WHERE is_active = true AND marker IS NOT NULL
                    GROUP BY marker ORDER BY marker
                """)
                print(f"\n{Colors.MATRIX_BRIGHT}Маркеры продюсеров:{Colors.ENDC}")
                for m in markers:
                    print(f"  - {m['marker']}: {m['cnt']} продюсеров")

                marker = input_styled("Введите маркер (NEW/HOT/STAR/VIP): ").strip().upper()
                count = await conn.fetchval("""
                    SELECT COUNT(*) FROM producers
                    WHERE is_active = true AND marker = $1
                """, marker)
                print(f"\nБудет изменено: {count} продюсеров с маркером {marker}")
                table, where_clause, params = "producers", "marker = $2", [marker]

            else:
                print_error("Неверный выбор")
                return

            if count == 0:
                print_warning("Нет записей для изменения")
                return

            print(f"\n{Colors.WARNING}Выберите новый уровень доступа:{Colors.ENDC}")
            print("1. 🆓 Free (все пользователи)")
            print("2. 💎 PRO+ (PRO, Premium, Unlimited)")
            print("3. 👑 Premium+ (Premium, Unlimited)")
            print("4. ⭐ Unlimited Only")
            print("0. Отмена")

            new_level = input_styled("Новый уровень: ")

            if new_level == '0':
                print_info("Отменено")
                return

            if new_level not in ['1', '2', '3', '4']:
                print_error("Неверный уровень")
                return

            new_level = int(new_level)

            confirm = input_styled(f"Подтвердить изменение {count} записей на уровень {self._get_level_short(new_level)}? (да/нет): ")
            if confirm.lower() != 'да':
                print_info("Отменено")
                return

            # Выполняем массовое обновление
            if params:
                query = f"""
                    UPDATE {table}
                    SET required_subscription_level = $1
                    WHERE is_active = true AND {where_clause}
                """
                await conn.execute(query, new_level, *params)
            else:
                query = f"""
                    UPDATE {table}
                    SET required_subscription_level = $1
                    WHERE is_active = true
                """
                await conn.execute(query, new_level)

            print_success(f"Уровень доступа изменён для {count} записей!")
            print(f"  Новый уровень: {self._get_level_name(new_level)}")

    # ==================== 8. ДОБАВЛЕНИЕ ПАРТНЕРОВ ====================

    async def add_partner(self):
        """Добавление пользователя в партнеры"""
        print_header("ДОБАВЛЕНИЕ ПАРТНЕРА")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)

            if not user:
                print_error("Пользователь не найден")
                return

            print_info(f"Пользователь: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")

            # Ввод промокода партнера
            import secrets
            partner_code = input_styled("Промокод партнера (Enter для авто-генерации): ").strip().upper()

            if not partner_code:
                partner_code = f"P{user['telegram_id']}_{secrets.token_hex(3).upper()}"
                print_info(f"Сгенерирован код: {partner_code}")
            else:
                # Проверяем уникальность кода
                code_exists = await conn.fetchval(
                    "SELECT id FROM partner_promocodes WHERE code = $1", partner_code
                )
                if code_exists:
                    print_error(f"Промокод '{partner_code}' уже существует!")
                    return

            discount = input_styled("Скидка для клиентов партнера в % (по умолчанию 10): ")
            discount = int(discount) if discount.isdigit() else 10

            split = input_styled("Доля партнера от продаж в % (по умолчанию 20): ")
            split = int(split) if split.isdigit() else 20

            # Проверяем существование партнерского промокода (активного)
            existing = await conn.fetchrow(
                "SELECT id, is_active, code FROM partner_promocodes WHERE partner_id = $1",
                user['id']
            )

            if existing:
                if existing['is_active']:
                    print_warning("Пользователь уже является активным партнером!")
                    update = input_styled("Обновить данные? (y/n): ")
                    if update.lower() != 'y':
                        return
                else:
                    print_info(f"Найден деактивированный промокод: {existing['code']}")
                    reactivate = input_styled("Реактивировать партнера? (y/n): ")
                    if reactivate.lower() != 'y':
                        return

                await conn.execute("""
                    UPDATE partner_promocodes
                    SET discount_percent = $1, code = $2, is_active = true
                    WHERE partner_id = $3
                """, discount, partner_code, user['id'])

                # Не меняем роль если пользователь модератор/админ
                current_role = user.get('role', 'user')
                if current_role in ['moderator', 'admin', 'super_admin']:
                    await conn.execute("""
                        UPDATE users SET partner_payment_split = $1 WHERE id = $2
                    """, split, user['id'])
                    print_info(f"Роль '{current_role}' сохранена")
                else:
                    await conn.execute("""
                        UPDATE users SET partner_payment_split = $1, role = 'partner' WHERE id = $2
                    """, split, user['id'])
            else:
                await conn.execute("""
                    INSERT INTO partner_promocodes (partner_id, code, discount_percent, is_active, created_at)
                    VALUES ($1, $2, $3, true, NOW())
                """, user['id'], partner_code, discount)

                # Не меняем роль если пользователь модератор/админ
                current_role = user.get('role', 'user') if user else 'user'
                if current_role in ['moderator', 'admin', 'super_admin']:
                    await conn.execute("""
                        UPDATE users SET partner_payment_split = $1 WHERE id = $2
                    """, split, user['id'])
                    print_info(f"Роль '{current_role}' сохранена")
                else:
                    await conn.execute("""
                        UPDATE users SET partner_payment_split = $1, role = 'partner' WHERE id = $2
                    """, split, user['id'])

            print_success(f"Партнер добавлен!")
            print_info(f"Промокод партнера: {partner_code}")
            print_info(f"Скидка для клиентов: {discount}%")
            print_info(f"Доля партнера: {split}%")

    async def delete_partner(self):
        """Удаление партнера"""
        print_header("УДАЛЕНИЕ ПАРТНЕРА")

        async with self.pool.acquire() as conn:
            # Показываем всех партнеров
            partners = await conn.fetch("""
                SELECT u.id, u.telegram_id, u.username, u.nickname,
                       u.partner_payment_split, pp.code, pp.discount_percent
                FROM users u
                JOIN partner_promocodes pp ON u.id = pp.partner_id
                WHERE pp.is_active = true
                ORDER BY u.username
            """)

            if not partners:
                print_warning("Нет активных партнеров")
                return

            print(f"\n{'ID':<6} {'TG ID':<12} {'Username':<18} {'Промокод':<20} {'Скидка %':<10} {'Доля %':<8}")
            print("-" * 80)

            for p in partners:
                username = f"@{p['username']}" if p['username'] else p['nickname'] or '-'
                print(f"{p['id']:<6} {p['telegram_id']:<12} {username[:18]:<18} {p['code']:<20} {p['discount_percent']:<10} {p['partner_payment_split'] or 0:<8}")

            user_input = input_styled("\nВведите Telegram ID или username партнера для удаления: ")

            if user_input.isdigit():
                user = await conn.fetchrow(
                    "SELECT u.*, pp.id as pp_id FROM users u JOIN partner_promocodes pp ON u.id = pp.partner_id WHERE u.telegram_id = $1 AND pp.is_active = true",
                    int(user_input)
                )
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow(
                    "SELECT u.*, pp.id as pp_id FROM users u JOIN partner_promocodes pp ON u.id = pp.partner_id WHERE u.username ILIKE $1 AND pp.is_active = true",
                    username
                )

            if not user:
                print_error("Партнер не найден")
                return

            print_info(f"Партнер: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")
            print_warning("Это действие деактивирует партнерский промокод!")

            confirm = input_styled("Введите 'да' для подтверждения: ")

            if confirm.lower() == 'да':
                # Деактивируем промокод
                await conn.execute("UPDATE partner_promocodes SET is_active = false WHERE partner_id = $1", user['id'])
                # Убираем роль партнера
                await conn.execute("UPDATE users SET role = 'user', partner_payment_split = NULL WHERE id = $1", user['id'])

                print_success(f"Партнер @{user['username'] or user['telegram_id']} удален!")
            else:
                print_info("Удаление отменено")

    # ==================== 9. БЛОКИРОВКА ПОЛЬЗОВАТЕЛЕЙ ====================

    async def block_user(self):
        """Блокировка пользователя"""
        print_header("БЛОКИРОВКА ПОЛЬЗОВАТЕЛЯ")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)

            if not user:
                print_error("Пользователь не найден")
                return

            print_info(f"Пользователь: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")
            print_info(f"Текущий статус: {'Заблокирован' if user['is_blocked'] else 'Активен'}")

            if user['is_blocked']:
                action = input_styled("Разблокировать? (y/n): ")
                if action.lower() == 'y':
                    await conn.execute("""
                        UPDATE users SET is_blocked = false, blocked_reason = NULL WHERE id = $1
                    """, user['id'])
                    print_success("Пользователь разблокирован!")
            else:
                reason = input_styled("Причина блокировки: ")
                confirm = input_styled("Подтвердите блокировку (y/n): ")

                if confirm.lower() == 'y':
                    await conn.execute("""
                        UPDATE users SET is_blocked = true, blocked_reason = $1 WHERE id = $2
                    """, reason or "Заблокирован администратором", user['id'])
                    print_success("Пользователь заблокирован!")

    # ==================== 10. УДАЛЕНИЕ ПОЛЬЗОВАТЕЛЕЙ ====================

    async def delete_user(self):
        """Удаление пользователя"""
        print_header("УДАЛЕНИЕ ПОЛЬЗОВАТЕЛЯ")
        print_warning("ВНИМАНИЕ! Это действие необратимо!")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)

            if not user:
                print_error("Пользователь не найден")
                return

            print_info(f"Пользователь: @{user['username'] or 'N/A'} (ID: {user['telegram_id']})")
            print_info(f"Зарегистрирован: {user['created_at']}")

            confirm = input_styled(f"Введите 'DELETE {user['telegram_id']}' для подтверждения: ")

            if confirm == f"DELETE {user['telegram_id']}":
                # Удаляем связанные данные
                await conn.execute("DELETE FROM user_subscriptions WHERE user_id = $1", user['id'])
                await conn.execute("DELETE FROM favorite_artists WHERE user_id = $1", user['id'])
                await conn.execute("DELETE FROM favorite_producers WHERE user_id = $1", user['id'])
                await conn.execute("DELETE FROM user_files WHERE user_id = $1", user['id'])
                await conn.execute("DELETE FROM payments WHERE user_id = $1", user['id'])
                await conn.execute("DELETE FROM used_promocodes WHERE user_id = $1", user['id'])
                await conn.execute("DELETE FROM users WHERE id = $1", user['id'])

                print_success("Пользователь и все связанные данные удалены!")
            else:
                print_info("Удаление отменено")

    # ==================== РАССЫЛКА СООБЩЕНИЙ ====================

    async def send_telegram_message(self, chat_id: int, text: str) -> bool:
        """Отправка сообщения через Telegram API"""
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }
        try:
            # TIMEOUT FIX #9: Add timeout to prevent hanging requests
            timeout = aiohttp.ClientTimeout(total=30)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=payload) as resp:
                    return resp.status == 200
        except Exception:
            return False

    async def broadcast_message(self):
        """Рассылка сообщений пользователям"""
        print_header("РАССЫЛКА СООБЩЕНИЙ")

        if not self.bot_token:
            print_error("BOT_TOKEN не найден в .env!")
            return

        print(f"{Colors.MATRIX_GREEN}Выберите тип рассылки:{Colors.ENDC}")
        print(f"  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC} Отправить одному пользователю")
        print(f"  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC} Отправить всем пользователям")
        print(f"  {Colors.MATRIX_BRIGHT}0.{Colors.ENDC} Назад")

        choice = input_styled("Выбор: ")

        if choice == '0':
            return

        elif choice == '1':
            # Одному пользователю
            telegram_id = input_styled("Введите Telegram ID пользователя: ")
            try:
                telegram_id = int(telegram_id)
            except ValueError:
                print_error("Неверный формат ID")
                return

            print_info("Введите текст сообщения (поддерживается HTML):")
            print_info("(для завершения введите пустую строку)")
            lines = []
            while True:
                line = input()
                if line == '':
                    break
                lines.append(line)

            message = '\n'.join(lines)
            if not message:
                print_error("Сообщение пустое!")
                return

            print_info(f"Отправка сообщения пользователю {telegram_id}...")
            if await self.send_telegram_message(telegram_id, message):
                print_success("Сообщение отправлено!")
            else:
                print_error("Ошибка отправки сообщения")

        elif choice == '2':
            # Всем пользователям
            async with self.pool.acquire() as conn:
                users = await conn.fetch("SELECT telegram_id, username FROM users WHERE is_blocked = false")

            print_info(f"Найдено {len(users)} активных пользователей")

            print_info("Введите текст сообщения (поддерживается HTML):")
            print_info("(для завершения введите пустую строку)")
            lines = []
            while True:
                line = input()
                if line == '':
                    break
                lines.append(line)

            message = '\n'.join(lines)
            if not message:
                print_error("Сообщение пустое!")
                return

            confirm = input_styled(f"Отправить сообщение {len(users)} пользователям? (да/нет): ")
            if confirm.lower() != 'да':
                print_info("Рассылка отменена")
                return

            print_info("Начинаю рассылку...")
            success = 0
            failed = 0

            for user in users:
                if await self.send_telegram_message(user['telegram_id'], message):
                    success += 1
                else:
                    failed += 1
                # Задержка чтобы не превысить лимиты Telegram
                await asyncio.sleep(0.05)

            print_success(f"Рассылка завершена: {success} успешно, {failed} ошибок")

    # ==================== ПОДМЕНЮ ====================

    async def subscriptions_menu(self):
        """Подменю: Подписки и монетизация"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}            ПОДПИСКИ И МОНЕТИЗАЦИЯ                         {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  💵 Редактирование цен подписок                    {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  ✏️  Редактирование описания подписок               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  📊 Редактирование лимитов подписок                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🎟️  Создание промокодов                           {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  📋 Просмотр промокодов                            {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}6.{Colors.ENDC}  🎁 Выдача подписки пользователю                   {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}7.{Colors.ENDC}  💎 Начисление кристаллов                           {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.edit_subscription_price()
                elif choice == '2':
                    await self.edit_subscription_description()
                elif choice == '3':
                    await self.edit_subscription_limits()
                elif choice == '4':
                    await self.create_promocode()
                elif choice == '5':
                    await self.show_promocodes()
                elif choice == '6':
                    await self.grant_subscription()
                elif choice == '7':
                    await self.manage_wheel_crystals()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def users_menu(self):
        """Подменю: Управление пользователями"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}            УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ                      {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  👥 Просмотр пользователей                         {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  ✏️  Редактирование пользователя                    {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🔄 Сброс лимитов пользователя                     {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🚫 Блокировка/Разблокировка пользователя          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  🗑️  Удаление пользователя                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}6.{Colors.ENDC}  📋 Логи активности пользователя                   {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}7.{Colors.ENDC}  ➕ Добавить пользователя                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}8.{Colors.ENDC}  🎁 Просмотр рефералов пользователя                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}9.{Colors.ENDC}  📊 Просмотр пользователей по подпискам            {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}10.{Colors.ENDC} 👤 Просмотр информации о пользователе             {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}11.{Colors.ENDC} 🔄 Сброс лимитов ВСЕХ пользователей               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.show_users()
                elif choice == '2':
                    await self.edit_user()
                elif choice == '3':
                    await self.reset_user_limits()
                elif choice == '4':
                    await self.block_user()
                elif choice == '5':
                    await self.delete_user()
                elif choice == '6':
                    await self.manage_wheel_crystals()
                elif choice == '7':
                    await self.show_user_activity_logs()
                elif choice == '7':
                    await self.add_user()
                elif choice == '8':
                    await self.show_user_referrals()
                elif choice == '9':
                    await self.view_users_by_subscription()
                elif choice == '10':
                    await self.view_user_info()
                elif choice == '11':
                    await self.reset_all_users_limits()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def artists_menu(self):
        """Подменю: Артисты и продюсеры"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}             АРТИСТЫ И ПРОДЮСЕРЫ                           {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  ➕ Добавление артиста/продюсера                   {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  🗑️  Удаление артиста/продюсера                     {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🏷️  Редактирование маркеров (NEW/HOT/STAR/VIP)     {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  ⭐ Рейтинг артистов/продюсеров                    {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}8.{Colors.ENDC}  ✏️  Редактировать референс / кол-во людей         {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}         🔐 УПРАВЛЕНИЕ УРОВНЯМИ ДОСТУПА                    {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  📋 Список по уровням доступа                      {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}6.{Colors.ENDC}  🔧 Изменить уровень доступа                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}7.{Colors.ENDC}  📦 Массовое изменение уровней                     {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.add_artist_or_producer()
                elif choice == '2':
                    await self.delete_artist_or_producer()
                elif choice == '3':
                    await self.edit_artist_marker()
                elif choice == '4':
                    await self.show_artist_ratings()
                elif choice == '5':
                    await self.list_by_subscription_level()
                elif choice == '6':
                    await self.manage_wheel_crystals()
                elif choice == '7':
                    await self.change_subscription_level()
                elif choice == '7':
                    await self.bulk_change_level()
                elif choice == '8':
                    await self.edit_artist_or_producer_details()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def edit_partner(self):
        """Редактирование партнера"""
        print_header("РЕДАКТИРОВАНИЕ ПАРТНЕРА")

        async with self.pool.acquire() as conn:
            # Показываем всех партнеров
            partners = await conn.fetch("""
                SELECT u.id, u.telegram_id, u.username, u.nickname,
                       u.partner_payment_split, pp.id as pp_id, pp.code, pp.discount_percent
                FROM users u
                JOIN partner_promocodes pp ON u.id = pp.partner_id
                WHERE pp.is_active = true
                ORDER BY u.username
            """)

            if not partners:
                print_warning("Нет активных партнеров")
                return

            print(f"\n{'ID':<6} {'TG ID':<12} {'Username':<18} {'Промокод':<20} {'Скидка %':<10} {'Доля %':<8}")
            print("-" * 80)

            for p in partners:
                username = f"@{p['username']}" if p['username'] else p['nickname'] or '-'
                print(f"{p['id']:<6} {p['telegram_id']:<12} {username[:18]:<18} {p['code']:<20} {p['discount_percent']:<10} {p['partner_payment_split'] or 0:<8}")

            user_input = input_styled("\nВведите Telegram ID или username партнера: ")

            if user_input.isdigit():
                partner = await conn.fetchrow("""
                    SELECT u.*, pp.id as pp_id, pp.code, pp.discount_percent
                    FROM users u
                    JOIN partner_promocodes pp ON u.id = pp.partner_id
                    WHERE u.telegram_id = $1 AND pp.is_active = true
                """, int(user_input))
            else:
                username = user_input.lstrip('@')
                partner = await conn.fetchrow("""
                    SELECT u.*, pp.id as pp_id, pp.code, pp.discount_percent
                    FROM users u
                    JOIN partner_promocodes pp ON u.id = pp.partner_id
                    WHERE u.username ILIKE $1 AND pp.is_active = true
                """, username)

            if not partner:
                print_error("Партнер не найден")
                return

            print_info(f"\nПартнер: @{partner['username'] or 'N/A'} (ID: {partner['telegram_id']})")
            print_info(f"Текущий промокод: {partner['code']}")
            print_info(f"Текущая скидка: {partner['discount_percent']}%")
            print_info(f"Текущая доля: {partner['partner_payment_split'] or 0}%")

            print(f"\n{Colors.MATRIX_BRIGHT}Что редактировать?{Colors.ENDC}")
            print("1. Промокод")
            print("2. Скидка для клиентов")
            print("3. Доля партнера от продаж")
            print("4. Всё сразу")
            print("0. Отмена")

            edit_choice = input_styled("\nВыбор: ")

            if edit_choice == '0':
                return

            new_code = partner['code']
            new_discount = partner['discount_percent']
            new_split = partner['partner_payment_split']

            if edit_choice in ['1', '4']:
                code_input = input_styled(f"Новый промокод (текущий: {partner['code']}): ").strip().upper()
                if code_input:
                    # Проверяем уникальность
                    exists = await conn.fetchval(
                        "SELECT id FROM partner_promocodes WHERE code = $1 AND id != $2",
                        code_input, partner['pp_id']
                    )
                    if exists:
                        print_error(f"Промокод '{code_input}' уже существует!")
                        return
                    new_code = code_input

            if edit_choice in ['2', '4']:
                discount_input = input_styled(f"Скидка для клиентов % (текущая: {partner['discount_percent']}): ")
                if discount_input.isdigit():
                    new_discount = int(discount_input)

            if edit_choice in ['3', '4']:
                split_input = input_styled(f"Доля партнера % (текущая: {partner['partner_payment_split'] or 0}): ")
                if split_input.isdigit():
                    new_split = int(split_input)

            # Применяем изменения
            await conn.execute("""
                UPDATE partner_promocodes
                SET code = $1, discount_percent = $2
                WHERE id = $3
            """, new_code, new_discount, partner['pp_id'])

            await conn.execute("""
                UPDATE users
                SET partner_payment_split = $1
                WHERE id = $2
            """, new_split, partner['id'])

            print_success("Данные партнера обновлены!")
            print_info(f"Промокод: {new_code}")
            print_info(f"Скидка: {new_discount}%")
            print_info(f"Доля: {new_split}%")

    async def partners_menu(self):
        """Подменю: Партнеры"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                     ПАРТНЕРЫ                              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  ➕ Добавление партнера                            {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  ✏️  Редактирование партнера                        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🗑️  Удаление партнера                              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.add_partner()
                elif choice == '2':
                    await self.edit_partner()
                elif choice == '3':
                    await self.delete_partner()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    # ==================== 11. МОДЕРАТОРЫ ====================

    async def view_moderators(self):
        """Просмотр всех модераторов и админов"""
        print_header("МОДЕРАТОРЫ И АДМИНИСТРАТОРЫ")

        async with self.pool.acquire() as conn:
            admins = await conn.fetch("""
                SELECT ar.id, ar.telegram_id, ar.username, ar.nickname, ar.role,
                       ar.is_active, ar.added_at,
                       u.username as added_by_username
                FROM admin_roles ar
                LEFT JOIN users u ON ar.added_by = u.id
                ORDER BY ar.role DESC, ar.added_at DESC
            """)

            if not admins:
                print_warning("Нет модераторов/администраторов")
                return

            role_icons = {
                'super_admin': '👑',
                'admin': '🔴',
                'moderator': '🟡'
            }

            print(f"\n{'ID':<5} {'TG ID':<12} {'Username':<18} {'Роль':<15} {'Активен':<10} {'Добавлен':<12}")
            print("-" * 85)

            for a in admins:
                username = f"@{a['username']}" if a['username'] else a['nickname'] or '-'
                role_icon = role_icons.get(a['role'], '⚪')
                role_text = f"{role_icon} {a['role']}"
                active = "✅" if a['is_active'] else "❌"
                added = a['added_at'].strftime('%d.%m.%Y') if a['added_at'] else '-'
                print(f"{a['id']:<5} {a['telegram_id']:<12} {username[:18]:<18} {role_text:<15} {active:<10} {added:<12}")

            print(f"\nВсего: {len(admins)}")

    async def add_moderator(self):
        """Добавление модератора"""
        print_header("ДОБАВЛЕНИЕ МОДЕРАТОРА/АДМИНА")

        user_input = input_styled("Telegram ID или username пользователя: ")

        async with self.pool.acquire() as conn:
            # Ищем пользователя
            if user_input.isdigit():
                user = await conn.fetchrow("SELECT * FROM users WHERE telegram_id = $1", int(user_input))
                telegram_id = int(user_input)
            else:
                username = user_input.lstrip('@')
                user = await conn.fetchrow("SELECT * FROM users WHERE username ILIKE $1", username)
                if user:
                    telegram_id = user['telegram_id']
                else:
                    print_error("Пользователь не найден в базе")
                    create_anyway = input_styled("Создать запись без пользователя? (y/n): ")
                    if create_anyway.lower() != 'y':
                        return
                    telegram_id = int(input_styled("Введите Telegram ID: "))

            # Проверяем существование
            existing = await conn.fetchrow(
                "SELECT * FROM admin_roles WHERE telegram_id = $1", telegram_id
            )

            if existing:
                print_warning(f"Пользователь уже в admin_roles с ролью: {existing['role']}")
                update = input_styled("Обновить роль? (y/n): ")
                if update.lower() != 'y':
                    return

            if user:
                print_info(f"Пользователь: @{user['username'] or 'N/A'} ({user['nickname'] or 'N/A'})")

            print(f"\n{Colors.MATRIX_BRIGHT}Выберите роль:{Colors.ENDC}")
            print("1. 🟡 Модератор (moderator)")
            print("2. 🔴 Администратор (admin)")
            print("3. 👑 Супер-админ (super_admin)")

            role_choice = input_styled("\nВыбор (1-3): ")
            role_map = {'1': 'moderator', '2': 'admin', '3': 'super_admin'}
            role = role_map.get(role_choice)

            if not role:
                print_error("Неверный выбор роли")
                return

            nickname = input_styled(f"Никнейм (Enter для '{user['nickname'] if user else 'Admin'}'): ").strip()
            if not nickname:
                nickname = user['nickname'] if user else 'Admin'

            if existing:
                await conn.execute("""
                    UPDATE admin_roles SET role = $1, nickname = $2, is_active = true
                    WHERE telegram_id = $3
                """, role, nickname, telegram_id)
                print_success(f"Роль обновлена на {role}!")
            else:
                await conn.execute("""
                    INSERT INTO admin_roles (telegram_id, username, nickname, role, is_active, added_at)
                    VALUES ($1, $2, $3, $4, true, NOW())
                """, telegram_id, user['username'] if user else None, nickname, role)
                print_success(f"Добавлен {role}: {nickname} (ID: {telegram_id})")

            # Также обновляем роль в таблице users
            if user:
                await conn.execute("UPDATE users SET role = $1 WHERE telegram_id = $2", role, telegram_id)
                print_info("Роль в таблице users также обновлена")

    async def remove_moderator(self):
        """Удаление модератора"""
        print_header("УДАЛЕНИЕ МОДЕРАТОРА/АДМИНА")

        async with self.pool.acquire() as conn:
            # Показываем список
            admins = await conn.fetch("""
                SELECT id, telegram_id, username, nickname, role, is_active
                FROM admin_roles
                WHERE is_active = true
                ORDER BY role DESC
            """)

            if not admins:
                print_warning("Нет активных модераторов/админов")
                return

            print(f"\n{'ID':<5} {'TG ID':<12} {'Username':<18} {'Никнейм':<15} {'Роль':<12}")
            print("-" * 70)

            for a in admins:
                username = f"@{a['username']}" if a['username'] else '-'
                print(f"{a['id']:<5} {a['telegram_id']:<12} {username:<18} {a['nickname']:<15} {a['role']:<12}")

            user_input = input_styled("\nВведите Telegram ID или username для удаления: ")

            if user_input.isdigit():
                admin = await conn.fetchrow(
                    "SELECT * FROM admin_roles WHERE telegram_id = $1 AND is_active = true",
                    int(user_input)
                )
            else:
                username = user_input.lstrip('@')
                admin = await conn.fetchrow(
                    "SELECT * FROM admin_roles WHERE username ILIKE $1 AND is_active = true",
                    username
                )

            if not admin:
                print_error("Модератор/админ не найден")
                return

            print_info(f"Найден: {admin['nickname']} (@{admin['username'] or 'N/A'})")
            print_info(f"Роль: {admin['role']}")
            print_warning("Это действие деактивирует права модератора!")

            confirm = input_styled("Введите 'да' для подтверждения: ")
            if confirm.lower() == 'да':
                await conn.execute(
                    "UPDATE admin_roles SET is_active = false WHERE id = $1",
                    admin['id']
                )
                # Возвращаем роль user в таблице users
                await conn.execute(
                    "UPDATE users SET role = 'user' WHERE telegram_id = $1",
                    admin['telegram_id']
                )
                print_success(f"Модератор {admin['nickname']} удалён!")
            else:
                print_info("Удаление отменено")

    async def moderators_menu(self):
        """Подменю: Модераторы"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                    МОДЕРАТОРЫ                             {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  📋 Список модераторов/админов                     {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  ➕ Добавить модератора/админа                     {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🗑️  Удалить модератора/админа                      {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.view_moderators()
                elif choice == '2':
                    await self.add_moderator()
                elif choice == '3':
                    await self.remove_moderator()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def broadcast_menu(self):
        """Подменю: Рассылка"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                     РАССЫЛКА                              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  📨 Рассылка сообщений                             {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.broadcast_message()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    # ==================== 12. ПРОМОКОДЫ ====================

    async def view_promocodes(self):
        """Просмотр всех промокодов"""
        print_header("ВСЕ ПРОМОКОДЫ")

        async with self.pool.acquire() as conn:
            # Обычные промокоды
            promocodes = await conn.fetch("""
                SELECT id, code, discount_percent, max_uses, current_uses,
                       is_active, expires_at, created_at
                FROM promocodes
                ORDER BY created_at DESC
            """)

            # Партнерские промокоды
            partner_promocodes = await conn.fetch("""
                SELECT pp.id, pp.code, pp.discount_percent, pp.max_uses, pp.current_uses,
                       pp.is_active, pp.expires_at, pp.created_at,
                       u.username, u.telegram_id, u.nickname
                FROM partner_promocodes pp
                JOIN users u ON pp.partner_id = u.id
                ORDER BY pp.created_at DESC
            """)

            if not promocodes and not partner_promocodes:
                print_warning("Промокоды не найдены")
                return

            print(f"\n{'ID':<5} {'Код':<20} {'Скидка %':<10} {'Исп.':<12} {'Активен':<10} {'Тип/Партнер':<25}")
            print("-" * 95)

            # Выводим обычные промокоды
            for p in promocodes:
                uses = f"{p['current_uses'] or 0}/{p['max_uses'] or '∞'}"
                active = "✅" if p['is_active'] else "❌"
                print(f"{p['id']:<5} {p['code']:<20} {p['discount_percent']:<10} {uses:<12} {active:<10} {'Обычный':<25}")

            # Выводим партнерские промокоды
            for p in partner_promocodes:
                uses = f"{p['current_uses'] or 0}/{p['max_uses'] or '∞'}"
                active = "✅" if p['is_active'] else "❌"
                partner_name = f"@{p['username']}" if p['username'] else p['nickname'] or str(p['telegram_id'])
                partner_info = f"🤝 {partner_name[:20]}"
                print(f"{p['id']:<5} {p['code']:<20} {p['discount_percent']:<10} {uses:<12} {active:<10} {partner_info:<25}")

            print(f"\nОбычных: {len(promocodes)} | Партнерских: {len(partner_promocodes)} | Всего: {len(promocodes) + len(partner_promocodes)}")

    async def add_promocode(self):
        """Создание нового промокода"""
        print_header("СОЗДАНИЕ ПРОМОКОДА")

        code = input_styled("Код промокода (или Enter для авто-генерации): ").strip().upper()

        if not code:
            import secrets
            code = f"PROMO{secrets.token_hex(4).upper()}"
            print_info(f"Сгенерирован код: {code}")

        async with self.pool.acquire() as conn:
            # Проверяем уникальность кода
            existing = await conn.fetchval("SELECT id FROM promocodes WHERE code = $1", code)
            if existing:
                print_error(f"Промокод '{code}' уже существует!")
                return

            discount = input_styled("Скидка в % (1-100): ")
            if not discount.isdigit() or not 1 <= int(discount) <= 100:
                print_error("Скидка должна быть числом от 1 до 100")
                return
            discount = int(discount)

            max_uses = input_styled("Макс. использований (Enter = безлимит): ")
            max_uses = int(max_uses) if max_uses.isdigit() else None

            expires = input_styled("Срок действия в днях (Enter = бессрочно): ")
            expires_at = None
            if expires.isdigit():
                from datetime import datetime, timedelta
                expires_at = datetime.now() + timedelta(days=int(expires))

            await conn.execute("""
                INSERT INTO promocodes (code, discount_percent, max_uses, is_active, expires_at, created_at)
                VALUES ($1, $2, $3, true, $4, NOW())
            """, code, discount, max_uses, expires_at)

            print_success(f"Промокод создан!")
            print_info(f"Код: {code}")
            print_info(f"Скидка: {discount}%")
            print_info(f"Макс. использований: {max_uses or 'безлимит'}")
            print_info(f"Истекает: {expires_at.strftime('%d.%m.%Y %H:%M') if expires_at else 'бессрочно'}")

    async def deactivate_promocode(self):
        """Деактивация промокода"""
        print_header("ДЕАКТИВАЦИЯ ПРОМОКОДА")

        code = input_styled("Введите код промокода: ").strip().upper()

        async with self.pool.acquire() as conn:
            promo = await conn.fetchrow("SELECT * FROM promocodes WHERE code = $1", code)

            if not promo:
                print_error(f"Промокод '{code}' не найден")
                return

            print_info(f"Промокод: {promo['code']}")
            print_info(f"Скидка: {promo['discount_percent']}%")
            print_info(f"Использований: {promo['current_uses'] or 0}/{promo['max_uses'] or '∞'}")
            print_info(f"Статус: {'Активен' if promo['is_active'] else 'Неактивен'}")

            if not promo['is_active']:
                reactivate = input_styled("Промокод неактивен. Активировать? (y/n): ")
                if reactivate.lower() == 'y':
                    await conn.execute("UPDATE promocodes SET is_active = true WHERE id = $1", promo['id'])
                    print_success("Промокод активирован!")
            else:
                confirm = input_styled("Деактивировать промокод? (y/n): ")
                if confirm.lower() == 'y':
                    await conn.execute("UPDATE promocodes SET is_active = false WHERE id = $1", promo['id'])
                    print_success("Промокод деактивирован!")

    async def delete_promocode(self):
        """Удаление промокода"""
        print_header("УДАЛЕНИЕ ПРОМОКОДА")

        code = input_styled("Введите код промокода: ").strip().upper()

        async with self.pool.acquire() as conn:
            promo = await conn.fetchrow("SELECT * FROM promocodes WHERE code = $1", code)

            if not promo:
                print_error(f"Промокод '{code}' не найден")
                return

            print_info(f"Промокод: {promo['code']}")
            print_info(f"Скидка: {promo['discount_percent']}%")
            print_info(f"Использований: {promo['current_uses'] or 0}")
            print_warning("Это действие необратимо!")

            confirm = input_styled("Введите 'удалить' для подтверждения: ")
            if confirm.lower() == 'удалить':
                await conn.execute("DELETE FROM promocodes WHERE id = $1", promo['id'])
                print_success("Промокод удален!")
            else:
                print_info("Удаление отменено")

    async def promocodes_menu(self):
        """Подменю: Промокоды"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                     ПРОМОКОДЫ                             {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  📋 Просмотр всех промокодов                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  ➕ Создать промокод                               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🔄 Деактивировать/Активировать промокод           {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🗑️  Удалить промокод                               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.view_promocodes()
                elif choice == '2':
                    await self.add_promocode()
                elif choice == '3':
                    await self.deactivate_promocode()
                elif choice == '4':
                    await self.delete_promocode()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    # ==================== АНАЛИТИКА И СТАТИСТИКА ====================

    async def analytics_menu(self):
        """Подменю: Аналитика и статистика"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}            АНАЛИТИКА И СТАТИСТИКА                         {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  📊 Общий дашборд                                  {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  💰 Доходы по периодам                             {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  👥 Статистика пользователей                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🎵 Топ артистов/продюсеров                        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  📈 Воронка конверсии                              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.show_dashboard()
                elif choice == '2':
                    await self.show_revenue_stats()
                elif choice == '3':
                    await self.show_user_stats()
                elif choice == '4':
                    await self.show_top_artists()
                elif choice == '5':
                    await self.show_conversion_funnel()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def show_dashboard(self):
        """Общий дашборд со статистикой"""
        print_header("ДАШБОРД")

        async with self.pool.acquire() as conn:
            # Общая статистика
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            active_users = await conn.fetchval("SELECT COUNT(*) FROM users WHERE is_active = true AND is_blocked = false")
            paid_users = await conn.fetchval("SELECT COUNT(*) FROM users WHERE subscription_id > 1")

            # Статистика за сегодня
            today_users = await conn.fetchval(
                "SELECT COUNT(*) FROM users WHERE created_at::date = CURRENT_DATE"
            )
            today_payments = await conn.fetchval(
                "SELECT COUNT(*) FROM payments WHERE status = 'completed' AND paid_at::date = CURRENT_DATE"
            )
            today_revenue = await conn.fetchval(
                "SELECT COALESCE(SUM(amount_rub), 0) FROM payments WHERE status = 'completed' AND paid_at::date = CURRENT_DATE"
            )

            # Статистика за месяц
            month_revenue = await conn.fetchval("""
                SELECT COALESCE(SUM(amount_rub), 0) FROM payments
                WHERE status = 'completed'
                AND paid_at >= DATE_TRUNC('month', CURRENT_DATE)
            """)
            month_payments = await conn.fetchval("""
                SELECT COUNT(*) FROM payments
                WHERE status = 'completed'
                AND paid_at >= DATE_TRUNC('month', CURRENT_DATE)
            """)

            # Подписки по типам
            subs = await conn.fetch("""
                SELECT s.name, COUNT(u.id) as count
                FROM subscriptions s
                LEFT JOIN users u ON u.subscription_id = s.id AND u.is_active = true
                GROUP BY s.id, s.name
                ORDER BY s.id
            """)

            # Артисты и продюсеры
            artists_count = await conn.fetchval("SELECT COUNT(*) FROM artists WHERE is_active = true")
            producers_count = await conn.fetchval("SELECT COUNT(*) FROM producers WHERE is_active = true")

        # Вывод дашборда
        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПОЛЬЗОВАТЕЛИ ═══{Colors.ENDC}")
        print(f"  Всего: {Colors.MATRIX_GREEN}{total_users}{Colors.ENDC}")
        print(f"  Активных: {Colors.MATRIX_GREEN}{active_users}{Colors.ENDC}")
        print(f"  С подпиской: {Colors.MATRIX_GREEN}{paid_users}{Colors.ENDC}")
        print(f"  Новых сегодня: {Colors.MATRIX_GREEN}{today_users}{Colors.ENDC}")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ФИНАНСЫ ═══{Colors.ENDC}")
        print(f"  Сегодня: {Colors.MATRIX_GREEN}{today_revenue:.0f}₽{Colors.ENDC} ({today_payments} платежей)")
        print(f"  За месяц: {Colors.MATRIX_GREEN}{month_revenue:.0f}₽{Colors.ENDC} ({month_payments} платежей)")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПОДПИСКИ ═══{Colors.ENDC}")
        for sub in subs:
            print(f"  {sub['name']}: {Colors.MATRIX_GREEN}{sub['count']}{Colors.ENDC}")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ КОНТЕНТ ═══{Colors.ENDC}")
        print(f"  Артистов: {Colors.MATRIX_GREEN}{artists_count}{Colors.ENDC}")
        print(f"  Продюсеров: {Colors.MATRIX_GREEN}{producers_count}{Colors.ENDC}")

    async def show_revenue_stats(self):
        """Статистика доходов"""
        print_header("ДОХОДЫ ПО ПЕРИОДАМ")

        async with self.pool.acquire() as conn:
            # За последние 7 дней
            daily = await conn.fetch("""
                SELECT paid_at::date as date,
                       COUNT(*) as count,
                       SUM(amount_rub) as revenue
                FROM payments
                WHERE status = 'completed' AND paid_at >= CURRENT_DATE - INTERVAL '7 days'
                GROUP BY paid_at::date
                ORDER BY date DESC
            """)

            # За последние 4 недели
            weekly = await conn.fetch("""
                SELECT DATE_TRUNC('week', paid_at)::date as week,
                       COUNT(*) as count,
                       SUM(amount_rub) as revenue
                FROM payments
                WHERE status = 'completed' AND paid_at >= CURRENT_DATE - INTERVAL '4 weeks'
                GROUP BY DATE_TRUNC('week', paid_at)
                ORDER BY week DESC
            """)

            # По типам подписок
            by_subscription = await conn.fetch("""
                SELECT s.name, COUNT(p.id) as count, SUM(p.amount_rub) as revenue
                FROM payments p
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.status = 'completed' AND p.paid_at >= CURRENT_DATE - INTERVAL '30 days'
                GROUP BY s.id, s.name
                ORDER BY revenue DESC
            """)

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПОСЛЕДНИЕ 7 ДНЕЙ ═══{Colors.ENDC}")
        print(f"{'Дата':<12} {'Платежей':<10} {'Сумма':<12}")
        print("-" * 35)
        for row in daily:
            print(f"{row['date'].strftime('%d.%m.%Y'):<12} {row['count']:<10} {row['revenue']:.0f}₽")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПО НЕДЕЛЯМ ═══{Colors.ENDC}")
        print(f"{'Неделя':<12} {'Платежей':<10} {'Сумма':<12}")
        print("-" * 35)
        for row in weekly:
            print(f"{row['week'].strftime('%d.%m.%Y'):<12} {row['count']:<10} {row['revenue']:.0f}₽")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПО ПОДПИСКАМ (30 дней) ═══{Colors.ENDC}")
        for row in by_subscription:
            print(f"  {row['name']}: {row['count']} платежей = {row['revenue']:.0f}₽")

    async def show_user_stats(self):
        """Статистика пользователей"""
        print_header("СТАТИСТИКА ПОЛЬЗОВАТЕЛЕЙ")

        async with self.pool.acquire() as conn:
            # Регистрации по дням
            registrations = await conn.fetch("""
                SELECT created_at::date as date, COUNT(*) as count
                FROM users
                WHERE created_at >= CURRENT_DATE - INTERVAL '7 days'
                GROUP BY created_at::date
                ORDER BY date DESC
            """)

            # Активность (последние действия)
            active_today = await conn.fetchval("""
                SELECT COUNT(DISTINCT telegram_id) FROM user_activity_logs
                WHERE created_at::date = CURRENT_DATE
            """) or 0

            active_week = await conn.fetchval("""
                SELECT COUNT(DISTINCT telegram_id) FROM user_activity_logs
                WHERE created_at >= CURRENT_DATE - INTERVAL '7 days'
            """) or 0

            # По языкам
            by_lang = await conn.fetch("""
                SELECT lang, COUNT(*) as count
                FROM users WHERE is_active = true
                GROUP BY lang
            """)

            # Истекающие подписки
            expiring = await conn.fetchval("""
                SELECT COUNT(*) FROM users
                WHERE subscription_id > 1
                AND subscription_expiry BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '3 days'
            """)

        print(f"\n{Colors.MATRIX_BRIGHT}═══ РЕГИСТРАЦИИ (7 дней) ═══{Colors.ENDC}")
        for row in registrations:
            bar = "█" * min(row['count'], 50)
            print(f"{row['date'].strftime('%d.%m')}: {bar} {row['count']}")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ АКТИВНОСТЬ ═══{Colors.ENDC}")
        print(f"  Активны сегодня: {Colors.MATRIX_GREEN}{active_today}{Colors.ENDC}")
        print(f"  Активны за неделю: {Colors.MATRIX_GREEN}{active_week}{Colors.ENDC}")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПО ЯЗЫКАМ ═══{Colors.ENDC}")
        for row in by_lang:
            lang_name = "Русский" if row['lang'] == 'ru' else "English"
            print(f"  {lang_name}: {row['count']}")

        print(f"\n{Colors.WARNING}⚠️  Истекает подписка в ближайшие 3 дня: {expiring} пользователей{Colors.ENDC}")

    async def show_top_artists(self):
        """Топ артистов и продюсеров по загрузкам"""
        print_header("ТОП АРТИСТОВ И ПРОДЮСЕРОВ")

        async with self.pool.acquire() as conn:
            # Топ артистов по количеству submissions
            top_artists = await conn.fetch("""
                SELECT a.name,
                       COUNT(s.id) as total_submissions,
                       COUNT(s.id) FILTER (WHERE s.file_type = 'beat') as beats,
                       COUNT(s.id) FILTER (WHERE s.file_type = 'loop') as loops
                FROM artists a
                LEFT JOIN submissions s ON s.artist_id = a.id
                WHERE a.is_active = true
                GROUP BY a.id, a.name
                ORDER BY total_submissions DESC
                LIMIT 15
            """)

            # Топ продюсеров по количеству submissions
            top_producers = await conn.fetch("""
                SELECT p.name,
                       COUNT(s.id) as total_submissions,
                       COUNT(s.id) FILTER (WHERE s.file_type = 'beat') as beats,
                       COUNT(s.id) FILTER (WHERE s.file_type = 'loop') as loops
                FROM producers p
                LEFT JOIN submissions s ON s.producer_id = p.id
                WHERE p.is_active = true
                GROUP BY p.id, p.name
                ORDER BY total_submissions DESC
                LIMIT 15
            """)

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ТОП-15 АРТИСТОВ ═══{Colors.ENDC}")
        print(f"{'#':<3} {'Имя':<25} {'Всего':<8} {'Биты':<8} {'Лупы':<8}")
        print("-" * 55)
        for i, a in enumerate(top_artists, 1):
            print(f"{i:<3} {a['name'][:25]:<25} {a['total_submissions'] or 0:<8} {a['beats'] or 0:<8} {a['loops'] or 0:<8}")

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ТОП-15 ПРОДЮСЕРОВ ═══{Colors.ENDC}")
        print(f"{'#':<3} {'Имя':<25} {'Всего':<8} {'Биты':<8} {'Лупы':<8}")
        print("-" * 55)
        for i, p in enumerate(top_producers, 1):
            print(f"{i:<3} {p['name'][:25]:<25} {p['total_submissions'] or 0:<8} {p['beats'] or 0:<8} {p['loops'] or 0:<8}")

    async def show_conversion_funnel(self):
        """Воронка конверсии"""
        print_header("ВОРОНКА КОНВЕРСИИ")

        async with self.pool.acquire() as conn:
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            with_agreement = await conn.fetchval("SELECT COUNT(*) FROM users WHERE agreement_accepted = true")
            with_activity = await conn.fetchval("""
                SELECT COUNT(DISTINCT telegram_id) FROM user_activity_logs
            """) or 0
            made_payment = await conn.fetchval("""
                SELECT COUNT(DISTINCT user_id) FROM payments WHERE status = 'completed'
            """)
            active_subscribers = await conn.fetchval("""
                SELECT COUNT(*) FROM users
                WHERE subscription_id > 1 AND subscription_expiry > CURRENT_DATE
            """)
            renewed = await conn.fetchval("""
                SELECT COUNT(DISTINCT user_id) FROM payments
                WHERE status = 'completed'
                GROUP BY user_id HAVING COUNT(*) > 1
            """) or 0

        # Расчёт процентов
        def pct(val, base):
            return (val / base * 100) if base > 0 else 0

        print(f"\n{Colors.MATRIX_BRIGHT}ЭТАП                              КОЛ-ВО      % ОТ ВСЕХ{Colors.ENDC}")
        print("-" * 60)

        stages = [
            ("1. Зарегистрировались", total_users, 100),
            ("2. Приняли соглашение", with_agreement, pct(with_agreement, total_users)),
            ("3. Были активны", with_activity, pct(with_activity, total_users)),
            ("4. Сделали платёж", made_payment, pct(made_payment, total_users)),
            ("5. Активная подписка", active_subscribers, pct(active_subscribers, total_users)),
            ("6. Продлили подписку", renewed, pct(renewed, total_users)),
        ]

        for name, count, pct_val in stages:
            bar_len = int(pct_val / 2)
            bar = "█" * bar_len + "░" * (50 - bar_len)
            print(f"{name:<30} {count:<10} {pct_val:>5.1f}%")
            print(f"  {Colors.MATRIX_GREEN}{bar}{Colors.ENDC}")

    # ==================== ПЛАТЕЖИ ====================

    async def payments_menu(self):
        """Подменю: Управление платежами"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                    ПЛАТЕЖИ                                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  📋 История платежей                               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  🔍 Поиск платежа                                  {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  ✅ Подтвердить / ❌ Отменить платёж                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  📥 Экспорт в CSV                                  {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  ⏳ Pending платежи                                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.show_payments_history()
                elif choice == '2':
                    await self.search_payment()
                elif choice == '3':
                    await self.confirm_payment_manually()
                elif choice == '4':
                    await self.export_payments_csv()
                elif choice == '5':
                    await self.show_pending_payments()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def show_payments_history(self):
        """История платежей с пагинацией"""
        print_header("ИСТОРИЯ ПЛАТЕЖЕЙ")

        page = 1
        per_page = 20

        while True:
            async with self.pool.acquire() as conn:
                total = await conn.fetchval("SELECT COUNT(*) FROM payments")
                payments = await conn.fetch("""
                    SELECT p.id, p.external_payment_id, p.user_id, u.username,
                           p.amount_rub, p.status, p.payment_provider, p.method, p.payment_method,
                           p.paid_at, p.created_at, s.name as sub_name
                    FROM payments p
                    LEFT JOIN users u ON p.user_id = u.id
                    LEFT JOIN subscriptions s ON p.subscription_id = s.id
                    ORDER BY p.created_at DESC
                    LIMIT $1 OFFSET $2
                """, per_page, (page - 1) * per_page)

            print(f"\nСтраница {page}/{(total + per_page - 1) // per_page} (всего {total})\n")
            print(f"{'ID':<6} {'Пользователь':<15} {'Сумма':<10} {'Статус':<12} {'Метод':<14} {'Дата':<12}")
            print("-" * 77)

            for p in payments:
                status_icon = "✅" if p['status'] == 'completed' else "⏳" if p['status'] == 'pending' else "❌"
                username = f"@{p['username']}" if p['username'] else f"ID:{p['user_id']}"
                date = p['paid_at'].strftime('%d.%m %H:%M') if p['paid_at'] else p['created_at'].strftime('%d.%m %H:%M')
                amount = f"{p['amount_rub']:.0f}₽" if p['amount_rub'] is not None else "-"
                # Show method: prefer payment_provider, fallback to method or payment_method
                method = p['payment_provider'] or p['method'] or p['payment_method'] or '-'
                # Format method names for display
                method_display = {
                    'stars': '⭐ Stars',
                    'telegram_stars': '⭐ Stars',
                    'cryptobot': '🤖 CryptoBot',
                    'crypto_bot': '🤖 CryptoBot',
                    'card': '💳 Card',
                    'sbp': '🏦 SBP'
                }.get(method.lower() if method else '', method)
                print(f"{p['id']:<6} {username[:15]:<15} {amount:<10} {status_icon}{p['status']:<10} {method_display:<14} {date:<12}")

            print("\n[N]ext [P]rev [Q]uit")
            action = input_styled("Действие: ").lower()

            if action == 'n' and page * per_page < total:
                page += 1
            elif action == 'p' and page > 1:
                page -= 1
            elif action == 'q':
                return

    async def search_payment(self):
        """Поиск платежа"""
        print_header("ПОИСК ПЛАТЕЖА")

        search = input_styled("ID платежа, external_id или username: ")

        async with self.pool.acquire() as conn:
            if search.isdigit():
                payment = await conn.fetchrow("""
                    SELECT p.*, u.username, u.telegram_id, s.name as sub_name
                    FROM payments p
                    LEFT JOIN users u ON p.user_id = u.id
                    LEFT JOIN subscriptions s ON p.subscription_id = s.id
                    WHERE p.id = $1 OR p.user_id = $1
                """, int(search))
            else:
                payment = await conn.fetchrow("""
                    SELECT p.*, u.username, u.telegram_id, s.name as sub_name
                    FROM payments p
                    LEFT JOIN users u ON p.user_id = u.id
                    LEFT JOIN subscriptions s ON p.subscription_id = s.id
                    WHERE p.external_payment_id = $1 OR u.username ILIKE $2
                    ORDER BY p.created_at DESC LIMIT 1
                """, search, search.lstrip('@'))

        if not payment:
            print_error("Платёж не найден")
            return

        print(f"\n{Colors.MATRIX_BRIGHT}═══ ИНФОРМАЦИЯ О ПЛАТЕЖЕ ═══{Colors.ENDC}")
        print(f"  ID: {payment['id']}")
        print(f"  External ID: {payment['external_payment_id']}")
        print(f"  Пользователь: @{payment['username'] or 'N/A'} (TG: {payment['telegram_id']})")
        print(f"  Подписка: {payment['sub_name'] or 'N/A'}")
        print(f"  Сумма: {payment['amount_rub'] or 0}₽")
        print(f"  Статус: {payment['status']}")
        # Show method: prefer payment_provider, fallback to method
        method = payment['payment_provider'] or payment.get('method') or payment.get('payment_method') or 'N/A'
        method_display = {
            'stars': '⭐ Stars',
            'telegram_stars': '⭐ Stars',
            'cryptobot': '🤖 CryptoBot',
            'crypto_bot': '🤖 CryptoBot',
            'card': '💳 Card',
            'sbp': '🏦 SBP'
        }.get(method.lower() if method else '', method)
        print(f"  Метод оплаты: {method_display}")
        print(f"  Создан: {payment['created_at']}")
        print(f"  Оплачен: {payment['paid_at'] or 'Не оплачен'}")

    async def confirm_payment_manually(self):
        """Ручное подтверждение или отмена платежа"""
        print_header("УПРАВЛЕНИЕ ПЛАТЕЖОМ")

        payment_id = input_styled("ID платежа: ")
        if not payment_id.isdigit():
            print_error("ID должен быть числом")
            return

        async with self.pool.acquire() as conn:
            payment = await conn.fetchrow("""
                SELECT p.*, u.username, u.telegram_id, s.name as sub_name, s.duration_days
                FROM payments p
                JOIN users u ON p.user_id = u.id
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.id = $1
            """, int(payment_id))

            if not payment:
                print_error("Платёж не найден")
                return

            status_icons = {
                'pending': '⏳',
                'completed': '✅',
                'cancelled': '❌',
                'failed': '💥',
                'expired': '⏰'
            }
            status_icon = status_icons.get(payment['status'], '❓')

            print(f"\n{Colors.WARNING}Платёж #{payment_id}:{Colors.ENDC}")
            print(f"  Пользователь: @{payment['username'] or 'N/A'} (TG: {payment['telegram_id']})")
            print(f"  Подписка: {payment['sub_name'] or 'N/A'} ({payment['duration_days'] or 0} дней)")
            print(f"  Сумма: {payment['amount_rub'] or 0}₽")
            print(f"  Провайдер: {payment['payment_provider'] or 'N/A'}")
            print(f"  Статус: {status_icon} {payment['status']}")
            print(f"  Создан: {payment['created_at']}")

            if payment['status'] == 'completed':
                print(f"\n{Colors.MATRIX_GREEN}Платёж уже подтверждён!{Colors.ENDC}")
                print(f"  Оплачен: {payment['paid_at']}")

                # Предложить отменить даже подтверждённый платёж
                cancel_completed = input_styled("\nОтменить подтверждённый платёж? (введите 'отменить'): ")
                if cancel_completed.lower() == 'отменить':
                    await conn.execute("""
                        UPDATE payments SET status = 'cancelled', paid_at = NULL
                        WHERE id = $1
                    """, int(payment_id))
                    print_warning(f"Платёж #{payment_id} отменён (был подтверждён)")
                    print_warning("ВНИМАНИЕ: Подписка пользователя НЕ была изменена автоматически!")
                return

            if payment['status'] == 'cancelled':
                print(f"\n{Colors.FAIL}Платёж уже отменён!{Colors.ENDC}")
                return

            print(f"\n{Colors.MATRIX_BRIGHT}Выберите действие:{Colors.ENDC}")
            print("1. ✅ Подтвердить платёж (выдать подписку)")
            print("2. ❌ Отменить платёж")
            print("0. Выйти")

            action = input_styled("Действие: ")

            if action == '1':
                # Подтверждаем платёж
                await conn.execute("""
                    UPDATE payments SET status = 'completed', paid_at = NOW()
                    WHERE id = $1
                """, int(payment_id))

                # Вычисляем новую дату окончания подписки
                new_expiry = await conn.fetchval("""
                    SELECT GREATEST(COALESCE(subscription_expiry, CURRENT_DATE), CURRENT_DATE) + INTERVAL '1 day' * $1
                    FROM users WHERE telegram_id = $2
                """, payment['duration_days'], payment['telegram_id'])

                # 1. Обновляем таблицу users
                await conn.execute("""
                    UPDATE users SET
                        subscription_id = $1,
                        subscription_expiry = $2
                    WHERE telegram_id = $3
                """, payment['subscription_id'], new_expiry, payment['telegram_id'])

                # 2. Получаем внутренний ID пользователя
                user_internal_id = await conn.fetchval("""
                    SELECT id FROM users WHERE telegram_id = $1
                """, payment['telegram_id'])

                if user_internal_id:
                    # 3. Удаляем старые записи из user_subscriptions
                    await conn.execute("""
                        DELETE FROM user_subscriptions WHERE user_id = $1
                    """, user_internal_id)

                    # 4. Создаём новую запись в user_subscriptions
                    await conn.execute("""
                        INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, expires_at, created_at, updated_at)
                        VALUES ($1, $2, 0, 0, $3, NOW(), NOW())
                    """, user_internal_id, payment['subscription_id'], new_expiry)

                print_success(f"Платёж #{payment_id} подтверждён!")
                print_success(f"Пользователю @{payment['username']} выдана подписка {payment['sub_name']}")
                print_success(f"Срок действия: до {new_expiry.strftime('%d.%m.%Y') if new_expiry else 'N/A'}")

            elif action == '2':
                reason = input_styled("Причина отмены (Enter - без причины): ").strip()

                await conn.execute("""
                    UPDATE payments SET status = 'cancelled'
                    WHERE id = $1
                """, int(payment_id))

                print_warning(f"Платёж #{payment_id} отменён!")
                if reason:
                    print_info(f"Причина: {reason}")

            else:
                print_info("Отменено")

    async def export_payments_csv(self):
        """Экспорт платежей в CSV"""
        print_header("ЭКСПОРТ ПЛАТЕЖЕЙ В CSV")

        print("Выберите период:")
        print("  1. Сегодня")
        print("  2. Последние 7 дней")
        print("  3. Последние 30 дней")
        print("  4. Весь период")

        choice = input_styled("Выбор: ")

        if choice == '1':
            date_filter = "AND p.created_at::date = CURRENT_DATE"
            filename = f"payments_today_{datetime.now().strftime('%Y%m%d')}.csv"
        elif choice == '2':
            date_filter = "AND p.created_at >= CURRENT_DATE - INTERVAL '7 days'"
            filename = f"payments_7days_{datetime.now().strftime('%Y%m%d')}.csv"
        elif choice == '3':
            date_filter = "AND p.created_at >= CURRENT_DATE - INTERVAL '30 days'"
            filename = f"payments_30days_{datetime.now().strftime('%Y%m%d')}.csv"
        else:
            date_filter = ""
            filename = f"payments_all_{datetime.now().strftime('%Y%m%d')}.csv"

        async with self.pool.acquire() as conn:
            payments = await conn.fetch(f"""
                SELECT p.id, p.external_payment_id, u.telegram_id, u.username,
                       p.amount_rub, p.status, p.payment_provider, s.name as subscription,
                       p.created_at, p.paid_at
                FROM payments p
                LEFT JOIN users u ON p.user_id = u.id
                LEFT JOIN subscriptions s ON p.subscription_id = s.id
                WHERE 1=1 {date_filter}
                ORDER BY p.created_at DESC
            """)

        if not payments:
            print_warning("Нет платежей за выбранный период")
            return

        # Создаём CSV
        import csv
        filepath = f"/tmp/{filename}"
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['ID', 'External ID', 'Telegram ID', 'Username', 'Сумма', 'Статус', 'Провайдер', 'Подписка', 'Создан', 'Оплачен'])
            for p in payments:
                writer.writerow([
                    p['id'], p['external_payment_id'], p['telegram_id'], p['username'],
                    p['amount_rub'], p['status'], p['payment_provider'], p['subscription'],
                    p['created_at'], p['paid_at']
                ])

        print_success(f"Экспортировано {len(payments)} платежей")
        print_success(f"Файл: {filepath}")

    async def show_pending_payments(self):
        """Показать ожидающие платежи"""
        print_header("PENDING ПЛАТЕЖИ")

        async with self.pool.acquire() as conn:
            payments = await conn.fetch("""
                SELECT p.id, p.external_payment_id, u.telegram_id, u.username,
                       p.amount_rub, p.payment_provider, s.name as subscription,
                       p.created_at,
                       EXTRACT(EPOCH FROM (NOW() - p.created_at))/3600 as hours_ago
                FROM payments p
                LEFT JOIN users u ON p.user_id = u.id
                LEFT JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.status = 'pending'
                ORDER BY p.created_at DESC
                LIMIT 50
            """)

        if not payments:
            print_info("Нет ожидающих платежей")
            return

        print(f"\n{'ID':<6} {'Пользователь':<15} {'Сумма':<10} {'Провайдер':<12} {'Часов назад':<12}")
        print("-" * 60)

        for p in payments:
            username = f"@{p['username']}" if p['username'] else f"ID:{p['telegram_id']}"
            hours = f"{p['hours_ago']:.1f}ч" if p['hours_ago'] is not None else "-"
            amount = f"{p['amount_rub']:.0f}₽" if p['amount_rub'] is not None else "-"
            print(f"{p['id']:<6} {username[:15]:<15} {amount:<10} {p['payment_provider'] or '-':<12} {hours:<12}")

        print(f"\nВсего: {len(payments)} ожидающих платежей")

    # ==================== СИСТЕМА ====================

    async def system_menu(self):
        """Подменю: Системные функции"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                    СИСТЕМА                                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  🏥 Health Check (статус сервисов)                {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  🗄️  Бэкап базы данных                             {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  📋 Логи ошибок                                   {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🧹 Очистка кэша Redis                            {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  🔄 Перезапуск бота                               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}6.{Colors.ENDC}  📊 Статус Redis                                  {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.health_check()
                elif choice == '2':
                    await self.backup_database()
                elif choice == '3':
                    await self.show_error_logs()
                elif choice == '4':
                    await self.clear_redis_cache()
                elif choice == '5':
                    await self.restart_bot()
                elif choice == '6':
                    await self.manage_wheel_crystals()
                elif choice == '7':
                    await self.show_redis_status()
                elif choice == '0':
                    return
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def health_check(self):
        """Проверка статуса всех сервисов"""
        print_header("HEALTH CHECK")

        import subprocess

        services = [
            ('PostgreSQL', 'postgresql'),
            ('PgBouncer', 'pgbouncer'),
            ('Redis', 'redis-server'),
            ('Nginx', 'nginx'),
            ('Telegram Bot', 'telegram-bot'),
        ]

        print(f"\n{Colors.MATRIX_BRIGHT}═══ СТАТУС СЕРВИСОВ ═══{Colors.ENDC}\n")

        for name, service in services:
            try:
                result = subprocess.run(
                    ['systemctl', 'is-active', service],
                    capture_output=True, text=True, timeout=5
                )
                status = result.stdout.strip()
                if status == 'active':
                    print(f"  {Colors.MATRIX_GREEN}✅ {name}: активен{Colors.ENDC}")
                else:
                    print(f"  {Colors.FAIL}❌ {name}: {status}{Colors.ENDC}")
            except Exception as e:
                print(f"  {Colors.WARNING}⚠️  {name}: ошибка проверки{Colors.ENDC}")

        # Проверка подключения к БД
        print(f"\n{Colors.MATRIX_BRIGHT}═══ ПОДКЛЮЧЕНИЯ ═══{Colors.ENDC}\n")
        try:
            async with self.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            print(f"  {Colors.MATRIX_GREEN}✅ PostgreSQL: подключение OK{Colors.ENDC}")
        except Exception as e:
            print(f"  {Colors.FAIL}❌ PostgreSQL: {e}{Colors.ENDC}")

        # Проверка Redis
        try:
            r = redis.Redis(
                host=os.getenv('REDIS_HOST', 'localhost'),
                port=int(os.getenv('REDIS_PORT', 6379)),
                password=self.redis_password or None,
                decode_responses=True
            )
            r.ping()
            print(f"  {Colors.MATRIX_GREEN}✅ Redis: подключение OK{Colors.ENDC}")
        except Exception as e:
            print(f"  {Colors.FAIL}❌ Redis: {e}{Colors.ENDC}")

        # Диск
        print(f"\n{Colors.MATRIX_BRIGHT}═══ РЕСУРСЫ ═══{Colors.ENDC}\n")
        try:
            result = subprocess.run(['df', '-h', '/'], capture_output=True, text=True)
            lines = result.stdout.strip().split('\n')
            if len(lines) > 1:
                parts = lines[1].split()
                print(f"  Диск: {parts[2]} использовано из {parts[1]} ({parts[4]})")
        except (subprocess.SubprocessError, IndexError, OSError):
            pass

        # Память
        try:
            result = subprocess.run(['free', '-h'], capture_output=True, text=True)
            lines = result.stdout.strip().split('\n')
            if len(lines) > 1:
                parts = lines[1].split()
                print(f"  Память: {parts[2]} использовано из {parts[1]}")
        except (subprocess.SubprocessError, IndexError, OSError):
            pass

    async def backup_database(self):
        """Создание бэкапа базы данных"""
        print_header("БЭКАП БАЗЫ ДАННЫХ")

        import subprocess

        db_name = os.getenv('DB_NAME', 'telegram_bot')
        db_user = os.getenv('DB_USER', 'juvycatcher')
        backup_dir = '/opt/telegram_bot/backups'
        filename = f"{db_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sql"
        filepath = f"{backup_dir}/{filename}"

        print(f"База данных: {db_name}")
        print(f"Файл бэкапа: {filepath}")

        confirm = input_styled("\nСоздать бэкап? (y/n): ")
        if confirm.lower() != 'y':
            print_info("Отменено")
            return

        try:
            # Создаём директорию если не существует
            subprocess.run(['mkdir', '-p', backup_dir], check=True)

            # Создаём бэкап
            result = subprocess.run(
                ['pg_dump', '-U', db_user, '-d', db_name, '-f', filepath],
                capture_output=True, text=True, timeout=300
            )

            if result.returncode == 0:
                # Сжимаем
                subprocess.run(['gzip', filepath], check=True)
                print_success(f"Бэкап создан: {filepath}.gz")

                # Показываем размер
                result = subprocess.run(['ls', '-lh', f'{filepath}.gz'], capture_output=True, text=True)
                if result.returncode == 0:
                    print_info(f"Размер: {result.stdout.split()[4]}")
            else:
                print_error(f"Ошибка: {result.stderr}")
        except Exception as e:
            print_error(f"Ошибка создания бэкапа: {e}")

    async def show_error_logs(self):
        """Показать последние ошибки из логов"""
        print_header("ЛОГИ ОШИБОК")

        import subprocess

        try:
            # Получаем последние ошибки из journalctl
            result = subprocess.run(
                ['journalctl', '-u', 'telegram-bot', '--no-pager', '-n', '100', '--grep', 'ERROR|Exception|error'],
                capture_output=True, text=True, timeout=10
            )

            if result.stdout:
                lines = result.stdout.strip().split('\n')[-30:]  # Последние 30 строк
                print(f"\n{Colors.MATRIX_BRIGHT}Последние ошибки:{Colors.ENDC}\n")
                for line in lines:
                    if 'ERROR' in line or 'Exception' in line:
                        print(f"{Colors.FAIL}{line[:120]}{Colors.ENDC}")
                    else:
                        print(line[:120])
            else:
                print_info("Ошибок не найдено в последних 100 записях")
        except Exception as e:
            print_error(f"Ошибка чтения логов: {e}")

    async def clear_redis_cache(self):
        """Очистка кэша Redis"""
        print_header("ОЧИСТКА КЭША REDIS")

        print(f"{Colors.WARNING}Это удалит все данные из Redis кэша!{Colors.ENDC}")
        confirm = input_styled("Введите 'очистить' для подтверждения: ")

        if confirm != 'очистить':
            print_info("Отменено")
            return

        try:
            r = redis.Redis(
                host=os.getenv('REDIS_HOST', 'localhost'),
                port=int(os.getenv('REDIS_PORT', 6379)),
                password=self.redis_password or None,
                decode_responses=True
            )
            r.flushdb()
            print_success("Кэш Redis очищен!")
        except Exception as e:
            print_error(f"Ошибка: {e}")

    async def restart_bot(self):
        """Перезапуск бота"""
        print_header("ПЕРЕЗАПУСК БОТА")

        confirm = input_styled("Перезапустить бота? (y/n): ")
        if confirm.lower() != 'y':
            print_info("Отменено")
            return

        import subprocess

        try:
            result = subprocess.run(
                ['sudo', 'systemctl', 'restart', 'telegram-bot'],
                capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                print_success("Бот перезапущен!")
            else:
                print_error(f"Ошибка: {result.stderr}")
        except Exception as e:
            print_error(f"Ошибка: {e}")

    async def show_redis_status(self):
        """Показать статус Redis"""
        print_header("СТАТУС REDIS")

        try:
            r = redis.Redis(
                host=os.getenv('REDIS_HOST', 'localhost'),
                port=int(os.getenv('REDIS_PORT', 6379)),
                password=self.redis_password or None,
                decode_responses=True
            )
            info = r.info()

            print(f"\n{Colors.MATRIX_BRIGHT}═══ ОБЩАЯ ИНФОРМАЦИЯ ═══{Colors.ENDC}")
            print(f"  Версия: {info.get('redis_version', 'N/A')}")
            print(f"  Uptime: {info.get('uptime_in_days', 0)} дней")
            print(f"  Подключённых клиентов: {info.get('connected_clients', 0)}")

            print(f"\n{Colors.MATRIX_BRIGHT}═══ ПАМЯТЬ ═══{Colors.ENDC}")
            used_memory = info.get('used_memory_human', 'N/A')
            peak_memory = info.get('used_memory_peak_human', 'N/A')
            print(f"  Использовано: {used_memory}")
            print(f"  Пик: {peak_memory}")

            print(f"\n{Colors.MATRIX_BRIGHT}═══ КЛЮЧИ ═══{Colors.ENDC}")
            db_info = info.get('db0', {})
            if isinstance(db_info, dict):
                print(f"  Всего ключей: {db_info.get('keys', 0)}")
            else:
                keys_count = r.dbsize()
                print(f"  Всего ключей: {keys_count}")

        except Exception as e:
            print_error(f"Ошибка подключения к Redis: {e}")

    # ==================== УВЕДОМЛЕНИЯ ====================

    async def notifications_menu(self):
        """Меню управления уведомлениями"""
        while True:
            clear_screen()
            print_header("🔔 УВЕДОМЛЕНИЯ")

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}              НАСТРОЙКИ УВЕДОМЛЕНИЙ                        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  📊 Статистика уведомлений                        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  ✅ Пользователи с ВКЛ уведомлениями               {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  ❌ Пользователи с ВЫКЛ уведомлениями              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🔍 Проверить настройки пользователя              {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  ⬅️  Назад                                          {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите действие: ")

            try:
                if choice == '1':
                    await self.notifications_stats()
                elif choice == '2':
                    await self.notifications_enabled_users()
                elif choice == '3':
                    await self.notifications_disabled_users()
                elif choice == '4':
                    await self.check_user_notifications()
                elif choice == '0':
                    break
                else:
                    print_error("Неверный выбор")

                if choice != '0':
                    input_styled("\nНажмите Enter для продолжения...")
            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")

    async def notifications_stats(self):
        """Статистика уведомлений"""
        clear_screen()
        print_header("📊 СТАТИСТИКА УВЕДОМЛЕНИЙ")

        # Общее количество пользователей
        total_users = await self.pool.fetchval("SELECT COUNT(*) FROM users WHERE is_active = TRUE")

        # Пользователи с настройками
        users_with_settings = await self.pool.fetchval("SELECT COUNT(*) FROM user_notification_settings")

        # Статистика по каждому типу
        stats = await self.pool.fetchrow("""
            SELECT
                COUNT(*) FILTER (WHERE limits_updated = FALSE) as limits_updated_off,
                COUNT(*) FILTER (WHERE limits_reminder = FALSE) as limits_reminder_off,
                COUNT(*) FILTER (WHERE inactivity_reminder = FALSE) as inactivity_off,
                COUNT(*) FILTER (WHERE broadcasts = FALSE) as broadcasts_off,
                COUNT(*) FILTER (WHERE limits_updated = FALSE AND limits_reminder = FALSE
                    AND inactivity_reminder = FALSE AND broadcasts = FALSE) as all_off
            FROM user_notification_settings
        """)

        print(f"\n{Colors.MATRIX_BRIGHT}Общая статистика:{Colors.ENDC}")
        print(f"  Всего активных пользователей: {Colors.CYAN}{total_users}{Colors.ENDC}")
        print(f"  Пользователей с настройками: {Colors.CYAN}{users_with_settings}{Colors.ENDC}")
        print(f"  Без настроек (все ВКЛ по умолчанию): {Colors.CYAN}{total_users - users_with_settings}{Colors.ENDC}")

        print(f"\n{Colors.MATRIX_BRIGHT}Отключённые уведомления:{Colors.ENDC}")
        print(f"  🔄 Обновление лимитов ВЫКЛ: {Colors.WARNING}{stats['limits_updated_off']}{Colors.ENDC}")
        print(f"  ⏰ Напоминание о лимитах ВЫКЛ: {Colors.WARNING}{stats['limits_reminder_off']}{Colors.ENDC}")
        print(f"  👋 Напоминание о неактивности ВЫКЛ: {Colors.WARNING}{stats['inactivity_off']}{Colors.ENDC}")
        print(f"  📢 Рассылки ВЫКЛ: {Colors.WARNING}{stats['broadcasts_off']}{Colors.ENDC}")
        print(f"  🚫 Все уведомления ВЫКЛ: {Colors.FAIL}{stats['all_off']}{Colors.ENDC}")

        input_styled("\nНажмите Enter для продолжения...")

    async def notifications_enabled_users(self):
        """Пользователи с включёнными уведомлениями"""
        clear_screen()
        print_header("✅ ПОЛЬЗОВАТЕЛИ С ВКЛ УВЕДОМЛЕНИЯМИ")

        # Пользователи без записи в настройках (все ВКЛ по умолчанию)
        users = await self.pool.fetch("""
            SELECT u.telegram_id, u.username, u.lang
            FROM users u
            LEFT JOIN user_notification_settings uns ON u.id = uns.user_id
            WHERE u.is_active = TRUE
            AND uns.user_id IS NULL
            ORDER BY u.telegram_id
            LIMIT 50
        """)

        print(f"\n{Colors.MATRIX_BRIGHT}Пользователи с ВКЛ всеми уведомлениями (без настроек):{Colors.ENDC}")
        print(f"{'ID':<15} {'Username':<20} {'Lang':<5}")
        print("-" * 45)

        for user in users:
            username = user['username'] or '-'
            print(f"{user['telegram_id']:<15} {username:<20} {user['lang']:<5}")

        print(f"\n{Colors.CYAN}Показано {len(users)} из первых 50{Colors.ENDC}")
        input_styled("\nНажмите Enter для продолжения...")

    async def notifications_disabled_users(self):
        """Пользователи с выключенными уведомлениями"""
        clear_screen()
        print_header("❌ ПОЛЬЗОВАТЕЛИ С ВЫКЛ УВЕДОМЛЕНИЯМИ")

        users = await self.pool.fetch("""
            SELECT u.telegram_id, u.username,
                   uns.limits_updated, uns.limits_reminder,
                   uns.inactivity_reminder, uns.broadcasts
            FROM users u
            JOIN user_notification_settings uns ON u.id = uns.user_id
            WHERE u.is_active = TRUE
            AND (uns.limits_updated = FALSE OR uns.limits_reminder = FALSE
                 OR uns.inactivity_reminder = FALSE OR uns.broadcasts = FALSE)
            ORDER BY u.telegram_id
            LIMIT 50
        """)

        print(f"\n{'ID':<15} {'Username':<15} {'Лимиты':<8} {'Напом':<8} {'Неакт':<8} {'Рассыл':<8}")
        print("-" * 70)

        for user in users:
            username = (user['username'] or '-')[:14]
            lim_upd = '✅' if user['limits_updated'] else '❌'
            lim_rem = '✅' if user['limits_reminder'] else '❌'
            inact = '✅' if user['inactivity_reminder'] else '❌'
            broad = '✅' if user['broadcasts'] else '❌'
            print(f"{user['telegram_id']:<15} {username:<15} {lim_upd:<8} {lim_rem:<8} {inact:<8} {broad:<8}")

        print(f"\n{Colors.CYAN}Показано {len(users)} пользователей{Colors.ENDC}")
        input_styled("\nНажмите Enter для продолжения...")

    async def check_user_notifications(self):
        """Проверить настройки конкретного пользователя"""
        clear_screen()
        print_header("🔍 ПРОВЕРКА НАСТРОЕК ПОЛЬЗОВАТЕЛЯ")

        user_input = input_styled("Введите Telegram ID или username: ").strip().lstrip('@')

        # Поиск пользователя
        if user_input.isdigit():
            user = await self.pool.fetchrow("""
                SELECT u.id, u.telegram_id, u.username, u.lang,
                       uns.limits_updated, uns.limits_reminder,
                       uns.inactivity_reminder, uns.broadcasts
                FROM users u
                LEFT JOIN user_notification_settings uns ON u.id = uns.user_id
                WHERE u.telegram_id = $1
            """, int(user_input))
        else:
            user = await self.pool.fetchrow("""
                SELECT u.id, u.telegram_id, u.username, u.lang,
                       uns.limits_updated, uns.limits_reminder,
                       uns.inactivity_reminder, uns.broadcasts
                FROM users u
                LEFT JOIN user_notification_settings uns ON u.id = uns.user_id
                WHERE LOWER(u.username) = LOWER($1)
            """, user_input)

        if not user:
            print_error(f"Пользователь '{user_input}' не найден")
            input_styled("\nНажмите Enter для продолжения...")
            return

        print(f"\n{Colors.MATRIX_BRIGHT}Пользователь:{Colors.ENDC}")
        print(f"  Telegram ID: {Colors.CYAN}{user['telegram_id']}{Colors.ENDC}")
        print(f"  Username: {Colors.CYAN}@{user['username'] or '-'}{Colors.ENDC}")
        print(f"  Язык: {Colors.CYAN}{user['lang']}{Colors.ENDC}")

        print(f"\n{Colors.MATRIX_BRIGHT}Настройки уведомлений:{Colors.ENDC}")

        # Если нет записи - все ВКЛ по умолчанию
        if user['limits_updated'] is None:
            print(f"  {Colors.GREEN}Все уведомления ВКЛ (настройки по умолчанию){Colors.ENDC}")
        else:
            lim_upd = f"{Colors.GREEN}ВКЛ{Colors.ENDC}" if user['limits_updated'] else f"{Colors.FAIL}ВЫКЛ{Colors.ENDC}"
            lim_rem = f"{Colors.GREEN}ВКЛ{Colors.ENDC}" if user['limits_reminder'] else f"{Colors.FAIL}ВЫКЛ{Colors.ENDC}"
            inact = f"{Colors.GREEN}ВКЛ{Colors.ENDC}" if user['inactivity_reminder'] else f"{Colors.FAIL}ВЫКЛ{Colors.ENDC}"
            broad = f"{Colors.GREEN}ВКЛ{Colors.ENDC}" if user['broadcasts'] else f"{Colors.FAIL}ВЫКЛ{Colors.ENDC}"

            print(f"  🔄 Обновление лимитов: {lim_upd}")
            print(f"  ⏰ Напоминание о лимитах: {lim_rem}")
            print(f"  👋 Напоминание о неактивности: {inact}")
            print(f"  📢 Рассылки: {broad}")

        input_styled("\nНажмите Enter для продолжения...")

    # ==================== ГЛАВНОЕ МЕНЮ ====================

    async def manage_wheel_crystals(self):
        """Начисление кристаллов для рулетки"""
        clear_screen()
        print(LOGO)
        print(f"{Colors.MATRIX_BRIGHT}💎 НАЧИСЛЕНИЕ КРИСТАЛЛОВ{Colors.ENDC}\n")

        telegram_id = input_styled("Введите Telegram ID пользователя: ")
        if not telegram_id.isdigit():
            print_error("Неверный формат ID")
            return

        telegram_id = int(telegram_id)

        # Check if user exists
        async with self.pool.acquire() as conn:
            user = await conn.fetchrow("SELECT telegram_id, username FROM users WHERE telegram_id = $1", telegram_id)
            if not user:
                print_error(f"Пользователь с ID {telegram_id} не найден")
                return

            print_success(f"Пользователь найден: @{user['username'] or 'без username'}")

            # Get current crystals
            current = await conn.fetchval("SELECT crystals FROM wheel_crystals WHERE user_id = $1", telegram_id)
            if current is None:
                current = 0
            print_info(f"Текущее количество кристаллов: {current}")

            amount = input_styled("Введите количество кристаллов для начисления: ")
            if not amount.lstrip('-').isdigit():
                print_error("Неверный формат количества")
                return

            amount = int(amount)
            new_total = current + amount

            if new_total < 0:
                print_error("Итоговое количество кристаллов не может быть отрицательным")
                return

            # Update crystals
            await conn.execute("""
                INSERT INTO wheel_crystals (user_id, crystals, last_updated)
                VALUES ($1, $2, NOW())
                ON CONFLICT (user_id) DO UPDATE
                SET crystals = $2, last_updated = NOW()
            """, telegram_id, new_total)

            print_success(f"Кристаллы начислены! Новое количество: {new_total}")


    async def main_menu(self):
        """Главное меню"""
        while True:
            clear_screen()
            print(LOGO)

            print(f"{Colors.MATRIX_GREEN}╔═══════════════════════════════════════════════════════════╗{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.MATRIX_BRIGHT}                    ГЛАВНОЕ МЕНЮ                           {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}1.{Colors.ENDC}  💰 Подписки и монетизация                         {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}2.{Colors.ENDC}  👥 Управление пользователями                      {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}3.{Colors.ENDC}  🎵 Артисты и продюсеры                            {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}4.{Colors.ENDC}  🤝 Партнеры                                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}5.{Colors.ENDC}  🎟️  Промокоды                                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}6.{Colors.ENDC}  👮 Модераторы                                      {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}7.{Colors.ENDC}  📨 Рассылка                                       {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}8.{Colors.ENDC}  📊 Аналитика и статистика                         {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}9.{Colors.ENDC}  💳 Платежи                                        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}10.{Colors.ENDC} 🔧 Система                                        {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.MATRIX_BRIGHT}11.{Colors.ENDC} 🔔 Уведомления                                    {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╠═══════════════════════════════════════════════════════════╣{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}║{Colors.ENDC}  {Colors.FAIL}0.{Colors.ENDC}  🚪 Выход                                           {Colors.MATRIX_GREEN}║{Colors.ENDC}")
            print(f"{Colors.MATRIX_GREEN}╚═══════════════════════════════════════════════════════════╝{Colors.ENDC}")

            choice = input_styled("Выберите раздел: ")

            try:
                if choice == '1':
                    await self.subscriptions_menu()
                elif choice == '2':
                    await self.users_menu()
                elif choice == '3':
                    await self.artists_menu()
                elif choice == '4':
                    await self.partners_menu()
                elif choice == '5':
                    await self.promocodes_menu()
                elif choice == '6':
                    await self.manage_wheel_crystals()
                elif choice == '7':
                    await self.moderators_menu()
                elif choice == '7':
                    await self.broadcast_menu()
                elif choice == '8':
                    await self.analytics_menu()
                elif choice == '9':
                    await self.payments_menu()
                elif choice == '10':
                    await self.system_menu()
                elif choice == '11':
                    await self.notifications_menu()
                elif choice == '0':
                    print_info("До свидания!")
                    break
                else:
                    print_error("Неверный выбор")
                    input_styled("\nНажмите Enter для продолжения...")

            except Exception as e:
                print_error(f"Ошибка: {e}")
                input_styled("\nНажмите Enter для продолжения...")


async def main():
    clear_screen()
    print(LOGO)
    print_info("Инициализация...")

    editor = DatabaseEditor()

    if not await editor.connect():
        return

    try:
        await editor.main_menu()
    finally:
        await editor.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nПрервано пользователем")
