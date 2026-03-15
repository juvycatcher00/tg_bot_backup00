#!/usr/bin/env python3
"""
Database Editor - Инструмент для управления базой данных бота
Позволяет управлять лимитами пользователей, подписками и другими данными
"""

import asyncio
import sys
from datetime import datetime, timedelta
from database_postgresql_pgbouncer import get_database
from logger import get_logger

logger = get_logger("db_editor")


class DBEditor:
    """Редактор базы данных"""

    def __init__(self):
        self.db = None

    def safe_input(self, prompt=""):
        """Безопасный ввод с обработкой EOF"""
        try:
            return input(prompt)
        except EOFError:
            print("\n\n👋 Получен сигнал EOF (Ctrl+D). Завершение...")
            raise EOFError

    def print_table(self, headers, rows, column_widths=None):
        """
        Вывод данных в виде таблицы

        Args:
            headers: Список заголовков колонок
            rows: Список списков с данными строк
            column_widths: Список ширины колонок (опционально)
        """
        if not rows:
            print("\n📋 Нет данных для отображения")
            return

        # Если ширины не заданы, вычисляем автоматически
        if column_widths is None:
            column_widths = []
            for i, header in enumerate(headers):
                max_width = len(str(header))
                for row in rows:
                    if i < len(row):
                        max_width = max(max_width, len(str(row[i])))
                column_widths.append(min(max_width + 2, 50))  # Максимум 50 символов

        # Создаем строку разделителя
        separator = "+" + "+".join("-" * width for width in column_widths) + "+"

        # Печатаем таблицу
        print(separator)

        # Заголовки
        header_row = "|"
        for header, width in zip(headers, column_widths):
            header_row += f" {str(header)[:width-2]:<{width-2}} |"
        print(header_row)
        print(separator)

        # Данные
        for row in rows:
            data_row = "|"
            for i, (cell, width) in enumerate(zip(row, column_widths)):
                cell_str = str(cell) if cell is not None else ""
                if len(cell_str) > width - 2:
                    cell_str = cell_str[:width-5] + "..."
                data_row += f" {cell_str:<{width-2}} |"
            print(data_row)

        print(separator)
        print(f"📊 Всего записей: {len(rows)}")

    async def initialize(self):
        """Инициализация подключения к БД"""
        self.db = await get_database()
        logger.info("✅ Подключение к базе данных установлено")

    async def show_menu(self):
        """Показать главное меню"""
        print("\n" + "="*60)
        print("🗄️  DATABASE EDITOR - Управление базой данных")
        print("="*60)
        print("\n📋 Главное меню:")
        print("  1. 👥 Управление пользователями")
        print("  2. 💎 Управление лимитами")
        print("  3. 🎤 Управление артистами")
        print("  4. 🎛️  Управление продюсерами")
        print("  5. 🤝 Партнеры и промокоды")
        print("  6. 📊 Статистика")
        print("  7. 💳 Управление подписками")
        print("  8. 💰 Платежи")
        print("  0. 🚪 Выход")
        print("="*60)

    async def users_menu(self):
        """Меню управления пользователями"""
        while True:
            print("\n" + "="*60)
            print("👥 УПРАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯМИ")
            print("="*60)
            print("  1. Показать всех пользователей")
            print("  2. Найти пользователя по ID")
            print("  3. Найти пользователя по username")
            print("  0. Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_users()
            elif choice == "2":
                await self.find_user_by_id()
            elif choice == "3":
                await self.find_user_by_username()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def limits_menu(self):
        """Меню управления лимитами"""
        while True:
            print("\n" + "="*60)
            print("💎 УПРАВЛЕНИЕ ЛИМИТАМИ ПОЛЬЗОВАТЕЛЕЙ")
            print("="*60)
            print("  1. 🔍 Показать лимиты пользователя")
            print("  2. ➕ Добавить лимиты пользователю")
            print("  3. 🔄 Сбросить использованные лимиты")
            print("  4. 📝 Изменить подписку пользователя")
            print("  5. ⏰ Продлить подписку")
            print("  6. ⏱️  Уменьшить срок подписки")
            print("  7. ⭐ Установить кастомные лимиты")
            print("  8. 🗑️  Удалить кастомные лимиты")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_user_limits()
            elif choice == "2":
                await self.add_user_limits()
            elif choice == "3":
                await self.reset_user_limits()
            elif choice == "4":
                await self.change_user_subscription()
            elif choice == "5":
                await self.extend_subscription()
            elif choice == "6":
                await self.reduce_subscription()
            elif choice == "7":
                await self.set_custom_limits()
            elif choice == "8":
                await self.remove_custom_limits()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_users(self):
        """Показать всех пользователей"""
        try:
            result = await self.db.pool.fetch("""
                SELECT u.id, u.telegram_id, u.username, u.nickname,
                       COALESCE(s.name, s.name_ru, s.name_en, 'FREE') as subscription,
                       u.created_at
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                ORDER BY u.created_at DESC
                LIMIT 50
            """)

            if not result:
                print("\n📋 В базе нет пользователей")
                return

            print(f"\n👥 СПИСОК ПОЛЬЗОВАТЕЛЕЙ (последние 50)")
            print("=" * 100)

            headers = ["ID", "Telegram ID", "Username", "Nickname", "Подписка", "Дата регистрации"]
            rows = []

            for row in result:
                created_date = row['created_at'].strftime('%d.%m.%Y %H:%M') if row['created_at'] else "—"

                rows.append([
                    row['id'],
                    row['telegram_id'],
                    f"@{row['username']}" if row['username'] else "—",
                    row['nickname'],
                    row['subscription'],  # COALESCE в SQL уже обеспечивает значение
                    created_date
                ])

            self.print_table(headers, rows, [6, 13, 20, 20, 15, 20])

        except Exception as e:
            logger.error(f"Ошибка при показе пользователей: {e}")
            print(f"❌ Ошибка: {e}")

    async def find_user_by_id(self):
        """Найти пользователя по Telegram ID"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if user:
                await self.show_user_details(user)
            else:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
        except Exception as e:
            logger.error(f"Ошибка при поиске пользователя: {e}")
            print(f"❌ Ошибка: {e}")

    async def find_user_by_username(self):
        """Найти пользователя по username"""
        username = self.safe_input("\n🔍 Введите username (без @): ").strip()

        try:
            result = await self.db.pool.fetch("""
                SELECT * FROM users WHERE username ILIKE $1
            """, f"%{username}%")

            if result:
                print(f"\n✅ Найдено пользователей: {len(result)}")
                for user in result:
                    await self.show_user_details(dict(user))
            else:
                print(f"❌ Пользователи с username '{username}' не найдены")
        except Exception as e:
            logger.error(f"Ошибка при поиске пользователя: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_user_details(self, user):
        """Показать детальную информацию о пользователе"""
        print("\n" + "="*60)
        print("👤 ИНФОРМАЦИЯ О ПОЛЬЗОВАТЕЛЕ")
        print("="*60)
        print(f"🆔 ID в БД: {user['id']}")
        print(f"📱 Telegram ID: {user['telegram_id']}")
        print(f"👤 Username: @{user.get('username', 'N/A')}")
        print(f"📛 Nickname: {user.get('nickname', 'N/A')}")
        print(f"💎 Подписка ID: {user.get('subscription_id', 'N/A')}")
        print(f"🌍 Язык: {user.get('lang', 'N/A')}")
        print(f"📅 Создан: {user.get('created_at', 'N/A')}")
        print("="*60)

    async def show_user_limits(self):
        """Показать лимиты пользователя"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            # Получаем пользователя
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            # Получаем подписку с кастомными лимитами
            subscription = await self.db.pool.fetchrow("""
                SELECT s.*,
                       us.bits_used, us.loops_used, us.expires_at,
                       us.custom_beats_limit, us.custom_loops_limit, us.is_permanent
                FROM subscriptions s
                LEFT JOIN user_subscriptions us ON us.subscription_id = s.id AND us.user_id = $1
                WHERE s.id = $2
            """, user['id'], user['subscription_id'])

            # Определяем реальные лимиты (кастомные переопределяют стандартные)
            beats_limit = subscription.get('custom_beats_limit') or subscription['beats_limit']
            loops_limit = subscription.get('custom_loops_limit') or subscription['loops_limit']
            is_custom = subscription.get('custom_beats_limit') is not None or subscription.get('custom_loops_limit') is not None
            is_permanent = subscription.get('is_permanent', False)

            print("\n" + "="*60)
            print(f"💎 ЛИМИТЫ ПОЛЬЗОВАТЕЛЯ @{user.get('username', user['telegram_id'])}")
            print("="*60)
            print(f"📦 Подписка: {subscription['name']}")

            if is_custom:
                print(f"⭐ Кастомные лимиты: {'Да' if is_custom else 'Нет'}")
                if subscription.get('custom_beats_limit'):
                    print(f"🎵 Биты (кастомные): {subscription.get('bits_used', 0)}/{subscription['custom_beats_limit']}")
                else:
                    print(f"🎵 Биты: {subscription.get('bits_used', 0)}/{subscription['beats_limit']}")

                if subscription.get('custom_loops_limit'):
                    print(f"🔄 Лупы (кастомные): {subscription.get('loops_used', 0)}/{subscription['custom_loops_limit']}")
                else:
                    print(f"🔄 Лупы: {subscription.get('loops_used', 0)}/{subscription['loops_limit']}")
            else:
                print(f"🎵 Биты: {subscription.get('bits_used', 0)}/{subscription['beats_limit']}")
                print(f"🔄 Лупы: {subscription.get('loops_used', 0)}/{subscription['loops_limit']}")

            if is_permanent:
                print(f"♾️  Постоянная подписка: Да (не сбрасывается)")
            elif subscription.get('expires_at'):
                print(f"⏰ Истекает: {subscription['expires_at']}")
            else:
                print(f"⏰ Истекает: Бессрочно")

            print("="*60)

        except Exception as e:
            logger.error(f"Ошибка при показе лимитов: {e}")
            print(f"❌ Ошибка: {e}")

    async def add_user_limits(self):
        """Добавить лимиты пользователю"""
        print("\n" + "="*60)
        print("➕ ДОБАВЛЕНИЕ ЛИМИТОВ ПОЛЬЗОВАТЕЛЮ")
        print("="*60)

        telegram_id = self.safe_input("🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            # Получаем пользователя
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            # Показываем доступные подписки
            subscriptions = await self.db.pool.fetch("SELECT * FROM subscriptions ORDER BY id")
            print("\n📦 Доступные подписки:")
            for sub in subscriptions:
                print(f"  {sub['id']}. {sub['name']} - "
                      f"Биты: {sub['beats_limit']}, Лупы: {sub['loops_limit']}")

            subscription_id = self.safe_input("\n💎 Введите ID подписки для добавления: ").strip()
            if not subscription_id.isdigit():
                print("❌ ID подписки должен быть числом")
                return

            subscription_id = int(subscription_id)
            subscription = await self.db.pool.fetchrow(
                "SELECT * FROM subscriptions WHERE id = $1", subscription_id
            )

            if not subscription:
                print(f"❌ Подписка с ID {subscription_id} не найдена")
                return

            # Спрашиваем срок действия
            print("\n⏰ Срок действия:")
            print("  1. 30 дней")
            print("  2. 90 дней")
            print("  3. 365 дней")
            print("  4. Бессрочно")
            print("  5. Свой срок")

            duration_choice = self.safe_input("\nВыберите срок: ").strip()

            expires_at = None
            if duration_choice == "1":
                expires_at = datetime.now() + timedelta(days=30)
            elif duration_choice == "2":
                expires_at = datetime.now() + timedelta(days=90)
            elif duration_choice == "3":
                expires_at = datetime.now() + timedelta(days=365)
            elif duration_choice == "4":
                expires_at = None
            elif duration_choice == "5":
                days = self.safe_input("Введите количество дней: ").strip()
                if days.isdigit():
                    expires_at = datetime.now() + timedelta(days=int(days))
                else:
                    print("❌ Неверный формат")
                    return
            else:
                print("❌ Неверный выбор")
                return

            # Добавляем/обновляем подписку
            await self.db.pool.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used)
                VALUES ($1, $2, $3, 0, 0)
                ON CONFLICT (user_id, subscription_id)
                DO UPDATE SET
                    expires_at = EXCLUDED.expires_at,
                    bits_used = 0,
                    loops_used = 0,
                    updated_at = CURRENT_TIMESTAMP
            """, user['id'], subscription_id, expires_at)

            # Обновляем subscription_id в таблице users
            await self.db.pool.execute("""
                UPDATE users SET subscription_id = $1, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
            """, subscription_id, user['id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            # Обновляем материализованное представление для актуализации данных
            try:
                await self.db.refresh_user_limits_view(int(telegram_id))
                logger.info(f"Материализованное представление обновлено для пользователя {telegram_id}")
            except Exception as e:
                logger.warning(f"Не удалось обновить материализованное представление: {e}")

            print("\n✅ Лимиты успешно добавлены!")
            print(f"📦 Подписка: {subscription['name']}")
            print(f"🎵 Биты: 0/{subscription['beats_limit']}")
            print(f"🔄 Лупы: 0/{subscription['loops_limit']}")
            if expires_at:
                print(f"⏰ Истекает: {expires_at}")
            else:
                print(f"⏰ Истекает: Бессрочно")

        except Exception as e:
            logger.error(f"Ошибка при добавлении лимитов: {e}")
            print(f"❌ Ошибка: {e}")

    async def reset_user_limits(self):
        """Сбросить использованные лимиты"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            confirm = self.safe_input("\n⚠️  Сбросить использованные лимиты? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отменено")
                return

            await self.db.pool.execute("""
                UPDATE user_subscriptions
                SET bits_used = 0, loops_used = 0, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = $1
            """, user['id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            # Обновляем материализованное представление для актуализации данных
            try:
                await self.db.refresh_user_limits_view(int(telegram_id))
                logger.info(f"Материализованное представление обновлено для пользователя {telegram_id}")
            except Exception as e:
                logger.warning(f"Не удалось обновить материализованное представление: {e}")

            print("✅ Лимиты успешно сброшены!")

        except Exception as e:
            logger.error(f"Ошибка при сбросе лимитов: {e}")
            print(f"❌ Ошибка: {e}")

    async def change_user_subscription(self):
        """Изменить подписку пользователя"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            # Показываем доступные подписки
            subscriptions = await self.db.pool.fetch("SELECT * FROM subscriptions ORDER BY id")
            print("\n📦 Доступные подписки:")
            for sub in subscriptions:
                print(f"  {sub['id']}. {sub['name']} - "
                      f"Биты: {sub['beats_limit']}, Лупы: {sub['loops_limit']}")

            new_sub_id = self.safe_input("\n💎 Введите новый ID подписки: ").strip()
            if not new_sub_id.isdigit():
                print("❌ ID подписки должен быть числом")
                return

            await self.db.pool.execute("""
                UPDATE users SET subscription_id = $1, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
            """, int(new_sub_id), user['id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            # Обновляем материализованное представление для актуализации данных
            try:
                await self.db.refresh_user_limits_view(int(telegram_id))
                logger.info(f"Материализованное представление обновлено для пользователя {telegram_id}")
            except Exception as e:
                logger.warning(f"Не удалось обновить материализованное представление: {e}")

            print("✅ Подписка успешно изменена!")

        except Exception as e:
            logger.error(f"Ошибка при изменении подписки: {e}")
            print(f"❌ Ошибка: {e}")

    async def extend_subscription(self):
        """Продлить подписку"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            days = self.safe_input("\n⏰ На сколько дней продлить? (или 0 для бессрочной): ").strip()
            if not days.isdigit():
                print("❌ Количество дней должно быть числом")
                return

            days = int(days)

            if days == 0:
                new_expires = None
                print("⚡ Устанавливаем бессрочную подписку...")
            else:
                # Получаем текущий срок (если запись существует)
                current = await self.db.pool.fetchval("""
                    SELECT expires_at FROM user_subscriptions
                    WHERE user_id = $1 AND subscription_id = $2
                """, user['id'], user['subscription_id'])

                # Если есть активная подписка - добавляем дни к ней, иначе к текущей дате
                if current and current > datetime.now():
                    new_expires = current + timedelta(days=days)
                    print(f"📅 Продлеваем существующую подписку с {current.strftime('%d.%m.%Y')} на {days} дней")
                else:
                    new_expires = datetime.now() + timedelta(days=days)
                    if current:
                        print(f"⏰ Подписка истекла {current.strftime('%d.%m.%Y')}, создаем новую на {days} дней")
                    else:
                        print(f"➕ Создаем новую подписку на {days} дней")

            # Сначала получаем текущие использованные лимиты (если запись существует)
            current_usage = await self.db.pool.fetchrow("""
                SELECT bits_used, loops_used FROM user_subscriptions
                WHERE user_id = $1 AND subscription_id = $2
            """, user['id'], user['subscription_id'])

            bits_used = current_usage['bits_used'] if current_usage else 0
            loops_used = current_usage['loops_used'] if current_usage else 0

            # Используем INSERT ... ON CONFLICT для создания записи если её нет
            # При этом сохраняем текущие использованные лимиты
            await self.db.pool.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used)
                VALUES ($1, $2, $3, $4, $5)
                ON CONFLICT (user_id, subscription_id)
                DO UPDATE SET
                    expires_at = EXCLUDED.expires_at,
                    updated_at = CURRENT_TIMESTAMP
            """, user['id'], user['subscription_id'], new_expires, bits_used, loops_used)

            # Инвалидируем кэш пользователя для обновления данных в боте
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                print("🔄 Кэш пользователя очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            # Обновляем материализованное представление для актуализации данных
            try:
                await self.db.refresh_user_limits_view(int(telegram_id))
                logger.info(f"Материализованное представление обновлено для пользователя {telegram_id}")
            except Exception as e:
                logger.warning(f"Не удалось обновить материализованное представление: {e}")

            print(f"✅ Подписка продлена до: {new_expires if new_expires else 'Бессрочно'}")

        except Exception as e:
            logger.error(f"Ошибка при продлении подписки: {e}")
            print(f"❌ Ошибка: {e}")

    async def reduce_subscription(self):
        """Уменьшить срок подписки"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            # Получаем текущий срок подписки
            current = await self.db.pool.fetchval("""
                SELECT expires_at FROM user_subscriptions
                WHERE user_id = $1 AND subscription_id = $2
            """, user['id'], user['subscription_id'])

            if not current:
                print("❌ У пользователя нет активной подписки в таблице user_subscriptions")
                return

            print(f"\n📅 Текущая дата истечения: {current.strftime('%d.%m.%Y %H:%M')}")

            if current <= datetime.now():
                print("⚠️  Подписка уже истекла")

            days = self.safe_input("\n⏱️  На сколько дней уменьшить? ").strip()
            if not days.isdigit():
                print("❌ Количество дней должно быть числом")
                return

            days = int(days)
            if days <= 0:
                print("❌ Количество дней должно быть больше 0")
                return

            # Уменьшаем срок подписки
            new_expires = current - timedelta(days=days)

            print(f"📉 Новая дата истечения: {new_expires.strftime('%d.%m.%Y %H:%M')}")

            # Проверяем, не станет ли дата в прошлом
            if new_expires < datetime.now():
                print(f"⚠️  Внимание! Новая дата истечения будет в прошлом")
                print(f"   Подписка станет неактивной")

            confirm = self.safe_input("\n⚠️  Подтвердить уменьшение срока подписки? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отменено")
                return

            # Обновляем дату истечения
            await self.db.pool.execute("""
                UPDATE user_subscriptions
                SET expires_at = $1, updated_at = CURRENT_TIMESTAMP
                WHERE user_id = $2 AND subscription_id = $3
            """, new_expires, user['id'], user['subscription_id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                print("🔄 Кэш пользователя очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            # Обновляем материализованное представление для актуализации данных
            try:
                await self.db.refresh_user_limits_view(int(telegram_id))
                logger.info(f"Материализованное представление обновлено для пользователя {telegram_id}")
            except Exception as e:
                logger.warning(f"Не удалось обновить материализованное представление: {e}")

            print(f"\n✅ Срок подписки уменьшен на {days} дней")
            print(f"📅 Старая дата: {current.strftime('%d.%m.%Y %H:%M')}")
            print(f"📅 Новая дата: {new_expires.strftime('%d.%m.%Y %H:%M')}")

        except Exception as e:
            logger.error(f"Ошибка при уменьшении срока подписки: {e}")
            print(f"❌ Ошибка: {e}")

    async def set_custom_limits(self):
        """Установить кастомные лимиты пользователю"""
        print("\n" + "="*60)
        print("⭐ УСТАНОВКА КАСТОМНЫХ ЛИМИТОВ")
        print("="*60)

        telegram_id = self.safe_input("🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            print("\n💡 Кастомные лимиты переопределяют стандартные лимиты подписки")
            print("💡 Оставьте пустым если хотите использовать лимит подписки")

            # Запрос кастомных лимитов
            beats_input = self.safe_input("\n🎵 Кастомный лимит битов (или Enter для пропуска): ").strip()
            loops_input = self.safe_input("🔄 Кастомный лимит лупов (или Enter для пропуска): ").strip()

            custom_beats = int(beats_input) if beats_input.isdigit() else None
            custom_loops = int(loops_input) if loops_input.isdigit() else None

            if custom_beats is None and custom_loops is None:
                print("❌ Нужно указать хотя бы один кастомный лимит")
                return

            # Спрашиваем про постоянность
            print("\n♾️  Сделать лимиты постоянными?")
            print("  Постоянные лимиты:")
            print("    - НЕ сбрасываются автоматически")
            print("    - НЕ истекают")
            print("    - Действуют всегда")
            is_permanent_input = self.safe_input("\n♾️  Сделать постоянными? (yes/no): ").strip().lower()
            is_permanent = is_permanent_input == 'yes'

            # Обновляем или создаём запись
            await self.db.pool.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, custom_beats_limit, custom_loops_limit, is_permanent, bits_used, loops_used)
                VALUES ($1, $2, $3, $4, $5, 0, 0)
                ON CONFLICT (user_id, subscription_id)
                DO UPDATE SET
                    custom_beats_limit = EXCLUDED.custom_beats_limit,
                    custom_loops_limit = EXCLUDED.custom_loops_limit,
                    is_permanent = EXCLUDED.is_permanent,
                    updated_at = CURRENT_TIMESTAMP
            """, user['id'], user['subscription_id'], custom_beats, custom_loops, is_permanent)

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            print("\n✅ Кастомные лимиты установлены!")
            if custom_beats:
                print(f"🎵 Биты: {custom_beats}")
            if custom_loops:
                print(f"🔄 Лупы: {custom_loops}")
            if is_permanent:
                print(f"♾️  Постоянные: Да (не сбрасываются)")

        except Exception as e:
            logger.error(f"Ошибка при установке кастомных лимитов: {e}")
            print(f"❌ Ошибка: {e}")

    async def remove_custom_limits(self):
        """Удалить кастомные лимиты"""
        telegram_id = self.safe_input("\n🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            confirm = self.safe_input("\n⚠️  Удалить кастомные лимиты? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отменено")
                return

            await self.db.pool.execute("""
                UPDATE user_subscriptions
                SET custom_beats_limit = NULL,
                    custom_loops_limit = NULL,
                    is_permanent = FALSE,
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = $1
            """, user['id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            print("✅ Кастомные лимиты удалены! Используются стандартные лимиты подписки.")

        except Exception as e:
            logger.error(f"Ошибка при удалении кастомных лимитов: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_statistics(self):
        """Показать статистику"""
        try:
            stats = await self.db.pool.fetchrow("""
                SELECT
                    (SELECT COUNT(*) FROM users) as total_users,
                    (SELECT COUNT(*) FROM artists WHERE is_active = true) as active_artists,
                    (SELECT COUNT(*) FROM producers WHERE is_active = true) as active_producers,
                    (SELECT COUNT(*) FROM user_subscriptions WHERE expires_at > NOW() OR expires_at IS NULL) as active_subscriptions,
                    (SELECT COUNT(*) FROM user_subscriptions WHERE custom_beats_limit IS NOT NULL OR custom_loops_limit IS NOT NULL) as custom_limits_users
            """)

            print("\n" + "="*60)
            print("📊 СТАТИСТИКА")
            print("="*60)
            print(f"👥 Всего пользователей: {stats['total_users']}")
            print(f"🎤 Активных артистов: {stats['active_artists']}")
            print(f"🎛️  Активных продюсеров: {stats['active_producers']}")
            print(f"💎 Активных подписок: {stats['active_subscriptions']}")
            print(f"⭐ С кастомными лимитами: {stats['custom_limits_users']}")
            print("="*60)

        except Exception as e:
            logger.error(f"Ошибка при показе статистики: {e}")
            print(f"❌ Ошибка: {e}")

    # ==================== УПРАВЛЕНИЕ ПОДПИСКАМИ ====================

    async def subscriptions_menu(self):
        """Меню управления подписками"""
        while True:
            print("\n" + "="*60)
            print("💳 УПРАВЛЕНИЕ ПОДПИСКАМИ")
            print("="*60)
            print("\n📋 Доступные действия:")
            print("  1. 📋 Показать все подписки")
            print("  2. ✏️  Редактировать подписку")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_subscriptions()
            elif choice == "2":
                await self.edit_subscription()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_subscriptions(self):
        """Показать все подписки"""
        try:
            subscriptions = await self.db.pool.fetch("""
                SELECT id, name, name_ru, name_en,
                       price, price_ru, price_en, price_xtr,
                       beats_limit, loops_limit, duration_days, is_active
                FROM subscriptions
                ORDER BY id
            """)

            if not subscriptions:
                print("\n📋 В базе нет подписок")
                return

            print(f"\n💳 СПИСОК ПОДПИСОК")
            print("=" * 160)

            for sub in subscriptions:
                status = "✅ Активна" if sub['is_active'] else "❌ Неактивна"
                print(f"\n🆔 ID: {sub['id']}")
                print(f"📛 Название: {sub.get('name') or sub.get('name_ru') or sub.get('name_en') or 'Без названия'}")
                print(f"   🇷🇺 RU: {sub.get('name_ru') or '—'}")
                print(f"   🇬🇧 EN: {sub.get('name_en') or '—'}")
                print(f"💰 Цены:")
                print(f"   💵 USD: ${sub.get('price', 0)}")
                print(f"   🇷🇺 RUB: {sub.get('price_ru', 0)} ₽")
                print(f"   🇬🇧 GBP: £{sub.get('price_en', 0)}")
                print(f"   ⭐ Stars: {sub.get('price_xtr', 0)} XTR")
                print(f"🎵 Биты: {sub['beats_limit']}")
                print(f"🔄 Лупы: {sub['loops_limit']}")
                print(f"⏱️  Длительность: {sub['duration_days']} дней")
                print(f"📊 Статус: {status}")
                print("-" * 80)

        except Exception as e:
            logger.error(f"Ошибка при показе подписок: {e}")
            print(f"❌ Ошибка: {e}")

    async def edit_subscription(self):
        """Редактировать подписку"""
        try:
            # Показываем список подписок
            await self.show_all_subscriptions()

            sub_id = self.safe_input("\n🆔 Введите ID подписки для редактирования: ").strip()
            if not sub_id.isdigit():
                print("❌ ID должен быть числом")
                return

            sub_id = int(sub_id)

            # Получаем текущие данные подписки
            subscription = await self.db.pool.fetchrow("""
                SELECT * FROM subscriptions WHERE id = $1
            """, sub_id)

            if not subscription:
                print(f"❌ Подписка с ID {sub_id} не найдена")
                return

            print(f"\n✏️  РЕДАКТИРОВАНИЕ ПОДПИСКИ: {subscription.get('name') or subscription.get('name_ru') or 'ID ' + str(sub_id)}")
            print("="*80)
            print("💡 Оставьте поле пустым, чтобы не изменять значение")
            print("="*80)

            # Названия
            print("\n📛 НАЗВАНИЯ:")
            name = self.safe_input(f"   Базовое название (текущее: '{subscription.get('name') or '—'}'): ").strip()
            name_ru = self.safe_input(f"   🇷🇺 Русское (текущее: '{subscription.get('name_ru') or '—'}'): ").strip()
            name_en = self.safe_input(f"   🇬🇧 Английское (текущее: '{subscription.get('name_en') or '—'}'): ").strip()

            # Описания
            print("\n📝 ОПИСАНИЯ:")
            desc_ru = self.safe_input(f"   🇷🇺 Описание RU (текущее: '{subscription.get('description_ru') or '—'}'): ").strip()
            desc_en = self.safe_input(f"   🇬🇧 Описание EN (текущее: '{subscription.get('description_en') or '—'}'): ").strip()

            # Цены
            print("\n💰 ЦЕНЫ:")
            price = self.safe_input(f"   💵 USD (текущая: ${subscription.get('price', 0)}): ").strip()
            price_ru = self.safe_input(f"   🇷🇺 RUB (текущая: {subscription.get('price_ru', 0)} ₽): ").strip()
            price_en = self.safe_input(f"   🇬🇧 GBP (текущая: £{subscription.get('price_en', 0)}): ").strip()
            price_xtr = self.safe_input(f"   ⭐ Stars (текущая: {subscription.get('price_xtr', 0)} XTR): ").strip()

            # Формируем запрос на обновление
            updates = []
            params = []
            param_count = 1

            if name:
                updates.append(f"name = ${param_count}")
                params.append(name)
                param_count += 1

            if name_ru:
                updates.append(f"name_ru = ${param_count}")
                params.append(name_ru)
                param_count += 1

            if name_en:
                updates.append(f"name_en = ${param_count}")
                params.append(name_en)
                param_count += 1

            if desc_ru:
                updates.append(f"description_ru = ${param_count}")
                params.append(desc_ru)
                param_count += 1

            if desc_en:
                updates.append(f"description_en = ${param_count}")
                params.append(desc_en)
                param_count += 1

            if price:
                try:
                    price_float = float(price)
                    updates.append(f"price = ${param_count}")
                    params.append(price_float)
                    param_count += 1
                except ValueError:
                    print(f"⚠️  Неверный формат цены USD: {price}, пропускаем")

            if price_ru:
                try:
                    price_ru_float = float(price_ru)
                    updates.append(f"price_ru = ${param_count}")
                    params.append(price_ru_float)
                    param_count += 1
                except ValueError:
                    print(f"⚠️  Неверный формат цены RUB: {price_ru}, пропускаем")

            if price_en:
                try:
                    price_en_float = float(price_en)
                    updates.append(f"price_en = ${param_count}")
                    params.append(price_en_float)
                    param_count += 1
                except ValueError:
                    print(f"⚠️  Неверный формат цены GBP: {price_en}, пропускаем")

            if price_xtr and price_xtr.isdigit():
                updates.append(f"price_xtr = ${param_count}")
                params.append(int(price_xtr))
                param_count += 1

            if not updates:
                print("\n❌ Не указано ни одного изменения")
                return

            # Добавляем ID подписки в конец параметров
            params.append(sub_id)

            # Формируем и выполняем запрос
            query = f"""
                UPDATE subscriptions
                SET {', '.join(updates)}
                WHERE id = ${param_count}
            """

            await self.db.pool.execute(query, *params)

            # Очищаем кэш
            try:
                from unified_cache_system import cache_service
                await cache_service.delete(f'subscription:{sub_id}')
                await cache_service.delete('subscriptions:all')
                logger.info(f"Кэш подписок очищен для ID {sub_id}")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            print(f"\n✅ Подписка ID {sub_id} успешно обновлена!")

            # Показываем обновленные данные
            updated = await self.db.pool.fetchrow("""
                SELECT * FROM subscriptions WHERE id = $1
            """, sub_id)

            print("\n📊 ОБНОВЛЕННЫЕ ДАННЫЕ:")
            print(f"   📛 Название: {updated.get('name') or updated.get('name_ru') or '—'}")
            print(f"   🇷🇺 RU: {updated.get('name_ru') or '—'}")
            print(f"   🇬🇧 EN: {updated.get('name_en') or '—'}")
            print(f"   💵 USD: ${updated.get('price', 0)}")
            print(f"   🇷🇺 RUB: {updated.get('price_ru', 0)} ₽")
            print(f"   🇬🇧 GBP: £{updated.get('price_en', 0)}")
            print(f"   ⭐ Stars: {updated.get('price_xtr', 0)} XTR")

        except Exception as e:
            logger.error(f"Ошибка при редактировании подписки: {e}")
            print(f"❌ Ошибка: {e}")

    # ==================== УПРАВЛЕНИЕ ПЛАТЕЖАМИ ====================

    async def payments_menu(self):
        """Меню управления платежами"""
        while True:
            print("\n" + "="*60)
            print("💰 УПРАВЛЕНИЕ ПЛАТЕЖАМИ")
            print("="*60)
            print("\n📋 Доступные действия:")
            print("  1. 📋 Показать все платежи")
            print("  2. 🔍 Детали платежа (по ID)")
            print("  3. 📊 Статистика платежей")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_payments()
            elif choice == "2":
                await self.show_payment_details()
            elif choice == "3":
                await self.show_payments_statistics()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_payments(self):
        """Показать все платежи"""
        try:
            payments = await self.db.pool.fetch("""
                SELECT
                    rp.id,
                    rp.payment_date,
                    rp.payment_amount,
                    rp.payment_amount_stars,
                    rp.subscription_name,
                    rp.status,
                    rp.promocode_code,
                    u.telegram_id as user_telegram_id,
                    u.username as user_username,
                    u.nickname as user_nickname,
                    p.telegram_id as partner_telegram_id,
                    p.username as partner_username,
                    p.nickname as partner_nickname,
                    pc.discount_percent,
                    pc.payment_split
                FROM referral_payments rp
                JOIN users u ON rp.user_id = u.id
                JOIN users p ON rp.partner_id = p.id
                LEFT JOIN partner_promocodes pc ON rp.promocode_id = pc.id
                ORDER BY rp.payment_date DESC
            """)

            if not payments:
                print("\n📋 В базе нет платежей")
                return

            print(f"\n💰 СПИСОК ПЛАТЕЖЕЙ (всего: {len(payments)})")
            print("=" * 160)

            headers = ["ID", "Дата", "Пользователь", "Подписка", "Сумма $", "Stars", "Промокод", "Скидка %", "Партнер %", "Статус"]
            rows = []

            for payment in payments:
                payment_date = payment['payment_date'].strftime('%d.%m.%Y %H:%M') if payment['payment_date'] else '—'
                user_name = f"@{payment['user_username']}" if payment['user_username'] else payment['user_nickname'] or f"ID{payment['user_telegram_id']}"
                partner_name = f"@{payment['partner_username']}" if payment['partner_username'] else payment['partner_nickname'] or f"ID{payment['partner_telegram_id']}"

                rows.append([
                    payment['id'],
                    payment_date,
                    user_name[:15],
                    payment['subscription_name'][:10] if payment['subscription_name'] else '—',
                    f"${payment['payment_amount']:.2f}",
                    f"{payment['payment_amount_stars']} ⭐" if payment['payment_amount_stars'] else '—',
                    payment['promocode_code'][:10] if payment['promocode_code'] else '—',
                    f"{payment['discount_percent']}%" if payment['discount_percent'] else '0%',
                    f"{payment['payment_split']}%" if payment['payment_split'] else '—',
                    "✅" if payment['status'] == 'completed' else "❌"
                ])

            self.print_table(headers, rows, [4, 16, 15, 12, 10, 10, 12, 10, 10, 7])

            print(f"\n💡 Используйте опцию '2' для просмотра деталей конкретного платежа")

        except Exception as e:
            logger.error(f"Ошибка при показе платежей: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_payment_details(self):
        """Показать детали конкретного платежа"""
        payment_id = self.safe_input("\n🔍 Введите ID платежа: ").strip()

        if not payment_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            payment = await self.db.pool.fetchrow("""
                SELECT
                    rp.*,
                    u.telegram_id as user_telegram_id,
                    u.username as user_username,
                    u.nickname as user_nickname,
                    p.telegram_id as partner_telegram_id,
                    p.username as partner_username,
                    p.nickname as partner_nickname,
                    pc.discount_percent,
                    pc.payment_split,
                    pc.code as promo_code
                FROM referral_payments rp
                JOIN users u ON rp.user_id = u.id
                JOIN users p ON rp.partner_id = p.id
                LEFT JOIN partner_promocodes pc ON rp.promocode_id = pc.id
                WHERE rp.id = $1
            """, int(payment_id))

            if not payment:
                print(f"❌ Платеж с ID {payment_id} не найден")
                return

            # Рассчитываем суммы
            total_amount = float(payment['payment_amount'])
            discount_percent = payment['discount_percent'] or 0
            partner_split = payment['payment_split'] or 0

            discount_amount = total_amount * (discount_percent / 100)
            amount_after_discount = total_amount - discount_amount
            partner_amount = total_amount * (partner_split / 100)
            admin_amount = total_amount - partner_amount

            print("\n" + "="*80)
            print(f"💰 ДЕТАЛИ ПЛАТЕЖА #{payment['id']}")
            print("="*80)

            print(f"\n📅 ОБЩАЯ ИНФОРМАЦИЯ:")
            print(f"   Дата: {payment['payment_date'].strftime('%d.%m.%Y %H:%M:%S')}")
            print(f"   Статус: {'✅ Завершен' if payment['status'] == 'completed' else '❌ Не завершен'}")
            print(f"   Подписка: {payment['subscription_name'] or '—'}")

            print(f"\n👤 ПОЛЬЗОВАТЕЛЬ:")
            user_display = f"@{payment['user_username']}" if payment['user_username'] else payment['user_nickname'] or "Без имени"
            print(f"   Telegram ID: {payment['user_telegram_id']}")
            print(f"   Username/Nickname: {user_display}")

            print(f"\n🤝 ПАРТНЕР:")
            partner_display = f"@{payment['partner_username']}" if payment['partner_username'] else payment['partner_nickname'] or "Без имени"
            print(f"   Telegram ID: {payment['partner_telegram_id']}")
            print(f"   Username/Nickname: {partner_display}")

            print(f"\n🎟️  ПРОМОКОД:")
            if payment['promo_code']:
                print(f"   Код: {payment['promo_code']}")
                print(f"   Скидка: {discount_percent}%")
                print(f"   Сумма скидки: ${discount_amount:.2f}")
            else:
                print(f"   Промокод не применялся")

            print(f"\n💵 ФИНАНСЫ (USD):")
            print(f"   Полная цена: ${total_amount:.2f}")
            if discount_amount > 0:
                print(f"   Скидка: -${discount_amount:.2f} ({discount_percent}%)")
                print(f"   Итого к оплате: ${amount_after_discount:.2f}")
            print(f"   Партнер получает: ${partner_amount:.2f} ({partner_split}%)")
            print(f"   Админ получает: ${admin_amount:.2f} ({100-partner_split}%)")

            print(f"\n⭐ ФИНАНСЫ (STARS):")
            if payment['payment_amount_stars']:
                stars = payment['payment_amount_stars']
                partner_stars = int(stars * (partner_split / 100))
                admin_stars = stars - partner_stars
                print(f"   Полная цена: {stars} ⭐")
                print(f"   Партнер получает: {partner_stars} ⭐ ({partner_split}%)")
                print(f"   Админ получает: {admin_stars} ⭐ ({100-partner_split}%)")
            else:
                print(f"   Оплата звездами не производилась")

            print("="*80)

        except Exception as e:
            logger.error(f"Ошибка при показе деталей платежа: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_payments_statistics(self):
        """Показать статистику платежей"""
        try:
            # Общая статистика
            stats = await self.db.pool.fetchrow("""
                SELECT
                    COUNT(*) as total_payments,
                    COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed_payments,
                    COALESCE(SUM(CASE WHEN status = 'completed' THEN payment_amount ELSE 0 END), 0) as total_amount_usd,
                    COALESCE(SUM(CASE WHEN status = 'completed' THEN payment_amount_stars ELSE 0 END), 0) as total_amount_stars
                FROM referral_payments
            """)

            # Статистика по партнерам
            partner_stats = await self.db.pool.fetch("""
                SELECT
                    p.telegram_id,
                    p.username,
                    p.nickname,
                    COUNT(*) as payments_count,
                    COALESCE(SUM(rp.payment_amount), 0) as total_revenue_usd,
                    COALESCE(SUM(rp.payment_amount_stars), 0) as total_revenue_stars,
                    COALESCE(AVG(pc.payment_split), 20) as avg_split
                FROM referral_payments rp
                JOIN users p ON rp.partner_id = p.id
                LEFT JOIN partner_promocodes pc ON rp.promocode_id = pc.id
                WHERE rp.status = 'completed'
                GROUP BY p.id, p.telegram_id, p.username, p.nickname
                ORDER BY total_revenue_usd DESC
            """)

            # Расчет долей
            total_usd = float(stats['total_amount_usd'])
            total_stars = int(stats['total_amount_stars'])

            # Подсчет долей партнеров и админа
            partner_total_usd = 0
            partner_total_stars = 0

            print("\n" + "="*80)
            print("📊 СТАТИСТИКА ПЛАТЕЖЕЙ")
            print("="*80)

            print(f"\n💰 ОБЩАЯ СТАТИСТИКА:")
            print(f"   Всего платежей: {stats['total_payments']}")
            print(f"   Завершенных: {stats['completed_payments']}")
            print(f"   Общая сумма USD: ${total_usd:.2f}")
            print(f"   Общая сумма Stars: {total_stars} ⭐")

            if partner_stats:
                print(f"\n👥 СТАТИСТИКА ПО ПАРТНЕРАМ:")
                print("-" * 80)

                for partner in partner_stats:
                    partner_display = f"@{partner['username']}" if partner['username'] else partner['nickname'] or f"ID{partner['telegram_id']}"
                    avg_split = float(partner['avg_split'])
                    revenue_usd = float(partner['total_revenue_usd'])
                    revenue_stars = int(partner['total_revenue_stars'])

                    partner_share_usd = revenue_usd * (avg_split / 100)
                    partner_share_stars = int(revenue_stars * (avg_split / 100))

                    partner_total_usd += partner_share_usd
                    partner_total_stars += partner_share_stars

                    print(f"\n   🤝 Партнер: {partner_display} (ID: {partner['telegram_id']})")
                    print(f"      Платежей: {partner['payments_count']}")
                    print(f"      Общий оборот USD: ${revenue_usd:.2f}")
                    print(f"      Доля партнера USD: ${partner_share_usd:.2f} ({avg_split:.0f}%)")
                    if revenue_stars > 0:
                        print(f"      Общий оборот Stars: {revenue_stars} ⭐")
                        print(f"      Доля партнера Stars: {partner_share_stars} ⭐ ({avg_split:.0f}%)")

            # Расчет доли администратора
            admin_share_usd = total_usd - partner_total_usd
            admin_share_stars = total_stars - partner_total_stars

            print(f"\n" + "="*80)
            print(f"👨‍💼 ДОЛЯ АДМИНИСТРАТОРА:")
            print(f"   USD: ${admin_share_usd:.2f} ({(admin_share_usd/total_usd*100) if total_usd > 0 else 0:.1f}%)")
            if total_stars > 0:
                print(f"   Stars: {admin_share_stars} ⭐ ({(admin_share_stars/total_stars*100) if total_stars > 0 else 0:.1f}%)")

            print(f"\n🤝 ДОЛЯ ПАРТНЕРОВ (СУММАРНО):")
            print(f"   USD: ${partner_total_usd:.2f} ({(partner_total_usd/total_usd*100) if total_usd > 0 else 0:.1f}%)")
            if total_stars > 0:
                print(f"   Stars: {partner_total_stars} ⭐ ({(partner_total_stars/total_stars*100) if total_stars > 0 else 0:.1f}%)")

            print("="*80)

        except Exception as e:
            logger.error(f"Ошибка при показе статистики платежей: {e}")
            print(f"❌ Ошибка: {e}")

    # ==================== УПРАВЛЕНИЕ АРТИСТАМИ ====================

    async def artists_menu(self):
        """Меню управления артистами"""
        while True:
            print("\n" + "="*60)
            print("🎤 УПРАВЛЕНИЕ АРТИСТАМИ")
            print("="*60)
            print("  1. 📋 Показать всех артистов")
            print("  2. ➕ Добавить нового артиста")
            print("  3. 🗑️  Удалить артиста")
            print("  4. 🏷️  Изменить категорию артиста")
            print("  5. 🔗 Добавить/обновить референс")
            print("  6. 👥 Изменить макс. кол-во людей")
            print("  7. 🔄 Изменить статус (активен/неактивен)")
            print("  8. 🔍 Поиск артистов")
            print("  9. 📊 Статистика артистов")
            print(" 10. 🔒 Управление уровнями доступа")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_artists()
            elif choice == "2":
                await self.add_artist()
            elif choice == "3":
                await self.delete_artist()
            elif choice == "4":
                await self.change_artist_category()
            elif choice == "5":
                await self.add_artist_reference()
            elif choice == "6":
                await self.change_artist_max_people()
            elif choice == "7":
                await self.toggle_artist_status()
            elif choice == "8":
                await self.search_artists()
            elif choice == "9":
                await self.show_artists_statistics()
            elif choice == "10":
                await self.manage_artist_access_levels()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_artists(self):
        """Показать всех артистов"""
        try:
            artists = await self.db.pool.fetch("""
                SELECT id, name, category, max_people, reference, is_active, created_at
                FROM artists
                ORDER BY category, name
            """)

            if not artists:
                print("\n📋 В базе нет артистов")
                return

            print(f"\n🎤 СПИСОК ВСЕХ АРТИСТОВ")
            print("=" * 100)

            # Группируем по категориям
            categories = {}
            for artist in artists:
                category = artist['category']
                if category not in categories:
                    categories[category] = []
                categories[category].append(artist)

            # Выводим таблицу для каждой категории
            for category in sorted(categories.keys()):
                print(f"\n🏷️  Категория: {category}")

                headers = ["ID", "Статус", "Имя", "Макс. людей", "Референс"]
                rows = []

                for artist in categories[category]:
                    status = "✅" if artist['is_active'] else "❌"
                    reference = "Есть" if artist['reference'] else "—"

                    rows.append([
                        artist['id'],
                        status,
                        artist['name'],
                        artist['max_people'],
                        reference
                    ])

                self.print_table(headers, rows, [6, 8, 35, 14, 12])

        except Exception as e:
            print(f"❌ Ошибка при получении списка артистов: {e}")

    async def add_artist(self):
        """Добавить нового артиста"""
        print("\n➕ Добавление нового артиста")
        print("-" * 40)

        name = self.safe_input("📝 Введите имя артиста: ").strip()
        if not name:
            print("❌ Имя не может быть пустым")
            return

        # Проверка на существование
        existing = await self.db.pool.fetchval(
            "SELECT id FROM artists WHERE LOWER(name) = LOWER($1)",
            name
        )
        if existing:
            print(f"❌ Артист '{name}' уже существует (ID: {existing})")
            return

        # Выбор категории
        print("\n📂 Выберите категорию:")
        print("  1. MAINSTREAM")
        print("  2. UNDERGROUND")
        print("  3. DRILL")
        print("  4. ROCK")
        print("  5. MAJOR")
        print("  6. RU")
        print("  7. OTHER")

        category_choice = self.safe_input("Выбор (1-7): ").strip()
        categories = {
            '1': 'MAINSTREAM',
            '2': 'UNDERGROUND',
            '3': 'DRILL',
            '4': 'ROCK',
            '5': 'MAJOR',
            '6': 'RU',
            '7': 'OTHER'
        }
        category = categories.get(category_choice, 'UNDERGROUND')

        # Ввод максимального количества людей
        max_people_input = self.safe_input("👥 Максимальное кол-во людей в бите (по умолчанию 1): ").strip()
        try:
            max_people = int(max_people_input) if max_people_input else 1
            if max_people < 1:
                max_people = 1
        except:
            max_people = 1

        # Ввод референса
        reference = self.safe_input("🔗 Ссылка на референс (Enter для пропуска): ").strip() or None

        # Активность
        is_active_input = self.safe_input("✅ Активен? (yes/no, по умолчанию yes): ").strip().lower()
        is_active = is_active_input != 'no'

        try:
            artist_id = await self.db.pool.fetchval("""
                INSERT INTO artists (name, category, max_people, reference, is_active)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING id
            """, name, category, max_people, reference, is_active)

            print(f"\n✅ Артист '{name}' успешно добавлен (ID: {artist_id})")
            print(f"   Категория: {category}")
            print(f"   Макс. людей: {max_people}")
            print(f"   Референс: {'Да' if reference else 'Нет'}")
            print(f"   Статус: {'Активен' if is_active else 'Неактивен'}")

        except Exception as e:
            print(f"❌ Ошибка при добавлении артиста: {e}")

    async def delete_artist(self):
        """Удалить артиста"""
        print("\n🗑️  Удаление артиста")
        print("-" * 40)

        artist_input = self.safe_input("🔢 Введите ID артиста для удаления (или имя): ").strip()
        if not artist_input:
            print("❌ Отмена удаления")
            return

        try:
            # Поиск артиста
            if artist_input.isdigit():
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE id = $1",
                    int(artist_input)
                )
            else:
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE LOWER(name) = LOWER($1)",
                    artist_input
                )

            if not artist:
                print(f"❌ Артист '{artist_input}' не найден")
                return

            print(f"\n⚠️  Вы уверены, что хотите удалить артиста:")
            print(f"   ID: {artist['id']}")
            print(f"   Имя: {artist['name']}")
            print(f"   Категория: {artist['category']}")

            confirm = self.safe_input("\nПодтвердить удаление? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отмена удаления")
                return

            await self.db.pool.execute(
                "DELETE FROM artists WHERE id = $1",
                artist['id']
            )

            print(f"✅ Артист '{artist['name']}' успешно удален")

        except Exception as e:
            print(f"❌ Ошибка при удалении артиста: {e}")

    async def change_artist_category(self):
        """Изменить категорию артиста"""
        print("\n🏷️  Изменение категории артиста")
        print("-" * 40)

        artist_input = self.safe_input("🔢 Введите ID артиста (или имя): ").strip()
        if not artist_input:
            print("❌ Отмена изменения")
            return

        try:
            # Поиск артиста
            if artist_input.isdigit():
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE id = $1",
                    int(artist_input)
                )
            else:
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE LOWER(name) = LOWER($1)",
                    artist_input
                )

            if not artist:
                print(f"❌ Артист '{artist_input}' не найден")
                return

            print(f"\n🎤 Артист: {artist['name']}")
            print(f"   Текущая категория: {artist['category']}")

            print("\n📂 Выберите новую категорию:")
            print("  1. MAINSTREAM")
            print("  2. UNDERGROUND")
            print("  3. DRILL")
            print("  4. ROCK")
            print("  5. MAJOR")
            print("  6. RU")
            print("  7. OTHER")

            category_choice = self.safe_input("Выбор (1-7): ").strip()
            categories = {
                '1': 'MAINSTREAM',
                '2': 'UNDERGROUND',
                '3': 'DRILL',
                '4': 'ROCK',
                '5': 'MAJOR',
                '6': 'RU',
                '7': 'OTHER'
            }
            new_category = categories.get(category_choice)

            if not new_category:
                print("❌ Неверный выбор")
                return

            if new_category == artist['category']:
                print("ℹ️  Категория не изменилась")
                return

            await self.db.pool.execute(
                "UPDATE artists SET category = $1 WHERE id = $2",
                new_category, artist['id']
            )

            print(f"✅ Категория артиста '{artist['name']}' изменена:")
            print(f"   {artist['category']} → {new_category}")

        except Exception as e:
            print(f"❌ Ошибка при изменении категории: {e}")

    async def add_artist_reference(self):
        """Добавить или обновить референс артиста"""
        print("\n🔗 Добавление/обновление референса")
        print("-" * 40)

        artist_input = self.safe_input("🔢 Введите ID артиста (или имя): ").strip()
        if not artist_input:
            print("❌ Отмена")
            return

        try:
            # Поиск артиста
            if artist_input.isdigit():
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE id = $1",
                    int(artist_input)
                )
            else:
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE LOWER(name) = LOWER($1)",
                    artist_input
                )

            if not artist:
                print(f"❌ Артист '{artist_input}' не найден")
                return

            print(f"\n🎤 Артист: {artist['name']}")
            if artist['reference']:
                print(f"   Текущий референс: {artist['reference']}")
                print("\n⚠️  У артиста уже есть референс. Он будет заменен.")

            reference = self.safe_input("\n🔗 Введите ссылку на референс: ").strip()
            if not reference:
                print("❌ Ссылка не может быть пустой")
                return

            await self.db.pool.execute(
                "UPDATE artists SET reference = $1 WHERE id = $2",
                reference, artist['id']
            )

            print(f"✅ Референс для артиста '{artist['name']}' обновлен")

        except Exception as e:
            print(f"❌ Ошибка при добавлении референса: {e}")

    async def change_artist_max_people(self):
        """Изменить требования к количеству людей в бите"""
        print("\n👥 Изменение требований к количеству людей")
        print("-" * 40)

        artist_input = self.safe_input("🔢 Введите ID артиста (или имя): ").strip()
        if not artist_input:
            print("❌ Отмена")
            return

        try:
            # Поиск артиста
            if artist_input.isdigit():
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE id = $1",
                    int(artist_input)
                )
            else:
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE LOWER(name) = LOWER($1)",
                    artist_input
                )

            if not artist:
                print(f"❌ Артист '{artist_input}' не найден")
                return

            print(f"\n🎤 Артист: {artist['name']}")
            print(f"   Текущее макс. кол-во людей: {artist['max_people']}")

            new_max_input = self.safe_input("\n👥 Введите новое макс. кол-во людей (1-10): ").strip()

            try:
                new_max = int(new_max_input)
                if new_max < 1 or new_max > 10:
                    print("❌ Значение должно быть от 1 до 10")
                    return
            except:
                print("❌ Неверное значение")
                return

            if new_max == artist['max_people']:
                print("ℹ️  Значение не изменилось")
                return

            await self.db.pool.execute(
                "UPDATE artists SET max_people = $1 WHERE id = $2",
                new_max, artist['id']
            )

            print(f"✅ Требования для артиста '{artist['name']}' изменены:")
            print(f"   Макс. людей: {artist['max_people']} → {new_max}")

        except Exception as e:
            print(f"❌ Ошибка при изменении требований: {e}")

    async def toggle_artist_status(self):
        """Активировать/деактивировать артиста"""
        print("\n🔄 Изменение статуса артиста")
        print("-" * 40)

        artist_input = self.safe_input("🔢 Введите ID артиста (или имя): ").strip()
        if not artist_input:
            print("❌ Отмена")
            return

        try:
            # Поиск артиста
            if artist_input.isdigit():
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE id = $1",
                    int(artist_input)
                )
            else:
                artist = await self.db.pool.fetchrow(
                    "SELECT * FROM artists WHERE LOWER(name) = LOWER($1)",
                    artist_input
                )

            if not artist:
                print(f"❌ Артист '{artist_input}' не найден")
                return

            new_status = not artist['is_active']
            await self.db.pool.execute(
                "UPDATE artists SET is_active = $1 WHERE id = $2",
                new_status, artist['id']
            )

            status_text = "активирован" if new_status else "деактивирован"
            print(f"✅ Артист '{artist['name']}' {status_text}")

        except Exception as e:
            print(f"❌ Ошибка при изменении статуса: {e}")

    async def search_artists(self):
        """Поиск артистов"""
        print("\n🔍 Поиск артистов")
        print("-" * 40)

        search_term = self.safe_input("🔍 Введите имя или часть имени: ").strip()
        if not search_term:
            print("❌ Пустой поисковый запрос")
            return

        try:
            artists = await self.db.pool.fetch("""
                SELECT id, name, category, max_people, reference, is_active
                FROM artists
                WHERE LOWER(name) LIKE LOWER($1)
                ORDER BY name
            """, f'%{search_term}%')

            if not artists:
                print(f"\n❌ Артисты по запросу '{search_term}' не найдены")
                return

            print(f"\n🔍 РЕЗУЛЬТАТЫ ПОИСКА: '{search_term}'")

            headers = ["ID", "Статус", "Имя", "Категория", "Макс. людей", "Референс"]
            rows = []

            for artist in artists:
                status = "✅" if artist['is_active'] else "❌"
                reference = "Есть" if artist['reference'] else "—"

                rows.append([
                    artist['id'],
                    status,
                    artist['name'],
                    artist['category'],
                    artist['max_people'],
                    reference
                ])

            self.print_table(headers, rows, [6, 8, 30, 15, 14, 12])

        except Exception as e:
            print(f"❌ Ошибка при поиске: {e}")

    async def show_artists_statistics(self):
        """Показать статистику по артистам"""
        print("\n📊 Статистика артистов")
        print("=" * 80)

        try:
            # Общее количество
            total = await self.db.pool.fetchval("SELECT COUNT(*) FROM artists")
            active = await self.db.pool.fetchval("SELECT COUNT(*) FROM artists WHERE is_active = true")
            with_reference = await self.db.pool.fetchval("SELECT COUNT(*) FROM artists WHERE reference IS NOT NULL")

            print(f"📈 Всего артистов: {total}")
            print(f"✅ Активных: {active}")
            print(f"❌ Неактивных: {total - active}")
            print(f"🔗 С референсами: {with_reference}")

            # По категориям
            categories = await self.db.pool.fetch("""
                SELECT category, COUNT(*) as count
                FROM artists
                GROUP BY category
                ORDER BY count DESC
            """)

            print("\n📂 По категориям:")
            for cat in categories:
                print(f"  • {cat['category']}: {cat['count']} артистов")

            # По требованиям к людям
            people_stats = await self.db.pool.fetch("""
                SELECT max_people, COUNT(*) as count
                FROM artists
                GROUP BY max_people
                ORDER BY max_people
            """)

            print("\n👥 По макс. количеству людей:")
            for stat in people_stats:
                print(f"  • {stat['max_people']} чел.: {stat['count']} артистов")

        except Exception as e:
            print(f"❌ Ошибка при получении статистики: {e}")

    async def manage_artist_access_levels(self):
        """Управление уровнями доступа для артистов"""
        while True:
            print("\n" + "="*60)
            print("🔒 УПРАВЛЕНИЕ УРОВНЯМИ ДОСТУПА АРТИСТОВ")
            print("="*60)
            print("\n📌 Уровни доступа:")
            print("  1 = Free (доступен всем)")
            print("  2 = PRO + PREMIUM (блокирован для Free)")
            print("  3 = PREMIUM (доступен только Premium)")
            print()
            print("  1. 📋 Показать артистов с уровнями доступа")
            print("  2. 🔒 Заблокировать артиста для Free (уровень 2)")
            print("  3. 🔒 Заблокировать артиста только для Premium (уровень 3)")
            print("  4. 🔓 Разблокировать артиста (уровень 1)")
            print("  5. 🔍 Поиск и изменение уровня")
            print("  6. 📊 Статистика по уровням")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_artists_access_levels()
            elif choice == "2":
                await self.set_artist_access_level(2)
            elif choice == "3":
                await self.set_artist_access_level(3)
            elif choice == "4":
                await self.set_artist_access_level(1)
            elif choice == "5":
                await self.search_and_change_artist_access()
            elif choice == "6":
                await self.show_artists_access_statistics()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_artists_access_levels(self):
        """Показать артистов с уровнями доступа"""
        try:
            artists = await self.db.pool.fetch("""
                SELECT id, name, category, required_subscription_level, is_active
                FROM artists
                ORDER BY required_subscription_level DESC, category, name
            """)

            if not artists:
                print("\n📋 В базе нет артистов")
                return

            print(f"\n🔒 АРТИСТЫ С УРОВНЯМИ ДОСТУПА")
            print("=" * 100)

            # Группируем по уровням доступа
            levels = {
                3: {"name": "🔒🔒 PREMIUM ONLY", "artists": []},
                2: {"name": "🔒 PRO + PREMIUM", "artists": []},
                1: {"name": "✅ FREE (Всем доступен)", "artists": []}
            }

            for artist in artists:
                level = artist['required_subscription_level'] or 1
                if level in levels:
                    levels[level]['artists'].append(artist)

            for level in [3, 2, 1]:
                if levels[level]['artists']:
                    print(f"\n{levels[level]['name']} (уровень {level})")
                    headers = ["ID", "Статус", "Имя", "Категория"]
                    rows = []

                    for artist in levels[level]['artists']:
                        status = "✅" if artist['is_active'] else "❌"
                        rows.append([
                            artist['id'],
                            status,
                            artist['name'],
                            artist['category']
                        ])

                    self.print_table(headers, rows, [6, 8, 35, 20])

        except Exception as e:
            print(f"❌ Ошибка при получении списка артистов: {e}")

    async def set_artist_access_level(self, target_level):
        """Установить уровень доступа для артиста"""
        level_names = {
            1: "FREE (доступен всем)",
            2: "PRO + PREMIUM (блокирован для Free)",
            3: "PREMIUM ONLY (только Premium)"
        }

        print(f"\n🔒 Установка уровня доступа: {level_names[target_level]}")
        print("-" * 60)

        # Показать текущих артистов
        artists = await self.db.pool.fetch("""
            SELECT id, name, category, required_subscription_level
            FROM artists
            WHERE is_active = true
            ORDER BY name
        """)

        if not artists:
            print("❌ Нет активных артистов")
            return

        # Показать список артистов
        print("\n📋 Доступные артисты:")
        for artist in artists[:20]:  # Показываем первые 20
            current_level = artist['required_subscription_level'] or 1
            level_icon = "🔒🔒" if current_level == 3 else "🔒" if current_level == 2 else "✅"
            print(f"  {artist['id']:>3}. {level_icon} {artist['name']} ({artist['category']})")

        if len(artists) > 20:
            print(f"  ... и ещё {len(artists) - 20} артистов")

        # Ввод ID артиста
        artist_id_input = self.safe_input("\n🔢 Введите ID артиста (или 'q' для отмены): ").strip()

        if artist_id_input.lower() == 'q':
            return

        try:
            artist_id = int(artist_id_input)
        except ValueError:
            print("❌ Неверный формат ID")
            return

        # Проверяем существование артиста
        artist = await self.db.pool.fetchrow(
            "SELECT id, name, required_subscription_level FROM artists WHERE id = $1",
            artist_id
        )

        if not artist:
            print(f"❌ Артист с ID {artist_id} не найден")
            return

        current_level = artist['required_subscription_level'] or 1

        if current_level == target_level:
            print(f"ℹ️  Артист '{artist['name']}' уже имеет уровень {target_level}")
            return

        # Подтверждение
        confirm = self.safe_input(
            f"❓ Изменить уровень артиста '{artist['name']}' с {current_level} на {target_level}? (yes/no): "
        ).strip().lower()

        if confirm != 'yes':
            print("❌ Операция отменена")
            return

        # Обновляем уровень
        await self.db.pool.execute(
            "UPDATE artists SET required_subscription_level = $1 WHERE id = $2",
            target_level, artist_id
        )

        print(f"✅ Уровень доступа артиста '{artist['name']}' изменен на {target_level} ({level_names[target_level]})")

    async def search_and_change_artist_access(self):
        """Поиск артиста и изменение уровня доступа"""
        print("\n🔍 Поиск и изменение уровня доступа артиста")
        print("-" * 60)

        search_query = self.safe_input("🔎 Введите имя артиста для поиска: ").strip()

        if not search_query:
            print("❌ Поисковый запрос не может быть пустым")
            return

        # Поиск артистов
        artists = await self.db.pool.fetch("""
            SELECT id, name, category, required_subscription_level, is_active
            FROM artists
            WHERE LOWER(name) LIKE LOWER($1)
            ORDER BY name
        """, f"%{search_query}%")

        if not artists:
            print(f"❌ Артисты с именем '{search_query}' не найдены")
            return

        print(f"\n📋 Найдено артистов: {len(artists)}")
        for artist in artists:
            current_level = artist['required_subscription_level'] or 1
            level_icon = "🔒🔒" if current_level == 3 else "🔒" if current_level == 2 else "✅"
            status = "✅" if artist['is_active'] else "❌"
            print(f"  {artist['id']:>3}. {level_icon} {status} {artist['name']} ({artist['category']}) - уровень {current_level}")

        # Выбор артиста
        artist_id_input = self.safe_input("\n🔢 Введите ID артиста (или 'q' для отмены): ").strip()

        if artist_id_input.lower() == 'q':
            return

        try:
            artist_id = int(artist_id_input)
        except ValueError:
            print("❌ Неверный формат ID")
            return

        # Проверяем что выбран один из найденных
        artist = next((a for a in artists if a['id'] == artist_id), None)

        if not artist:
            print(f"❌ Выберите ID из списка найденных артистов")
            return

        # Выбор нового уровня
        print("\n📌 Выберите новый уровень доступа:")
        print("  1 = FREE (доступен всем)")
        print("  2 = PRO + PREMIUM (блокирован для Free)")
        print("  3 = PREMIUM ONLY (только Premium)")

        new_level_input = self.safe_input("➡️  Новый уровень (1-3): ").strip()

        try:
            new_level = int(new_level_input)
            if new_level not in [1, 2, 3]:
                print("❌ Уровень должен быть 1, 2 или 3")
                return
        except ValueError:
            print("❌ Неверный формат уровня")
            return

        current_level = artist['required_subscription_level'] or 1

        if current_level == new_level:
            print(f"ℹ️  Артист уже имеет уровень {new_level}")
            return

        # Обновляем уровень
        await self.db.pool.execute(
            "UPDATE artists SET required_subscription_level = $1 WHERE id = $2",
            new_level, artist_id
        )

        level_names = {
            1: "FREE (доступен всем)",
            2: "PRO + PREMIUM",
            3: "PREMIUM ONLY"
        }

        print(f"✅ Уровень артиста '{artist['name']}' изменен: {current_level} → {new_level} ({level_names[new_level]})")

    async def show_artists_access_statistics(self):
        """Показать статистику по уровням доступа артистов"""
        try:
            stats = await self.db.pool.fetch("""
                SELECT
                    required_subscription_level as level,
                    COUNT(*) as count,
                    COUNT(CASE WHEN is_active = true THEN 1 END) as active_count
                FROM artists
                GROUP BY required_subscription_level
                ORDER BY required_subscription_level DESC
            """)

            total = await self.db.pool.fetchval("SELECT COUNT(*) FROM artists")

            print(f"\n📊 СТАТИСТИКА ПО УРОВНЯМ ДОСТУПА АРТИСТОВ")
            print("=" * 60)
            print(f"Всего артистов: {total}")
            print()

            level_names = {
                3: "🔒🔒 PREMIUM ONLY",
                2: "🔒 PRO + PREMIUM",
                1: "✅ FREE (всем)",
                None: "✅ FREE (всем, по умолчанию)"
            }

            for stat in stats:
                level = stat['level']
                percentage = (stat['count'] / total * 100) if total > 0 else 0
                print(f"{level_names.get(level, f'Уровень {level}')}:")
                print(f"  Всего: {stat['count']} ({percentage:.1f}%)")
                print(f"  Активных: {stat['active_count']}")
                print()

        except Exception as e:
            print(f"❌ Ошибка при получении статистики: {e}")

    # ==================== УПРАВЛЕНИЕ ПРОДЮСЕРАМИ ====================

    async def producers_menu(self):
        """Меню управления продюсерами"""
        while True:
            print("\n" + "="*60)
            print("🎛️  УПРАВЛЕНИЕ ПРОДЮСЕРАМИ")
            print("="*60)
            print("  1. 📋 Показать всех продюсеров")
            print("  2. ➕ Добавить нового продюсера")
            print("  3. 🗑️  Удалить продюсера")
            print("  4. 🔗 Добавить/обновить референс")
            print("  5. 👥 Изменить макс. кол-во людей в лупе")
            print("  6. 🔄 Изменить статус (активен/неактивен)")
            print("  7. 🔍 Поиск продюсеров")
            print("  8. 📊 Статистика продюсеров")
            print("  9. 🔒 Управление уровнями доступа")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_producers()
            elif choice == "2":
                await self.add_producer()
            elif choice == "3":
                await self.delete_producer()
            elif choice == "4":
                await self.add_producer_reference()
            elif choice == "5":
                await self.change_producer_max_people()
            elif choice == "6":
                await self.toggle_producer_status()
            elif choice == "7":
                await self.search_producers()
            elif choice == "8":
                await self.show_producers_statistics()
            elif choice == "9":
                await self.manage_producer_access_levels()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_producers(self):
        """Показать всех продюсеров"""
        try:
            producers = await self.db.pool.fetch("""
                SELECT id, name, max_people, reference, is_active, created_at
                FROM producers
                ORDER BY name
            """)

            if not producers:
                print("\n📋 В базе нет продюсеров")
                return

            print(f"\n🎛️  СПИСОК ВСЕХ ПРОДЮСЕРОВ")
            print("=" * 100)

            headers = ["ID", "Статус", "Имя продюсера", "Макс. в лупе", "Референс", "Дата добавления"]
            rows = []

            for producer in producers:
                status = "✅" if producer['is_active'] else "❌"
                reference = "Есть" if producer['reference'] else "—"
                created_date = producer['created_at'].strftime('%d.%m.%Y') if producer['created_at'] else "—"

                rows.append([
                    producer['id'],
                    status,
                    producer['name'],
                    producer['max_people'],
                    reference,
                    created_date
                ])

            self.print_table(headers, rows, [6, 8, 35, 14, 12, 17])

        except Exception as e:
            print(f"❌ Ошибка при получении списка продюсеров: {e}")

    async def add_producer(self):
        """Добавить нового продюсера"""
        print("\n➕ Добавление нового продюсера")
        print("-" * 40)

        name = self.safe_input("📝 Введите имя продюсера: ").strip()
        if not name:
            print("❌ Имя не может быть пустым")
            return

        # Проверка на существование
        existing = await self.db.pool.fetchval(
            "SELECT id FROM producers WHERE LOWER(name) = LOWER($1)",
            name
        )
        if existing:
            print(f"❌ Продюсер '{name}' уже существует (ID: {existing})")
            return

        # Ввод максимального количества людей в лупе
        max_people_input = self.safe_input("👥 Максимальное кол-во людей в лупе (по умолчанию 1): ").strip()
        try:
            max_people = int(max_people_input) if max_people_input else 1
            if max_people < 1:
                max_people = 1
        except:
            max_people = 1

        # Ввод референса
        reference = self.safe_input("🔗 Ссылка на референс (Enter для пропуска): ").strip() or None

        # Активность
        is_active_input = self.safe_input("✅ Активен? (yes/no, по умолчанию yes): ").strip().lower()
        is_active = is_active_input != 'no'

        try:
            producer_id = await self.db.pool.fetchval("""
                INSERT INTO producers (name, max_people, reference, is_active)
                VALUES ($1, $2, $3, $4)
                RETURNING id
            """, name, max_people, reference, is_active)

            print(f"\n✅ Продюсер '{name}' успешно добавлен (ID: {producer_id})")
            print(f"   Макс. людей в лупе: {max_people}")
            print(f"   Референс: {'Да' if reference else 'Нет'}")
            print(f"   Статус: {'Активен' if is_active else 'Неактивен'}")

        except Exception as e:
            print(f"❌ Ошибка при добавлении продюсера: {e}")

    async def delete_producer(self):
        """Удалить продюсера"""
        print("\n🗑️  Удаление продюсера")
        print("-" * 40)

        producer_input = self.safe_input("🔢 Введите ID продюсера для удаления (или имя): ").strip()
        if not producer_input:
            print("❌ Отмена удаления")
            return

        try:
            # Поиск продюсера
            if producer_input.isdigit():
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE id = $1",
                    int(producer_input)
                )
            else:
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE LOWER(name) = LOWER($1)",
                    producer_input
                )

            if not producer:
                print(f"❌ Продюсер '{producer_input}' не найден")
                return

            print(f"\n⚠️  Вы уверены, что хотите удалить продюсера:")
            print(f"   ID: {producer['id']}")
            print(f"   Имя: {producer['name']}")
            print(f"   Макс. людей: {producer['max_people']}")

            confirm = self.safe_input("\nПодтвердить удаление? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отмена удаления")
                return

            await self.db.pool.execute(
                "DELETE FROM producers WHERE id = $1",
                producer['id']
            )

            print(f"✅ Продюсер '{producer['name']}' успешно удален")

        except Exception as e:
            print(f"❌ Ошибка при удалении продюсера: {e}")

    async def add_producer_reference(self):
        """Добавить или обновить референс продюсера"""
        print("\n🔗 Добавление/обновление референса")
        print("-" * 40)

        producer_input = self.safe_input("🔢 Введите ID продюсера (или имя): ").strip()
        if not producer_input:
            print("❌ Отмена")
            return

        try:
            # Поиск продюсера
            if producer_input.isdigit():
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE id = $1",
                    int(producer_input)
                )
            else:
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE LOWER(name) = LOWER($1)",
                    producer_input
                )

            if not producer:
                print(f"❌ Продюсер '{producer_input}' не найден")
                return

            print(f"\n🎛️  Продюсер: {producer['name']}")
            if producer['reference']:
                print(f"   Текущий референс: {producer['reference']}")
                print("\n⚠️  У продюсера уже есть референс. Он будет заменен.")

            reference = self.safe_input("\n🔗 Введите ссылку на референс: ").strip()
            if not reference:
                print("❌ Ссылка не может быть пустой")
                return

            await self.db.pool.execute(
                "UPDATE producers SET reference = $1 WHERE id = $2",
                reference, producer['id']
            )

            print(f"✅ Референс для продюсера '{producer['name']}' обновлен")

        except Exception as e:
            print(f"❌ Ошибка при добавлении референса: {e}")

    async def change_producer_max_people(self):
        """Изменить требования к количеству людей в лупе"""
        print("\n👥 Изменение требований к количеству людей в лупе")
        print("-" * 40)

        producer_input = self.safe_input("🔢 Введите ID продюсера (или имя): ").strip()
        if not producer_input:
            print("❌ Отмена")
            return

        try:
            # Поиск продюсера
            if producer_input.isdigit():
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE id = $1",
                    int(producer_input)
                )
            else:
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE LOWER(name) = LOWER($1)",
                    producer_input
                )

            if not producer:
                print(f"❌ Продюсер '{producer_input}' не найден")
                return

            print(f"\n🎛️  Продюсер: {producer['name']}")
            print(f"   Текущее макс. кол-во людей в лупе: {producer['max_people']}")

            new_max_input = self.safe_input("\n👥 Введите новое макс. кол-во людей в лупе (1-10): ").strip()

            try:
                new_max = int(new_max_input)
                if new_max < 1 or new_max > 10:
                    print("❌ Значение должно быть от 1 до 10")
                    return
            except:
                print("❌ Неверное значение")
                return

            if new_max == producer['max_people']:
                print("ℹ️  Значение не изменилось")
                return

            await self.db.pool.execute(
                "UPDATE producers SET max_people = $1 WHERE id = $2",
                new_max, producer['id']
            )

            print(f"✅ Требования для продюсера '{producer['name']}' изменены:")
            print(f"   Макс. людей в лупе: {producer['max_people']} → {new_max}")

        except Exception as e:
            print(f"❌ Ошибка при изменении требований: {e}")

    async def toggle_producer_status(self):
        """Активировать/деактивировать продюсера"""
        print("\n🔄 Изменение статуса продюсера")
        print("-" * 40)

        producer_input = self.safe_input("🔢 Введите ID продюсера (или имя): ").strip()
        if not producer_input:
            print("❌ Отмена")
            return

        try:
            # Поиск продюсера
            if producer_input.isdigit():
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE id = $1",
                    int(producer_input)
                )
            else:
                producer = await self.db.pool.fetchrow(
                    "SELECT * FROM producers WHERE LOWER(name) = LOWER($1)",
                    producer_input
                )

            if not producer:
                print(f"❌ Продюсер '{producer_input}' не найден")
                return

            new_status = not producer['is_active']
            await self.db.pool.execute(
                "UPDATE producers SET is_active = $1 WHERE id = $2",
                new_status, producer['id']
            )

            status_text = "активирован" if new_status else "деактивирован"
            print(f"✅ Продюсер '{producer['name']}' {status_text}")

        except Exception as e:
            print(f"❌ Ошибка при изменении статуса: {e}")

    async def search_producers(self):
        """Поиск продюсеров"""
        print("\n🔍 Поиск продюсеров")
        print("-" * 40)

        search_term = self.safe_input("🔍 Введите имя или часть имени: ").strip()
        if not search_term:
            print("❌ Пустой поисковый запрос")
            return

        try:
            producers = await self.db.pool.fetch("""
                SELECT id, name, max_people, reference, is_active, created_at
                FROM producers
                WHERE LOWER(name) LIKE LOWER($1)
                ORDER BY name
            """, f'%{search_term}%')

            if not producers:
                print(f"\n❌ Продюсеры по запросу '{search_term}' не найдены")
                return

            print(f"\n🔍 РЕЗУЛЬТАТЫ ПОИСКА: '{search_term}'")

            headers = ["ID", "Статус", "Имя продюсера", "Макс. в лупе", "Референс"]
            rows = []

            for producer in producers:
                status = "✅" if producer['is_active'] else "❌"
                reference = "Есть" if producer['reference'] else "—"

                rows.append([
                    producer['id'],
                    status,
                    producer['name'],
                    producer['max_people'],
                    reference
                ])

            self.print_table(headers, rows, [6, 8, 35, 14, 12])

        except Exception as e:
            print(f"❌ Ошибка при поиске: {e}")

    async def show_producers_statistics(self):
        """Показать статистику по продюсерам"""
        print("\n📊 Статистика продюсеров")
        print("=" * 80)

        try:
            # Общее количество
            total = await self.db.pool.fetchval("SELECT COUNT(*) FROM producers")
            active = await self.db.pool.fetchval("SELECT COUNT(*) FROM producers WHERE is_active = true")
            with_reference = await self.db.pool.fetchval("SELECT COUNT(*) FROM producers WHERE reference IS NOT NULL")

            print(f"📈 Всего продюсеров: {total}")
            print(f"✅ Активных: {active}")
            print(f"❌ Неактивных: {total - active}")
            print(f"🔗 С референсами: {with_reference}")

            # По требованиям к людям в лупе
            people_stats = await self.db.pool.fetch("""
                SELECT max_people, COUNT(*) as count
                FROM producers
                GROUP BY max_people
                ORDER BY max_people
            """)

            print("\n👥 По макс. количеству людей в лупе:")
            for stat in people_stats:
                print(f"  • {stat['max_people']} чел.: {stat['count']} продюсеров")

        except Exception as e:
            print(f"❌ Ошибка при получении статистики: {e}")

    # ==================== ПАРТНЕРЫ И ПРОМОКОДЫ ====================

    async def partners_menu(self):
        """Меню управления партнерами и промокодами"""
        while True:
            print("\n" + "="*60)
            print("🤝 ПАРТНЕРЫ И ПРОМОКОДЫ")
            print("="*60)
            print("  1. 👥 Управление партнерами")
            print("  2. 🎟️  Управление промокодами")
            print("  3. 📊 Статистика партнеров")
            print("  4. 📈 История использования промокодов")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.partners_management_menu()
            elif choice == "2":
                await self.promocodes_management_menu()
            elif choice == "3":
                await self.show_partners_statistics()
            elif choice == "4":
                await self.show_referral_history()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def partners_management_menu(self):
        """Меню управления партнерами"""
        while True:
            print("\n" + "="*60)
            print("👥 УПРАВЛЕНИЕ ПАРТНЕРАМИ")
            print("="*60)
            print("  1. 📋 Показать всех партнеров")
            print("  2. ➕ Назначить пользователя партнером")
            print("  3. ➖ Убрать роль партнера")
            print("  4. 🔍 Найти партнера")
            print("  5. 👤 Просмотр рефералов партнера")
            print("  6. 💰 Просмотр платежей партнера")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_partners()
            elif choice == "2":
                await self.assign_partner_role()
            elif choice == "3":
                await self.remove_partner_role()
            elif choice == "4":
                await self.find_partner()
            elif choice == "5":
                await self.show_partner_referrals()
            elif choice == "6":
                await self.show_partner_payments()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_partners(self):
        """Показать всех партнеров"""
        try:
            partners = await self.db.pool.fetch("""
                SELECT u.id, u.telegram_id, u.username, u.nickname,
                       COUNT(DISTINCT pc.id) as total_promocodes,
                       COUNT(DISTINCT CASE WHEN pc.is_active THEN pc.id END) as active_promocodes,
                       COALESCE(SUM(pc.total_earned), 0) as total_earned,
                       u.created_at
                FROM users u
                LEFT JOIN partner_promocodes pc ON u.id = pc.partner_id
                WHERE u.role = 'partner'
                GROUP BY u.id, u.telegram_id, u.username, u.nickname, u.created_at
                ORDER BY total_earned DESC
            """)

            if not partners:
                print("\n📋 В базе нет партнеров")
                return

            print(f"\n👥 СПИСОК ПАРТНЕРОВ")
            print("=" * 120)

            headers = ["ID", "Telegram ID", "Username", "Nickname", "Промокодов", "Активных", "Заработано ₽", "Дата регистрации"]
            rows = []

            for partner in partners:
                created_date = partner['created_at'].strftime('%d.%m.%Y') if partner['created_at'] else "—"

                rows.append([
                    partner['id'],
                    partner['telegram_id'],
                    f"@{partner['username']}" if partner['username'] else "—",
                    partner['nickname'] or "—",
                    partner['total_promocodes'],
                    partner['active_promocodes'],
                    f"{float(partner['total_earned']):.2f}",
                    created_date
                ])

            self.print_table(headers, rows, [6, 13, 20, 20, 12, 10, 15, 17])

        except Exception as e:
            logger.error(f"Ошибка при показе партнеров: {e}")
            print(f"❌ Ошибка: {e}")

    async def assign_partner_role(self):
        """Назначить пользователя партнером"""
        print("\n➕ НАЗНАЧЕНИЕ РОЛИ ПАРТНЕРА")
        print("-" * 40)

        telegram_id = self.safe_input("🔍 Введите Telegram ID пользователя: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            if user['role'] == 'partner':
                print("\n⚠️  Пользователь уже является партнером")
                return

            confirm = self.safe_input("\n✅ Назначить роль партнера? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отменено")
                return

            await self.db.pool.execute("""
                UPDATE users SET role = 'partner', updated_at = CURRENT_TIMESTAMP
                WHERE id = $1
            """, user['id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            print(f"\n✅ Пользователь @{user.get('username', user['telegram_id'])} назначен партнером!")

        except Exception as e:
            logger.error(f"Ошибка при назначении роли: {e}")
            print(f"❌ Ошибка: {e}")

    async def remove_partner_role(self):
        """Убрать роль партнера"""
        print("\n➖ УДАЛЕНИЕ РОЛИ ПАРТНЕРА")
        print("-" * 40)

        telegram_id = self.safe_input("🔍 Введите Telegram ID партнера: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            user = await self.db.get_user(int(telegram_id))
            if not user:
                print(f"❌ Пользователь с ID {telegram_id} не найден")
                return

            await self.show_user_details(user)

            if user['role'] != 'partner':
                print("\n⚠️  Пользователь не является партнером")
                return

            # Проверяем наличие промокодов
            promocode_count = await self.db.pool.fetchval("""
                SELECT COUNT(*) FROM partner_promocodes WHERE partner_id = $1
            """, user['id'])

            if promocode_count > 0:
                print(f"\n⚠️  У партнера есть {promocode_count} промокодов")
                print("⚠️  При удалении роли промокоды будут удалены")

            confirm = self.safe_input("\n⚠️  Убрать роль партнера? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отменено")
                return

            await self.db.pool.execute("""
                UPDATE users SET role = 'user', updated_at = CURRENT_TIMESTAMP
                WHERE id = $1
            """, user['id'])

            # Инвалидируем кэш пользователя
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(int(telegram_id))
                logger.info(f"Кэш пользователя {telegram_id} очищен")
            except Exception as e:
                logger.warning(f"Не удалось очистить кэш: {e}")

            print(f"\n✅ Роль партнера убрана у @{user.get('username', user['telegram_id'])}")

        except Exception as e:
            logger.error(f"Ошибка при удалении роли: {e}")
            print(f"❌ Ошибка: {e}")

    async def find_partner(self):
        """Найти партнера"""
        print("\n🔍 ПОИСК ПАРТНЕРА")
        print("-" * 40)

        search = self.safe_input("🔍 Введите Telegram ID или username: ").strip()

        if not search:
            print("❌ Пустой запрос")
            return

        try:
            if search.isdigit():
                user = await self.db.pool.fetchrow("""
                    SELECT * FROM users WHERE telegram_id = $1 AND role = 'partner'
                """, int(search))
            else:
                user = await self.db.pool.fetchrow("""
                    SELECT * FROM users WHERE username ILIKE $1 AND role = 'partner'
                """, f"%{search}%")

            if not user:
                print(f"❌ Партнер '{search}' не найден")
                return

            await self.show_user_details(dict(user))

            # Показываем статистику партнера
            stats = await self.db.pool.fetchrow("""
                SELECT
                    COUNT(DISTINCT pc.id) as total_promocodes,
                    COUNT(DISTINCT CASE WHEN pc.is_active THEN pc.id END) as active_promocodes,
                    COALESCE(SUM(pc.total_earned), 0) as total_earned,
                    COUNT(DISTINCT rp.user_id) as total_referrals
                FROM partner_promocodes pc
                LEFT JOIN referral_payments rp ON pc.id = rp.promocode_id
                WHERE pc.partner_id = $1
            """, user['id'])

            if stats:
                print("\n📊 Статистика партнера:")
                print(f"🎟️  Всего промокодов: {stats['total_promocodes']}")
                print(f"✅ Активных промокодов: {stats['active_promocodes']}")
                print(f"👥 Рефералов: {stats['total_referrals']}")
                print(f"💰 Заработано: {float(stats['total_earned']):.2f} ₽")

        except Exception as e:
            logger.error(f"Ошибка при поиске партнера: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_partner_referrals(self):
        """Показать рефералов партнера и сколько они принесли денег"""
        print("\n👤 ПРОСМОТР РЕФЕРАЛОВ ПАРТНЕРА")
        print("-" * 60)

        telegram_id = self.safe_input("🔍 Введите Telegram ID партнера: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            # Находим партнера
            partner = await self.db.pool.fetchrow("""
                SELECT id, username, nickname FROM users
                WHERE telegram_id = $1 AND role = 'partner'
            """, int(telegram_id))

            if not partner:
                print("❌ Партнер не найден")
                return

            partner_username = f"@{partner['username']}" if partner['username'] else partner['nickname'] or f"ID: {telegram_id}"
            print(f"\n👥 Рефералы партнера: {partner_username}")
            print("=" * 140)

            # Получаем всех рефералов этого партнера
            referrals = await self.db.pool.fetch("""
                SELECT
                    u.id,
                    u.telegram_id,
                    u.username,
                    u.nickname,
                    u.partner_payment_split,
                    u.created_at,
                    COUNT(DISTINCT rp.id) as total_payments,
                    COALESCE(SUM(rp.payment_amount), 0) as total_earned_usd,
                    COALESCE(SUM(rp.payment_amount_stars), 0) as total_earned_stars,
                    MAX(rp.payment_date) as last_payment_date
                FROM users u
                LEFT JOIN referral_payments rp ON u.id = rp.user_id AND rp.partner_id = $1 AND rp.status = 'completed'
                WHERE u.referred_by_partner_id = $1
                GROUP BY u.id, u.telegram_id, u.username, u.nickname, u.partner_payment_split, u.created_at
                ORDER BY total_earned_usd DESC, total_earned_stars DESC
            """, partner['id'])

            if not referrals:
                print("\n📋 У этого партнера пока нет рефералов")
                return

            headers = ["ID", "Telegram ID", "Username", "Nickname", "Сплит %", "Платежей", "Заработано $", "Заработано ⭐", "Последний платеж", "Дата регистрации"]
            rows = []

            total_usd = 0
            total_stars = 0
            total_payments = 0

            for ref in referrals:
                created_date = ref['created_at'].strftime('%d.%m.%Y') if ref['created_at'] else "—"
                last_payment = ref['last_payment_date'].strftime('%d.%m.%Y') if ref['last_payment_date'] else "—"
                username = f"@{ref['username']}" if ref['username'] else "—"
                nickname = ref['nickname'] or "—"

                earned_usd = float(ref['total_earned_usd'])
                earned_stars = int(ref['total_earned_stars'])
                payments = int(ref['total_payments'])

                total_usd += earned_usd
                total_stars += earned_stars
                total_payments += payments

                rows.append([
                    ref['id'],
                    ref['telegram_id'],
                    username,
                    nickname,
                    f"{ref['partner_payment_split']}%",
                    payments,
                    f"{earned_usd:.2f}",
                    f"{earned_stars}",
                    last_payment,
                    created_date
                ])

            self.print_table(headers, rows, [6, 12, 18, 18, 8, 10, 14, 14, 16, 16])

            print(f"\n💰 ИТОГО:")
            print(f"👥 Всего рефералов: {len(referrals)}")
            print(f"💳 Всего платежей: {total_payments}")
            print(f"💵 Заработано (USD): ${total_usd:.2f}")
            print(f"⭐ Заработано (Stars): {total_stars}")

        except Exception as e:
            logger.error(f"Ошибка при показе рефералов партнера: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_partner_payments(self):
        """Показать все платежи партнера (от новых к старым)"""
        print("\n💰 ПРОСМОТР ПЛАТЕЖЕЙ ПАРТНЕРА")
        print("-" * 60)

        telegram_id = self.safe_input("🔍 Введите Telegram ID партнера: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            # Находим партнера
            partner = await self.db.pool.fetchrow("""
                SELECT id, username, nickname FROM users
                WHERE telegram_id = $1 AND role = 'partner'
            """, int(telegram_id))

            if not partner:
                print("❌ Партнер не найден")
                return

            partner_username = f"@{partner['username']}" if partner['username'] else partner['nickname'] or f"ID: {telegram_id}"
            print(f"\n💳 Платежи партнера: {partner_username}")
            print("=" * 160)

            # Получаем все платежи партнера
            payments = await self.db.pool.fetch("""
                SELECT
                    rp.id,
                    rp.payment_date,
                    rp.payment_amount,
                    rp.payment_amount_stars,
                    rp.subscription_name,
                    rp.promocode_code,
                    rp.status,
                    u.telegram_id as user_telegram_id,
                    u.username as user_username,
                    u.nickname as user_nickname,
                    p.method as payment_method
                FROM referral_payments rp
                JOIN users u ON rp.user_id = u.id
                LEFT JOIN payments p ON rp.payment_id = p.id
                WHERE rp.partner_id = $1
                ORDER BY rp.payment_date DESC
                LIMIT 100
            """, partner['id'])

            if not payments:
                print("\n📋 У этого партнера пока нет платежей")
                return

            headers = ["ID", "Дата", "Пользователь", "Username", "Подписка", "Промокод", "Сумма $", "Звезды ⭐", "Метод", "Статус"]
            rows = []

            total_usd = 0
            total_stars = 0

            for payment in payments:
                payment_date = payment['payment_date'].strftime('%d.%m.%Y %H:%M') if payment['payment_date'] else "—"
                username = f"@{payment['user_username']}" if payment['user_username'] else payment['user_nickname'] or f"ID:{payment['user_telegram_id']}"
                promocode = payment['promocode_code'] or "AUTO"  # Если нет промокода, значит автоматический платеж
                status = "✅" if payment['status'] == 'completed' else "⏳"
                payment_method = payment['payment_method'] or "—"

                amount_usd = float(payment['payment_amount'])
                amount_stars = int(payment['payment_amount_stars'])

                if payment['status'] == 'completed':
                    total_usd += amount_usd
                    total_stars += amount_stars

                rows.append([
                    payment['id'],
                    payment_date,
                    payment['user_telegram_id'],
                    username,
                    payment['subscription_name'],
                    promocode,
                    f"{amount_usd:.2f}",
                    f"{amount_stars}",
                    payment_method,
                    status
                ])

            self.print_table(headers, rows, [6, 14, 12, 18, 20, 12, 10, 10, 10, 8])

            print(f"\n💰 ИТОГО (только завершенные):")
            print(f"💳 Всего платежей: {len(payments)}")
            print(f"💵 Заработано (USD): ${total_usd:.2f}")
            print(f"⭐ Заработано (Stars): {total_stars}")

        except Exception as e:
            logger.error(f"Ошибка при показе платежей партнера: {e}")
            print(f"❌ Ошибка: {e}")

    async def promocodes_management_menu(self):
        """Меню управления промокодами"""
        while True:
            print("\n" + "="*60)
            print("🎟️  УПРАВЛЕНИЕ ПРОМОКОДАМИ")
            print("="*60)
            print("  1. 📋 Показать все промокоды")
            print("  2. ➕ Создать новый промокод")
            print("  3. ✏️  Редактировать промокод")
            print("  4. 🔄 Активировать/деактивировать промокод")
            print("  5. 🗑️  Удалить промокод")
            print("  6. 🔍 Найти промокод")
            print("  0. ⬅️  Назад")
            print("="*60)

            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.show_all_promocodes()
            elif choice == "2":
                await self.create_promocode()
            elif choice == "3":
                await self.edit_promocode()
            elif choice == "4":
                await self.toggle_promocode()
            elif choice == "5":
                await self.delete_promocode()
            elif choice == "6":
                await self.find_promocode()
            elif choice == "0":
                break
            else:
                print("❌ Неверный выбор")

    async def show_all_promocodes(self):
        """Показать все промокоды"""
        try:
            promocodes = await self.db.pool.fetch("""
                SELECT pc.id, pc.code, pc.description, pc.is_active,
                       pc.total_uses, pc.total_earned, pc.max_uses, pc.expires_at,
                       pc.discount_percent, pc.payment_split,
                       u.username, u.telegram_id, u.nickname
                FROM partner_promocodes pc
                JOIN users u ON pc.partner_id = u.id
                ORDER BY pc.created_at DESC
            """)

            if not promocodes:
                print("\n📋 В базе нет промокодов")
                return

            print(f"\n🎟️  СПИСОК ПРОМОКОДОВ")
            print("=" * 160)

            headers = ["ID", "Код", "Партнер", "Описание", "Скидка%", "Сплит%", "Использований", "Заработано ₽", "Лимит", "Истекает", "Статус"]
            rows = []

            for promo in promocodes:
                status = "✅" if promo['is_active'] else "❌"
                partner_name = promo['nickname'] or f"@{promo['username']}" or str(promo['telegram_id'])
                max_uses_str = str(promo['max_uses']) if promo['max_uses'] else "∞"
                expires_str = promo['expires_at'].strftime('%d.%m.%Y') if promo['expires_at'] else "∞"
                discount = promo.get('discount_percent', 0)
                split = promo.get('payment_split', 20)

                rows.append([
                    promo['id'],
                    promo['code'],
                    partner_name,
                    promo['description'] or "—",
                    f"{discount}%",
                    f"{split}%",
                    promo['total_uses'],
                    f"{float(promo['total_earned']):.2f}",
                    max_uses_str,
                    expires_str,
                    status
                ])

            self.print_table(headers, rows, [4, 12, 18, 18, 8, 7, 13, 13, 7, 11, 7])

        except Exception as e:
            logger.error(f"Ошибка при показе промокодов: {e}")
            print(f"❌ Ошибка: {e}")

    async def create_promocode(self):
        """Создать новый промокод"""
        print("\n➕ СОЗДАНИЕ ПРОМОКОДА")
        print("-" * 40)

        # Ввод Telegram ID партнера
        telegram_id = self.safe_input("🔍 Введите Telegram ID партнера: ").strip()

        if not telegram_id.isdigit():
            print("❌ ID должен быть числом")
            return

        try:
            # Проверяем, что пользователь является партнером
            partner = await self.db.pool.fetchrow("""
                SELECT * FROM users WHERE telegram_id = $1 AND role = 'partner'
            """, int(telegram_id))

            if not partner:
                print(f"❌ Партнер с ID {telegram_id} не найден")
                print("💡 Подсказка: сначала назначьте роль партнера в меню 'Управление партнерами'")
                return

            print(f"\n✅ Партнер: @{partner['username'] or partner['telegram_id']} ({partner['nickname']})")

            # Ввод кода промокода
            code = self.safe_input("\n🎟️  Введите код промокода (например, IVAN2025): ").strip().upper()

            if not code:
                print("❌ Код не может быть пустым")
                return

            # Проверка на существование
            existing = await self.db.pool.fetchval("""
                SELECT id FROM partner_promocodes WHERE code = $1
            """, code)

            if existing:
                print(f"❌ Промокод '{code}' уже существует")
                return

            # Описание
            description = self.safe_input("📝 Введите описание (например, Иванов): ").strip()

            # Максимум использований
            print("\n📊 Максимум использований:")
            print("  0 или Enter - без ограничений")
            print("  Число - максимальное количество использований")
            max_uses_input = self.safe_input("Максимум использований: ").strip()
            max_uses = int(max_uses_input) if max_uses_input and max_uses_input.isdigit() and int(max_uses_input) > 0 else None

            # Срок действия
            print("\n⏰ Срок действия:")
            print("  0 или Enter - бессрочный")
            print("  Число - количество дней")
            expires_input = self.safe_input("Срок действия (дней): ").strip()
            expires_at = None
            if expires_input and expires_input.isdigit() and int(expires_input) > 0:
                from datetime import datetime, timedelta
                expires_at = datetime.now() + timedelta(days=int(expires_input))

            # Скидка для пользователя
            print("\n🎁 Скидка для пользователя (%):")
            print("  0 или Enter - без скидки")
            print("  Число (0-100) - процент скидки")
            discount_input = self.safe_input("Скидка (%): ").strip()
            discount_percent = 0
            if discount_input and discount_input.isdigit():
                discount_percent = min(max(int(discount_input), 0), 100)

            # Процент партнера (сплит платежа)
            print("\n💸 Процент партнера от полной цены (%):")
            print("  Enter - 20% (по умолчанию)")
            print("  Число (0-100) - процент партнера")
            split_input = self.safe_input("Процент партнера (%): ").strip()
            payment_split = 20  # По умолчанию 20%
            if split_input and split_input.isdigit():
                payment_split = min(max(int(split_input), 0), 100)

            # Создаем промокод
            admin_id = await self.db.pool.fetchval("SELECT id FROM users WHERE role IN ('admin', 'super_admin') LIMIT 1")

            promocode_id = await self.db.pool.fetchval("""
                INSERT INTO partner_promocodes
                (partner_id, code, description, max_uses, expires_at, discount_percent, payment_split, created_by)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING id
            """, partner['id'], code, description, max_uses, expires_at, discount_percent, payment_split, admin_id)

            print(f"\n✅ Промокод успешно создан!")
            print(f"🎟️  Код: {code}")
            print(f"👤 Партнер: @{partner['username'] or partner['telegram_id']}")
            print(f"📝 Описание: {description or '—'}")
            print(f"🎁 Скидка пользователю: {discount_percent}%")
            print(f"💸 Процент партнера: {payment_split}%")
            print(f"📊 Макс. использований: {max_uses or '∞'}")
            print(f"⏰ Истекает: {expires_at.strftime('%d.%m.%Y %H:%M') if expires_at else '∞'}")

        except Exception as e:
            logger.error(f"Ошибка при создании промокода: {e}")
            print(f"❌ Ошибка: {e}")

    async def edit_promocode(self):
        """Редактировать промокод"""
        print("\n✏️  РЕДАКТИРОВАНИЕ ПРОМОКОДА")
        print("-" * 40)

        code = self.safe_input("🎟️  Введите код промокода: ").strip().upper()

        if not code:
            print("❌ Код не может быть пустым")
            return

        try:
            promo = await self.db.pool.fetchrow("""
                SELECT pc.*, u.username, u.nickname
                FROM partner_promocodes pc
                JOIN users u ON pc.partner_id = u.id
                WHERE pc.code = $1
            """, code)

            if not promo:
                print(f"❌ Промокод '{code}' не найден")
                return

            print(f"\n🎟️  Промокод: {promo['code']}")
            print(f"👤 Партнер: {promo['nickname'] or promo['username']}")
            print(f"📝 Описание: {promo['description'] or '—'}")
            print(f"🎁 Скидка пользователю: {promo.get('discount_percent', 0)}%")
            print(f"💸 Процент партнера: {promo.get('payment_split', 20)}%")
            print(f"📊 Использований: {promo['total_uses']}/{promo['max_uses'] or '∞'}")
            print(f"💰 Заработано: {float(promo['total_earned']):.2f} ₽")

            print("\n📝 Что хотите изменить?")
            print("  1. Описание")
            print("  2. Макс. использований")
            print("  3. Срок действия")
            print("  4. Скидка пользователю (%)")
            print("  5. Процент партнера (%)")
            print("  0. Отмена")

            choice = self.safe_input("Выбор: ").strip()

            if choice == "1":
                new_description = self.safe_input("Новое описание: ").strip()
                await self.db.pool.execute("""
                    UPDATE partner_promocodes SET description = $1, updated_at = CURRENT_TIMESTAMP
                    WHERE id = $2
                """, new_description, promo['id'])
                print(f"✅ Описание обновлено: {new_description}")

            elif choice == "2":
                max_uses_input = self.safe_input("Новый макс. использований (0 = без ограничений): ").strip()
                new_max_uses = int(max_uses_input) if max_uses_input and max_uses_input.isdigit() and int(max_uses_input) > 0 else None
                await self.db.pool.execute("""
                    UPDATE partner_promocodes SET max_uses = $1, updated_at = CURRENT_TIMESTAMP
                    WHERE id = $2
                """, new_max_uses, promo['id'])
                print(f"✅ Макс. использований обновлено: {new_max_uses or '∞'}")

            elif choice == "3":
                expires_input = self.safe_input("Срок действия в днях (0 = бессрочный): ").strip()
                new_expires_at = None
                if expires_input and expires_input.isdigit() and int(expires_input) > 0:
                    from datetime import datetime, timedelta
                    new_expires_at = datetime.now() + timedelta(days=int(expires_input))
                await self.db.pool.execute("""
                    UPDATE partner_promocodes SET expires_at = $1, updated_at = CURRENT_TIMESTAMP
                    WHERE id = $2
                """, new_expires_at, promo['id'])
                print(f"✅ Срок действия обновлен: {new_expires_at.strftime('%d.%m.%Y %H:%M') if new_expires_at else '∞'}")

            elif choice == "4":
                print(f"\n🎁 Текущая скидка: {promo.get('discount_percent', 0)}%")
                discount_input = self.safe_input("Новая скидка пользователю (0-100%): ").strip()
                if discount_input and discount_input.isdigit():
                    new_discount = min(max(int(discount_input), 0), 100)
                    await self.db.pool.execute("""
                        UPDATE partner_promocodes SET discount_percent = $1, updated_at = CURRENT_TIMESTAMP
                        WHERE id = $2
                    """, new_discount, promo['id'])
                    print(f"✅ Скидка пользователю обновлена: {new_discount}%")
                else:
                    print("❌ Неверное значение")

            elif choice == "5":
                print(f"\n💸 Текущий процент партнера: {promo.get('payment_split', 20)}%")
                split_input = self.safe_input("Новый процент партнера (0-100%): ").strip()
                if split_input and split_input.isdigit():
                    new_split = min(max(int(split_input), 0), 100)
                    await self.db.pool.execute("""
                        UPDATE partner_promocodes SET payment_split = $1, updated_at = CURRENT_TIMESTAMP
                        WHERE id = $2
                    """, new_split, promo['id'])
                    print(f"✅ Процент партнера обновлен: {new_split}%")
                    print(f"💡 Партнер теперь будет получать {new_split}% от полной цены подписки")
                else:
                    print("❌ Неверное значение")

            elif choice == "0":
                print("❌ Отменено")
            else:
                print("❌ Неверный выбор")

        except Exception as e:
            logger.error(f"Ошибка при редактировании промокода: {e}")
            print(f"❌ Ошибка: {e}")

    async def toggle_promocode(self):
        """Активировать/деактивировать промокод"""
        print("\n🔄 ИЗМЕНЕНИЕ СТАТУСА ПРОМОКОДА")
        print("-" * 40)

        code = self.safe_input("🎟️  Введите код промокода: ").strip().upper()

        if not code:
            print("❌ Код не может быть пустым")
            return

        try:
            promo = await self.db.pool.fetchrow("""
                SELECT * FROM partner_promocodes WHERE code = $1
            """, code)

            if not promo:
                print(f"❌ Промокод '{code}' не найден")
                return

            new_status = not promo['is_active']
            status_text = "активирован" if new_status else "деактивирован"

            await self.db.pool.execute("""
                UPDATE partner_promocodes SET is_active = $1, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
            """, new_status, promo['id'])

            print(f"✅ Промокод '{code}' {status_text}")

        except Exception as e:
            logger.error(f"Ошибка при изменении статуса промокода: {e}")
            print(f"❌ Ошибка: {e}")

    async def delete_promocode(self):
        """Удалить промокод"""
        print("\n🗑️  УДАЛЕНИЕ ПРОМОКОДА")
        print("-" * 40)

        code = self.safe_input("🎟️  Введите код промокода: ").strip().upper()

        if not code:
            print("❌ Код не может быть пустым")
            return

        try:
            promo = await self.db.pool.fetchrow("""
                SELECT pc.*, u.username, u.nickname
                FROM partner_promocodes pc
                JOIN users u ON pc.partner_id = u.id
                WHERE pc.code = $1
            """, code)

            if not promo:
                print(f"❌ Промокод '{code}' не найден")
                return

            print(f"\n⚠️  Вы уверены, что хотите удалить промокод:")
            print(f"🎟️  Код: {promo['code']}")
            print(f"👤 Партнер: {promo['nickname'] or promo['username']}")
            print(f"📊 Использований: {promo['total_uses']}")
            print(f"💰 Заработано: {float(promo['total_earned']):.2f} ₽")
            print("\n⚠️  Внимание: история использований будет удалена!")

            confirm = self.safe_input("\nПодтвердить удаление? (yes/no): ").strip().lower()
            if confirm != 'yes':
                print("❌ Отменено")
                return

            await self.db.pool.execute("""
                DELETE FROM partner_promocodes WHERE id = $1
            """, promo['id'])

            print(f"✅ Промокод '{code}' успешно удален")

        except Exception as e:
            logger.error(f"Ошибка при удалении промокода: {e}")
            print(f"❌ Ошибка: {e}")

    async def find_promocode(self):
        """Найти промокод"""
        print("\n🔍 ПОИСК ПРОМОКОДА")
        print("-" * 40)

        search = self.safe_input("🎟️  Введите код или часть кода: ").strip().upper()

        if not search:
            print("❌ Пустой запрос")
            return

        try:
            promocodes = await self.db.pool.fetch("""
                SELECT pc.*, u.username, u.nickname
                FROM partner_promocodes pc
                JOIN users u ON pc.partner_id = u.id
                WHERE pc.code LIKE $1
                ORDER BY pc.created_at DESC
            """, f"%{search}%")

            if not promocodes:
                print(f"❌ Промокоды с кодом '{search}' не найдены")
                return

            print(f"\n🔍 РЕЗУЛЬТАТЫ ПОИСКА: '{search}'")
            print("=" * 100)

            for promo in promocodes:
                status = "✅ Активен" if promo['is_active'] else "❌ Неактивен"
                partner_name = promo['nickname'] or f"@{promo['username']}"

                print(f"\n🎟️  Промокод: {promo['code']}")
                print(f"👤 Партнер: {partner_name}")
                print(f"📝 Описание: {promo['description'] or '—'}")
                print(f"📊 Использований: {promo['total_uses']}/{promo['max_uses'] or '∞'}")
                print(f"💰 Заработано: {float(promo['total_earned']):.2f} ₽")
                print(f"⏰ Истекает: {promo['expires_at'].strftime('%d.%m.%Y') if promo['expires_at'] else '∞'}")
                print(f"🔄 Статус: {status}")
                print("-" * 80)

        except Exception as e:
            logger.error(f"Ошибка при поиске промокода: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_partners_statistics(self):
        """Показать статистику партнеров"""
        try:
            # Используем VIEW partner_statistics
            stats = await self.db.pool.fetch("""
                SELECT * FROM partner_statistics
                ORDER BY total_earned DESC
                LIMIT 20
            """)

            if not stats:
                print("\n📋 Нет данных по партнерам")
                return

            print(f"\n📊 СТАТИСТИКА ПАРТНЕРОВ (ТОП 20)")
            print("=" * 140)

            headers = ["Partner ID", "Username", "Nickname", "Промокодов", "Активных", "Рефералов", "Оплат", "Заработано ₽", "Средний чек ₽", "Последняя оплата"]
            rows = []

            for stat in stats:
                last_payment = stat['last_payment_date'].strftime('%d.%m.%Y') if stat['last_payment_date'] else "—"
                username = f"@{stat['partner_username']}" if stat['partner_username'] else "—"
                nickname = stat['partner_nickname'] or "—"

                rows.append([
                    stat['partner_id'],
                    username,
                    nickname,
                    stat['total_promocodes'],
                    stat['active_promocodes'],
                    stat['total_referrals'],
                    stat['total_payments'],
                    f"{float(stat['total_earned']):.2f}",
                    f"{float(stat['avg_payment']):.2f}",
                    last_payment
                ])

            self.print_table(headers, rows, [10, 18, 18, 12, 10, 10, 8, 14, 14, 16])

            # Общая статистика
            total_stats = await self.db.pool.fetchrow("""
                SELECT
                    COUNT(DISTINCT partner_id) as total_partners,
                    COUNT(DISTINCT promocode_id) as total_promocodes,
                    COUNT(DISTINCT user_id) as total_referrals,
                    SUM(payment_amount) as total_revenue
                FROM referral_payments
                WHERE status = 'completed'
            """)

            print("\n📈 ОБЩАЯ СТАТИСТИКА:")
            print(f"👥 Всего партнеров: {total_stats['total_partners']}")
            print(f"🎟️  Всего промокодов: {total_stats['total_promocodes']}")
            print(f"👤 Всего рефералов: {total_stats['total_referrals']}")
            print(f"💰 Общая выручка: {float(total_stats['total_revenue'] or 0):.2f} ₽")

        except Exception as e:
            logger.error(f"Ошибка при показе статистики партнеров: {e}")
            print(f"❌ Ошибка: {e}")

    async def show_referral_history(self):
        """Показать историю использования промокодов"""
        print("\n📈 ИСТОРИЯ ИСПОЛЬЗОВАНИЯ ПРОМОКОДОВ")
        print("-" * 40)

        print("\n🔍 Фильтр:")
        print("  1. Все записи (последние 50)")
        print("  2. По промокоду")
        print("  3. По партнеру")
        print("  4. По пользователю")

        choice = self.safe_input("Выбор: ").strip()

        try:
            if choice == "1":
                history = await self.db.pool.fetch("""
                    SELECT rp.*, u.username, u.nickname,
                           p.username as partner_username, p.nickname as partner_nickname
                    FROM referral_payments rp
                    JOIN users u ON rp.user_id = u.id
                    JOIN users p ON rp.partner_id = p.id
                    WHERE rp.status = 'completed'
                    ORDER BY rp.payment_date DESC
                    LIMIT 50
                """)

            elif choice == "2":
                code = self.safe_input("Введите код промокода: ").strip().upper()
                history = await self.db.pool.fetch("""
                    SELECT rp.*, u.username, u.nickname,
                           p.username as partner_username, p.nickname as partner_nickname
                    FROM referral_payments rp
                    JOIN users u ON rp.user_id = u.id
                    JOIN users p ON rp.partner_id = p.id
                    WHERE rp.promocode_code = $1 AND rp.status = 'completed'
                    ORDER BY rp.payment_date DESC
                """, code)

            elif choice == "3":
                telegram_id = self.safe_input("Введите Telegram ID партнера: ").strip()
                if not telegram_id.isdigit():
                    print("❌ ID должен быть числом")
                    return
                partner = await self.db.pool.fetchval("""
                    SELECT id FROM users WHERE telegram_id = $1 AND role = 'partner'
                """, int(telegram_id))
                if not partner:
                    print("❌ Партнер не найден")
                    return
                history = await self.db.pool.fetch("""
                    SELECT rp.*, u.username, u.nickname,
                           p.username as partner_username, p.nickname as partner_nickname
                    FROM referral_payments rp
                    JOIN users u ON rp.user_id = u.id
                    JOIN users p ON rp.partner_id = p.id
                    WHERE rp.partner_id = $1 AND rp.status = 'completed'
                    ORDER BY rp.payment_date DESC
                """, partner)

            elif choice == "4":
                telegram_id = self.safe_input("Введите Telegram ID пользователя: ").strip()
                if not telegram_id.isdigit():
                    print("❌ ID должен быть числом")
                    return
                user = await self.db.pool.fetchval("""
                    SELECT id FROM users WHERE telegram_id = $1
                """, int(telegram_id))
                if not user:
                    print("❌ Пользователь не найден")
                    return
                history = await self.db.pool.fetch("""
                    SELECT rp.*, u.username, u.nickname,
                           p.username as partner_username, p.nickname as partner_nickname
                    FROM referral_payments rp
                    JOIN users u ON rp.user_id = u.id
                    JOIN users p ON rp.partner_id = p.id
                    WHERE rp.user_id = $1 AND rp.status = 'completed'
                    ORDER BY rp.payment_date DESC
                """, user)

            else:
                print("❌ Неверный выбор")
                return

            if not history:
                print("\n📋 Нет записей")
                return

            print(f"\n📈 ИСТОРИЯ ИСПОЛЬЗОВАНИЯ")
            print("=" * 140)

            headers = ["ID", "Дата", "Пользователь", "Партнер", "Промокод", "Подписка", "Сумма ₽", "Статус"]
            rows = []

            for record in history:
                payment_date = record['payment_date'].strftime('%d.%m.%Y %H:%M') if record['payment_date'] else "—"
                user_name = record['nickname'] or f"@{record['username']}" or "—"
                partner_name = record['partner_nickname'] or f"@{record['partner_username']}" or "—"

                rows.append([
                    record['id'],
                    payment_date,
                    user_name,
                    partner_name,
                    record['promocode_code'],
                    record['subscription_name'] or "—",
                    f"{float(record['payment_amount']):.2f}",
                    record['status']
                ])

            self.print_table(headers, rows, [6, 16, 18, 18, 15, 15, 12, 12])

        except Exception as e:
            logger.error(f"Ошибка при показе истории: {e}")
            print(f"❌ Ошибка: {e}")

    async def run(self):
        """Запустить редактор"""
        await self.initialize()

        while True:
            await self.show_menu()
            choice = self.safe_input("\n➡️  Выберите действие: ").strip()

            if choice == "1":
                await self.users_menu()
            elif choice == "2":
                await self.limits_menu()
            elif choice == "3":
                await self.artists_menu()
            elif choice == "4":
                await self.producers_menu()
            elif choice == "5":
                await self.partners_menu()
            elif choice == "6":
                await self.show_statistics()
            elif choice == "7":
                await self.subscriptions_menu()
            elif choice == "8":
                await self.payments_menu()
            elif choice == "0":
                print("\n👋 До свидания!")
                break
            else:
                print("❌ Неверный выбор")


async def main():
    """Главная функция"""
    editor = DBEditor()
    await editor.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, EOFError):
        print("\n\n👋 Работа прервана пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        print(f"\n❌ Критическая ошибка: {e}")
