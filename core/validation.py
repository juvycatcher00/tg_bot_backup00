#!/usr/bin/env python3
"""
Унифицированная система валидации и санитизации
Объединяет все валидаторы в одну эффективную реализацию
"""

import re
import html
import os
import mimetypes
from typing import Optional, Tuple, Any, List, Dict, Union
from datetime import datetime, date
from enum import Enum
from logger import get_logger

logger = get_logger("unified_validation")

class ValidationLevel(Enum):
    """Уровни валидации"""
    STRICT = "strict"
    MODERATE = "moderate"
    LENIENT = "lenient"

class ValidationError(Exception):
    """Исключение для ошибок валидации"""
    pass

class UnifiedValidator:
    """Унифицированный валидатор"""
    
    def __init__(self):
        self.logger = get_logger("validator")
        
        # Регулярные выражения для валидации
        self.patterns = {
            'promocode': re.compile(r'^[A-Z0-9_-]{3,20}$'),
            'username': re.compile(r'^[a-zA-Z0-9_]{3,32}$'),
            'nickname': re.compile(r'^[a-zA-Zа-яА-Я0-9_\s]{2,50}$'),
            'email': re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'),
            'phone': re.compile(r'^\+?[1-9]\d{1,14}$'),
            'telegram_id': re.compile(r'^\d{8,12}$'),
            'currency': re.compile(r'^[A-Z]{3}$'),
            'url': re.compile(r'^https?://[^\s/$.?#].[^\s]*$'),
            'card_number': re.compile(r'^\d{13,19}$'),
            'sql_injection': re.compile(r'(\b(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|EXEC|UNION|SCRIPT)\b)', re.IGNORECASE),
            'xss': re.compile(r'<script[^>]*>.*?</script>', re.IGNORECASE | re.DOTALL),
            'path_traversal': re.compile(r'\.\./|\.\.\\|%2e%2e%2f|%2e%2e%5c', re.IGNORECASE)
        }
        
        # Разрешенные типы файлов
        self.allowed_extensions = {
            'image': ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp'],
            'audio': ['mp3', 'wav', 'ogg', 'm4a', 'flac', 'aac'],
            'document': ['pdf', 'doc', 'docx', 'txt', 'rtf', 'odt'],
            'video': ['mp4', 'avi', 'mov', 'wmv', 'flv', 'webm']
        }
        
        # Максимальные размеры файлов (в байтах)
        self.max_file_sizes = {
            'image': 10 * 1024 * 1024,    # 10 MB
            'audio': 50 * 1024 * 1024,    # 50 MB
            'document': 20 * 1024 * 1024, # 20 MB
            'video': 100 * 1024 * 1024     # 100 MB
        }
        
        # Запрещенные SQL ключевые слова
        self.forbidden_sql_keywords = [
            'SELECT', 'INSERT', 'UPDATE', 'DELETE', 'DROP', 'CREATE', 'ALTER',
            'EXEC', 'EXECUTE', 'UNION', 'SCRIPT', 'SHUTDOWN', 'BACKUP',
            'RESTORE', 'GRANT', 'REVOKE', 'TRUNCATE', 'MERGE'
        ]
    
    def sanitize_input(self, text: str, max_length: int = 1000, level: ValidationLevel = ValidationLevel.MODERATE) -> str:
        """
        Универсальная санитизация пользовательского ввода
        
        Args:
            text: Текст для очистки
            max_length: Максимальная длина
            level: Уровень санитизации
            
        Returns:
            str: Очищенный текст
        """
        if not isinstance(text, str):
            text = str(text)
        
        if not text:
            return ""
        
        # Базовая очистка
        text = text.strip()
        
        if level == ValidationLevel.STRICT:
            # Строгая санитизация
            text = html.escape(text)
            text = re.sub(r'[<>"\']', '', text)
            text = re.sub(r'[^\w\s\-\.@]', '', text)
            
        elif level == ValidationLevel.MODERATE:
            # Умеренная санитизация
            text = html.escape(text)
            text = re.sub(r'[<>"\']', '', text)
            
        elif level == ValidationLevel.LENIENT:
            # Мягкая санитизация
            text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.IGNORECASE | re.DOTALL)
            text = re.sub(r'<[^>]+>', '', text)
        
        # Обрезка по длине
        if len(text) > max_length:
            text = text[:max_length]
        
        return text
    
    def validate_promocode(self, promocode: str) -> Tuple[bool, str]:
        """Валидация промокода"""
        if not promocode:
            return False, "Промокод не может быть пустым"
        
        promocode = promocode.strip().upper()
        
        if len(promocode) < 3:
            return False, "Промокод должен содержать минимум 3 символа"
        
        if len(promocode) > 20:
            return False, "Промокод не может содержать более 20 символов"
        
        if not self.patterns['promocode'].match(promocode):
            return False, "Промокод может содержать только буквы, цифры, дефисы и подчеркивания"
        
        return True, ""
    
    def validate_username(self, username: str) -> Tuple[bool, str]:
        """Валидация имени пользователя"""
        if not username:
            return False, "Имя пользователя не может быть пустым"
        
        username = username.strip()
        
        if len(username) < 3:
            return False, "Имя пользователя должно содержать минимум 3 символа"
        
        if len(username) > 32:
            return False, "Имя пользователя не может содержать более 32 символов"
        
        if not self.patterns['username'].match(username):
            return False, "Имя пользователя может содержать только буквы, цифры и подчеркивания"
        
        return True, ""
    
    def validate_nickname(self, nickname: str) -> Tuple[bool, str]:
        """Валидация никнейма"""
        if not nickname:
            return False, "Никнейм не может быть пустым"
        
        nickname = nickname.strip()
        
        if len(nickname) < 2:
            return False, "Никнейм должен содержать минимум 2 символа"
        
        if len(nickname) > 50:
            return False, "Никнейм не может содержать более 50 символов"
        
        if not self.patterns['nickname'].match(nickname):
            return False, "Никнейм содержит недопустимые символы"
        
        # Проверка на запрещенные символы
        if re.search(r'[<>"\']', nickname):
            return False, "Никнейм содержит запрещенные символы"
        
        return True, ""
    
    def validate_telegram_id(self, user_id: Any) -> Tuple[bool, int]:
        """Валидация Telegram ID"""
        try:
            user_id = int(user_id)
            if user_id <= 0 or user_id > 2**63 - 1:
                return False, 0
            return True, user_id
        except (ValueError, TypeError):
            return False, 0
    
    def validate_email(self, email: str) -> Tuple[bool, str]:
        """Валидация email"""
        if not email:
            return False, "Email не может быть пустым"
        
        email = email.strip().lower()
        
        if not self.patterns['email'].match(email):
            return False, "Неверный формат email"
        
        return True, email
    
    def validate_phone(self, phone: str) -> Tuple[bool, str]:
        """Валидация номера телефона"""
        if not phone:
            return False, "Номер телефона не может быть пустым"
        
        phone = phone.strip()
        
        if not self.patterns['phone'].match(phone):
            return False, "Неверный формат номера телефона"
        
        return True, phone
    
    def validate_url(self, url: str) -> Tuple[bool, str]:
        """Валидация URL"""
        if not url:
            return False, "URL не может быть пустым"
        
        url = url.strip()
        
        if not self.patterns['url'].match(url):
            return False, "Неверный формат URL"
        
        return True, url
    
    def validate_card_number(self, card_number: str) -> Tuple[bool, str]:
        """Валидация номера карты"""
        if not card_number:
            return False, "Номер карты не может быть пустым"
        
        # Удаляем пробелы и дефисы
        card_number = re.sub(r'[\s\-]', '', card_number)
        
        if not self.patterns['card_number'].match(card_number):
            return False, "Неверный формат номера карты"
        
        # Проверка алгоритма Луна
        if not self._luhn_check(card_number):
            return False, "Неверный номер карты"
        
        return True, card_number
    
    def validate_file(self, filename: str, file_size: int, file_type: str = None) -> Tuple[bool, str]:
        """Валидация файла"""
        if not filename:
            return False, "Имя файла не может быть пустым"
        
        # Проверка имени файла
        if len(filename) > 255:
            return False, "Имя файла слишком длинное"
        
        # Проверка на запрещенные символы
        if re.search(r'[<>:"/\\|?*]', filename):
            return False, "Имя файла содержит запрещенные символы"
        
        # Проверка расширения
        extension = filename.lower().split('.')[-1] if '.' in filename else ''
        
        if file_type:
            if extension not in self.allowed_extensions.get(file_type, []):
                return False, f"Неподдерживаемый тип файла: {extension}"
            
            # Проверка размера
            max_size = self.max_file_sizes.get(file_type, 10 * 1024 * 1024)
            if file_size > max_size:
                return False, f"Файл слишком большой. Максимум: {max_size // (1024*1024)} MB"
        
        return True, ""
    
    def validate_sql_input(self, input_text: str, level: ValidationLevel = ValidationLevel.STRICT) -> Tuple[bool, str]:
        """Валидация ввода на предмет SQL инъекций"""
        if not input_text:
            return True, ""
        
        # Проверка на SQL ключевые слова
        input_upper = input_text.upper()
        for keyword in self.forbidden_sql_keywords:
            if keyword in input_upper:
                return False, f"Обнаружено запрещенное SQL ключевое слово: {keyword}"
        
        # Проверка на паттерны SQL инъекций
        if self.patterns['sql_injection'].search(input_text):
            return False, "Обнаружена попытка SQL инъекции"
        
        # Проверка на специальные символы
        dangerous_chars = ["'", '"', ';', '--', '/*', '*/', 'xp_', 'sp_']
        for char in dangerous_chars:
            if char in input_text:
                if level == ValidationLevel.STRICT:
                    return False, f"Обнаружен опасный символ: {char}"
        
        return True, ""
    
    def validate_xss_input(self, input_text: str) -> Tuple[bool, str]:
        """Валидация ввода на предмет XSS"""
        if not input_text:
            return True, ""
        
        # Проверка на XSS паттерны
        if self.patterns['xss'].search(input_text):
            return False, "Обнаружена попытка XSS атаки"
        
        # Проверка на другие опасные теги
        dangerous_tags = ['<iframe', '<object', '<embed', '<link', '<meta', '<style']
        for tag in dangerous_tags:
            if tag in input_text.lower():
                return False, f"Обнаружен опасный HTML тег: {tag}"
        
        return True, ""
    
    def validate_path_traversal(self, path: str) -> Tuple[bool, str]:
        """Валидация пути на предмет path traversal"""
        if not path:
            return True, ""
        
        # Проверка на path traversal паттерны
        if self.patterns['path_traversal'].search(path):
            return False, "Обнаружена попытка path traversal атаки"
        
        return True, ""
    
    def validate_numeric_range(self, value: Any, min_value: float = None, max_value: float = None) -> Tuple[bool, str, Union[int, float]]:
        """Валидация числового значения в диапазоне"""
        try:
            if isinstance(value, str):
                # Пытаемся преобразовать в число
                if '.' in value:
                    num_value = float(value)
                else:
                    num_value = int(value)
            else:
                num_value = float(value)
            
            if min_value is not None and num_value < min_value:
                return False, f"Значение не может быть меньше {min_value}", None
            
            if max_value is not None and num_value > max_value:
                return False, f"Значение не может быть больше {max_value}", None
            
            return True, "", num_value
            
        except (ValueError, TypeError):
            return False, "Недопустимое числовое значение", None
    
    def validate_date(self, date_str: str, format: str = "%Y-%m-%d") -> Tuple[bool, str, Optional[datetime]]:
        """Валидация даты"""
        if not date_str:
            return False, "Дата не может быть пустой", None
        
        try:
            parsed_date = datetime.strptime(date_str, format)
            return True, "", parsed_date
        except ValueError:
            return False, f"Неверный формат даты. Ожидается: {format}", None
    
    def validate_json(self, json_str: str) -> Tuple[bool, str, Optional[Dict]]:
        """Валидация JSON"""
        if not json_str:
            return False, "JSON не может быть пустым", None
        
        try:
            import json
            parsed_json = json.loads(json_str)
            return True, "", parsed_json
        except json.JSONDecodeError as e:
            return False, f"Неверный формат JSON: {str(e)}", None
    
    def _luhn_check(self, card_number: str) -> bool:
        """Проверка номера карты по алгоритму Луна"""
        def digits_of(n):
            return [int(d) for d in str(n)]
        
        digits = digits_of(card_number)
        odd_digits = digits[-1::-2]
        even_digits = digits[-2::-2]
        checksum = sum(odd_digits)
        for d in even_digits:
            checksum += sum(digits_of(d * 2))
        return checksum % 10 == 0
    
    def get_validation_summary(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Получение сводки валидации для набора данных"""
        results = {}
        
        for key, value in data.items():
            if key == 'promocode':
                is_valid, error = self.validate_promocode(value)
            elif key == 'username':
                is_valid, error = self.validate_username(value)
            elif key == 'nickname':
                is_valid, error = self.validate_nickname(value)
            elif key == 'email':
                is_valid, error = self.validate_email(value)
            elif key == 'phone':
                is_valid, error = self.validate_phone(value)
            elif key == 'url':
                is_valid, error = self.validate_url(value)
            elif key == 'card_number':
                is_valid, error = self.validate_card_number(value)
            else:
                is_valid, error = True, ""
            
            results[key] = {
                'valid': is_valid,
                'error': error,
                'value': value
            }
        
        return results

# Глобальный экземпляр валидатора
validator = UnifiedValidator()

# Функции для обратной совместимости
def sanitize_input(text: str, max_length: int = 1000) -> str:
    """Санитизация ввода (обратная совместимость)"""
    return validator.sanitize_input(text, max_length)

def validate_promocode(promocode: str) -> Tuple[bool, str]:
    """Валидация промокода (обратная совместимость)"""
    return validator.validate_promocode(promocode)

def validate_username(username: str) -> Tuple[bool, str]:
    """Валидация имени пользователя (обратная совместимость)"""
    return validator.validate_username(username)

def validate_nickname(nickname: str) -> Tuple[bool, str]:
    """Валидация никнейма (обратная совместимость)"""
    return validator.validate_nickname(nickname)

def validate_telegram_id(user_id: Any) -> Tuple[bool, int]:
    """Валидация Telegram ID (обратная совместимость)"""
    return validator.validate_telegram_id(user_id)

def validate_file(filename: str, file_size: int, file_type: str = None) -> Tuple[bool, str]:
    """Валидация файла (обратная совместимость)"""
    return validator.validate_file(filename, file_size, file_type)

def validate_sql_input(input_text: str) -> Tuple[bool, str]:
    """Валидация SQL ввода (обратная совместимость)"""
    return validator.validate_sql_input(input_text)
