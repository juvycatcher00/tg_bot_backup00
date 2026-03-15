#!/usr/bin/env python3
"""
Pydantic модели для валидации данных бота
"""

from pydantic import BaseModel, validator, Field, EmailStr
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, date
from enum import Enum
import re

# ============================================================================
# ENUMS
# ============================================================================

class UserRole(str, Enum):
    """Роли пользователей"""
    USER = "user"
    ADMIN = "admin"
    SUPERADMIN = "superadmin"
    MODERATOR = "moderator"

class Language(str, Enum):
    """Поддерживаемые языки"""
    RU = "ru"
    EN = "en"

class SubscriptionStatus(str, Enum):
    """Статусы подписок"""
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    PENDING = "pending"

class PaymentMethod(str, Enum):
    """Методы оплаты"""
    PAYPAL = "paypal"
    STRIPE = "stripe"
    CASHAPP = "cashapp"
    APPLE_PAY = "apple_pay"
    STARS = "stars"

class FileType(str, Enum):
    """Типы файлов"""
    AUDIO = "audio"
    DOCUMENT = "document"
    PHOTO = "photo"
    VIDEO = "video"
    VOICE = "voice"

# ============================================================================
# USER MODELS
# ============================================================================

class UserCreate(BaseModel):
    """Модель для создания пользователя"""
    telegram_id: int = Field(..., gt=0, description="Telegram ID должен быть положительным")
    username: Optional[str] = Field(None, max_length=32, description="Имя пользователя Telegram")
    nickname: str = Field(..., min_length=1, max_length=50, description="Никнейм пользователя")
    lang: Language = Field(default=Language.RU, description="Язык пользователя")
    
    @validator('telegram_id')
    def validate_telegram_id(cls, v):
        """Валидация Telegram ID"""
        if v is None:
            raise ValueError('telegram_id не может быть None')
        if v <= 0:
            raise ValueError('telegram_id должен быть положительным числом')
        if v > 2**63 - 1:
            raise ValueError('telegram_id слишком большой')
        return v
    
    @validator('username')
    def validate_username(cls, v):
        """Валидация имени пользователя"""
        if v is not None:
            # Удаляем @ если есть
            v = v.lstrip('@')
            # Проверяем формат
            if not re.match(r'^[a-zA-Z0-9_]{1,32}$', v):
                raise ValueError('Неверный формат имени пользователя')
        return v
    
    @validator('nickname')
    def validate_nickname(cls, v):
        """Валидация никнейма"""
        if not v or not v.strip():
            raise ValueError('Никнейм не может быть пустым')
        
        v = v.strip()
        
        # Проверяем длину
        if len(v) < 1 or len(v) > 50:
            raise ValueError('Никнейм должен быть от 1 до 50 символов')
        
        # Проверяем на запрещенные символы
        if re.search(r'[<>"\']', v):
            raise ValueError('Никнейм содержит запрещенные символы')
        
        return v

class UserUpdate(BaseModel):
    """Модель для обновления пользователя"""
    username: Optional[str] = Field(None, max_length=32)
    nickname: Optional[str] = Field(None, min_length=1, max_length=50)
    lang: Optional[Language] = None
    subscription_id: Optional[int] = Field(None, ge=1)
    beats_left: Optional[int] = Field(None, ge=0)
    loops_left: Optional[int] = Field(None, ge=0)
    
    @validator('username')
    def validate_username(cls, v):
        if v is not None:
            v = v.lstrip('@')
            if not re.match(r'^[a-zA-Z0-9_]{1,32}$', v):
                raise ValueError('Неверный формат имени пользователя')
        return v
    
    @validator('nickname')
    def validate_nickname(cls, v):
        if v is not None:
            v = v.strip()
            if len(v) < 1 or len(v) > 50:
                raise ValueError('Никнейм должен быть от 1 до 50 символов')
            if re.search(r'[<>"\']', v):
                raise ValueError('Никнейм содержит запрещенные символы')
        return v

class UserResponse(BaseModel):
    """Модель для ответа с данными пользователя"""
    id: int
    telegram_id: int
    username: Optional[str]
    nickname: str
    lang: Language
    subscription_id: int
    beats_left: int
    loops_left: int
    subscription_expiry: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True

# ============================================================================
# SUBSCRIPTION MODELS
# ============================================================================

class SubscriptionCreate(BaseModel):
    """Модель для создания подписки"""
    name_ru: str = Field(..., min_length=1, max_length=100, description="Название на русском")
    name_en: str = Field(..., min_length=1, max_length=100, description="Название на английском")
    description_ru: Optional[str] = Field(None, max_length=1000, description="Описание на русском")
    description_en: Optional[str] = Field(None, max_length=1000, description="Описание на английском")
    price_ru: float = Field(..., gt=0, description="Цена в рублях")
    price_en: float = Field(..., gt=0, description="Цена в долларах")
    beats_limit: int = Field(..., ge=0, description="Лимит битов")
    loops_limit: int = Field(..., ge=0, description="Лимит лупов")
    duration_days: int = Field(..., gt=0, description="Длительность в днях")
    is_active: bool = Field(default=True, description="Активна ли подписка")
    
    @validator('name_ru', 'name_en')
    def validate_name(cls, v):
        """Валидация названия подписки"""
        if not v or not v.strip():
            raise ValueError('Название не может быть пустым')
        
        v = v.strip()
        
        # Проверяем на запрещенные символы
        if re.search(r'[<>"\']', v):
            raise ValueError('Название содержит запрещенные символы')
        
        return v
    
    @validator('price_ru', 'price_en')
    def validate_price(cls, v):
        """Валидация цены"""
        if v <= 0:
            raise ValueError('Цена должна быть положительной')
        if v > 1000000:  # Максимум 1 миллион
            raise ValueError('Цена слишком высокая')
        return round(v, 2)  # Округляем до 2 знаков
    
    @validator('beats_limit', 'loops_limit')
    def validate_limits(cls, v):
        """Валидация лимитов"""
        if v < 0:
            raise ValueError('Лимит не может быть отрицательным')
        if v > 100000:  # Максимум 100 тысяч
            raise ValueError('Лимит слишком высокий')
        return v

class SubscriptionUpdate(BaseModel):
    """Модель для обновления подписки"""
    name_ru: Optional[str] = Field(None, min_length=1, max_length=100)
    name_en: Optional[str] = Field(None, min_length=1, max_length=100)
    description_ru: Optional[str] = Field(None, max_length=1000)
    description_en: Optional[str] = Field(None, max_length=1000)
    price_ru: Optional[float] = Field(None, gt=0)
    price_en: Optional[float] = Field(None, gt=0)
    beats_limit: Optional[int] = Field(None, ge=0)
    loops_limit: Optional[int] = Field(None, ge=0)
    duration_days: Optional[int] = Field(None, gt=0)
    is_active: Optional[bool] = None
    
    @validator('name_ru', 'name_en')
    def validate_name(cls, v):
        if v is not None:
            v = v.strip()
            if re.search(r'[<>"\']', v):
                raise ValueError('Название содержит запрещенные символы')
        return v
    
    @validator('price_ru', 'price_en')
    def validate_price(cls, v):
        if v is not None:
            if v <= 0:
                raise ValueError('Цена должна быть положительной')
            if v > 1000000:
                raise ValueError('Цена слишком высокая')
            return round(v, 2)
        return v

class SubscriptionResponse(BaseModel):
    """Модель для ответа с данными подписки"""
    id: int
    name_ru: str
    name_en: str
    description_ru: Optional[str]
    description_en: Optional[str]
    price_ru: float
    price_en: float
    beats_limit: int
    loops_limit: int
    duration_days: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ============================================================================
# PROMOCODE MODELS
# ============================================================================

class PromocodeCreate(BaseModel):
    """Модель для создания промокода"""
    name: str = Field(..., min_length=3, max_length=50, description="Название промокода")
    discount_percent: int = Field(..., ge=1, le=100, description="Процент скидки")
    max_uses: int = Field(..., ge=1, description="Максимальное количество использований")
    expires_at: Optional[datetime] = Field(None, description="Дата истечения")
    subscription_id: Optional[int] = Field(None, ge=1, description="ID подписки")
    is_active: bool = Field(default=True, description="Активен ли промокод")
    
    @validator('name')
    def validate_promocode_name(cls, v):
        """Валидация названия промокода"""
        if not v or not v.strip():
            raise ValueError('Название промокода не может быть пустым')
        
        v = v.strip().upper()
        
        # Проверяем формат (только буквы, цифры, дефисы, подчеркивания)
        if not re.match(r'^[A-Z0-9_-]+$', v):
            raise ValueError('Название промокода может содержать только буквы, цифры, дефисы и подчеркивания')
        
        return v
    
    @validator('expires_at')
    def validate_expires_at(cls, v):
        """Валидация даты истечения"""
        if v is not None and v <= datetime.now():
            raise ValueError('Дата истечения должна быть в будущем')
        return v

class PromocodeUpdate(BaseModel):
    """Модель для обновления промокода"""
    name: Optional[str] = Field(None, min_length=3, max_length=50)
    discount_percent: Optional[int] = Field(None, ge=1, le=100)
    max_uses: Optional[int] = Field(None, ge=1)
    expires_at: Optional[datetime] = None
    subscription_id: Optional[int] = Field(None, ge=1)
    is_active: Optional[bool] = None
    
    @validator('name')
    def validate_promocode_name(cls, v):
        if v is not None:
            v = v.strip().upper()
            if not re.match(r'^[A-Z0-9_-]+$', v):
                raise ValueError('Название промокода может содержать только буквы, цифры, дефисы и подчеркивания')
        return v

class PromocodeResponse(BaseModel):
    """Модель для ответа с данными промокода"""
    id: int
    name: str
    discount_percent: int
    max_uses: int
    used_count: int
    expires_at: Optional[datetime]
    subscription_id: Optional[int]
    is_active: bool
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ============================================================================
# PAYMENT MODELS
# ============================================================================

class PaymentCreate(BaseModel):
    """Модель для создания платежа"""
    user_id: int = Field(..., ge=1, description="ID пользователя")
    subscription_id: int = Field(..., ge=1, description="ID подписки")
    amount: float = Field(..., gt=0, description="Сумма платежа")
    currency: str = Field(..., pattern=r'^(RUB|USD)$', description="Валюта")
    payment_method: PaymentMethod = Field(..., description="Метод оплаты")
    promocode_id: Optional[int] = Field(None, ge=1, description="ID промокода")
    
    @validator('amount')
    def validate_amount(cls, v):
        """Валидация суммы платежа"""
        if v <= 0:
            raise ValueError('Сумма платежа должна быть положительной')
        if v > 1000000:  # Максимум 1 миллион
            raise ValueError('Сумма платежа слишком высокая')
        return round(v, 2)

class PaymentResponse(BaseModel):
    """Модель для ответа с данными платежа"""
    id: int
    user_id: int
    subscription_id: int
    amount: float
    currency: str
    payment_method: PaymentMethod
    promocode_id: Optional[int]
    status: str
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

# ============================================================================
# FILE MODELS
# ============================================================================

class FileUpload(BaseModel):
    """Модель для загрузки файла"""
    user_id: int = Field(..., ge=1, description="ID пользователя")
    file_type: FileType = Field(..., description="Тип файла")
    file_name: str = Field(..., min_length=1, max_length=255, description="Имя файла")
    file_size: int = Field(..., gt=0, le=100*1024*1024, description="Размер файла в байтах")  # Максимум 100MB
    mime_type: str = Field(..., description="MIME тип файла")
    
    @validator('file_name')
    def validate_file_name(cls, v):
        """Валидация имени файла"""
        if not v or not v.strip():
            raise ValueError('Имя файла не может быть пустым')
        
        v = v.strip()
        
        # Проверяем на запрещенные символы
        if re.search(r'[<>:"/\\|?*]', v):
            raise ValueError('Имя файла содержит запрещенные символы')
        
        # Проверяем длину
        if len(v) > 255:
            raise ValueError('Имя файла слишком длинное')
        
        return v
    
    @validator('mime_type')
    def validate_mime_type(cls, v):
        """Валидация MIME типа"""
        allowed_types = [
            'audio/mpeg', 'audio/mp3', 'audio/wav', 'audio/ogg',
            'application/pdf', 'application/zip', 'application/x-rar',
            'image/jpeg', 'image/png', 'image/gif',
            'video/mp4', 'video/avi', 'video/mov'
        ]
        
        if v not in allowed_types:
            raise ValueError(f'Неподдерживаемый тип файла: {v}')
        
        return v

class FileResponse(BaseModel):
    """Модель для ответа с данными файла"""
    id: int
    user_id: int
    file_type: FileType
    file_name: str
    file_size: int
    mime_type: str
    file_path: str
    uploaded_at: datetime
    
    class Config:
        from_attributes = True

# ============================================================================
# ADMIN MODELS
# ============================================================================

class AdminRoleCreate(BaseModel):
    """Модель для создания роли администратора"""
    user_id: int = Field(..., ge=1, description="ID пользователя")
    role: UserRole = Field(..., description="Роль")
    granted_by: int = Field(..., ge=1, description="ID пользователя, который предоставил роль")
    
    @validator('role')
    def validate_role(cls, v):
        """Валидация роли"""
        if v not in [UserRole.ADMIN, UserRole.MODERATOR]:
            raise ValueError('Можно назначить только роль ADMIN или MODERATOR')
        return v

class AdminRoleResponse(BaseModel):
    """Модель для ответа с данными роли администратора"""
    id: int
    user_id: int
    role: UserRole
    granted_by: int
    granted_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True

# ============================================================================
# ERROR MODELS
# ============================================================================

class ValidationError(BaseModel):
    """Модель для ошибок валидации"""
    field: str = Field(..., description="Поле с ошибкой")
    message: str = Field(..., description="Сообщение об ошибке")
    value: Any = Field(None, description="Значение, вызвавшее ошибку")

class ErrorResponse(BaseModel):
    """Модель для ответа с ошибкой"""
    error: str = Field(..., description="Тип ошибки")
    message: str = Field(..., description="Сообщение об ошибке")
    details: Optional[List[ValidationError]] = Field(None, description="Детали ошибок валидации")
    timestamp: datetime = Field(default_factory=datetime.now, description="Время ошибки")

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def validate_telegram_id(user_id: Any) -> int:
    """Валидация Telegram ID"""
    try:
        user_id = int(user_id)
        if user_id <= 0 or user_id > 2**63 - 1:
            raise ValueError("Invalid Telegram ID range")
        return user_id
    except (ValueError, TypeError):
        raise ValueError("Invalid Telegram ID format")

def sanitize_string(value: str, max_length: int = 1000) -> str:
    """Санитизация строки"""
    if not isinstance(value, str):
        raise ValueError("Expected string")
    
    # Удаляем потенциально опасные символы
    sanitized = re.sub(r'[<>"\']', '', value)
    sanitized = sanitized.strip()
    
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length]
    
    return sanitized

def validate_file_type(file_name: str, allowed_extensions: List[str]) -> bool:
    """Валидация типа файла"""
    if not file_name:
        return False
    
    extension = file_name.lower().split('.')[-1]
    return extension in allowed_extensions

# ============================================================================
# CONFIGURATION
# ============================================================================

class Config:
    """Конфигурация Pydantic"""
    # Включаем валидацию при присваивании
    validate_assignment = True
    
    # Используем enum значения
    use_enum_values = True
    
    # Позволяем популяцию по имени поля
    allow_population_by_field_name = True
    
    # Схема для JSON
    schema_extra = {
        "example": {
            "telegram_id": 123456789,
            "username": "testuser",
            "nickname": "Test User",
            "lang": "ru"
        }
    }
