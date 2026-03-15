#!/usr/bin/env python3
"""
Универсальные декораторы для обработчиков Telegram бота
"""

import asyncio
import time
from typing import Optional, Callable, Any
from functools import wraps
from logger import get_logger
from enhanced_error_handler import enhanced_error_handler, HandlerContext, HandlerType
from enhanced_rate_limiter import enhanced_rate_limit

logger = get_logger("handler_decorators")

def safe_handler(
    fallback_message: str = "❌ Произошла ошибка. Попробуйте позже.",
    rate_limit_type: Optional[str] = None,
    track_performance: bool = True
):
    """
    Универсальный декоратор для безопасной обработки ошибок в обработчиках
    
    Args:
        fallback_message: Сообщение при ошибке
        rate_limit_type: Тип rate limiting
        track_performance: Отслеживать производительность
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            
            # Определяем контекст обработчика
            handler_context = None
            message_obj = None
            
            # Ищем объекты Message или CallbackQuery в аргументах
            for arg in args:
                if hasattr(arg, 'from_user') and hasattr(arg, 'chat'):
                    message_obj = arg
                    handler_context = HandlerContext(
                        handler_type=HandlerType.MESSAGE if hasattr(arg, 'text') else HandlerType.CALLBACK,
                        handler_name=func.__name__,
                        user_id=arg.from_user.id if arg.from_user else None,
                        chat_id=arg.chat.id if arg.chat else None,
                        message_id=arg.message_id if hasattr(arg, 'message_id') else None,
                        callback_data=getattr(arg, 'data', None)
                    )
                    break
            
            # Применяем rate limiting если указан
            if rate_limit_type and message_obj:
                try:
                    from enhanced_rate_limiter import check_rate_limit, RateLimitType
                    allowed, error_message = await check_rate_limit(
                        message_obj.from_user.id,
                        getattr(RateLimitType, rate_limit_type.upper()),
                        func.__name__
                    )
                    
                    if not allowed:
                        await message_obj.answer(f"⚠️ {error_message}")
                        return
                except Exception as e:
                    logger.warning(f"Rate limiting error in {func.__name__}: {e}")
            
            try:
                # Выполняем основную функцию
                result = await func(*args, **kwargs)
                
                # Отслеживаем производительность
                if track_performance:
                    duration = time.time() - start_time
                    logger.debug(f"Handler {func.__name__} completed in {duration:.3f}s")
                
                return result
                
            except Exception as e:
                # Обрабатываем ошибку
                if handler_context:
                    await enhanced_error_handler.handle_handler_error(
                        e,
                        handler_context,
                        fallback_action=lambda: _send_fallback_message(message_obj, fallback_message)
                    )
                else:
                    logger.error(f"Error in {func.__name__}: {e}", exc_info=True)
                
                return None
        
        return wrapper
    return decorator

async def _send_fallback_message(message_obj, message: str):
    """Отправка fallback сообщения"""
    if message_obj and hasattr(message_obj, 'answer'):
        try:
            await message_obj.answer(message)
        except Exception as e:
            logger.error(f"Failed to send fallback message: {e}")

def database_operation(
    operation_name: str,
    retry_on_failure: bool = True,
    fallback_message: str = "❌ Временные проблемы с базой данных. Попробуйте позже."
):
    """
    Декоратор для операций с базой данных
    
    Args:
        operation_name: Название операции
        retry_on_failure: Повторять при ошибке
        fallback_message: Сообщение при ошибке
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                # Определяем user_id из аргументов
                user_id = None
                for arg in args:
                    if hasattr(arg, 'from_user') and arg.from_user:
                        user_id = arg.from_user.id
                        break
                
                # Обрабатываем ошибку базы данных
                await enhanced_error_handler.handle_database_error(
                    e,
                    operation_name,
                    user_id
                )
                
                logger.error(f"Database operation {operation_name} failed: {e}", exc_info=True)
                
                # Отправляем fallback сообщение
                for arg in args:
                    if hasattr(arg, 'answer'):
                        try:
                            await arg.answer(fallback_message)
                        except Exception:
                            pass
                        break
                
                return None
        
        return wrapper
    return decorator

def payment_operation(
    operation_name: str,
    fallback_message: str = "❌ Проблемы с платежной системой. Попробуйте позже."
):
    """
    Декоратор для платежных операций
    
    Args:
        operation_name: Название операции
        fallback_message: Сообщение при ошибке
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                # Определяем user_id и amount из аргументов
                user_id = None
                amount = None
                
                for arg in args:
                    if hasattr(arg, 'from_user') and arg.from_user:
                        user_id = arg.from_user.id
                    if isinstance(arg, (int, float)):
                        amount = arg
                
                # Обрабатываем ошибку платежа
                await enhanced_error_handler.handle_payment_error(
                    e,
                    operation_name,
                    user_id,
                    amount
                )
                
                logger.error(f"Payment operation {operation_name} failed: {e}", exc_info=True)
                
                # Отправляем fallback сообщение
                for arg in args:
                    if hasattr(arg, 'answer'):
                        try:
                            await arg.answer(fallback_message)
                        except Exception:
                            pass
                        break
                
                return None
        
        return wrapper
    return decorator

def telegram_api_operation(
    operation_name: str,
    fallback_message: str = "❌ Проблемы с Telegram API. Попробуйте позже."
):
    """
    Декоратор для операций Telegram API
    
    Args:
        operation_name: Название операции
        fallback_message: Сообщение при ошибке
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                # Определяем user_id и chat_id из аргументов
                user_id = None
                chat_id = None
                
                for arg in args:
                    if hasattr(arg, 'from_user') and arg.from_user:
                        user_id = arg.from_user.id
                    if hasattr(arg, 'chat') and arg.chat:
                        chat_id = arg.chat.id
                
                # Обрабатываем ошибку Telegram API
                await enhanced_error_handler.handle_telegram_error(
                    e,
                    operation_name,
                    user_id,
                    chat_id
                )
                
                logger.error(f"Telegram API operation {operation_name} failed: {e}", exc_info=True)
                
                # Отправляем fallback сообщение
                for arg in args:
                    if hasattr(arg, 'answer'):
                        try:
                            await arg.answer(fallback_message)
                        except Exception:
                            pass
                        break
                
                return None
        
        return wrapper
    return decorator

def performance_monitor(operation_name: str):
    """
    Декоратор для мониторинга производительности
    
    Args:
        operation_name: Название операции
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            
            try:
                result = await func(*args, **kwargs)
                
                duration = time.time() - start_time
                logger.info(f"Performance: {operation_name} completed in {duration:.3f}s")
                
                # Логируем медленные операции
                if duration > 5.0:
                    logger.warning(f"Slow operation: {operation_name} took {duration:.3f}s")
                
                return result
                
            except Exception as e:
                duration = time.time() - start_time
                logger.error(f"Performance: {operation_name} failed after {duration:.3f}s: {e}")
                raise
        
        return wrapper
    return decorator


