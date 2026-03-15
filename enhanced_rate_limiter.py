#!/usr/bin/env python3
"""
Улучшенная система rate limiting с более строгими ограничениями
"""

import time
import asyncio
import hashlib
import secrets
from typing import Dict, Optional, Callable, Any, List
from dataclasses import dataclass
from datetime import datetime, timedelta
from logger import get_logger
from functools import wraps

logger = get_logger("enhanced_rate_limiter")

@dataclass
class EnhancedRateLimit:
    """Расширенные настройки rate limiting"""
    max_requests: int
    time_window: int  # в секундах
    block_duration: int = 600  # в секундах (10 минут по умолчанию)
    warning_threshold: float = 0.8  # Предупреждение при 80% лимита
    progressive_penalty: bool = True  # Прогрессивные штрафы
    admin_bypass: bool = False  # Обход для админов

@dataclass
class UserViolation:
    """Запись о нарушении пользователя"""
    user_id: int
    action: str
    timestamp: float
    violation_type: str  # 'limit_exceeded', 'rapid_fire', 'suspicious_pattern'
    severity: int  # 1-5, где 5 - критическое

class EnhancedRateLimiter:
    """Улучшенный класс для ограничения частоты запросов"""
    
    def __init__(self):
        self.requests: Dict[str, List[float]] = {}  # user_id:action -> [timestamps]
        self.blocked_users: Dict[int, Dict[str, Any]] = {}  # user_id -> {block_until, reason, severity}
        self.violations: Dict[int, List[UserViolation]] = {}  # user_id -> [violations]
        self.suspicious_patterns: Dict[int, Dict[str, Any]] = {}  # user_id -> pattern_data
        self.logger = get_logger("enhanced_rate_limiter")

        # Счетчики для автоматической очистки памяти
        self._cleanup_counter = 0
        self._cleanup_threshold = 100  # Очистка каждые 100 операций

        # Максимальные размеры для предотвращения утечек памяти
        self.MAX_TRACKED_USERS = 10000  # Максимум пользователей в памяти
        self.MAX_VIOLATIONS_PER_USER = 50  # Максимум нарушений на пользователя
        
        # Оптимизированные настройки для продакшена (поддержка высокой нагрузки)
        import os
        rate_multiplier = float(os.getenv('RATE_LIMIT_MULTIPLIER', 5.0))  # Множитель для 1000+ пользователей

        self.default_limits = {
            # Обычные пользователи - оптимизированные лимиты для продакшена
            'message': EnhancedRateLimit(
                max_requests=int(100 * rate_multiplier),  # 200 запросов в минуту (было 32)
                time_window=60,
                block_duration=120
            ),
            'callback': EnhancedRateLimit(
                max_requests=int(120 * rate_multiplier),  # 240 запросов в минуту (было 34)
                time_window=60,
                block_duration=120
            ),
            'file_upload': EnhancedRateLimit(
                max_requests=int(30 * rate_multiplier),  # 300 загрузок за 5 минут (было 8)
                time_window=300,
                block_duration=120
            ),
            'payment': EnhancedRateLimit(
                max_requests=int(10 * rate_multiplier),  # 20 платежей в час (было 5)
                time_window=3600,
                block_duration=7200
            ),
            'registration': EnhancedRateLimit(
                max_requests=int(20 * rate_multiplier),  # 40 попыток за 5 минут (было 10)
                time_window=300,
                block_duration=900
            ),
            'promocode': EnhancedRateLimit(
                max_requests=int(30 * rate_multiplier),  # 60 попыток за 5 минут (было 15)
                time_window=300,
                block_duration=120
            ),
            
            # Административные действия - неограниченный доступ для админов
            'admin': EnhancedRateLimit(max_requests=999999, time_window=60, block_duration=120, admin_bypass=True),
            'admin_critical': EnhancedRateLimit(max_requests=999999, time_window=60, block_duration=120, admin_bypass=True),
            
            # Специальные ограничения - оптимизированы для продакшена
            'rapid_fire': EnhancedRateLimit(
                max_requests=int(30 * rate_multiplier),  # 60 запросов за 10 секунд (было 15)
                time_window=10,
                block_duration=120
            ),
            'suspicious': EnhancedRateLimit(
                max_requests=int(10 * rate_multiplier),  # 20 подозрительных действий в минуту (было 5)
                time_window=60,
                block_duration=3600
            ),
        }
        
        # Паттерны подозрительного поведения - смягчены
        self.suspicious_patterns_config = {
            'rapid_succession': {'threshold': 15, 'window': 10},  # 15 запросов за 10 секунд (было 5)
            'repeated_failures': {'threshold': 8, 'window': 60},  # 8 неудач за минуту (было 3)
            'unusual_timing': {'threshold': 50, 'window': 300},  # 50 запросов за 5 минут ночью (было 10)
        }
    
    def _get_user_key(self, user_id: int, action: str) -> str:
        """Получить ключ для пользователя и действия"""
        return f"{user_id}:{action}"
    
    # Cache for admin IDs to avoid repeated warnings
    _admin_ids_cache = None
    _admin_cache_loaded = False

    def _is_admin(self, user_id: int) -> bool:
        """
        Проверить, является ли пользователь администратором (sync fallback).
        Uses cached ADMIN_IDS for sync contexts where async is not available.
        """
        # Load cache once
        if not EnhancedRateLimiter._admin_cache_loaded:
            try:
                from config import ADMIN_IDS
                EnhancedRateLimiter._admin_ids_cache = set(ADMIN_IDS)
            except Exception:
                EnhancedRateLimiter._admin_ids_cache = set()
            EnhancedRateLimiter._admin_cache_loaded = True
        
        return user_id in (EnhancedRateLimiter._admin_ids_cache or set())

    async def _check_admin_async(self, user_id: int) -> bool:
        """Асинхронная проверка админского статуса через БД ролей (РЕКОМЕНДУЕМЫЙ МЕТОД)"""
        import logging
        logger = logging.getLogger(__name__)
        try:
            db = await get_database()
            is_admin = await db.is_admin(user_id) or await db.is_super_admin(user_id)
            return is_admin
        except Exception as e:
            # SECURITY FIX #11: Log fallback usage as warning
            logger.warning(f"⚠️ Database role check failed for user {user_id}, using hardcoded fallback: {e}")
            from config import ADMIN_IDS
            return user_id in ADMIN_IDS
    
    def _cleanup_old_requests(self, user_key: str, time_window: int):
        """Очистить старые запросы"""
        current_time = time.time()
        cutoff_time = current_time - time_window
        
        if user_key in self.requests:
            self.requests[user_key] = [
                timestamp for timestamp in self.requests[user_key]
                if timestamp > cutoff_time
            ]
    
    def _is_user_blocked(self, user_id: int) -> tuple[bool, str, int]:
        """Проверить, заблокирован ли пользователь"""
        if user_id in self.blocked_users:
            block_data = self.blocked_users[user_id]
            if time.time() < block_data['block_until']:
                remaining_time = int(block_data['block_until'] - time.time())
                return True, block_data['reason'], remaining_time
            else:
                # Время блокировки истекло
                del self.blocked_users[user_id]
        return False, "", 0
    
    def _block_user(self, user_id: int, duration: int, reason: str, severity: int = 3):
        """Заблокировать пользователя с детальной информацией"""
        block_until = time.time() + duration
        self.blocked_users[user_id] = {
            'block_until': block_until,
            'reason': reason,
            'severity': severity,
            'timestamp': time.time()
        }

        # Записываем нарушение
        violation = UserViolation(
            user_id=user_id,
            action="block",
            timestamp=time.time(),
            violation_type="rate_limit_exceeded",
            severity=severity
        )

        if user_id not in self.violations:
            self.violations[user_id] = []
        self.violations[user_id].append(violation)

        # Ограничиваем количество нарушений на пользователя (предотвращение утечки памяти)
        if len(self.violations[user_id]) > self.MAX_VIOLATIONS_PER_USER:
            # Оставляем только последние MAX_VIOLATIONS_PER_USER нарушений
            self.violations[user_id] = self.violations[user_id][-self.MAX_VIOLATIONS_PER_USER:]

        self.logger.warning(f"🚫 User {user_id} blocked for {duration}s: {reason} (severity: {severity})")
    
    def _detect_suspicious_patterns(self, user_id: int, action: str) -> tuple[bool, str]:
        """Обнаружить подозрительные паттерны поведения"""
        current_time = time.time()
        
        if user_id not in self.suspicious_patterns:
            self.suspicious_patterns[user_id] = {
                'rapid_succession': [],
                'repeated_failures': [],
                'unusual_timing': []
            }
        
        patterns = self.suspicious_patterns[user_id]
        
        # Проверка быстрой последовательности запросов
        patterns['rapid_succession'].append(current_time)
        cutoff_time = current_time - self.suspicious_patterns_config['rapid_succession']['window']
        patterns['rapid_succession'] = [t for t in patterns['rapid_succession'] if t > cutoff_time]
        
        if len(patterns['rapid_succession']) >= self.suspicious_patterns_config['rapid_succession']['threshold']:
            return True, "Подозрительно быстрая последовательность запросов"
        
        # Проверка необычного времени (ночные запросы)
        hour = datetime.now().hour
        if 2 <= hour <= 6:  # Ночное время
            patterns['unusual_timing'].append(current_time)
            cutoff_time = current_time - self.suspicious_patterns_config['unusual_timing']['window']
            patterns['unusual_timing'] = [t for t in patterns['unusual_timing'] if t > cutoff_time]
            
            if len(patterns['unusual_timing']) >= self.suspicious_patterns_config['unusual_timing']['threshold']:
                return True, "Мягкое ограничение ночной активности"
        
        return False, ""
    
    def _calculate_progressive_penalty(self, user_id: int, action: str) -> int:
        """Вычислить прогрессивный штраф на основе истории нарушений"""
        if user_id not in self.violations:
            return 0
        
        # Подсчитываем нарушения за последние 24 часа
        current_time = time.time()
        recent_violations = [
            v for v in self.violations[user_id]
            if current_time - v.timestamp < 86400  # 24 часа
        ]
        
        if not recent_violations:
            return 0
        
        # Базовый штраф увеличивается с каждым нарушением
        base_penalty = len(recent_violations) * 300  # 5 минут за нарушение
        
        # Дополнительный штраф за высокую серьезность
        severity_penalty = sum(v.severity * 60 for v in recent_violations)
        
        return min(base_penalty + severity_penalty, 7200)  # Максимум 2 часа
    
    def _auto_cleanup_if_needed(self):
        """Автоматическая очистка каждые N операций для предотвращения утечек памяти"""
        self._cleanup_counter += 1
        if self._cleanup_counter >= self._cleanup_threshold:
            self.cleanup_expired_data()
            self._cleanup_counter = 0

            # Принудительная очистка если превышен лимит пользователей
            total_users = len(set(
                list(self.blocked_users.keys()) +
                list(self.violations.keys()) +
                list(self.suspicious_patterns.keys())
            ))
            if total_users > self.MAX_TRACKED_USERS:
                self._emergency_cleanup()

    def _emergency_cleanup(self):
        """Экстренная очистка памяти при превышении лимитов"""
        current_time = time.time()

        # Удаляем самые старые записи из violations
        if len(self.violations) > self.MAX_TRACKED_USERS:
            # Сортируем по времени последнего нарушения
            sorted_users = sorted(
                self.violations.items(),
                key=lambda x: max((v.timestamp for v in x[1]), default=0)
            )
            # Удаляем 20% самых старых
            to_remove = int(len(sorted_users) * 0.2)
            for user_id, _ in sorted_users[:to_remove]:
                del self.violations[user_id]

        # Удаляем старые паттерны (старше 1 часа)
        for user_id in list(self.suspicious_patterns.keys()):
            patterns = self.suspicious_patterns[user_id]
            all_empty = True
            for pattern_name in patterns:
                patterns[pattern_name] = [
                    t for t in patterns[pattern_name]
                    if current_time - t < 3600
                ]
                if patterns[pattern_name]:
                    all_empty = False
            if all_empty:
                del self.suspicious_patterns[user_id]

        self.logger.warning(f"⚠️ Emergency cleanup executed. Tracked users: {len(self.violations)}")

    def check_rate_limit(
        self,
        user_id: int,
        action: str,
        custom_limit: Optional[EnhancedRateLimit] = None
    ) -> tuple[bool, str, int, Dict[str, Any]]:
        """
        Проверить rate limit для пользователя с расширенной логикой

        Args:
            user_id: ID пользователя
            action: Тип действия
            custom_limit: Кастомные лимиты

        Returns:
            tuple[bool, str, int, Dict]: (is_allowed, message, remaining_requests, stats)
        """
        # Автоматическая очистка для предотвращения утечек памяти
        self._auto_cleanup_if_needed()

        # Проверяем, не заблокирован ли пользователь
        is_blocked, block_reason, remaining_time = self._is_user_blocked(user_id)
        if is_blocked:
            return False, f"🚫 Заблокирован: {block_reason}. Осталось: {remaining_time}с", remaining_time, {}
        
        # Получаем лимиты
        limit = custom_limit or self.default_limits.get(action)
        if not limit:
            return True, "Лимит не установлен", -1, {}
        
        # Проверяем права администратора - для админов неограниченный доступ
        if self._is_admin(user_id):
            # Для админов устанавливаем очень высокие лимиты или полный обход
            if limit.admin_bypass:
                return True, "Админский доступ", -1, {"admin_bypass": True}
            else:
                # Даже если лимит не помечен как admin_bypass, админы получают увеличенные лимиты
                admin_limit = EnhancedRateLimit(
                    max_requests=999999, 
                    time_window=limit.time_window, 
                    block_duration=limit.block_duration,
                    admin_bypass=True
                )
                # Применяем админские лимиты
                limit = admin_limit
        
        user_key = self._get_user_key(user_id, action)
        current_time = time.time()
        
        # Очищаем старые запросы
        self._cleanup_old_requests(user_key, limit.time_window)
        
        # Инициализируем список запросов если нужно
        if user_key not in self.requests:
            self.requests[user_key] = []
        
        # Проверяем подозрительные паттерны
        is_suspicious, suspicion_reason = self._detect_suspicious_patterns(user_id, action)
        if is_suspicious:
            self._block_user(user_id, 3600, f"Подозрительное поведение: {suspicion_reason}", 4)
            return False, f"🚨 Заблокирован за подозрительное поведение: {suspicion_reason}", 3600, {}
        
        # Проверяем лимит
        current_requests = len(self.requests[user_key])
        
        if current_requests >= limit.max_requests:
            # Превышен лимит - вычисляем прогрессивный штраф
            penalty = self._calculate_progressive_penalty(user_id, action)
            block_duration = limit.block_duration + penalty
            
            self._block_user(user_id, block_duration, f"Превышен лимит {action}", 3)
            return False, f"🚫 Превышен лимит запросов. Блокировка на {block_duration}с", block_duration, {
                "penalty": penalty,
                "violations_count": len(self.violations.get(user_id, []))
            }
        
        # Добавляем текущий запрос
        self.requests[user_key].append(current_time)
        
        # Вычисляем оставшиеся запросы
        remaining = limit.max_requests - len(self.requests[user_key])
        
        # Проверяем порог предупреждения
        warning_threshold = int(limit.max_requests * limit.warning_threshold)
        if remaining <= (limit.max_requests - warning_threshold):
            warning_msg = f"⚠️ Внимание: осталось {remaining} запросов"
        else:
            warning_msg = "OK"
        
        # Статистика
        stats = {
            "current_requests": current_requests + 1,
            "max_requests": limit.max_requests,
            "remaining": remaining - 1,
            "time_window": limit.time_window,
            "warning_threshold": warning_threshold,
            "is_suspicious": is_suspicious,
            "violations_count": len(self.violations.get(user_id, []))
        }
        
        return True, warning_msg, remaining - 1, stats
    
    def get_user_security_report(self, user_id: int) -> Dict[str, Any]:
        """Получить подробный отчет о безопасности пользователя"""
        current_time = time.time()
        
        # Статистика по всем действиям
        action_stats = {}
        for action in self.default_limits.keys():
            user_key = self._get_user_key(user_id, action)
            if user_key in self.requests:
                self._cleanup_old_requests(user_key, self.default_limits[action].time_window)
                action_stats[action] = {
                    "current_requests": len(self.requests[user_key]),
                    "max_requests": self.default_limits[action].max_requests,
                    "remaining": self.default_limits[action].max_requests - len(self.requests[user_key])
                }
        
        # История нарушений
        violations_history = []
        if user_id in self.violations:
            for violation in self.violations[user_id]:
                if current_time - violation.timestamp < 86400:  # За последние 24 часа
                    violations_history.append({
                        "timestamp": violation.timestamp,
                        "action": violation.action,
                        "type": violation.violation_type,
                        "severity": violation.severity,
                        "time_ago": int(current_time - violation.timestamp)
                    })
        
        # Текущий статус блокировки
        is_blocked, block_reason, remaining_time = self._is_user_blocked(user_id)
        
        return {
            "user_id": user_id,
            "is_blocked": is_blocked,
            "block_reason": block_reason,
            "block_remaining": remaining_time,
            "action_stats": action_stats,
            "violations_history": violations_history,
            "total_violations": len(self.violations.get(user_id, [])),
            "is_admin": self._is_admin(user_id),
            "suspicious_patterns": self.suspicious_patterns.get(user_id, {}),
            "security_score": self._calculate_security_score(user_id)
        }
    
    def _calculate_security_score(self, user_id: int) -> int:
        """Вычислить оценку безопасности пользователя (0-100)"""
        score = 100
        
        # Штрафы за нарушения
        if user_id in self.violations:
            recent_violations = [
                v for v in self.violations[user_id]
                if time.time() - v.timestamp < 86400  # За последние 24 часа
            ]
            score -= len(recent_violations) * 10
            score -= sum(v.severity * 5 for v in recent_violations)
        
        # Штраф за текущую блокировку
        if self._is_user_blocked(user_id)[0]:
            score -= 30
        
        # Штраф за подозрительные паттерны
        if user_id in self.suspicious_patterns:
            patterns = self.suspicious_patterns[user_id]
            for pattern_name, timestamps in patterns.items():
                if len(timestamps) > 0:
                    score -= 5
        
        return max(0, min(100, score))
    
    def reset_user_security(self, user_id: int, admin_user_id: int = None):
        """Полный сброс безопасности пользователя (только для админов)"""
        if admin_user_id and not self._is_admin(admin_user_id):
            raise PermissionError("Только администраторы могут сбрасывать безопасность пользователей")
        
        # Сбрасываем все данные пользователя
        for action in self.default_limits.keys():
            user_key = self._get_user_key(user_id, action)
            if user_key in self.requests:
                del self.requests[user_key]
        
        if user_id in self.blocked_users:
            del self.blocked_users[user_id]
        
        if user_id in self.violations:
            del self.violations[user_id]
        
        if user_id in self.suspicious_patterns:
            del self.suspicious_patterns[user_id]
        
        self.logger.info(f"🔄 Security data reset for user {user_id} by admin {admin_user_id}")
    
    def cleanup_expired_data(self):
        """Очистить устаревшие данные"""
        current_time = time.time()
        
        # Очищаем заблокированных пользователей
        expired_users = [
            user_id for user_id, block_data in self.blocked_users.items()
            if current_time >= block_data['block_until']
        ]
        for user_id in expired_users:
            del self.blocked_users[user_id]
        
        # Очищаем старые запросы
        for user_key in list(self.requests.keys()):
            max_window = max(limit.time_window for limit in self.default_limits.values())
            self._cleanup_old_requests(user_key, max_window)
            
            if not self.requests[user_key]:
                del self.requests[user_key]
        
        # Очищаем старые нарушения (старше 7 дней)
        for user_id in list(self.violations.keys()):
            self.violations[user_id] = [
                v for v in self.violations[user_id]
                if current_time - v.timestamp < 604800  # 7 дней
            ]
            if not self.violations[user_id]:
                del self.violations[user_id]
        
        # Очищаем старые паттерны
        for user_id in list(self.suspicious_patterns.keys()):
            patterns = self.suspicious_patterns[user_id]
            for pattern_name in patterns:
                patterns[pattern_name] = [
                    t for t in patterns[pattern_name]
                    if current_time - t < 3600  # 1 час
                ]
            
            # Удаляем пустые записи
            if all(not patterns[name] for name in patterns):
                del self.suspicious_patterns[user_id]

# Глобальный экземпляр улучшенного rate limiter
enhanced_rate_limiter = EnhancedRateLimiter()

# Функции для быстрого доступа
def check_enhanced_rate_limit(user_id: int, action: str, custom_limit: Optional[EnhancedRateLimit] = None) -> tuple[bool, str, int, Dict[str, Any]]:
    """Быстрая проверка улучшенного rate limit"""
    return enhanced_rate_limiter.check_rate_limit(user_id, action, custom_limit)

def get_user_security_report(user_id: int) -> Dict[str, Any]:
    """Быстрое получение отчета о безопасности пользователя"""
    return enhanced_rate_limiter.get_user_security_report(user_id)

def reset_user_security(user_id: int, admin_user_id: int = None):
    """Быстрый сброс безопасности пользователя"""
    enhanced_rate_limiter.reset_user_security(user_id, admin_user_id)

# Улучшенный декоратор для rate limiting
def enhanced_rate_limit(action: str, custom_limit: Optional[EnhancedRateLimit] = None):
    """
    Улучшенный декоратор для rate limiting
    
    Args:
        action: Тип действия
        custom_limit: Кастомные лимиты
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Пытаемся извлечь user_id из аргументов
            user_id = None
            
            # Ищем user_id в различных типах аргументов
            for arg in args:
                if hasattr(arg, 'from_user') and hasattr(arg.from_user, 'id'):
                    user_id = arg.from_user.id
                    break
                elif hasattr(arg, 'id'):
                    user_id = arg.id
                    break
            
            if user_id is None:
                logger.warning(f"Could not extract user_id for enhanced rate limiting in {func.__name__}")
                return await func(*args, **kwargs)
            
            # Проверяем улучшенный rate limit
            is_allowed, message, remaining, stats = check_enhanced_rate_limit(user_id, action, custom_limit)
            
            if not is_allowed:
                # Отправляем сообщение пользователю если возможно
                for arg in args:
                    if hasattr(arg, 'answer'):
                        try:
                            await arg.answer(f"🚫 {message}")
                        except Exception as e:
                            logger.debug(f"Ignoring exception: {e}")
                        break
                
                # Логируем блокировку
                logger.warning(f"Rate limit exceeded for user {user_id} in {func.__name__}: {message}")
                return
            
            # Логируем предупреждения
            if "⚠️" in message:
                logger.info(f"Rate limit warning for user {user_id} in {func.__name__}: {message}")
            
            # Выполняем функцию
            return await func(*args, **kwargs)
        
        return wrapper
    return decorator

# Периодическая очистка данных
async def start_enhanced_cleanup_task():
    """Запустить задачу периодической очистки для улучшенного rate limiter"""
    while True:
        try:
            enhanced_rate_limiter.cleanup_expired_data()
            await asyncio.sleep(300)  # Очистка каждые 5 минут
        except Exception as e:
            logger.error(f"Error in enhanced rate limiter cleanup: {e}")
            await asyncio.sleep(60)  # При ошибке ждем минуту
