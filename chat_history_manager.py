#!/usr/bin/env python3
"""
Менеджер истории чата для Telegram бота
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict
from aiogram.types import Message

logger = logging.getLogger(__name__)

class ChatHistoryManager:
    """Менеджер для управления историей чата"""
    
    def __init__(self, max_history_size: int = 100, cleanup_interval: int = 3600):
        """
        Инициализация менеджера истории чата
        
        Args:
            max_history_size: Максимальный размер истории для каждого пользователя
            cleanup_interval: Интервал очистки в секундах
        """
        self.history: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
        self.max_history_size = max_history_size
        self.cleanup_interval = cleanup_interval
        self._cleanup_task: Optional[asyncio.Task] = None
        
    async def add_message(self, user_id: int, message: Message):
        """Добавить сообщение в историю"""
        try:
            entry = {
                'message_id': message.message_id,
                'text': message.text or '',
                'timestamp': datetime.now(),
                'type': 'user'
            }
            
            self.history[user_id].append(entry)
            
            # Ограничиваем размер истории
            if len(self.history[user_id]) > self.max_history_size:
                self.history[user_id] = self.history[user_id][-self.max_history_size:]
                
            logger.debug(f"Added message to history for user {user_id}")
            
        except Exception as e:
            logger.error(f"Error adding message to history: {e}")
    
    async def get_history(self, user_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """Получить историю сообщений пользователя"""
        try:
            user_history = self.history.get(user_id, [])
            return user_history[-limit:] if user_history else []
        except Exception as e:
            logger.error(f"Error getting history: {e}")
            return []
    
    async def clear_history(self, user_id: int):
        """Очистить историю пользователя"""
        try:
            if user_id in self.history:
                del self.history[user_id]
                logger.info(f"Cleared history for user {user_id}")
        except Exception as e:
            logger.error(f"Error clearing history: {e}")
    
    async def cleanup_old_entries(self):
        """Очистка старых записей"""
        try:
            cutoff_time = datetime.now() - timedelta(hours=24)
            
            for user_id in list(self.history.keys()):
                # Фильтруем старые записи
                self.history[user_id] = [
                    entry for entry in self.history[user_id]
                    if entry['timestamp'] > cutoff_time
                ]
                
                # Удаляем пустые истории
                if not self.history[user_id]:
                    del self.history[user_id]
            
            logger.info(f"Cleaned up old history entries. Active users: {len(self.history)}")
            
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
    
    async def _cleanup_task_worker(self):
        """Фоновая задача для периодической очистки"""
        while True:
            try:
                await asyncio.sleep(self.cleanup_interval)
                await self.cleanup_old_entries()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup task: {e}")
                await asyncio.sleep(60)  # Retry after 1 minute
    
    async def start_cleanup_scheduler(self):
        """Запустить планировщик очистки"""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_task_worker())
            logger.info("Chat history cleanup scheduler started")
    
    async def stop_cleanup_scheduler(self):
        """Остановить планировщик очистки"""
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            logger.info("Chat history cleanup scheduler stopped")

# Глобальный экземпляр менеджера
chat_manager = ChatHistoryManager()

# Декоратор для отслеживания истории чата
def track_chat_history(func):
    """Декоратор для автоматического отслеживания истории чата"""
    import functools
    
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            # Пытаемся найти объект Message в аргументах
            message = None
            for arg in args:
                if isinstance(arg, Message):
                    message = arg
                    break
            
            # Добавляем сообщение в историю
            if message and hasattr(message, 'from_user') and message.from_user:
                await chat_manager.add_message(message.from_user.id, message)
        except Exception as e:
            logger.error(f"Error tracking chat history: {e}")
        
        # Вызываем оригинальную функцию
        return await func(*args, **kwargs)
    
    return wrapper
