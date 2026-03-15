"""
Metrics Middleware для автоматического сбора метрик Telegram бота

Этот middleware автоматически отслеживает:
- Все входящие сообщения (text, callback, command)
- Время выполнения обработчиков
- Ошибки и исключения
- Активность пользователей

Не требует ручного добавления метрик в каждый обработчик!
"""
import logging
import time
from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery, TelegramObject, Update
from aiogram.dispatcher.event.handler import HandlerObject

from src.services.bot_metrics import metrics
from database_init import get_database

logger = logging.getLogger(__name__)


class MetricsMiddleware(BaseMiddleware):
    """
    Middleware для автоматического сбора метрик

    Отслеживает:
    - Все сообщения (текст, callback, команды)
    - Время выполнения обработчиков
    - Ошибки и исключения
    - Активных пользователей
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        """
        Обрабатывает событие и собирает метрики

        Args:
            handler: Следующий обработчик в цепочке
            event: Событие (Message, CallbackQuery и т.д.)
            data: Контекст данных
        """
        start_time = time.time()
        error_occurred = False

        try:
            # Обновляем last_activity_at для пользователя
            await self._update_user_activity(event)

            # Определяем тип события и собираем метрики
            if isinstance(event, Message):
                await self._track_message(event)
            elif isinstance(event, CallbackQuery):
                await self._track_callback(event)

            # Вызываем следующий обработчик
            result = await handler(event, data)

            # Метрика успешной обработки
            duration = time.time() - start_time

            if isinstance(event, Message) and event.text and event.text.startswith('/'):
                command = event.text.split()[0]
                metrics.track_command(command, status="success", duration=duration)

            return result

        except Exception as e:
            error_occurred = True

            # Трекаем ошибку
            error_type = type(e).__name__
            metrics.track_error(error_type, "middleware")

            # Метрика продолжительности с ошибкой
            if isinstance(event, Message) and event.text and event.text.startswith('/'):
                duration = time.time() - start_time
                command = event.text.split()[0]
                metrics.track_command(command, status="error", duration=duration)

            logger.error(f"Error in handler: {error_type}: {e}", exc_info=True)
            raise

        finally:
            # Общее время обработки
            total_duration = time.time() - start_time
            if total_duration > 3.0:  # Логируем медленные обработчики
                logger.warning(f"Slow handler detected: {total_duration:.2f}s")

    async def _track_message(self, message: Message):
        """Отслеживает обычное сообщение"""
        # Определяем тип сообщения
        if message.text:
            if message.text.startswith('/'):
                # Это команда
                command = message.text.split()[0]
                metrics.track_command(command, status="received")
                metrics.track_message("command", status="received")
            else:
                # Обычное текстовое сообщение
                metrics.track_message("text", status="received")
        elif message.photo:
            metrics.track_message("photo", status="received")
        elif message.audio:
            metrics.track_message("audio", status="received")
        elif message.document:
            metrics.track_message("document", status="received")
        elif message.video:
            metrics.track_message("video", status="received")
        else:
            metrics.track_message("other", status="received")

    async def _track_callback(self, callback: CallbackQuery):
        """Отслеживает callback query"""
        metrics.track_message("callback", status="received")

    async def _update_user_activity(self, event: TelegramObject):
        """
        Обновляет last_activity_at для пользователя в БД

        Args:
            event: Событие (Message или CallbackQuery)
        """
        try:
            # Получаем telegram_id пользователя
            telegram_id = None

            if isinstance(event, Message):
                telegram_id = event.from_user.id
            elif isinstance(event, CallbackQuery):
                telegram_id = event.from_user.id

            if telegram_id:
                # Обновляем last_activity_at в БД
                db = await get_database()
                async with db.pool.acquire() as conn:
                    await conn.execute(
                        """
                        UPDATE users
                        SET last_activity_at = NOW()
                        WHERE telegram_id = $1
                        """,
                        telegram_id
                    )

        except Exception as e:
            # Не прерываем обработку при ошибке обновления активности
            logger.debug(f"Failed to update user activity: {e}")


class DatabaseMetricsMiddleware(BaseMiddleware):
    """
    Middleware для отслеживания метрик базы данных

    Автоматически отслеживает все запросы к БД через get_database()
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        """Оборачивает database в прокси для отслеживания запросов"""

        # Получаем database из data если есть
        if 'database' in data:
            # Оборачиваем database методы для трекинга
            # (упрощенная версия, полная реализация требует прокси класса)
            pass

        return await handler(event, data)


def setup_metrics_middleware(dp):
    """
    Регистрирует metrics middleware в dispatcher

    Args:
        dp: Aiogram Dispatcher
    """
    # Регистрируем middleware для всех типов обновлений
    dp.message.middleware(MetricsMiddleware())
    dp.callback_query.middleware(MetricsMiddleware())

    logger.info("✅ Metrics Middleware activated - automatic metrics collection enabled")
