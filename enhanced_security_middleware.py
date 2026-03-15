#!/usr/bin/env python3
"""
Улучшенный middleware безопасности для Telegram бота
Включает расширенные проверки, обнаружение угроз и аудит
"""

import asyncio
import time
import re
import hashlib
from typing import Any, Dict, Optional, Callable, Awaitable
from datetime import datetime, timedelta
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message, CallbackQuery, Update
from aiogram.dispatcher.event.handler import HandlerObject
from logger import get_logger
from security_audit_system import (
    SecurityAuditSystem, SecurityEventType, ThreatLevel,
    get_security_audit
)
from security_rate_limiter import security_rate_limiter, RateLimitType
from security_validator import SecurityValidator

logger = get_logger("enhanced_security_middleware")

class EnhancedSecurityMiddleware(BaseMiddleware):
    """Улучшенный middleware безопасности"""
    
    def __init__(self):
        super().__init__()
        self.security_audit: Optional[SecurityAuditSystem] = None
        self.request_counts: Dict[str, List[float]] = {}
        self.suspicious_patterns = {
            'sql_injection': [
                r"('|(\\')|(;)|(--)|(/\*)|(\*/)|(\bor\b)|(\band\b)|(\bunion\b)|(\bselect\b)|(\binsert\b)|(\bupdate\b)|(\bdelete\b)|(\bdrop\b)|(\bcreate\b)|(\balter\b))",
                r"(union\s+select)",
                r"(drop\s+table)",
                r"(delete\s+from)",
                r"(insert\s+into)",
                r"(update\s+set)",
                r"(create\s+table)",
                r"(alter\s+table)"
            ],
            'xss': [
                r"<script[^>]*>.*?</script>",
                r"javascript:",
                r"on\w+\s*=",
                r"<iframe[^>]*>",
                r"<object[^>]*>",
                r"<embed[^>]*>",
                r"<link[^>]*>",
                r"<meta[^>]*>",
                r"<style[^>]*>.*?</style>"
            ],
            'command_injection': [
                r"[;&|`$(){}[\]\\]",
                r"(rm\s+-rf)",
                r"(wget\s+)",
                r"(curl\s+)",
                r"(nc\s+)",
                r"(netcat\s+)",
                r"(bash\s+)",
                r"(sh\s+)",
                r"(python\s+)",
                r"(perl\s+)"
            ],
            'path_traversal': [
                r"\.\./",
                r"\.\.\\",
                r"\.\.%2f",
                r"\.\.%5c",
                r"%2e%2e%2f",
                r"%2e%2e%5c"
            ]
        }
        
        # Статистика безопасности
        self.security_stats = {
            'total_requests': 0,
            'blocked_requests': 0,
            'suspicious_requests': 0,
            'rate_limited_requests': 0,
            'sql_injection_attempts': 0,
            'xss_attempts': 0,
            'command_injection_attempts': 0,
            'path_traversal_attempts': 0
        }
    
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        """Основной метод middleware"""
        
        # Инициализируем систему аудита если нужно
        if self.security_audit is None:
            self.security_audit = await get_security_audit()
        
        # Получаем информацию о пользователе
        user_id = self._extract_user_id(event)
        telegram_id = self._extract_telegram_id(event)
        
        # Обновляем статистику
        self.security_stats['total_requests'] += 1
        
        # Проводим проверки безопасности
        security_check = await self._perform_security_checks(event, user_id, telegram_id)
        
        if not security_check['allowed']:
            # Блокируем запрос
            self.security_stats['blocked_requests'] += 1
            
            # Логируем событие безопасности
            await self._log_security_event(
                event, user_id, telegram_id, 
                security_check['reason'], 
                security_check['threat_level']
            )
            
            # Отвечаем пользователю
            await self._handle_blocked_request(event, security_check['reason'])
            return
        
        # Если запрос разрешен, продолжаем обработку
        try:
            return await handler(event, data)
        except Exception as e:
            # Логируем ошибку
            await self._log_security_event(
                event, user_id, telegram_id,
                f"Handler error: {str(e)}",
                ThreatLevel.MEDIUM
            )
            raise
    
    def _extract_user_id(self, event: TelegramObject) -> Optional[int]:
        """Извлечение user_id из события"""
        if isinstance(event, (Message, CallbackQuery)):
            return event.from_user.id if event.from_user else None
        return None
    
    def _extract_telegram_id(self, event: TelegramObject) -> Optional[int]:
        """Извлечение telegram_id из события"""
        return self._extract_user_id(event)
    
    async def _perform_security_checks(
        self, 
        event: TelegramObject, 
        user_id: Optional[int], 
        telegram_id: Optional[int]
    ) -> Dict[str, Any]:
        """Выполнение проверок безопасности"""
        
        # Проверка 1: Rate Limiting
        rate_limit_check = await self._check_rate_limiting(event, user_id)
        if not rate_limit_check['allowed']:
            return {
                'allowed': False,
                'reason': f"Rate limit exceeded: {rate_limit_check['reason']}",
                'threat_level': ThreatLevel.MEDIUM
            }
        
        # Проверка 2: Валидация входных данных
        input_validation = await self._validate_input(event)
        if not input_validation['valid']:
            return {
                'allowed': False,
                'reason': f"Input validation failed: {input_validation['reason']}",
                'threat_level': input_validation['threat_level']
            }
        
        # Проверка 3: Обнаружение аномалий
        anomaly_check = await self._check_anomalies(event, user_id)
        if not anomaly_check['normal']:
            return {
                'allowed': False,
                'reason': f"Anomaly detected: {anomaly_check['reason']}",
                'threat_level': anomaly_check['threat_level']
            }
        
        # Проверка 4: Проверка подозрительных паттернов
        pattern_check = await self._check_suspicious_patterns(event)
        if not pattern_check['safe']:
            return {
                'allowed': False,
                'reason': f"Suspicious pattern detected: {pattern_check['reason']}",
                'threat_level': pattern_check['threat_level']
            }
        
        return {'allowed': True}
    
    async def _check_rate_limiting(
        self, 
        event: TelegramObject, 
        user_id: Optional[int]
    ) -> Dict[str, Any]:
        """Проверка rate limiting"""
        
        if user_id is None:
            return {'allowed': True}
        
        # Определяем тип лимита
        limit_type = RateLimitType.GENERAL
        
        if isinstance(event, Message):
            if event.text:
                if any(keyword in event.text.lower() for keyword in ['payment', 'pay', 'subscribe']):
                    limit_type = RateLimitType.PAYMENT
                elif any(keyword in event.text.lower() for keyword in ['admin', 'moderator']):
                    limit_type = RateLimitType.ADMIN_ACTION
            elif event.document or event.photo or event.audio or event.video:
                limit_type = RateLimitType.FILE_UPLOAD
        
        elif isinstance(event, CallbackQuery):
            if event.data:
                if any(keyword in event.data.lower() for keyword in ['payment', 'pay', 'subscribe']):
                    limit_type = RateLimitType.PAYMENT
                elif 'admin' in event.data.lower():
                    limit_type = RateLimitType.ADMIN_ACTION
        
        # Проверяем лимит
        try:
            allowed, error_message = await security_rate_limiter.check_rate_limit(
                user_id, limit_type, f"{event.__class__.__name__}:{self._get_event_summary(event)}"
            )
            
            if not allowed:
                self.security_stats['rate_limited_requests'] += 1
                return {
                    'allowed': False,
                    'reason': error_message
                }
            
            return {'allowed': True}
            
        except Exception as e:
            logger.error(f"Error in rate limiting: {e}")
            return {'allowed': True}  # Fail-open при ошибке
    
    async def _validate_input(self, event: TelegramObject) -> Dict[str, Any]:
        """Валидация входных данных"""
        
        if isinstance(event, Message):
            if event.text:
                # Проверяем длину текста
                if len(event.text) > 4000:
                    return {
                        'valid': False,
                        'reason': 'Text too long',
                        'threat_level': ThreatLevel.MEDIUM
                    }
                
                # Проверяем на подозрительные символы
                if not SecurityValidator.validate_input(event.text):
                    return {
                        'valid': False,
                        'reason': 'Suspicious characters detected',
                        'threat_level': ThreatLevel.HIGH
                    }
        
        elif isinstance(event, CallbackQuery):
            if event.data:
                # Проверяем длину callback data
                if len(event.data) > 64:
                    return {
                        'valid': False,
                        'reason': 'Callback data too long',
                        'threat_level': ThreatLevel.MEDIUM
                    }
        
        return {'valid': True}
    
    async def _check_anomalies(
        self, 
        event: TelegramObject, 
        user_id: Optional[int]
    ) -> Dict[str, Any]:
        """Проверка на аномалии"""
        
        if user_id is None:
            return {'normal': True}
        
        current_time = time.time()
        user_key = f"user_{user_id}"
        
        # Инициализируем счетчик запросов для пользователя
        if user_key not in self.request_counts:
            self.request_counts[user_key] = []
        
        # Добавляем текущий запрос
        self.request_counts[user_key].append(current_time)
        
        # Удаляем старые запросы (старше 1 минуты)
        self.request_counts[user_key] = [
            req_time for req_time in self.request_counts[user_key]
            if current_time - req_time < 60
        ]
        
        # Проверяем частоту запросов
        recent_requests = len(self.request_counts[user_key])
        
        if recent_requests > 20:  # Более 20 запросов в минуту
            self.security_stats['suspicious_requests'] += 1
            return {
                'normal': False,
                'reason': f'Too many requests: {recent_requests} in 1 minute',
                'threat_level': ThreatLevel.HIGH
            }
        
        return {'normal': True}
    
    async def _check_suspicious_patterns(self, event: TelegramObject) -> Dict[str, Any]:
        """Проверка на подозрительные паттерны"""
        
        text_to_check = ""
        
        if isinstance(event, Message) and event.text:
            text_to_check = event.text
        elif isinstance(event, CallbackQuery) and event.data:
            text_to_check = event.data
        
        if not text_to_check:
            return {'safe': True}
        
        # Проверяем на SQL injection
        for pattern in self.suspicious_patterns['sql_injection']:
            if re.search(pattern, text_to_check, re.IGNORECASE):
                self.security_stats['sql_injection_attempts'] += 1
                return {
                    'safe': False,
                    'reason': 'SQL injection pattern detected',
                    'threat_level': ThreatLevel.CRITICAL
                }
        
        # Проверяем на XSS
        for pattern in self.suspicious_patterns['xss']:
            if re.search(pattern, text_to_check, re.IGNORECASE):
                self.security_stats['xss_attempts'] += 1
                return {
                    'safe': False,
                    'reason': 'XSS pattern detected',
                    'threat_level': ThreatLevel.HIGH
                }
        
        # Проверяем на command injection
        for pattern in self.suspicious_patterns['command_injection']:
            if re.search(pattern, text_to_check, re.IGNORECASE):
                self.security_stats['command_injection_attempts'] += 1
                return {
                    'safe': False,
                    'reason': 'Command injection pattern detected',
                    'threat_level': ThreatLevel.CRITICAL
                }
        
        # Проверяем на path traversal
        for pattern in self.suspicious_patterns['path_traversal']:
            if re.search(pattern, text_to_check, re.IGNORECASE):
                self.security_stats['path_traversal_attempts'] += 1
                return {
                    'safe': False,
                    'reason': 'Path traversal pattern detected',
                    'threat_level': ThreatLevel.HIGH
                }
        
        return {'safe': True}
    
    async def _log_security_event(
        self,
        event: TelegramObject,
        user_id: Optional[int],
        telegram_id: Optional[int],
        reason: str,
        threat_level: ThreatLevel
    ):
        """Логирование события безопасности"""
        
        if not self.security_audit:
            return
        
        # Определяем тип события
        event_type = SecurityEventType.SUSPICIOUS_ACTIVITY
        
        if "rate limit" in reason.lower():
            event_type = SecurityEventType.RATE_LIMIT_EXCEEDED
        elif "sql injection" in reason.lower():
            event_type = SecurityEventType.SQL_INJECTION_ATTEMPT
        elif "xss" in reason.lower():
            event_type = SecurityEventType.XSS_ATTEMPT
        elif "command injection" in reason.lower():
            event_type = SecurityEventType.COMMAND_INJECTION
        elif "path traversal" in reason.lower():
            event_type = SecurityEventType.DATA_BREACH_ATTEMPT
        
        await self.security_audit.log_security_event(
            event_type=event_type,
            user_id=user_id,
            telegram_id=telegram_id,
            description=reason,
            details={
                'event_type': event.__class__.__name__,
                'summary': self._get_event_summary(event)
            },
            source="enhanced_security_middleware",
            threat_level=threat_level
        )
    
    async def _handle_blocked_request(self, event: TelegramObject, reason: str):
        """Обработка заблокированного запроса"""
        
        if isinstance(event, Message):
            await event.answer("⚠️ Ваш запрос заблокирован системой безопасности.")
        elif isinstance(event, CallbackQuery):
            await event.answer("⚠️ Запрос заблокирован системой безопасности.", show_alert=True)
    
    def _get_event_summary(self, event: TelegramObject) -> str:
        """Получение краткого описания события"""
        
        if isinstance(event, Message):
            if event.text:
                return f"Message: {event.text[:50]}..."
            elif event.document:
                return f"Document: {event.document.file_name or 'unnamed'}"
            elif event.photo:
                return "Photo message"
            elif event.audio:
                return f"Audio: {event.audio.title or 'unnamed'}"
            else:
                return "Other message type"
        
        elif isinstance(event, CallbackQuery):
            return f"Callback: {event.data[:30]}..."
        
        return f"Event: {event.__class__.__name__}"
    
    async def get_security_statistics(self) -> Dict[str, Any]:
        """Получение статистики безопасности"""
        
        return {
            'security_stats': self.security_stats.copy(),
            'active_threats': len(self.request_counts),
            'timestamp': datetime.now().isoformat()
        }
    
    async def cleanup_old_data(self):
        """Очистка старых данных"""
        
        current_time = time.time()
        
        # Очищаем старые счетчики запросов
        for user_key in list(self.request_counts.keys()):
            self.request_counts[user_key] = [
                req_time for req_time in self.request_counts[user_key]
                if current_time - req_time < 3600  # Оставляем только последний час
            ]
            
            # Удаляем пустые записи
            if not self.request_counts[user_key]:
                del self.request_counts[user_key]

# Глобальный экземпляр middleware
enhanced_security_middleware = EnhancedSecurityMiddleware()
