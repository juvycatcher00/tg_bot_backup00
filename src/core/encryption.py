#!/usr/bin/env python3
"""
Модуль шифрования для защиты чувствительных данных
Использует AES-256 в режиме GCM для аутентифицированного шифрования
"""

import os
import base64
import logging
from typing import Optional, Union, Dict, Any
from datetime import datetime, timedelta
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.backends import default_backend
import hashlib
import json

logger = logging.getLogger(__name__)


class EncryptionService:
    """
    Сервис шифрования для защиты чувствительных данных
    Использует AES-256-GCM для шифрования и PBKDF2 для деривации ключей
    """

    def __init__(self, master_key: Optional[str] = None):
        """
        Инициализация сервиса шифрования

        Args:
            master_key: Мастер-ключ для шифрования (если не указан, берется из переменных окружения)
        """
        self._master_key = self._get_or_generate_key(master_key)
        self._cipher = AESGCM(self._master_key)
        self._key_rotation_interval = timedelta(days=90)
        self._last_rotation = datetime.now()

        logger.info("✅ Encryption service initialized with AES-256-GCM")

    def _get_or_generate_salt(self, salt_file: str) -> bytes:
        """
        Получить или сгенерировать salt для мастер-ключа

        Args:
            salt_file: Путь к файлу с salt

        Returns:
            16-байтный salt
        """
        if os.path.exists(salt_file):
            try:
                with open(salt_file, 'rb') as f:
                    stored_salt = f.read()
                if len(stored_salt) >= 16:
                    logger.debug(f"Loaded salt from {salt_file}")
                    return stored_salt
            except Exception as e:
                logger.error(f"Failed to load salt: {e}")

        # Генерируем новый salt
        new_salt = os.urandom(32)

        try:
            with open(salt_file, 'wb') as f:
                f.write(new_salt)
            os.chmod(salt_file, 0o600)
            logger.info(f"Generated new salt and saved to {salt_file}")
        except Exception as e:
            logger.error(f"Failed to save salt: {e}")

        return new_salt

    def _get_or_generate_key(self, provided_key: Optional[str] = None) -> bytes:
        """Получить или сгенерировать мастер-ключ"""
        key_file = os.getenv('ENCRYPTION_KEY_FILE', 'encryption.key')
        salt_file = os.getenv('ENCRYPTION_SALT_FILE', 'encryption.salt')

        if provided_key:
            # Используем предоставленный ключ с персистентным salt
            salt = self._get_or_generate_salt(salt_file)
            return self._derive_key(provided_key, salt)

        # Пытаемся получить из переменных окружения
        env_key = os.getenv('ENCRYPTION_MASTER_KEY')
        if env_key:
            salt = self._get_or_generate_salt(salt_file)
            return self._derive_key(env_key, salt)

        # Пытаемся загрузить из файла (прямой ключ без деривации)
        if os.path.exists(key_file):
            try:
                with open(key_file, 'rb') as f:
                    stored_key = f.read()
                if len(stored_key) == 32:  # Valid AES-256 key
                    logger.info(f"Loaded encryption key from {key_file}")
                    return stored_key
            except Exception as e:
                logger.error(f"Failed to load encryption key: {e}")

        # Генерируем новый ключ (без деривации - прямая генерация)
        new_key = AESGCM.generate_key(bit_length=256)

        # Сохраняем ключ в файл
        try:
            with open(key_file, 'wb') as f:
                f.write(new_key)
            os.chmod(key_file, 0o600)  # Только владелец может читать
            logger.warning(f"Generated new encryption key and saved to {key_file}")
        except Exception as e:
            logger.error(f"Failed to save encryption key: {e}")

        return new_key

    def _derive_key(self, password: str, salt: bytes) -> bytes:
        """
        Деривация ключа из пароля используя PBKDF2

        Args:
            password: Пароль для деривации
            salt: Соль (обязательный параметр, должна быть уникальной)

        Returns:
            32-байтный ключ для AES-256
        """
        if len(salt) < 16:
            raise ValueError("Salt must be at least 16 bytes")

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )

        return kdf.derive(password.encode())

    def encrypt(self, data: Union[str, bytes, Dict[str, Any]],
                associated_data: Optional[bytes] = None) -> str:
        """
        Зашифровать данные

        Args:
            data: Данные для шифрования (строка, байты или словарь)
            associated_data: Дополнительные аутентифицированные данные (AAD)

        Returns:
            Base64-кодированная строка с зашифрованными данными
        """
        try:
            # Преобразуем данные в байты
            if isinstance(data, dict):
                plaintext = json.dumps(data).encode('utf-8')
            elif isinstance(data, str):
                plaintext = data.encode('utf-8')
            else:
                plaintext = data

            # Генерируем nonce (96 бит для GCM)
            nonce = os.urandom(12)

            # Шифруем данные
            ciphertext = self._cipher.encrypt(nonce, plaintext, associated_data)

            # Комбинируем nonce и ciphertext
            encrypted_data = nonce + ciphertext

            # Кодируем в base64 для удобного хранения
            return base64.b64encode(encrypted_data).decode('utf-8')

        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            raise

    def decrypt(self, encrypted_data: str,
                associated_data: Optional[bytes] = None,
                return_type: type = str) -> Union[str, bytes, Dict[str, Any]]:
        """
        Расшифровать данные

        Args:
            encrypted_data: Base64-кодированные зашифрованные данные
            associated_data: Дополнительные аутентифицированные данные (AAD)
            return_type: Тип возвращаемых данных (str, bytes или dict)

        Returns:
            Расшифрованные данные
        """
        try:
            # Декодируем из base64
            encrypted_bytes = base64.b64decode(encrypted_data)

            # Извлекаем nonce и ciphertext
            nonce = encrypted_bytes[:12]
            ciphertext = encrypted_bytes[12:]

            # Расшифровываем
            plaintext = self._cipher.decrypt(nonce, ciphertext, associated_data)

            # Возвращаем в нужном формате
            if return_type == dict:
                return json.loads(plaintext.decode('utf-8'))
            elif return_type == str:
                return plaintext.decode('utf-8')
            else:
                return plaintext

        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise

    def encrypt_field(self, value: Any, field_name: str) -> str:
        """
        Зашифровать поле с контекстом

        Args:
            value: Значение для шифрования
            field_name: Имя поля (используется как AAD)

        Returns:
            Зашифрованное значение
        """
        aad = field_name.encode('utf-8')
        return self.encrypt(str(value), aad)

    def decrypt_field(self, encrypted_value: str, field_name: str) -> str:
        """
        Расшифровать поле с контекстом

        Args:
            encrypted_value: Зашифрованное значение
            field_name: Имя поля (используется как AAD)

        Returns:
            Расшифрованное значение
        """
        aad = field_name.encode('utf-8')
        return self.decrypt(encrypted_value, aad, str)

    def hash_password(self, password: str, salt: Optional[str] = None) -> str:
        """
        Хешировать пароль с солью

        Args:
            password: Пароль для хеширования
            salt: Соль (если не указана, генерируется)

        Returns:
            Хешированный пароль в формате salt$hash
        """
        if salt is None:
            salt = base64.b64encode(os.urandom(32)).decode('utf-8')

        # Используем PBKDF2 для хеширования пароля
        key = self._derive_key(password, salt.encode('utf-8'))
        hash_value = base64.b64encode(key).decode('utf-8')

        return f"{salt}${hash_value}"

    def verify_password(self, password: str, hashed: str) -> bool:
        """
        Проверить пароль против хеша

        Args:
            password: Проверяемый пароль
            hashed: Хешированный пароль в формате salt$hash

        Returns:
            True если пароль правильный
        """
        try:
            salt, hash_value = hashed.split('$')
            new_hash = self.hash_password(password, salt)
            return new_hash == hashed
        except Exception as e:
            logger.error(f"Password verification failed: {e}")
            return False

    def generate_token(self, user_id: int, purpose: str = "api",
                      expiry_hours: int = 24) -> str:
        """
        Генерировать зашифрованный токен

        Args:
            user_id: ID пользователя
            purpose: Назначение токена
            expiry_hours: Срок действия в часах

        Returns:
            Зашифрованный токен
        """
        token_data = {
            'user_id': user_id,
            'purpose': purpose,
            'created': datetime.now().isoformat(),
            'expires': (datetime.now() + timedelta(hours=expiry_hours)).isoformat(),
            'nonce': base64.b64encode(os.urandom(16)).decode('utf-8')
        }

        return self.encrypt(token_data)

    def verify_token(self, token: str, purpose: str = "api") -> Optional[int]:
        """
        Проверить и расшифровать токен

        Args:
            token: Зашифрованный токен
            purpose: Ожидаемое назначение токена

        Returns:
            user_id если токен валидный, иначе None
        """
        try:
            token_data = self.decrypt(token, return_type=dict)

            # Проверяем назначение
            if token_data.get('purpose') != purpose:
                logger.warning(f"Token purpose mismatch: expected {purpose}, got {token_data.get('purpose')}")
                return None

            # Проверяем срок действия
            expires = datetime.fromisoformat(token_data['expires'])
            if datetime.now() > expires:
                logger.info("Token expired")
                return None

            return token_data['user_id']

        except Exception as e:
            logger.error(f"Token verification failed: {e}")
            return None

    def rotate_key(self, new_key: Optional[str] = None) -> bool:
        """
        Ротация мастер-ключа

        Args:
            new_key: Новый мастер-ключ (если не указан, генерируется)

        Returns:
            True если ротация успешна
        """
        try:
            # Сохраняем старый ключ для миграции
            old_cipher = self._cipher

            # Генерируем или используем новый ключ
            self._master_key = self._get_or_generate_key(new_key)
            self._cipher = AESGCM(self._master_key)

            self._last_rotation = datetime.now()

            logger.info("✅ Key rotation completed successfully")
            return True

        except Exception as e:
            logger.error(f"Key rotation failed: {e}")
            return False

    def should_rotate_key(self) -> bool:
        """Проверить, нужна ли ротация ключа"""
        return datetime.now() - self._last_rotation > self._key_rotation_interval


# Глобальный экземпляр сервиса шифрования
encryption_service = EncryptionService()


# Вспомогательные функции для удобства использования
def encrypt_sensitive_data(data: Union[str, Dict[str, Any]]) -> str:
    """Быстрое шифрование чувствительных данных"""
    return encryption_service.encrypt(data)


def decrypt_sensitive_data(encrypted: str, return_type: type = str) -> Any:
    """Быстрая расшифровка чувствительных данных"""
    return encryption_service.decrypt(encrypted, return_type=return_type)


def hash_user_password(password: str) -> str:
    """Хеширование пользовательского пароля"""
    return encryption_service.hash_password(password)


def verify_user_password(password: str, hashed: str) -> bool:
    """Проверка пользовательского пароля"""
    return encryption_service.verify_password(password, hashed)