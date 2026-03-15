#!/usr/bin/env python3
"""
УЛУЧШЕННАЯ система обработки ошибок с graceful shutdown
"""

import asyncio
import traceback
import sys
import signal
import time
from typing import Dict, Any, Optional, Callable, Union
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
import logging
from logger import get_logger

logger = get_logger("error_handler_improved")

class ErrorSeverity(Enum):
    """Уровни серьезности ошибок"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class ErrorCategory(Enum):
    """Категории ошибок"""
    DATABASE = "database"
    NETWORK = "network"
    VALIDATION = "validation"
    BUSINESS_LOGIC = "business_logic"
    SYSTEM = "system"
    SECURITY = "security"
    PERFORMANCE = "performance"

@dataclass
class ErrorContext:
    """Контекст ошибки"""
    error_type: str
    error_message: str
    severity: ErrorSeverity
    category: ErrorCategory
    timestamp: float = field(default_factory=time.time)
    user_id: Optional[int] = None
    request_id: Optional[str] = None
    stack_trace: Optional[str] = None
    additional_data: Dict[str, Any] = field(default_factory=dict)

@dataclass
class RetryConfig:
    """Конфигурация повторных попыток"""
    max_attempts: int = 3
    base_delay: float = 1.0
    max_delay: float = 60.0
    exponential_backoff: bool = True
    jitter: bool = True
    retryable_exceptions: tuple = (Exception,)

class GracefulShutdownManager:
    """Менеджер graceful shutdown"""
    
    def __init__(self):
        self._shutdown_initiated = False
        self._shutdown_callbacks: list[Callable] = []
        self._shutdown_timeout = 30.0
        self._force_shutdown_timeout = 60.0
        self._shutdown_start_time: Optional[float] = None
        
        # Регистрируем обработчики сигналов
        self._setup_signal_handlers()
    
    def _setup_signal_handlers(self):
        """Настройка обработчиков сигналов"""
        def signal_handler(signum, frame):
            logger.info(f"🛑 Получен сигнал {signum}, инициируем graceful shutdown...")
            asyncio.create_task(self.initiate_shutdown())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def add_shutdown_callback(self, callback: Callable):
        """Добавление callback для graceful shutdown"""
        self._shutdown_callbacks.append(callback)
    
    async def initiate_shutdown(self):
        """Инициация graceful shutdown"""
        if self._shutdown_initiated:
            logger.warning("⚠️ Graceful shutdown уже инициирован")
            return
        
        self._shutdown_initiated = True
        self._shutdown_start_time = time.time()
        
        logger.info("🛑 Начало graceful shutdown...")
        
        try:
            # Выполняем все shutdown callbacks
            shutdown_tasks = []
            for callback in self._shutdown_callbacks:
                if asyncio.iscoroutinefunction(callback):
                    shutdown_tasks.append(callback())
                else:
                    shutdown_tasks.append(asyncio.create_task(asyncio.to_thread(callback)))
            
            # Ждем завершения всех задач с таймаутом
            if shutdown_tasks:
                await asyncio.wait_for(
                    asyncio.gather(*shutdown_tasks, return_exceptions=True),
                    timeout=self._shutdown_timeout
                )
            
            logger.info("✅ Graceful shutdown завершен успешно")
            
        except asyncio.TimeoutError:
            logger.error(f"❌ Таймаут graceful shutdown ({self._shutdown_timeout}s)")
            await self._force_shutdown()
        
        except Exception as e:
            logger.error(f"❌ Ошибка в graceful shutdown: {e}")
            await self._force_shutdown()
    
    async def _force_shutdown(self):
        """Принудительное завершение"""
        logger.warning("⚠️ Принудительное завершение...")
        
        # Отменяем все активные задачи
        tasks = [task for task in asyncio.all_tasks() if not task.done()]
        if tasks:
            logger.info(f"🔄 Отмена {len(tasks)} активных задач...")
            for task in tasks:
                task.cancel()
            
            # Ждем завершения отмены
            await asyncio.gather(*tasks, return_exceptions=True)
        
        logger.info("✅ Принудительное завершение завершено")
        sys.exit(1)
    
    def is_shutdown_initiated(self) -> bool:
        """Проверка инициации shutdown"""
        return self._shutdown_initiated

# Глобальный экземпляр менеджера shutdown
shutdown_manager = GracefulShutdownManager()

class ErrorHandler:
    """Улучшенный обработчик ошибок"""
    
    def __init__(self):
        self._error_counts: Dict[str, int] = {}
        self._error_history: list[ErrorContext] = []
        self._max_history_size = 1000
        self._retry_configs: Dict[str, RetryConfig] = {}
        self._error_callbacks: Dict[ErrorCategory, list[Callable]] = {
            category: [] for category in ErrorCategory
        }
        
        # Регистрируем стандартные конфигурации retry
        self._register_default_retry_configs()
    
    def _register_default_retry_configs(self):
        """Регистрация стандартных конфигураций retry"""
        self._retry_configs.update({
            'database': RetryConfig(
                max_attempts=3,
                base_delay=1.0,
                max_delay=10.0,
                retryable_exceptions=(ConnectionError, TimeoutError, asyncio.TimeoutError)
            ),
            'network': RetryConfig(
                max_attempts=5,
                base_delay=0.5,
                max_delay=30.0,
                retryable_exceptions=(ConnectionError, TimeoutError, asyncio.TimeoutError)
            ),
            'telegram_api': RetryConfig(
                max_attempts=5,
                base_delay=1.0,
                max_delay=60.0,
                retryable_exceptions=(ConnectionError, TimeoutError, asyncio.TimeoutError)
            ),
            'file_operations': RetryConfig(
                max_attempts=3,
                base_delay=0.5,
                max_delay=5.0,
                retryable_exceptions=(IOError, OSError, PermissionError)
            ),
            'external_api': RetryConfig(
                max_attempts=4,
                base_delay=1.0,
                max_delay=30.0,
                retryable_exceptions=(ConnectionError, TimeoutError, asyncio.TimeoutError)
            ),
            'default': RetryConfig(
                max_attempts=3,
                base_delay=1.0,
                max_delay=10.0,
                retryable_exceptions=(Exception,)
            )
        })
    
    def register_retry_config(self, name: str, config: RetryConfig):
        """Регистрация конфигурации retry"""
        self._retry_configs[name] = config
        logger.info(f"Зарегистрирована конфигурация retry '{name}': {config.max_attempts} попыток")
    
    def add_error_callback(self, category: ErrorCategory, callback: Callable):
        """Добавление callback для определенной категории ошибок"""
        self._error_callbacks[category].append(callback)
    
    def _categorize_error(self, error: Exception) -> ErrorCategory:
        """Определение категории ошибки"""
        error_type = type(error).__name__
        
        if 'database' in error_type.lower() or 'postgresql' in error_type.lower():
            return ErrorCategory.DATABASE
        elif 'connection' in error_type.lower() or 'network' in error_type.lower():
            return ErrorCategory.NETWORK
        elif 'validation' in error_type.lower() or 'value' in error_type.lower():
            return ErrorCategory.VALIDATION
        elif 'security' in error_type.lower() or 'auth' in error_type.lower():
            return ErrorCategory.SECURITY
        elif 'timeout' in error_type.lower() or 'performance' in error_type.lower():
            return ErrorCategory.PERFORMANCE
        else:
            return ErrorCategory.SYSTEM
    
    def _determine_severity(self, error: Exception, category: ErrorCategory) -> ErrorSeverity:
        """Определение серьезности ошибки"""
        error_type = type(error).__name__
        
        # Критические ошибки
        if error_type in ['SystemExit', 'KeyboardInterrupt']:
            return ErrorSeverity.CRITICAL
        
        # Высокие ошибки
        if category in [ErrorCategory.DATABASE, ErrorCategory.SECURITY]:
            return ErrorSeverity.HIGH
        
        # Средние ошибки
        if category in [ErrorCategory.NETWORK, ErrorCategory.PERFORMANCE]:
            return ErrorSeverity.MEDIUM
        
        # Низкие ошибки
        return ErrorSeverity.LOW
    
    async def handle_error(
        self,
        error: Exception,
        context: Optional[Dict[str, Any]] = None,
        user_id: Optional[int] = None,
        request_id: Optional[str] = None,
        category: Optional[ErrorCategory] = None,
        severity: Optional[ErrorSeverity] = None
    ) -> ErrorContext:
        """Обработка ошибки с полным контекстом"""
        
        # Создаем контекст ошибки
        if category is None:
            category = self._categorize_error(error)
        if severity is None:
            severity = self._determine_severity(error, category)
        
        error_context = ErrorContext(
            error_type=type(error).__name__,
            error_message=str(error),
            severity=severity,
            category=category,
            user_id=user_id,
            request_id=request_id,
            stack_trace=traceback.format_exc(),
            additional_data=context or {}
        )
        
        # Обновляем статистику
        error_key = f"{error_context.error_type}:{category.value}"
        self._error_counts[error_key] = self._error_counts.get(error_key, 0) + 1
        
        # Добавляем в историю
        self._error_history.append(error_context)
        if len(self._error_history) > self._max_history_size:
            self._error_history.pop(0)
        
        # Логируем ошибку
        self._log_error(error_context)
        
        # Вызываем callbacks
        await self._trigger_error_callbacks(error_context)
        
        # Проверяем на критические ошибки
        if severity == ErrorSeverity.CRITICAL:
            await self._handle_critical_error(error_context)
        
        return error_context
    
    def _log_error(self, error_context: ErrorContext):
        """Логирование ошибки"""
        log_message = (
            f"❌ {error_context.category.value.upper()} ERROR: "
            f"{error_context.error_type} - {error_context.error_message}"
        )
        
        if error_context.user_id:
            log_message += f" (User: {error_context.user_id})"
        
        if error_context.request_id:
            log_message += f" (Request: {error_context.request_id})"
        
        # Выбираем уровень логирования
        if error_context.severity == ErrorSeverity.CRITICAL:
            logger.critical(log_message)
        elif error_context.severity == ErrorSeverity.HIGH:
            logger.error(log_message)
        elif error_context.severity == ErrorSeverity.MEDIUM:
            logger.warning(log_message)
        else:
            logger.info(log_message)
        
        # Логируем stack trace для высоких и критических ошибок
        if error_context.severity in [ErrorSeverity.HIGH, ErrorSeverity.CRITICAL]:
            logger.debug(f"Stack trace: {error_context.stack_trace}")
    
    async def _trigger_error_callbacks(self, error_context: ErrorContext):
        """Вызов callbacks для ошибки"""
        callbacks = self._error_callbacks.get(error_context.category, [])
        
        for callback in callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(error_context)
                else:
                    callback(error_context)
            except Exception as e:
                logger.error(f"❌ Ошибка в error callback: {e}")
    
    async def _handle_critical_error(self, error_context: ErrorContext):
        """Обработка критических ошибок"""
        logger.critical(f"🚨 КРИТИЧЕСКАЯ ОШИБКА: {error_context.error_message}")
        
        # Инициируем graceful shutdown
        if not shutdown_manager.is_shutdown_initiated():
            await shutdown_manager.initiate_shutdown()
    
    async def retry_with_backoff(
        self,
        func: Callable,
        *args,
        retry_config_name: str = 'default',
        **kwargs
    ) -> Any:
        """Выполнение функции с повторными попытками"""
        
        config = self._retry_configs.get(retry_config_name, self._retry_configs['default'])
        
        last_exception = None
        
        for attempt in range(config.max_attempts):
            try:
                if asyncio.iscoroutinefunction(func):
                    return await func(*args, **kwargs)
                else:
                    return func(*args, **kwargs)
            
            except config.retryable_exceptions as e:
                last_exception = e
                
                if attempt == config.max_attempts - 1:
                    # Последняя попытка
                    logger.error(f"❌ Все попытки исчерпаны для {func.__name__}: {e}")
                    raise e
                
                # Вычисляем задержку
                delay = config.base_delay
                if config.exponential_backoff:
                    delay *= (2 ** attempt)
                
                delay = min(delay, config.max_delay)
                
                if config.jitter:
                    import random
                    delay *= (0.5 + random.random() * 0.5)
                
                logger.warning(f"⚠️ Попытка {attempt + 1}/{config.max_attempts} неудачна для {func.__name__}: {e}. Повтор через {delay:.2f}s")
                
                await asyncio.sleep(delay)
            
            except Exception as e:
                # Неповторяемая ошибка
                logger.error(f"❌ Неповторяемая ошибка в {func.__name__}: {e}")
                raise e
        
        # Этот код не должен выполняться
        raise last_exception
    
    def get_error_stats(self) -> Dict[str, Any]:
        """Получение статистики ошибок"""
        return {
            'total_errors': len(self._error_history),
            'error_counts': self._error_counts.copy(),
            'recent_errors': [
                {
                    'type': ctx.error_type,
                    'message': ctx.error_message,
                    'severity': ctx.severity.value,
                    'category': ctx.category.value,
                    'timestamp': ctx.timestamp,
                    'user_id': ctx.user_id
                }
                for ctx in self._error_history[-10:]  # Последние 10 ошибок
            ],
            'severity_distribution': {
                severity.value: sum(1 for ctx in self._error_history if ctx.severity == severity)
                for severity in ErrorSeverity
            },
            'category_distribution': {
                category.value: sum(1 for ctx in self._error_history if ctx.category == category)
                for category in ErrorCategory
            }
        }

# Декоратор для автоматической обработки ошибок
def handle_errors(
    category: Optional[ErrorCategory] = None,
    severity: Optional[ErrorSeverity] = None,
    retry_config: Optional[str] = None,
    user_id_param: Optional[str] = None,
    request_id_param: Optional[str] = None
):
    """Декоратор для автоматической обработки ошибок"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                # Извлекаем параметры для контекста
                context = {}
                user_id = None
                request_id = None
                
                if user_id_param and user_id_param in kwargs:
                    user_id = kwargs[user_id_param]
                if request_id_param and request_id_param in kwargs:
                    request_id = kwargs[request_id_param]
                
                # Выполняем функцию с retry если указано
                if retry_config:
                    return await error_handler.retry_with_backoff(
                        func, *args, retry_config_name=retry_config, **kwargs
                    )
                else:
                    if asyncio.iscoroutinefunction(func):
                        return await func(*args, **kwargs)
                    else:
                        return func(*args, **kwargs)
            
            except Exception as e:
                # Обрабатываем ошибку
                await error_handler.handle_error(
                    e,
                    context=context,
                    user_id=user_id,
                    request_id=request_id
                )
                raise
        
        return wrapper
    return decorator

# Глобальный экземпляр обработчика ошибок
error_handler = ErrorHandler()

# Регистрируем shutdown callback
shutdown_manager.add_shutdown_callback(error_handler.get_error_stats)

# Функция safe_execute для обратной совместимости
async def safe_execute(
    func,
    *args,
    operation_name: str = "unknown",
    user_id: Optional[int] = None,
    fallback_func: Optional[Callable] = None,
    fallback_args: tuple = (),
    retry_config_name: str = 'default',
    **kwargs
):
    """Безопасное выполнение функции с обработкой ошибок и fallback"""
    try:
        if asyncio.iscoroutinefunction(func):
            return await func(*args, **kwargs)
        else:
            return func(*args, **kwargs)
    except Exception as e:
        # Обрабатываем ошибку
        await error_handler.handle_error(
            e,
            context={"operation": operation_name, "function": func.__name__},
            user_id=user_id,
            category=ErrorCategory.SYSTEM
        )
        
        # Выполняем fallback если есть
        if fallback_func:
            try:
                logger.info(f"Выполнение fallback для {operation_name}")
                if asyncio.iscoroutinefunction(fallback_func):
                    return await fallback_func(*fallback_args)
                else:
                    return fallback_func(*fallback_args)
            except Exception as fallback_error:
                await error_handler.handle_error(
                    fallback_error,
                    context={"operation": f"{operation_name}_fallback", "function": fallback_func.__name__},
                    user_id=user_id,
                    category=ErrorCategory.SYSTEM
                )
                raise fallback_error
        
        raise e
