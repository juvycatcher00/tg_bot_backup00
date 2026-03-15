import logging
import logging.handlers
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

# Создаем папку для логов, если её нет
LOGS_DIR = Path("logs")
LOGS_DIR.mkdir(exist_ok=True)

# Настройки логирования
LOG_LEVEL = os.getenv('LOG_LEVEL', 'DEBUG').upper()
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# Максимальный размер файла лога (10 MB)
MAX_LOG_SIZE = 10 * 1024 * 1024
# Количество файлов для ротации
BACKUP_COUNT = 5

class ColoredFormatter(logging.Formatter):
    """Форматтер с цветным выводом для консоли"""
    
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record):
        # Добавляем цвет к уровню логирования
        if record.levelname in self.COLORS:
            record.levelname = f"{self.COLORS[record.levelname]}{record.levelname}{self.COLORS['RESET']}"
        
        return super().format(record)

def setup_logger(name: str = None, level: str = None) -> logging.Logger:
    """
    Настройка логгера с детализированными настройками
    
    Args:
        name: Имя логгера (по умолчанию - корневой логгер)
        level: Уровень логирования (по умолчанию - из переменной окружения)
    
    Returns:
        Настроенный логгер
    """
    logger = logging.getLogger(name)
    
    # Устанавливаем уровень логирования
    log_level = getattr(logging, level or LOG_LEVEL, logging.INFO)
    logger.setLevel(log_level)
    
    # Очищаем существующие обработчики
    logger.handlers.clear()
    
    # Создаем форматтеры
    detailed_formatter = logging.Formatter(
        fmt=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT
    )
    
    colored_formatter = ColoredFormatter(
        fmt=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT
    )
    
    # 1. Обработчик для файла с детализированными логами (все уровни)
    detailed_handler = logging.handlers.RotatingFileHandler(
        filename=LOGS_DIR / "detailed.log",
        maxBytes=MAX_LOG_SIZE,
        backupCount=BACKUP_COUNT,
        encoding='utf-8'
    )
    detailed_handler.setLevel(logging.DEBUG)
    detailed_handler.setFormatter(detailed_formatter)
    
    # 2. Обработчик для файла с ошибками (только ERROR и выше)
    error_handler = logging.handlers.RotatingFileHandler(
        filename=LOGS_DIR / "errors.log",
        maxBytes=MAX_LOG_SIZE,
        backupCount=BACKUP_COUNT,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(detailed_formatter)
    
    # 3. Обработчик для файла с предупреждениями (WARNING и выше)
    warning_handler = logging.handlers.RotatingFileHandler(
        filename=LOGS_DIR / "warnings.log",
        maxBytes=MAX_LOG_SIZE,
        backupCount=BACKUP_COUNT,
        encoding='utf-8'
    )
    warning_handler.setLevel(logging.WARNING)
    warning_handler.setFormatter(detailed_formatter)
    
    # 4. Обработчик для консоли (с цветным выводом)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(colored_formatter)
    
    # 5. Обработчик для основного файла логов (INFO и выше)
    main_handler = logging.handlers.RotatingFileHandler(
        filename="bot.log",
        maxBytes=MAX_LOG_SIZE,
        backupCount=BACKUP_COUNT,
        encoding='utf-8'
    )
    main_handler.setLevel(logging.INFO)
    main_handler.setFormatter(detailed_formatter)
    
    # Добавляем все обработчики к логгеру
    logger.addHandler(detailed_handler)
    logger.addHandler(error_handler)
    logger.addHandler(warning_handler)
    logger.addHandler(console_handler)
    logger.addHandler(main_handler)
    
    # Отключаем передачу логов родительскому логгеру
    logger.propagate = False
    
    return logger

def get_logger(name: str = None) -> logging.Logger:
    """
    Получить настроенный логгер
    
    Args:
        name: Имя логгера
    
    Returns:
        Настроенный логгер
    """
    return setup_logger(name)

def log_function_call(func):
    """
    Декоратор для логирования вызовов функций
    
    Args:
        func: Функция для логирования
    
    Returns:
        Обёрнутая функция
    """
    def wrapper(*args, **kwargs):
        logger = get_logger(func.__module__)
        logger.debug(f"Вызов функции {func.__name__} с аргументами: args={args}, kwargs={kwargs}")
        try:
            result = func(*args, **kwargs)
            logger.debug(f"Функция {func.__name__} завершена успешно")
            return result
        except Exception as e:
            logger.error(f"Ошибка в функции {func.__name__}: {e}", exc_info=True)
            raise
    return wrapper

def log_database_operation(operation: str, table: str, details: str = ""):
    """
    Логирование операций с базой данных
    
    Args:
        operation: Тип операции (SELECT, INSERT, UPDATE, DELETE)
        table: Название таблицы
        details: Дополнительные детали
    """
    logger = get_logger("database")
    logger.info(f"DB {operation} на таблице {table} - {details}")

def log_user_action(user_id: int, action: str, details: str = ""):
    """
    Логирование действий пользователей
    
    Args:
        user_id: ID пользователя
        action: Действие пользователя
        details: Дополнительные детали
    """
    logger = get_logger("user_actions")
    logger.info(f"Пользователь {user_id}: {action} - {details}")

def log_admin_action(admin_id: int, action: str, details: str = ""):
    """
    Логирование действий администраторов
    
    Args:
        admin_id: ID администратора
        action: Действие администратора
        details: Дополнительные детали
    """
    logger = get_logger("admin_actions")
    logger.warning(f"Администратор {admin_id}: {action} - {details}")

def log_payment_operation(user_id: int, operation: str, amount: float = None, status: str = ""):
    """
    Логирование платежных операций
    
    Args:
        user_id: ID пользователя
        operation: Тип операции
        amount: Сумма
        status: Статус операции
    """
    logger = get_logger("payments")
    amount_str = f" на сумму {amount}" if amount else ""
    status_str = f" - {status}" if status else ""
    logger.info(f"Платеж пользователя {user_id}: {operation}{amount_str}{status_str}")

def log_error(error: Exception, context: str = "", user_id: Optional[int] = None):
    """
    Логирование ошибок с контекстом
    
    Args:
        error: Объект ошибки
        context: Контекст, в котором произошла ошибка
        user_id: ID пользователя (если применимо)
    """
    logger = get_logger("errors")
    user_info = f" (пользователь: {user_id})" if user_id else ""
    logger.error(f"Ошибка в {context}{user_info}: {error}", exc_info=True)

def log_performance(operation: str, duration: float, details: str = ""):
    """
    Логирование производительности операций
    
    Args:
        operation: Название операции
        duration: Время выполнения в секундах
        details: Дополнительные детали
    """
    logger = get_logger("performance")
    if duration > 1.0:
        logger.warning(f"Медленная операция {operation}: {duration:.2f}с - {details}")
    else:
        logger.debug(f"Операция {operation}: {duration:.2f}с - {details}")

# Создаем основной логгер при импорте модуля
main_logger = setup_logger("main")

# Логируем запуск системы логирования
main_logger.info("Система логирования инициализирована")
main_logger.info(f"Уровень логирования: {LOG_LEVEL}")
main_logger.info(f"Папка логов: {LOGS_DIR.absolute()}")
main_logger.info(f"Максимальный размер файла: {MAX_LOG_SIZE / (1024*1024):.1f} MB")
main_logger.info(f"Количество файлов для ротации: {BACKUP_COUNT}")

