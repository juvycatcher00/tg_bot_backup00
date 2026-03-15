#!/usr/bin/env python3
"""
Механизм блокировки для предотвращения множественных запусков бота
"""

import os
import tempfile
import platform
from pathlib import Path
from typing import Optional
from logger import get_logger

# Импортируем fcntl только для Unix-систем
if platform.system() != 'Windows':
    import fcntl

logger = get_logger("bot_lock")

class BotLock:
    """Класс для блокировки множественных запусков бота"""
    
    def __init__(self, lock_file: str = "bot.lock"):
        self.lock_file = Path(lock_file)
        self.lock_fd: Optional[int] = None
        self.lock_path = self.lock_file.absolute()
    
    def acquire(self) -> bool:
        """Получить блокировку"""
        try:
            # Проверяем, существует ли уже файл блокировки
            if self.lock_path.exists():
                if self.is_locked():
                    logger.warning(f"⚠️ Бот уже запущен (файл блокировки существует)")
                    return False
                else:
                    # Удаляем старый файл блокировки
                    self.lock_path.unlink()
            
            # Создаем файл блокировки
            self.lock_fd = os.open(str(self.lock_path), os.O_CREAT | os.O_WRONLY | os.O_TRUNC)
            
            # Для Unix-систем используем fcntl
            if platform.system() != 'Windows':
                fcntl.flock(self.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            
            # Записываем PID процесса
            os.write(self.lock_fd, str(os.getpid()).encode())
            os.fsync(self.lock_fd)
            
            logger.info(f"🔒 Блокировка получена: {self.lock_path}")
            return True
            
        except (OSError, IOError) as e:
            if self.lock_fd is not None:
                try:
                    os.close(self.lock_fd)
                except Exception as e:
                    logger.debug(f"Ignoring exception: {e}")
                self.lock_fd = None
            
            logger.warning(f"⚠️ Не удалось получить блокировку: {e}")
            return False
    
    def release(self):
        """Освободить блокировку"""
        if self.lock_fd is not None:
            try:
                # Для Unix-систем освобождаем блокировку fcntl
                if platform.system() != 'Windows':
                    fcntl.flock(self.lock_fd, fcntl.LOCK_UN)
                
                os.close(self.lock_fd)
                self.lock_fd = None
                
                # Удаляем файл блокировки
                if self.lock_path.exists():
                    self.lock_path.unlink()
                
                logger.info(f"🔓 Блокировка освобождена: {self.lock_path}")
                
            except (OSError, IOError) as e:
                logger.error(f"❌ Ошибка при освобождении блокировки: {e}")
    
    def is_locked(self) -> bool:
        """Проверить, заблокирован ли бот"""
        if not self.lock_path.exists():
            return False
        
        try:
            with open(self.lock_path, 'r') as f:
                pid = int(f.read().strip())
            
            # Проверяем, существует ли процесс с этим PID
            try:
                os.kill(pid, 0)  # Проверка существования процесса
                return True
            except OSError:
                # Процесс не существует, удаляем старый файл блокировки
                self.lock_path.unlink()
                return False
                
        except (OSError, ValueError):
            return False
    
    def __enter__(self):
        """Контекстный менеджер - вход"""
        if not self.acquire():
            raise RuntimeError("Не удалось получить блокировку. Возможно, бот уже запущен.")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Контекстный менеджер - выход"""
        self.release()

# Глобальный экземпляр блокировки
bot_lock = BotLock()
