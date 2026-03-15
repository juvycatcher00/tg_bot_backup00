"""
Middleware для логирования всех действий пользователей в БД
"""

import logging
import json
import asyncio
from typing import Callable, Any, Awaitable, Dict, Optional
from datetime import datetime
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery
from aiogram.fsm.context import FSMContext

logger = logging.getLogger(__name__)


class ActivityLoggingMiddleware(BaseMiddleware):
    """
    Middleware для записи всех действий пользователей в таблицу user_activity_logs.
    Работает асинхронно, не блокирует обработку сообщений.
    """

    def __init__(self, db):
        """
        Args:
            db: Экземпляр базы данных
        """
        self.db = db
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        # Собираем информацию о событии
        log_data = await self._extract_event_data(event, data)

        # Запускаем логирование в фоне (не блокируем обработку)
        if log_data:
            asyncio.create_task(self._save_log(log_data))

        # Выполняем обработчик
        try:
            result = await handler(event, data)
            return result
        except Exception as e:
            # Логируем ошибку
            if log_data:
                error_log = log_data.copy()
                error_log['success'] = False
                error_log['error_message'] = str(e)
                asyncio.create_task(self._save_log(error_log))
            raise

    async def _extract_event_data(self, event: TelegramObject, data: Dict[str, Any]) -> Optional[Dict]:
        """Извлекает данные из события для логирования"""
        try:
            telegram_id = None
            action_type = None
            action_data = {}

            # Получаем FSM состояние если есть
            fsm_state = None
            state: FSMContext = data.get('state')
            if state:
                try:
                    fsm_state = await state.get_state()
                except Exception:
                    # BARE EXCEPT FIX #8: FSM state may be unavailable
                    pass

            if isinstance(event, Message):
                telegram_id = event.from_user.id if event.from_user else None

                if event.text:
                    if event.text.startswith('/'):
                        action_type = 'command'
                        action_data = {
                            'command': event.text.split()[0],
                            'args': event.text.split()[1:] if len(event.text.split()) > 1 else []
                        }
                    else:
                        action_type = 'message'
                        # Не сохраняем полный текст для приватности, только длину
                        action_data = {
                            'text_length': len(event.text),
                            'preview': event.text[:50] + '...' if len(event.text) > 50 else event.text
                        }
                elif event.photo:
                    action_type = 'file_upload'
                    action_data = {'file_type': 'photo', 'file_id': event.photo[-1].file_id[:20]}
                elif event.document:
                    action_type = 'file_upload'
                    action_data = {
                        'file_type': 'document',
                        'mime_type': event.document.mime_type,
                        'file_size': event.document.file_size,
                        'file_name': event.document.file_name
                    }
                elif event.audio:
                    action_type = 'file_upload'
                    action_data = {
                        'file_type': 'audio',
                        'mime_type': event.audio.mime_type,
                        'file_size': event.audio.file_size,
                        'duration': event.audio.duration
                    }
                elif event.voice:
                    action_type = 'file_upload'
                    action_data = {'file_type': 'voice', 'duration': event.voice.duration}
                elif event.video:
                    action_type = 'file_upload'
                    action_data = {'file_type': 'video', 'duration': event.video.duration}
                else:
                    action_type = 'other_message'
                    action_data = {'content_type': event.content_type}

            elif isinstance(event, CallbackQuery):
                telegram_id = event.from_user.id if event.from_user else None
                action_type = 'callback'
                action_data = {
                    'callback_data': event.data,
                    'message_id': event.message.message_id if event.message else None
                }

            if not telegram_id:
                return None

            return {
                'telegram_id': telegram_id,
                'action_type': action_type,
                'action_data': action_data,
                'fsm_state': fsm_state,
                'success': True,
                'error_message': None
            }

        except Exception as e:
            logger.error(f"Ошибка извлечения данных события: {e}")
            return None

    async def _save_log(self, log_data: Dict):
        """Сохраняет лог в БД"""
        try:
            await self.db.execute(
                """
                INSERT INTO user_activity_logs
                (telegram_id, action_type, action_data, fsm_state, success, error_message)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                log_data['telegram_id'],
                log_data['action_type'],
                json.dumps(log_data['action_data'], ensure_ascii=False),
                log_data['fsm_state'],
                log_data['success'],
                log_data['error_message']
            )
        except Exception as e:
            # Не падаем если не удалось записать лог
            logger.warning(f"Не удалось сохранить лог активности: {e}")


async def setup_activity_logging_middleware(dp, db):
    """Настройка middleware для логирования активности"""
    middleware = ActivityLoggingMiddleware(db)
    dp.message.middleware(middleware)
    dp.callback_query.middleware(middleware)
    logger.info("📋 Middleware логирования активности зарегистрирован")
