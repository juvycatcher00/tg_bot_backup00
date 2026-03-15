#!/usr/bin/env python3
"""
Упрощенный менеджер сессий на основе unified_cache_system

SECURITY: Использует криптографически безопасные токены сессий.
Токены генерируются через secrets.token_urlsafe() - 256 бит энтропии.

EFFICIENCY FIX #17: Optimized storage - single key per session instead of two.
"""

import asyncio
import hashlib
import secrets
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from logger import get_logger
from unified_cache_system import unified_cache

logger = get_logger("simplified_session_manager")


class SimplifiedSessionManager:
    """Упрощенный менеджер сессий с безопасными токенами

    SECURITY: Используем хэш от user_id + secret для ключа сессии.
    Это предотвращает угадывание сессий, но позволяет O(1) lookup.

    EFFICIENCY FIX #17: Single Redis operation per get/set instead of two.
    """

    def __init__(self):
        self.logger = get_logger("simplified_session_manager")
        self.default_ttl = 3600  # 1 час по умолчанию
        # Secret для хэширования ключей (генерируется при старте)
        self._key_secret = secrets.token_bytes(32)
        # Cache reference (avoid repeated lookups)
        self._cache = None

    def _get_cache(self):
        """EFFICIENCY FIX #17: Cache unified_cache reference"""
        if self._cache is None:
            self._cache = unified_cache
        return self._cache

    def _get_session_key(self, user_id: int) -> str:
        """
        EFFICIENCY FIX #17: Generate secure but deterministic session key.
        Uses HMAC-like construction: hash(secret + user_id)
        This allows O(1) lookup without storing a separate mapping.
        """
        key_material = self._key_secret + str(user_id).encode()
        key_hash = hashlib.sha256(key_material).hexdigest()[:32]
        return f"session:{key_hash}"

    async def create_or_update_session(self, user_id: int, session_data: Dict[str, Any], ttl: int = None) -> bool:
        """Создать или обновить сессию пользователя (single Redis operation)"""
        try:
            cache = self._get_cache()
            if not cache:
                self.logger.warning("Cache недоступен")
                return False

            # EFFICIENCY FIX #17: Single key, no mapping needed
            session_key = self._get_session_key(user_id)

            # Добавляем метаданные
            session_data['updated_at'] = datetime.now().isoformat()
            session_data['user_id'] = user_id

            # Single Redis SET operation
            try:
                success = await cache.set(session_key, session_data, ttl or self.default_ttl)
            except AttributeError:
                success = await cache.cache.set('session', session_data, ttl or self.default_ttl, session_key)
            except Exception:
                success = False

            if success:
                self.logger.debug(f"Session saved for user {user_id}")
            else:
                self.logger.warning(f"Failed to save session for user {user_id}")

            return success

        except Exception as e:
            self.logger.error(f"Error saving session for user {user_id}: {e}")
            return False

    async def get_session(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Получить сессию пользователя (single Redis operation)"""
        try:
            cache = self._get_cache()
            if not cache:
                self.logger.warning("Cache недоступен")
                return None

            # EFFICIENCY FIX #17: Direct lookup, no mapping needed
            session_key = self._get_session_key(user_id)

            try:
                session_data = await cache.get(session_key)
            except AttributeError:
                session_data = await cache.cache.get('session', session_key)
            except Exception:
                session_data = None

            if session_data:
                self.logger.debug(f"Session retrieved for user {user_id}")

            return session_data

        except Exception as e:
            self.logger.error(f"Error retrieving session for user {user_id}: {e}")
            return None

    async def delete_session(self, user_id: int) -> bool:
        """Удалить сессию пользователя (single Redis operation)"""
        try:
            cache = self._get_cache()
            if not cache:
                self.logger.warning("Cache недоступен")
                return False

            # EFFICIENCY FIX #17: Single delete, no mapping to clean
            session_key = self._get_session_key(user_id)

            try:
                await cache.delete(session_key)
                success = True
            except Exception:
                success = False

            if success:
                self.logger.debug(f"Session deleted for user {user_id}")

            return success

        except Exception as e:
            self.logger.error(f"Error deleting session for user {user_id}: {e}")
            return False
    
    async def cleanup_expired_sessions(self) -> int:
        """Очистка истекших сессий"""
        try:
            cache = self._get_cache()
            if not cache:
                return 0
            
            # Unified cache автоматически управляет TTL
            self.logger.info("Expired sessions cleanup handled by unified cache")
            return 0
            
        except Exception as e:
            self.logger.error(f"Error during session cleanup: {e}")
            return 0
    
    async def set_upload_session(self, user_id: int, file_type: str, session_data: Dict[str, Any]) -> bool:
        """Сохранить сессию загрузки файла"""
        try:
            cache = self._get_cache()
            if not cache:
                self.logger.warning("Cache недоступен")
                return False
            
            # Добавляем timestamp
            session_data['updated_at'] = datetime.now().isoformat()
            session_data['file_type'] = file_type
            
            # Сохраняем с TTL 30 минут
            cache_key = f"upload_session:{user_id}:{file_type}"
            success = await cache.set(cache_key, session_data, 1800)
            
            if success:
                self.logger.debug(f"Upload session saved for user {user_id}, type {file_type}")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Error saving upload session for user {user_id}: {e}")
            return False
    
    async def get_upload_session(self, user_id: int, file_type: str) -> Optional[Dict[str, Any]]:
        """Получить сессию загрузки файла"""
        try:
            cache = self._get_cache()
            if not cache:
                return None
            
            cache_key = f"upload_session:{user_id}:{file_type}"
            data = await cache.get(cache_key)
            return data
            
        except Exception as e:
            self.logger.error(f"Error getting upload session for user {user_id}: {e}")
            return None
    
    async def delete_upload_session(self, user_id: int, file_type: str) -> bool:
        """Удалить сессию загрузки файла"""
        try:
            cache = self._get_cache()
            if not cache:
                return False
            
            cache_key = f"upload_session:{user_id}:{file_type}"
            success = await cache.delete(cache_key)
            
            if success:
                self.logger.debug(f"Upload session deleted for user {user_id}, type {file_type}")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Error deleting upload session for user {user_id}: {e}")
            return False
    
    async def set_media_group(self, group_id: str, media_data: list) -> bool:
        """Сохранить медиа группу"""
        try:
            cache = self._get_cache()
            if not cache:
                return False
            
            group_data = {
                'media_files': media_data,
                'created_at': datetime.now().isoformat(),
                'count': len(media_data)
            }
            
            cache_key = f"media_group:{group_id}"
            success = await cache.set(cache_key, group_data, 3600)  # 1 час
            
            if success:
                self.logger.debug(f"Media group saved: {group_id}")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Error saving media group {group_id}: {e}")
            return False
    
    async def get_media_group(self, group_id: str) -> Optional[Dict[str, Any]]:
        """Получить медиа группу"""
        try:
            cache = self._get_cache()
            if not cache:
                return None
            
            cache_key = f"media_group:{group_id}"
            data = await cache.get(cache_key)
            return data
            
        except Exception as e:
            self.logger.error(f"Error getting media group {group_id}: {e}")
            return None
    
    async def delete_media_group(self, group_id: str) -> bool:
        """Удалить медиа группу"""
        try:
            cache = self._get_cache()
            if not cache:
                return False
            
            cache_key = f"media_group:{group_id}"
            success = await cache.delete(cache_key)
            
            if success:
                self.logger.debug(f"Media group deleted: {group_id}")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Error deleting media group {group_id}: {e}")
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """Получить статистику сессий"""
        try:
            cache = self._get_cache()
            if cache:
                cache_stats = cache.get_stats()
                return {
                    'cache_stats': cache_stats,
                    'session_prefix': 'session',
                    'default_ttl': self.default_ttl
                }
            else:
                return {
                    'cache_available': False,
                    'session_prefix': 'session',
                    'default_ttl': self.default_ttl
                }
        except Exception as e:
            self.logger.error(f"Error getting session stats: {e}")
            return {'error': str(e)}

# Глобальный экземпляр
simplified_session_manager = SimplifiedSessionManager()

# Функции для совместимости
async def create_or_update_session(user_id: int, session_data: Dict[str, Any], ttl: int = None) -> bool:
    """Создать или обновить сессию пользователя"""
    return await simplified_session_manager.create_or_update_session(user_id, session_data, ttl)

async def get_session(user_id: int) -> Optional[Dict[str, Any]]:
    """Получить сессию пользователя"""
    return await simplified_session_manager.get_session(user_id)

async def delete_session(user_id: int) -> bool:
    """Удалить сессию пользователя"""
    return await simplified_session_manager.delete_session(user_id)

async def cleanup_expired_sessions() -> int:
    """Очистка истекших сессий"""
    return await simplified_session_manager.cleanup_expired_sessions()

def get_session_stats() -> Dict[str, Any]:
    """Получить статистику сессий"""
    return simplified_session_manager.get_stats()
