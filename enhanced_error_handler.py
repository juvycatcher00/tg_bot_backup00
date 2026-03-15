#!/usr/bin/env python3
"""
Улучшенная система обработки ошибок
"""

import asyncio
import traceback
import time
from typing import Optional, Dict, Any, Callable, Union
from enum import Enum
from dataclasses import dataclass, field
from logger import get_logger
from error_handler import ErrorCategory, ErrorSeverity, ErrorContext, ErrorHandler

logger = get_logger("enhanced_error_handler")

class HandlerType(Enum):
    """Типы обработчиков"""
    MESSAGE = "message"
    CALLBACK = "callback"
    COMMAND = "command"
    MIDDLEWARE = "middleware"
    DATABASE = "database"
    PAYMENT = "payment"

@dataclass
class HandlerContext:
    """Контекст обработчика"""
    handler_type: HandlerType
    handler_name: str
    user_id: Optional[int] = None
    chat_id: Optional[int] = None
    message_id: Optional[int] = None
    callback_data: Optional[str] = None
    state_data: Optional[Dict[str, Any]] = None
    extra_data: Optional[Dict[str, Any]] = None

class EnhancedErrorHandler:
    """Улучшенный обработчик ошибок для Telegram бота"""
    
    def __init__(self):
        self.error_handler = ErrorHandler()
        self._error_counts: Dict[str, int] = {}
        self._last_error_times: Dict[str, float] = {}
        self._circuit_breakers: Dict[str, bool] = {}
        
        # Конфигурация для разных типов ошибок
        self._error_configs = {
            ErrorCategory.DATABASE: {
                'max_errors_per_minute': 10,
                'circuit_breaker_threshold': 5,
                'retry_enabled': True,
                'fallback_message': "❌ Временные проблемы с базой данных. Попробуйте позже."
            },
            ErrorCategory.NETWORK: {
                'max_errors_per_minute': 20,
                'circuit_breaker_threshold': 10,
                'retry_enabled': True,
                'fallback_message': "❌ Проблемы с сетью. Попробуйте позже."
            },
            ErrorCategory.SECURITY: {
                'max_errors_per_minute': 5,
                'circuit_breaker_threshold': 3,
                'retry_enabled': False,
                'fallback_message': "❌ Обнаружена подозрительная активность."
            },
            ErrorCategory.BUSINESS_LOGIC: {
                'max_errors_per_minute': 15,
                'circuit_breaker_threshold': 8,
                'retry_enabled': True,
                'fallback_message': "❌ Проблемы с платежной системой. Попробуйте позже."
            },
            ErrorCategory.PERFORMANCE: {
                'max_errors_per_minute': 25,
                'circuit_breaker_threshold': 15,
                'retry_enabled': True,
                'fallback_message': "❌ Система перегружена. Попробуйте позже."
            }
        }
    
    async def handle_handler_error(
        self,
        error: Exception,
        handler_context: HandlerContext,
        fallback_action: Optional[Callable] = None
    ) -> bool:
        """
        Обработка ошибок в обработчиках
        
        Args:
            error: Исключение
            handler_context: Контекст обработчика
            fallback_action: Действие при ошибке
            
        Returns:
            bool: True если ошибка обработана, False если нужно пробросить дальше
        """
        
        # Определяем категорию ошибки
        error_category = self._categorize_error(error)
        
        # Проверяем circuit breaker
        if self._is_circuit_breaker_open(error_category):
            logger.warning(f"Circuit breaker открыт для {error_category.value}")
            await self._execute_fallback_action(fallback_action, handler_context)
            return True
        
        # Проверяем rate limiting
        if self._is_rate_limited(error_category):
            logger.warning(f"Rate limit превышен для {error_category.value}")
            await self._execute_fallback_action(fallback_action, handler_context)
            return True
        
        # Создаем контекст ошибки
        error_context = ErrorContext(
            error_type=type(error).__name__,
            error_message=str(error),
            severity=self._determine_severity(error, error_category),
            category=error_category,
            user_id=handler_context.user_id,
            request_id=f"{handler_context.handler_type.value}_{handler_context.handler_name}",
            stack_trace=traceback.format_exc()
        )
        
        # Обрабатываем ошибку
        await self.error_handler.handle_error(error_context)
        
        # Обновляем счетчики
        self._update_error_counts(error_category)
        
        # Выполняем fallback действие
        await self._execute_fallback_action(fallback_action, handler_context)
        
        return True
    
    def _categorize_error(self, error: Exception) -> ErrorCategory:
        """Определение категории ошибки"""
        error_name = type(error).__name__.lower()
        error_message = str(error).lower()
        
        # База данных
        if any(keyword in error_name for keyword in ['database', 'postgres', 'sql', 'connection']):
            return ErrorCategory.DATABASE
        
        # Сеть
        if any(keyword in error_name for keyword in ['network', 'timeout', 'connection', 'telegram']):
            return ErrorCategory.NETWORK
        
        # Безопасность
        if any(keyword in error_message for keyword in ['security', 'unauthorized', 'forbidden', 'invalid']):
            return ErrorCategory.SECURITY
        
        # Платежи (используем BUSINESS_LOGIC)
        if any(keyword in error_name for keyword in ['payment', 'stripe', 'paypal', 'transaction']):
            return ErrorCategory.BUSINESS_LOGIC
        
        # Производительность
        if any(keyword in error_name for keyword in ['timeout', 'memory', 'resource']):
            return ErrorCategory.PERFORMANCE
        
        return ErrorCategory.SYSTEM
    
    def _determine_severity(self, error: Exception, category: ErrorCategory) -> ErrorSeverity:
        """Определение серьезности ошибки"""
        error_name = type(error).__name__.lower()
        
        # Критические ошибки
        if any(keyword in error_name for keyword in ['critical', 'fatal', 'security']):
            return ErrorSeverity.CRITICAL
        
        # Высокие ошибки
        if any(keyword in error_name for keyword in ['database', 'payment', 'connection']):
            return ErrorSeverity.HIGH
        
        # Средние ошибки
        if any(keyword in error_name for keyword in ['timeout', 'network', 'validation']):
            return ErrorSeverity.MEDIUM
        
        return ErrorSeverity.LOW
    
    def _is_circuit_breaker_open(self, category: ErrorCategory) -> bool:
        """Проверка circuit breaker"""
        circuit_key = f"{category.value}_circuit"
        return self._circuit_breakers.get(circuit_key, False)
    
    def _is_rate_limited(self, category: ErrorCategory) -> bool:
        """Проверка rate limiting"""
        config = self._error_configs.get(category, self._error_configs[ErrorCategory.SYSTEM])
        
        current_time = time.time()
        error_key = f"{category.value}_errors"
        
        # Очищаем старые ошибки (старше минуты)
        if error_key in self._last_error_times:
            if current_time - self._last_error_times[error_key] > 60:
                self._error_counts[error_key] = 0
        
        # Проверяем лимит
        error_count = self._error_counts.get(error_key, 0)
        return error_count >= config['max_errors_per_minute']
    
    def _update_error_counts(self, category: ErrorCategory):
        """Обновление счетчиков ошибок"""
        current_time = time.time()
        error_key = f"{category.value}_errors"
        
        self._error_counts[error_key] = self._error_counts.get(error_key, 0) + 1
        self._last_error_times[error_key] = current_time
        
        # Проверяем circuit breaker
        config = self._error_configs.get(category, self._error_configs[ErrorCategory.SYSTEM])
        if self._error_counts[error_key] >= config['circuit_breaker_threshold']:
            circuit_key = f"{category.value}_circuit"
            self._circuit_breakers[circuit_key] = True
            logger.warning(f"Circuit breaker активирован для {category.value}")
            
            # Автоматическое восстановление через 5 минут
            asyncio.create_task(self._reset_circuit_breaker(circuit_key, 300))
    
    async def _reset_circuit_breaker(self, circuit_key: str, delay: float):
        """Сброс circuit breaker"""
        await asyncio.sleep(delay)
        self._circuit_breakers[circuit_key] = False
        logger.info(f"Circuit breaker сброшен для {circuit_key}")
    
    async def _execute_fallback_action(
        self,
        fallback_action: Optional[Callable],
        handler_context: HandlerContext
    ):
        """Выполнение fallback действия"""
        if fallback_action:
            try:
                if asyncio.iscoroutinefunction(fallback_action):
                    await fallback_action()
                else:
                    fallback_action()
            except Exception as e:
                logger.error(f"Ошибка в fallback действии: {e}")
    
    async def handle_database_error(
        self,
        error: Exception,
        operation: str,
        user_id: Optional[int] = None
    ) -> bool:
        """Специальная обработка ошибок базы данных"""
        handler_context = HandlerContext(
            handler_type=HandlerType.DATABASE,
            handler_name=operation,
            user_id=user_id
        )
        
        return await self.handle_handler_error(error, handler_context)
    
    async def handle_payment_error(
        self,
        error: Exception,
        operation: str,
        user_id: Optional[int] = None,
        amount: Optional[float] = None
    ) -> bool:
        """Специальная обработка ошибок платежей"""
        handler_context = HandlerContext(
            handler_type=HandlerType.PAYMENT,
            handler_name=operation,
            user_id=user_id,
            extra_data={'amount': amount}
        )
        
        return await self.handle_handler_error(error, handler_context)
    
    async def handle_telegram_error(
        self,
        error: Exception,
        operation: str,
        user_id: Optional[int] = None,
        chat_id: Optional[int] = None
    ) -> bool:
        """Специальная обработка ошибок Telegram API"""
        handler_context = HandlerContext(
            handler_type=HandlerType.MESSAGE,
            handler_name=operation,
            user_id=user_id,
            chat_id=chat_id
        )
        
        return await self.handle_handler_error(error, handler_context)
    
    def get_error_stats(self) -> Dict[str, Any]:
        """Получение статистики ошибок"""
        return {
            'error_counts': self._error_counts.copy(),
            'circuit_breakers': self._circuit_breakers.copy(),
            'last_error_times': self._last_error_times.copy()
        }
    
    def reset_error_stats(self):
        """Сброс статистики ошибок"""
        self._error_counts.clear()
        self._circuit_breakers.clear()
        self._last_error_times.clear()
        logger.info("Статистика ошибок сброшена")

# Глобальный экземпляр
enhanced_error_handler = EnhancedErrorHandler()

# Декоратор для автоматической обработки ошибок
def handle_errors(
    fallback_message: str = "❌ Произошла ошибка. Попробуйте позже.",
    retry_enabled: bool = True
):
    """Декоратор для автоматической обработки ошибок в обработчиках"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                # Определяем контекст из аргументов
                handler_context = None
                
                # Ищем объекты Message или CallbackQuery в аргументах
                for arg in args:
                    if hasattr(arg, 'from_user') and hasattr(arg, 'chat'):
                        # Это Message или CallbackQuery
                        handler_context = HandlerContext(
                            handler_type=HandlerType.MESSAGE if hasattr(arg, 'text') else HandlerType.CALLBACK,
                            handler_name=func.__name__,
                            user_id=arg.from_user.id if arg.from_user else None,
                            chat_id=arg.chat.id if arg.chat else None,
                            message_id=arg.message_id if hasattr(arg, 'message_id') else None,
                            callback_data=getattr(arg, 'data', None)
                        )
                        break
                
                if not handler_context:
                    handler_context = HandlerContext(
                        handler_type=HandlerType.COMMAND,
                        handler_name=func.__name__
                    )
                
                # Обрабатываем ошибку
                await enhanced_error_handler.handle_handler_error(
                    e,
                    handler_context,
                    fallback_action=lambda: None  # Fallback будет выполнен в обработчике
                )
                
                # Логируем ошибку
                logger.error(f"Ошибка в {func.__name__}: {e}", exc_info=True)
                
                return None
        
        return wrapper
    return decorator
