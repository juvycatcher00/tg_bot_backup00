#!/usr/bin/env python3
"""
Менеджер сессий на основе Redis для замены глобальных переменных
"""

import json
import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from logger import get_logger
# Импорты удалены - используем unified_cache_system
from unified_cache_system import unified_cache
# Импортируем simplified_session_manager для fallback
from simplified_session_manager import simplified_session_manager as simple_session_manager

logger = get_logger("session_manager")

class SessionManager:
    """Менеджер сессий на основе Redis"""
    
    def __init__(self):
        self.logger = get_logger("session_manager")
        self.session_prefix = "session:"
        self.upload_sessions_prefix = "upload_sessions:"
        self.media_groups_prefix = "media_groups:"
        self.default_ttl = 3600  # 1 час по умолчанию
    
    async def _get_cache(self):
        """Получить кэш соединение"""
        try:
            # Используем unified cache system
            cache = unified_cache
            if not cache:
                self.logger.warning("Cache connection failed, using fallback mode")
                return None
            return cache
        except Exception as e:
            self.logger.warning(f"Cache connection failed: {e}, using fallback mode")
            return None
    
    def _use_fallback(self) -> bool:
        """Проверить, нужно ли использовать fallback режим"""
        # Проверяем доступность кэша
        try:
            cache = unified_cache
            return cache is None
        except Exception as e:
            logger.warning(f"Exception occurred: {e}")
            return True
    
    async def set_session(self, user_id: int, session_data: Dict[str, Any], ttl: int = None) -> bool:
        """
        Сохранить сессию пользователя
        
        Args:
            user_id: ID пользователя
            session_data: Данные сессии
            ttl: Время жизни в секундах
            
        Returns:
            bool: Успешность операции
        """
        try:
            cache = await self._get_cache()
            if not cache:
                # Fallback к simple_session_manager
                return await simple_session_manager.create_or_update_session(user_id, session_data, ttl)
                
            key = f"{self.session_prefix}{user_id}"
            
            # Добавляем timestamp
            session_data['updated_at'] = datetime.now().isoformat()
            
            # Сохраняем в кэш
            await cache.set('session', session_data, ttl or self.default_ttl, user_id)
            
            self.logger.debug(f"Session saved for user {user_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error saving session for user {user_id}: {e}")
            # Fallback к simple_session_manager при ошибке
            return await simple_session_manager.create_or_update_session(user_id, session_data, ttl)
    
    async def get_session(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        Получить сессию пользователя
        
        Args:
            user_id: ID пользователя
            
        Returns:
            Optional[Dict[str, Any]]: Данные сессии или None
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.get_session(user_id)
                
            key = f"{self.session_prefix}{user_id}"
            
            # Используем unified cache для получения данных
            data = await cache.get('session', user_id)
            return data
            
        except Exception as e:
            self.logger.error(f"Error getting session for user {user_id}: {e}")
            return await simple_session_manager.get_session(user_id)
    
    async def update_session(self, user_id: int, updates: Dict[str, Any], ttl: int = None) -> bool:
        """
        Обновить сессию пользователя
        
        Args:
            user_id: ID пользователя
            updates: Обновления для сессии
            ttl: Время жизни в секундах
            
        Returns:
            bool: Успешность операции
        """
        try:
            # Получаем текущую сессию
            current_session = await self.get_session(user_id) or {}
            
            # Обновляем данные
            current_session.update(updates)
            
            # Сохраняем обновленную сессию
            return await self.set_session(user_id, current_session, ttl)
            
        except Exception as e:
            self.logger.error(f"Error updating session for user {user_id}: {e}")
            return False
    
    async def delete_session(self, user_id: int) -> bool:
        """
        Удалить сессию пользователя
        
        Args:
            user_id: ID пользователя
            
        Returns:
            bool: Успешность операции
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.delete_session(user_id)
            
            # Используем unified cache для удаления
            await cache.delete('session', user_id)
            self.logger.debug(f"Session deleted for user {user_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error deleting session for user {user_id}: {e}")
            return await simple_session_manager.delete_session(user_id)
    
    async def set_upload_session(self, user_id: int, file_type: str, session_data: Dict[str, Any]) -> bool:
        """
        Сохранить сессию загрузки файла
        
        Args:
            user_id: ID пользователя
            file_type: Тип файла (beats/loops)
            session_data: Данные сессии загрузки
            
        Returns:
            bool: Успешность операции
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.set_upload_session(user_id, file_type, session_data)
            
            # Добавляем timestamp
            session_data['updated_at'] = datetime.now().isoformat()
            session_data['file_type'] = file_type
            
            # Сохраняем с TTL 30 минут используя unified cache
            cache_key = f"upload_session:{user_id}:{file_type}"
            await cache.set(cache_key, session_data, 1800)
            
            self.logger.debug(f"Upload session saved for user {user_id}, type {file_type}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error saving upload session for user {user_id}: {e}")
            return await simple_session_manager.set_upload_session(user_id, file_type, session_data)
    
    async def get_upload_session(self, user_id: int, file_type: str) -> Optional[Dict[str, Any]]:
        """
        Получить сессию загрузки файла
        
        Args:
            user_id: ID пользователя
            file_type: Тип файла (beats/loops)
            
        Returns:
            Optional[Dict[str, Any]]: Данные сессии загрузки или None
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.get_upload_session(user_id, file_type)
            
            # Получаем данные из unified cache
            cache_key = f"upload_session:{user_id}:{file_type}"
            data = await cache.get(cache_key)
            return data
            
        except Exception as e:
            self.logger.error(f"Error getting upload session for user {user_id}: {e}")
            return await simple_session_manager.get_upload_session(user_id, file_type)
    
    async def delete_upload_session(self, user_id: int, file_type: str) -> bool:
        """
        Удалить сессию загрузки файла
        
        Args:
            user_id: ID пользователя
            file_type: Тип файла (beats/loops)
            
        Returns:
            bool: Успешность операции
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.delete_upload_session(user_id, file_type)
            
            # Удаляем из unified cache
            cache_key = f"upload_session:{user_id}:{file_type}"
            await cache.delete(cache_key)
            self.logger.debug(f"Upload session deleted for user {user_id}, type {file_type}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error deleting upload session for user {user_id}: {e}")
            return await simple_session_manager.delete_upload_session(user_id, file_type)
    
    async def set_media_group(self, group_id: str, media_data: List[Dict[str, Any]]) -> bool:
        """
        Сохранить медиа группу
        
        Args:
            group_id: ID медиа группы
            media_data: Данные медиа файлов
            
        Returns:
            bool: Успешность операции
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.set_media_group(group_id, media_data)
            
            # Добавляем timestamp
            group_data = {
                'media_files': media_data,
                'created_at': datetime.now().isoformat(),
                'count': len(media_data)
            }
            
            # Сохраняем с TTL 1 час используя unified cache
            cache_key = f"media_group:{group_id}"
            await cache.set(cache_key, group_data, 3600)
            
            self.logger.debug(f"Media group saved: {group_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error saving media group {group_id}: {e}")
            return await simple_session_manager.set_media_group(group_id, media_data)
    
    async def get_media_group(self, group_id: str) -> Optional[Dict[str, Any]]:
        """
        Получить медиа группу
        
        Args:
            group_id: ID медиа группы
            
        Returns:
            Optional[Dict[str, Any]]: Данные медиа группы или None
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.get_media_group(group_id)
            
            # Получаем данные из unified cache
            cache_key = f"media_group:{group_id}"
            data = await cache.get(cache_key)
            return data
            
        except Exception as e:
            self.logger.error(f"Error getting media group {group_id}: {e}")
            return await simple_session_manager.get_media_group(group_id)
    
    async def delete_media_group(self, group_id: str) -> bool:
        """
        Удалить медиа группу
        
        Args:
            group_id: ID медиа группы
            
        Returns:
            bool: Успешность операции
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.delete_media_group(group_id)
            
            # Удаляем из unified cache
            cache_key = f"media_group:{group_id}"
            await cache.delete(cache_key)
            self.logger.debug(f"Media group deleted: {group_id}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error deleting media group {group_id}: {e}")
            return await simple_session_manager.delete_media_group(group_id)
    
    async def cleanup_expired_sessions(self) -> int:
        """
        Очистить истекшие сессии
        
        Returns:
            int: Количество очищенных сессий
        """
        try:
            cache = await self._get_cache()
            if not cache:
                return await simple_session_manager.cleanup_expired_sessions()
            
            # Unified cache автоматически управляет TTL
            # Просто возвращаем 0 так как очистка происходит автоматически
            self.logger.debug("Session cleanup handled automatically by unified cache")
            return 0
            
        except Exception as e:
            self.logger.error(f"Error cleaning up expired sessions: {e}")
            return await simple_session_manager.cleanup_expired_sessions()

# Глобальный экземпляр менеджера сессий
session_manager = SessionManager()

# Функции для быстрого доступа (совместимость с глобальными переменными)
async def get_upload_sessions() -> Dict[str, Dict[str, Any]]:
    """Получить все сессии загрузки (для совместимости)"""
    try:
        cache = await session_manager._get_cache()
        if not cache:
            logger.warning("Cache unavailable, returning empty sessions")
            return {}
        
        # Unified cache не поддерживает получение всех ключей по паттерну
        # Возвращаем пустой словарь для совместимости
        logger.debug("get_upload_sessions called - returning empty dict (unified cache)")
        return {}
    except Exception as e:
        logger.error(f"Error getting upload sessions: {e}")
        return {}

async def get_media_groups() -> Dict[str, Dict[str, Any]]:
    """Получить все медиа группы (для совместимости)"""
    try:
        cache = await session_manager._get_cache()
        if not cache:
            logger.warning("Cache unavailable, returning empty media groups")
            return {}
        
        # Unified cache не поддерживает получение всех ключей по паттерну
        # Возвращаем пустой словарь для совместимости
        logger.debug("get_media_groups called - returning empty dict (unified cache)")
        return {}
    except Exception as e:
        logger.error(f"Error getting media groups: {e}")
        return {}

# Периодическая очистка сессий
async def start_session_cleanup_task():
    """Запустить задачу периодической очистки сессий"""
    while True:
        try:
            await session_manager.cleanup_expired_sessions()
            await asyncio.sleep(1800)  # Очистка каждые 30 минут
        except Exception as e:
            logger.error(f"Error in session cleanup task: {e}")
            await asyncio.sleep(300)  # При ошибке ждем 5 минут
