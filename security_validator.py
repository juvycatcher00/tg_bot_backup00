#!/usr/bin/env python3
"""
Усиленная система валидации для безопасности
"""

import re
import html
import unicodedata
from typing import Optional, Tuple, Any, List, Dict
from datetime import datetime
from logger import get_logger

logger = get_logger("security_validator")

class SecurityValidator:
    """Усиленный валидатор для обеспечения безопасности"""
    
    # Опасные паттерны для блокировки
    DANGEROUS_PATTERNS = [
        # SQL инъекции
        r"(union\s+select|drop\s+table|delete\s+from|insert\s+into|update\s+set)",
        r"(exec\s*\(|eval\s*\(|system\s*\(|os\.|subprocess\.)",
        r"(script\s*>|javascript:|vbscript:|onload=|onerror=)",
        r"(<\s*script|<\s*iframe|<\s*object|<\s*embed)",
        # XSS попытки
        r"(<.*?on\w+\s*=|<.*?href\s*=\s*[\"']javascript:)",
        # Попытки обхода
        r"(\.\./|\.\.\|/etc/passwd|/proc/|/sys/)",
        # Команды оболочки
        r"(;\s*rm\s|-rf\s|&&\s*rm\s|\|\s*rm\s)",
        # LDAP инъекции
        r"(\*\)|\(\||\)\(|\(\&)",
    ]
    
    # Разрешенные символы для разных типов ввода
    ALLOWED_NICKNAME_CHARS = re.compile(r'^[a-zA-Zа-яА-Я0-9\s\._-]+$')
    ALLOWED_USERNAME_CHARS = re.compile(r'^[a-zA-Z0-9_]+$')
    ALLOWED_PROMOCODE_CHARS = re.compile(r'^[A-Z0-9_-]+$')
    
    # Максимальные длины
    MAX_NICKNAME_LENGTH = 50
    MAX_USERNAME_LENGTH = 32
    MAX_PROMOCODE_LENGTH = 20
    MAX_MESSAGE_LENGTH = 1000
    
    @staticmethod
    def validate_input(text: str) -> bool:
        """Базовая валидация входных данных"""
        if not isinstance(text, str):
            return False
        
        # Проверяем на опасные паттерны
        for pattern in SecurityValidator.DANGEROUS_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return False
        
        return True
    
    @staticmethod
    def sanitize_input(text: str) -> str:
        """Санитизация входных данных"""
        if not isinstance(text, str):
            return str(text)
        
        # Удаляем HTML теги
        text = re.sub(r'<[^>]+>', '', text)
        
        # Экранируем HTML сущности
        text = html.escape(text)
        
        # Удаляем опасные символы
        text = re.sub(r'[<>"\']', '', text)
        
        return text.strip()
    
    @staticmethod
    def sanitize_html(text: str) -> str:
        """Санитизация HTML и опасных символов"""
        if not isinstance(text, str):
            return str(text)
        
        # Удаляем HTML теги
        text = re.sub(r'<[^>]+>', '', text)
        
        # Экранируем HTML сущности
        text = html.escape(text, quote=True)
        
        # Нормализуем Unicode
        text = unicodedata.normalize('NFKC', text)
        
        return text.strip()
    
    @staticmethod
    def check_dangerous_patterns(text: str) -> Tuple[bool, List[str]]:
        """Проверка на опасные паттерны"""
        dangerous_found = []
        
        text_lower = text.lower()
        
        for pattern in SecurityValidator.DANGEROUS_PATTERNS:
            if re.search(pattern, text_lower, re.IGNORECASE):
                dangerous_found.append(pattern)
        
        return len(dangerous_found) == 0, dangerous_found
    
    @staticmethod
    def validate_nickname(nickname: str) -> Tuple[bool, str]:
        """Усиленная валидация никнейма"""
        if not nickname or not isinstance(nickname, str):
            return False, "Никнейм не может быть пустым"
        
        # Базовая очистка
        nickname = SecurityValidator.sanitize_html(nickname.strip())
        
        # Проверка длины
        if len(nickname) < 2:
            return False, "Никнейм должен содержать минимум 2 символа"
        if len(nickname) > SecurityValidator.MAX_NICKNAME_LENGTH:
            return False, f"Никнейм не может содержать более {SecurityValidator.MAX_NICKNAME_LENGTH} символов"
        
        # Проверка на опасные паттерны
        is_safe, dangerous = SecurityValidator.check_dangerous_patterns(nickname)
        if not is_safe:
            logger.warning(f"Обнаружены опасные паттерны в никнейме: {dangerous}")
            return False, "Никнейм содержит недопустимые символы"
        
        # Проверка разрешенных символов
        if not SecurityValidator.ALLOWED_NICKNAME_CHARS.match(nickname):
            return False, "Никнейм может содержать только буквы, цифры, пробелы, точки, подчеркивания и дефисы"
        
        # Дополнительные проверки
        if nickname.count('@') > 0:
            return False, "Никнейм не может содержать символ @"
        
        if nickname.count('.') > 3:
            return False, "Никнейм содержит слишком много точек"
        
        # Проверка на попытки выдать себя за домен или email
        if re.search(r'\w+\.\w+\.\w+', nickname):
            return False, "Никнейм не может выглядеть как доменное имя"
        
        return True, ""
    
    @staticmethod
    def validate_username(username: str) -> Tuple[bool, str]:
        """Усиленная валидация имени пользователя"""
        if not username or not isinstance(username, str):
            return False, "Имя пользователя не может быть пустым"
        
        # Удаляем @ если есть
        username = username.lstrip('@').strip()
        
        # Санитизация
        username = SecurityValidator.sanitize_html(username)
        
        # Проверка длины
        if len(username) < 3:
            return False, "Имя пользователя должно содержать минимум 3 символа"
        if len(username) > SecurityValidator.MAX_USERNAME_LENGTH:
            return False, f"Имя пользователя не может содержать более {SecurityValidator.MAX_USERNAME_LENGTH} символов"
        
        # Проверка на опасные паттерны
        is_safe, dangerous = SecurityValidator.check_dangerous_patterns(username)
        if not is_safe:
            logger.warning(f"Обнаружены опасные паттерны в username: {dangerous}")
            return False, "Имя пользователя содержит недопустимые символы"
        
        # Проверка разрешенных символов
        if not SecurityValidator.ALLOWED_USERNAME_CHARS.match(username):
            return False, "Имя пользователя может содержать только буквы, цифры и подчеркивания"
        
        return True, ""
    
    @staticmethod
    def validate_promocode(promocode: str) -> Tuple[bool, str]:
        """Усиленная валидация промокода"""
        if not promocode or not isinstance(promocode, str):
            return False, "Промокод не может быть пустым"
        
        # Приводим к верхнему регистру и очищаем
        promocode = SecurityValidator.sanitize_html(promocode.strip().upper())
        
        # Проверка длины
        if len(promocode) < 3:
            return False, "Промокод должен содержать минимум 3 символа"
        if len(promocode) > SecurityValidator.MAX_PROMOCODE_LENGTH:
            return False, f"Промокод не может содержать более {SecurityValidator.MAX_PROMOCODE_LENGTH} символов"
        
        # Проверка на опасные паттерны
        is_safe, dangerous = SecurityValidator.check_dangerous_patterns(promocode)
        if not is_safe:
            logger.warning(f"Обнаружены опасные паттерны в промокоде: {dangerous}")
            return False, "Промокод содержит недопустимые символы"
        
        # Проверка разрешенных символов
        if not SecurityValidator.ALLOWED_PROMOCODE_CHARS.match(promocode):
            return False, "Промокод может содержать только буквы, цифры, дефисы и подчеркивания"
        
        return True, ""
    
    @staticmethod
    def validate_telegram_id(telegram_id: Any) -> Tuple[bool, str, Optional[int]]:
        """Усиленная валидация Telegram ID"""
        try:
            # Приводим к строке для проверки
            str_id = str(telegram_id).strip()
            
            # Проверка на опасные паттерны
            is_safe, dangerous = SecurityValidator.check_dangerous_patterns(str_id)
            if not is_safe:
                logger.warning(f"Обнаружены опасные паттерны в Telegram ID: {dangerous}")
                return False, "Недопустимый формат Telegram ID", None
            
            # Проверка, что это число
            if not str_id.isdigit():
                return False, "Telegram ID должен содержать только цифры", None
            
            # Конвертация в число
            user_id = int(str_id)
            
            # Проверка диапазона (Telegram ID обычно от 1 до 2^63-1)
            if user_id <= 0:
                return False, "Telegram ID должен быть положительным числом", None
            if user_id > 2**63 - 1:
                return False, "Telegram ID слишком большой", None
            
            # Проверка минимальной длины (Telegram ID обычно минимум 5 цифр)
            if len(str_id) < 5:
                return False, "Telegram ID слишком короткий", None
            
            return True, "", user_id
            
        except (ValueError, TypeError, OverflowError):
            return False, "Неверный формат Telegram ID", None
    
    @staticmethod
    def validate_message_content(content: str) -> Tuple[bool, str]:
        """Валидация содержимого сообщения"""
        if not content or not isinstance(content, str):
            return False, "Сообщение не может быть пустым"
        
        # Санитизация
        content = SecurityValidator.sanitize_html(content.strip())
        
        # Проверка длины
        if len(content) > SecurityValidator.MAX_MESSAGE_LENGTH:
            return False, f"Сообщение не может содержать более {SecurityValidator.MAX_MESSAGE_LENGTH} символов"
        
        # Проверка на опасные паттерны
        is_safe, dangerous = SecurityValidator.check_dangerous_patterns(content)
        if not is_safe:
            logger.warning(f"Обнаружены опасные паттерны в сообщении: {dangerous}")
            return False, "Сообщение содержит недопустимый контент"
        
        return True, ""
    
    @staticmethod
    def secure_sanitize(text: str, max_length: int = 1000) -> str:
        """Безопасная санитизация текста"""
        if not isinstance(text, str):
            text = str(text)
        
        # Базовая санитизация
        text = SecurityValidator.sanitize_html(text)
        
        # Удаляем опасные символы
        text = re.sub(r'[<>"\']', '', text)
        
        # Удаляем множественные пробелы
        text = re.sub(r'\s+', ' ', text)
        
        # Обрезаем до максимальной длины
        if len(text) > max_length:
            text = text[:max_length]
        
        return text.strip()
    
    @staticmethod
    def log_security_event(event_type: str, user_id: Optional[int], details: str):
        """Логирование событий безопасности"""
        timestamp = datetime.now().isoformat()
        user_info = f"User {user_id}" if user_id else "Unknown user"
        
        logger.warning(f"SECURITY EVENT [{timestamp}] {event_type}: {user_info} - {details}")
        
        # Можно добавить отправку в систему мониторинга
        try:
            import asyncio
            from integrated_monitoring import log_security_event
            asyncio.create_task(log_security_event(event_type, user_id, details))
        except ImportError:
            pass

# Глобальный экземпляр валидатора
security_validator = SecurityValidator()

# Функции быстрого доступа
def secure_validate_nickname(nickname: str) -> Tuple[bool, str]:
    """Безопасная валидация никнейма"""
    return security_validator.validate_nickname(nickname)

def secure_validate_username(username: str) -> Tuple[bool, str]:
    """Безопасная валидация имени пользователя"""
    return security_validator.validate_username(username)

def secure_validate_promocode(promocode: str) -> Tuple[bool, str]:
    """Безопасная валидация промокода"""
    return security_validator.validate_promocode(promocode)

def secure_validate_telegram_id(telegram_id: Any) -> Tuple[bool, str, Optional[int]]:
    """Безопасная валидация Telegram ID"""
    return security_validator.validate_telegram_id(telegram_id)

def secure_sanitize_input(text: str, max_length: int = 1000) -> str:
    """Безопасная санитизация ввода"""
    return security_validator.secure_sanitize(text, max_length)

def validate_message_security(content: str) -> Tuple[bool, str]:
    """Проверка безопасности сообщения"""
    return security_validator.validate_message_content(content)
