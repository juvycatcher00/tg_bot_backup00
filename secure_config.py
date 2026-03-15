#!/usr/bin/env python3
"""
Безопасное управление конфиденциальными данными
"""

import os
import json
import base64
import logging
from cryptography.fernet import Fernet
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

class SecureConfig:
    """Класс для безопасного хранения конфигурации"""

    def __init__(self, config_path: str = ".env.encrypted"):
        self.config_path = Path(config_path)
        self.key_path = Path(".encryption_key")
        self.cipher = None
        self._init_cipher()

    def _init_cipher(self):
        """Инициализация шифрования"""
        if not self.key_path.exists():
            # Генерируем новый ключ
            key = Fernet.generate_key()
            self.key_path.write_bytes(key)
            # Устанавливаем права доступа только для владельца
            os.chmod(self.key_path, 0o600)

        key = self.key_path.read_bytes()
        self.cipher = Fernet(key)

    def encrypt_value(self, value: str) -> str:
        """Зашифровать значение"""
        return self.cipher.encrypt(value.encode()).decode()

    def decrypt_value(self, encrypted_value: str) -> str:
        """Расшифровать значение"""
        return self.cipher.decrypt(encrypted_value.encode()).decode()

    def save_config(self, config: Dict[str, Any]):
        """Сохранить зашифрованную конфигурацию"""
        encrypted_config = {}
        for key, value in config.items():
            if isinstance(value, str) and key in ['BOT_TOKEN', 'DB_PASSWORD', 'API_KEY', 'SECRET_KEY']:
                # Шифруем чувствительные данные
                encrypted_config[key] = self.encrypt_value(value)
            else:
                encrypted_config[key] = value

        with open(self.config_path, 'w') as f:
            json.dump(encrypted_config, f, indent=2)

        # Устанавливаем права доступа
        os.chmod(self.config_path, 0o600)

    def load_config(self) -> Dict[str, Any]:
        """Загрузить и расшифровать конфигурацию"""
        if not self.config_path.exists():
            return {}

        with open(self.config_path, 'r') as f:
            encrypted_config = json.load(f)

        config = {}
        for key, value in encrypted_config.items():
            if isinstance(value, str) and key in ['BOT_TOKEN', 'DB_PASSWORD', 'API_KEY', 'SECRET_KEY']:
                try:
                    # Расшифровываем чувствительные данные
                    config[key] = self.decrypt_value(value)
                except Exception as decrypt_error:
                    # SECURITY FIX #10: NEVER return plaintext on decryption failure
                    # This prevents accidental data leakage
                    logger.error(f"CRITICAL: Decryption failed for {key}: {decrypt_error}")
                    raise ValueError(f"Failed to decrypt sensitive field '{key}'. Cannot proceed with plaintext data.") from decrypt_error
            else:
                config[key] = value

        return config

    def get_bot_token(self) -> Optional[str]:
        """Получить BOT_TOKEN безопасным способом"""
        # Пробуем из переменных окружения
        token = os.getenv('BOT_TOKEN')
        if token:
            return token

        # Пробуем из зашифрованной конфигурации
        config = self.load_config()
        return config.get('BOT_TOKEN')

    def set_bot_token(self, token: str):
        """Установить BOT_TOKEN безопасным способом"""
        config = self.load_config()
        config['BOT_TOKEN'] = token
        self.save_config(config)

def migrate_from_env():
    """Миграция из .env в зашифрованный формат"""
    from dotenv import load_dotenv
    load_dotenv()

    secure = SecureConfig()

    # Читаем существующие переменные
    config = {}
    for key in ['BOT_TOKEN', 'DB_NAME', 'DB_USER', 'DB_PASSWORD', 'DB_HOST', 'DB_PORT']:
        value = os.getenv(key)
        if value:
            config[key] = value

    # Сохраняем в зашифрованном виде
    if config:
        secure.save_config(config)
        print("✅ Конфигурация успешно зашифрована")
        print("⚠️  ВАЖНО: Удалите старый .env файл после проверки")
        print("📁 Зашифрованная конфигурация сохранена в .env.encrypted")
        print("🔑 Ключ шифрования сохранен в .encryption_key")
        print("⚠️  Сохраните .encryption_key в безопасном месте!")

if __name__ == "__main__":
    # Выполняем миграцию
    migrate_from_env()