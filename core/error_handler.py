#!/usr/bin/env python3
"""
Унифицированная система обработки ошибок
Объединяет все системы обработки ошибок в одну эффективную реализацию
"""

import asyncio
import traceback
import sys
import signal
import time
from typing import Dict, Any, Optional, Callable, Union, List
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
import logging
from logger import get_logger

logger = get_logger("unified_error_handler")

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
    USER_INPUT = "user_input"
    EXTERNAL_API = "external_api"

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
    component: str = ""
    function: str = ""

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
        self._shutdown_callbacks: List[Callable] = []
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
                try:
                    if asyncio.iscoroutinefunction(callback):
                        shutdown_tasks.append(callback())
                    else:
                        callback()
                except Exception as e:
                    logger.error(f"❌ Ошибка в shutdown callback: {e}")
            
            # Ждем завершения всех задач
            if shutdown_tasks:
                await asyncio.gather(*shutdown_tasks, return_exceptions=True)
            
            logger.info("✅ Graceful shutdown завершен")
            
        except Exception as e:
            logger.error(f"❌ Ошибка при graceful shutdown: {e}")
        finally:
            # Принудительное завершение через timeout
            if time.time() - self._shutdown_start_time > self._force_shutdown_timeout:
                logger.error("❌ Принудительное завершение по timeout")
                sys.exit(1)

class UnifiedErrorHandler:
    """Унифицированная система обработки ошибок"""
    
    def __init__(self):
        self.logger = get_logger("error_handler")
        self.shutdown_manager = GracefulShutdownManager()
        
        # Статистика ошибок
        self.error_stats = {
            'total_errors': 0,
            'errors_by_category': {},
            'errors_by_severity': {},
            'errors_by_component': {},
            'recent_errors': []
        }
        
        # Конфигурация
        self.max_recent_errors = 100
        self.enable_notifications = True
        self.notification_threshold = {
            ErrorSeverity.HIGH: 5,
            ErrorSeverity.CRITICAL: 1
        }
        
        # Callbacks для обработки ошибок
        self.error_callbacks: List[Callable] = []
    
    def add_error_callback(self, callback: Callable):
        """Добавление callback для обработки ошибок"""
        self.error_callbacks.append(callback)
    
    async def handle_error(
        self,
        error: Exception,
        context: Dict[str, Any] = None,
        category: ErrorCategory = ErrorCategory.SYSTEM,
        severity: ErrorSeverity = ErrorSeverity.MEDIUM,
        user_id: Optional[int] = None,
        component: str = "",
        function: str = ""
    ) -> ErrorContext:
        """Обработка ошибки"""
        try:
            # Создаем контекст ошибки
            error_context = ErrorContext(
                error_type=type(error).__name__,
                error_message=str(error),
                severity=severity,
                category=category,
                user_id=user_id,
                stack_trace=traceback.format_exc(),
                additional_data=context or {},
                component=component,
                function=function
            )
            
            # Обновляем статистику
            self._update_error_stats(error_context)
            
            # Логируем ошибку
            await self._log_error(error_context)
            
            # Выполняем callbacks
            await self._execute_error_callbacks(error_context)
            
            # Проверяем на критические ошибки
            await self._check_critical_errors(error_context)
            
            return error_context
            
        except Exception as e:
            self.logger.error(f"❌ Ошибка в обработчике ошибок: {e}")
            # Создаем базовый контекст
            return ErrorContext(
                error_type=type(error).__name__,
                error_message=str(error),
                severity=severity,
                category=category,
                stack_trace=traceback.format_exc()
            )
    
    def _update_error_stats(self, error_context: ErrorContext):
        """Обновление статистики ошибок"""
        self.error_stats['total_errors'] += 1
        
        # По категориям
        category = error_context.category.value
        self.error_stats['errors_by_category'][category] = self.error_stats['errors_by_category'].get(category, 0) + 1
        
        # По серьезности
        severity = error_context.severity.value
        self.error_stats['errors_by_severity'][severity] = self.error_stats['errors_by_severity'].get(severity, 0) + 1
        
        # По компонентам
        component = error_context.component or 'unknown'
        self.error_stats['errors_by_component'][component] = self.error_stats['errors_by_component'].get(component, 0) + 1
        
        # Недавние ошибки
        self.error_stats['recent_errors'].append(error_context)
        if len(self.error_stats['recent_errors']) > self.max_recent_errors:
            self.error_stats['recent_errors'] = self.error_stats['recent_errors'][-self.max_recent_errors:]
    
    async def _log_error(self, error_context: ErrorContext):
        """Логирование ошибки"""
        log_message = f"❌ ERROR: {error_context.error_type}: {error_context.error_message}"
        
        if error_context.user_id:
            log_message += f" | User: {error_context.user_id}"
        
        if error_context.component:
            log_message += f" | Component: {error_context.component}"
        
        if error_context.function:
            log_message += f" | Function: {error_context.function}"
        
        # Логируем в зависимости от серьезности
        if error_context.severity == ErrorSeverity.CRITICAL:
            self.logger.critical(log_message)
        elif error_context.severity == ErrorSeverity.HIGH:
            self.logger.error(log_message)
        elif error_context.severity == ErrorSeverity.MEDIUM:
            self.logger.warning(log_message)
        else:
            self.logger.info(log_message)
        
        # Детальная информация в debug
        self.logger.debug(f"Error details: {error_context.additional_data}")
        if error_context.stack_trace:
            self.logger.debug(f"Stack trace: {error_context.stack_trace}")
    
    async def _execute_error_callbacks(self, error_context: ErrorContext):
        """Выполнение callbacks для обработки ошибок"""
        for callback in self.error_callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(error_context)
                else:
                    callback(error_context)
            except Exception as e:
                self.logger.error(f"❌ Ошибка в error callback: {e}")
    
    async def _check_critical_errors(self, error_context: ErrorContext):
        """Проверка на критические ошибки"""
        if error_context.severity in [ErrorSeverity.HIGH, ErrorSeverity.CRITICAL]:
            threshold = self.notification_threshold.get(error_context.severity, 1)
            current_count = self.error_stats['errors_by_severity'].get(error_context.severity.value, 0)
            
            if current_count >= threshold:
                await self._send_critical_notification(error_context)
    
    async def _send_critical_notification(self, error_context: ErrorContext):
        """Отправка уведомления о критической ошибке"""
        if not self.enable_notifications:
            return
        
        try:
            notification_message = f"""
🚨 КРИТИЧЕСКАЯ ОШИБКА
Тип: {error_context.error_type}
Сообщение: {error_context.error_message}
Серьезность: {error_context.severity.value}
Категория: {error_context.category.value}
Компонент: {error_context.component}
Время: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(error_context.timestamp))}
"""
            
            if error_context.user_id:
                notification_message += f"Пользователь: {error_context.user_id}\n"
            
            self.logger.critical(notification_message)
            
            # Здесь можно добавить отправку уведомлений в Telegram, email и т.д.
            
        except Exception as e:
            self.logger.error(f"❌ Ошибка отправки уведомления: {e}")
    
    def get_error_stats(self) -> Dict[str, Any]:
        """Получение статистики ошибок"""
        return {
            'total_errors': self.error_stats['total_errors'],
            'errors_by_category': self.error_stats['errors_by_category'].copy(),
            'errors_by_severity': self.error_stats['errors_by_severity'].copy(),
            'errors_by_component': self.error_stats['errors_by_component'].copy(),
            'recent_errors_count': len(self.error_stats['recent_errors']),
            'timestamp': time.time()
        }
    
    def get_recent_errors(self, limit: int = 10) -> List[ErrorContext]:
        """Получение недавних ошибок"""
        return self.error_stats['recent_errors'][-limit:]
    
    def clear_error_stats(self):
        """Очистка статистики ошибок"""
        self.error_stats = {
            'total_errors': 0,
            'errors_by_category': {},
            'errors_by_severity': {},
            'errors_by_component': {},
            'recent_errors': []
        }

# Декораторы для обработки ошибок
def handle_errors(
    category: ErrorCategory = ErrorCategory.SYSTEM,
    severity: ErrorSeverity = ErrorSeverity.MEDIUM,
    reraise: bool = False
):
    """Декоратор для обработки ошибок в функциях"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                error_handler = get_error_handler()
                await error_handler.handle_error(
                    e,
                    context={'function': func.__name__, 'args': str(args), 'kwargs': str(kwargs)},
                    category=category,
                    severity=severity,
                    component=func.__module__,
                    function=func.__name__
                )
                if reraise:
                    raise
                return None
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error_handler = get_error_handler()
                asyncio.create_task(error_handler.handle_error(
                    e,
                    context={'function': func.__name__, 'args': str(args), 'kwargs': str(kwargs)},
                    category=category,
                    severity=severity,
                    component=func.__module__,
                    function=func.__name__
                ))
                if reraise:
                    raise
                return None
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator

def retry_on_error(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff_factor: float = 2.0,
    exceptions: tuple = (Exception,)
):
    """Декоратор для повторных попыток при ошибках"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_attempts - 1:
                        # Последняя попытка, логируем ошибку
                        error_handler = get_error_handler()
                        await error_handler.handle_error(
                            e,
                            context={'function': func.__name__, 'attempt': attempt + 1},
                            category=ErrorCategory.SYSTEM,
                            severity=ErrorSeverity.MEDIUM,
                            component=func.__module__,
                            function=func.__name__
                        )
                        raise
                    
                    # Ждем перед следующей попыткой
                    wait_time = delay * (backoff_factor ** attempt)
                    await asyncio.sleep(wait_time)
            
            raise last_exception
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_attempts - 1:
                        # Последняя попытка, логируем ошибку
                        error_handler = get_error_handler()
                        asyncio.create_task(error_handler.handle_error(
                            e,
                            context={'function': func.__name__, 'attempt': attempt + 1},
                            category=ErrorCategory.SYSTEM,
                            severity=ErrorSeverity.MEDIUM,
                            component=func.__module__,
                            function=func.__name__
                        ))
                        raise
                    
                    # Ждем перед следующей попыткой
                    wait_time = delay * (backoff_factor ** attempt)
                    time.sleep(wait_time)
            
            raise last_exception
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper
    
    return decorator

# Глобальный экземпляр обработчика ошибок
_error_handler: Optional[UnifiedErrorHandler] = None

def get_error_handler() -> UnifiedErrorHandler:
    """Получение глобального экземпляра обработчика ошибок"""
    global _error_handler
    
    if _error_handler is None:
        _error_handler = UnifiedErrorHandler()
    
    return _error_handler

def initialize_error_handler() -> UnifiedErrorHandler:
    """Инициализация обработчика ошибок"""
    global _error_handler
    _error_handler = UnifiedErrorHandler()
    return _error_handler

# Функции для обратной совместимости
async def handle_error(error: Exception, context: str = "", user_id: Optional[int] = None):
    """Обработка ошибки (обратная совместимость)"""
    error_handler = get_error_handler()
    await error_handler.handle_error(
        error,
        context={'context': context},
        user_id=user_id
    )

def log_error(error: Exception, context: str = "", user_id: Optional[int] = None):
    """Логирование ошибки (обратная совместимость)"""
    error_handler = get_error_handler()
    asyncio.create_task(error_handler.handle_error(
        error,
        context={'context': context},
        user_id=user_id
    ))
