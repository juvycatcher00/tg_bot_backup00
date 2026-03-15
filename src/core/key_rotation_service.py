#!/usr/bin/env python3
"""
Сервис автоматической ротации ключей шифрования
Обеспечивает безопасную ротацию с перешифрованием данных
"""

import asyncio
import os
import logging
import json
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

logger = logging.getLogger(__name__)


# SECURITY: Whitelist of tables and fields that can have encrypted data updated
# This prevents SQL injection even if data sources are compromised
ALLOWED_ENCRYPTED_TABLES = frozenset({
    'users',
    'payments',
    'promocodes',
    'ar_invite_links',
})

ALLOWED_ENCRYPTED_FIELDS = {
    'users': frozenset({'payment_data', 'api_tokens', 'personal_info'}),
    'payments': frozenset({'payment_data', 'encrypted_details'}),
    'promocodes': frozenset({'encrypted_code'}),
    'ar_invite_links': frozenset({'encrypted_data'}),
}


class KeyRotationService:
    """
    Сервис автоматической ротации ключей шифрования

    Функции:
    - Автоматическая проверка необходимости ротации
    - Безопасное перешифрование данных
    - Хранение истории ключей
    - Уведомления о ротации
    """

    def __init__(
        self,
        encryption_service,
        database_service,
        rotation_interval_days: int = 90,
        warn_days_before: int = 7,
        key_history_file: str = "key_history.json"
    ):
        """
        Инициализация сервиса ротации ключей

        Args:
            encryption_service: Сервис шифрования
            database_service: Сервис базы данных
            rotation_interval_days: Интервал ротации в днях
            warn_days_before: За сколько дней предупреждать о ротации
            key_history_file: Файл для хранения истории ключей
        """
        self.encryption = encryption_service
        self.db = database_service
        self.rotation_interval = timedelta(days=rotation_interval_days)
        self.warn_before = timedelta(days=warn_days_before)
        self.key_history_file = key_history_file

        # Загружаем историю ключей
        self.key_history = self._load_key_history()

        # Флаги
        self.running = False
        self.rotation_task = None

        logger.info(f"🔐 Key Rotation Service initialized (interval: {rotation_interval_days} days)")

    def _load_key_history(self) -> Dict[str, Any]:
        """Загрузить историю ключей из файла"""
        if os.path.exists(self.key_history_file):
            try:
                with open(self.key_history_file, 'r') as f:
                    history = json.load(f)
                logger.info(f"✅ Loaded key history from {self.key_history_file}")
                return history
            except Exception as e:
                logger.error(f"❌ Failed to load key history: {e}")
                return self._create_default_history()
        else:
            return self._create_default_history()

    def _create_default_history(self) -> Dict[str, Any]:
        """Создать историю ключей по умолчанию"""
        history = {
            'current_version': 1,
            'last_rotation': datetime.now().isoformat(),
            'next_rotation': (datetime.now() + self.rotation_interval).isoformat(),
            'rotations': [],
            'encrypted_fields_count': 0
        }
        self._save_key_history(history)
        return history

    def _save_key_history(self, history: Dict[str, Any]):
        """Сохранить историю ключей в файл (синхронная версия для __init__)"""
        try:
            with open(self.key_history_file, 'w') as f:
                json.dump(history, f, indent=2)
            os.chmod(self.key_history_file, 0o600)  # Только владелец может читать
            logger.debug(f"💾 Key history saved to {self.key_history_file}")
        except Exception as e:
            logger.error(f"❌ Failed to save key history: {e}")

    async def _save_key_history_async(self, history: Dict[str, Any]):
        """
        BLOCKING FIX #14: Асинхронная версия сохранения истории ключей.
        Использует run_in_executor для неблокирующего файлового I/O.
        """
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._save_key_history, history)

    async def start(self):
        """Запустить сервис автоматической ротации"""
        if self.running:
            logger.warning("Key rotation service already running")
            return

        self.running = True
        logger.info("🚀 Starting automatic key rotation service...")

        # Проверяем необходимость ротации при старте
        await self.check_rotation_needed()

        # Запускаем фоновую задачу
        self.rotation_task = asyncio.create_task(self._rotation_loop())
        logger.info("✅ Key rotation service started")

    async def stop(self):
        """Остановить сервис"""
        self.running = False
        if self.rotation_task:
            self.rotation_task.cancel()
            try:
                await self.rotation_task
            except asyncio.CancelledError:
                pass
        logger.info("🛑 Key rotation service stopped")

    async def _rotation_loop(self):
        """Основной цикл проверки ротации"""
        while self.running:
            try:
                # Проверяем каждый день
                await asyncio.sleep(86400)  # 24 часа
                await self.check_rotation_needed()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in rotation loop: {e}")
                await asyncio.sleep(3600)  # Retry через час

    async def check_rotation_needed(self) -> bool:
        """
        Проверить необходимость ротации ключа

        Returns:
            True если нужна ротация
        """
        try:
            last_rotation = datetime.fromisoformat(self.key_history['last_rotation'])
            time_since_rotation = datetime.now() - last_rotation

            days_until_rotation = (self.rotation_interval - time_since_rotation).days

            # Проверяем нужна ли ротация
            if time_since_rotation >= self.rotation_interval:
                logger.warning(f"⚠️ Key rotation overdue by {abs(days_until_rotation)} days!")
                await self._notify_rotation_needed(urgent=True)
                return True

            # Проверяем нужно ли предупредить
            elif time_since_rotation >= (self.rotation_interval - self.warn_before):
                logger.info(f"📅 Key rotation needed in {days_until_rotation} days")
                await self._notify_rotation_needed(days_left=days_until_rotation)
                return False

            else:
                logger.debug(f"✅ Key rotation not needed (next in {days_until_rotation} days)")
                return False

        except Exception as e:
            logger.error(f"Error checking rotation: {e}")
            return False

    async def _notify_rotation_needed(self, urgent: bool = False, days_left: int = 0):
        """
        Уведомить о необходимости ротации

        Args:
            urgent: Срочное уведомление
            days_left: Дней до ротации
        """
        if urgent:
            message = "🚨 URGENT: Encryption key rotation is overdue! Please rotate keys immediately."
        else:
            message = f"⚠️ WARNING: Encryption key rotation needed in {days_left} days"

        logger.warning(message)

        # Здесь можно добавить отправку уведомлений админам через Telegram
        # await self._send_admin_notification(message)

    async def rotate_keys_automatic(self) -> bool:
        """
        Автоматическая ротация ключей с перешифрованием данных

        Returns:
            True если ротация успешна
        """
        try:
            logger.info("🔄 Starting automatic key rotation...")

            # 1. Получаем список зашифрованных полей из БД
            encrypted_data = await self._get_encrypted_data_from_db()

            if not encrypted_data:
                logger.info("ℹ️ No encrypted data found to re-encrypt")
                return await self._complete_rotation(data_migrated=0)

            logger.info(f"📊 Found {len(encrypted_data)} encrypted fields to re-encrypt")

            # 2. Генерируем новый ключ
            new_key = AESGCM.generate_key(bit_length=256)
            logger.info("🔑 New encryption key generated")

            # 3. Перешифровываем данные
            migrated_count = await self._re_encrypt_data(encrypted_data, new_key)

            # 4. Завершаем ротацию
            if migrated_count == len(encrypted_data):
                await self._complete_rotation(data_migrated=migrated_count)
                logger.info(f"✅ Key rotation completed: {migrated_count} fields re-encrypted")
                return True
            else:
                logger.error(f"❌ Key rotation failed: only {migrated_count}/{len(encrypted_data)} fields migrated")
                return False

        except Exception as e:
            logger.error(f"❌ Key rotation failed: {e}", exc_info=True)
            return False

    async def _get_encrypted_data_from_db(self) -> List[Dict[str, Any]]:
        """
        Получить все зашифрованные данные из БД

        Returns:
            Список записей с зашифрованными полями
        """
        encrypted_fields = []

        try:
            # Получаем данные из таблицы users
            # Поля: payment_data, api_tokens, personal_info
            conn = await self.db.get_connection()
            try:
                rows = await conn.fetch("""
                    SELECT id, telegram_id, payment_data, api_tokens, personal_info
                    FROM users
                    WHERE payment_data IS NOT NULL
                       OR api_tokens IS NOT NULL
                       OR personal_info IS NOT NULL
                """)

                for row in rows:
                    for field in ['payment_data', 'api_tokens', 'personal_info']:
                        if row[field]:
                            encrypted_fields.append({
                                'table': 'users',
                                'id': row['id'],
                                'telegram_id': row['telegram_id'],
                                'field': field,
                                'encrypted_value': row[field]
                            })
            finally:
                await self.db.release_connection(conn)

            # Можно добавить другие таблицы с зашифрованными полями
            # payments, promocodes, ar_invite_links и т.д.

            logger.info(f"📦 Retrieved {len(encrypted_fields)} encrypted fields from database")
            return encrypted_fields

        except Exception as e:
            logger.error(f"Error getting encrypted data: {e}")
            return []

    async def _re_encrypt_data(
        self,
        encrypted_data: List[Dict[str, Any]],
        new_key: bytes
    ) -> int:
        """
        Перешифровать данные новым ключом

        Args:
            encrypted_data: Список данных для перешифрования
            new_key: Новый ключ шифрования

        Returns:
            Количество успешно перешифрованных полей
        """
        migrated_count = 0

        # Создаем новый cipher с новым ключом
        new_cipher = AESGCM(new_key)

        for item in encrypted_data:
            try:
                # 1. Расшифровываем старым ключом
                decrypted = self.encryption.decrypt_field(
                    item['encrypted_value'],
                    item['field']
                )

                # 2. Шифруем новым ключом
                # Временно сохраняем старый cipher
                old_cipher = self.encryption._cipher

                # Устанавливаем новый cipher
                self.encryption._cipher = new_cipher

                # Шифруем
                new_encrypted = self.encryption.encrypt_field(decrypted, item['field'])

                # Восстанавливаем старый cipher (на случай ошибки)
                self.encryption._cipher = old_cipher

                # 3. Обновляем в БД
                await self._update_encrypted_field(
                    table=item['table'],
                    record_id=item['id'],
                    field=item['field'],
                    new_value=new_encrypted
                )

                migrated_count += 1

                # Логируем прогресс каждые 10 записей
                if migrated_count % 10 == 0:
                    logger.info(f"🔄 Progress: {migrated_count}/{len(encrypted_data)} fields migrated")

            except Exception as e:
                logger.error(f"Failed to re-encrypt {item['table']}.{item['field']} for ID {item['id']}: {e}")
                continue

        # После успешной миграции обновляем ключ в encryption service
        if migrated_count == len(encrypted_data):
            self.encryption._master_key = new_key
            self.encryption._cipher = new_cipher
            logger.info("✅ Encryption service updated with new key")

        return migrated_count

    async def _update_encrypted_field(
        self,
        table: str,
        record_id: int,
        field: str,
        new_value: str
    ):
        """
        Обновить зашифрованное поле в БД

        SECURITY: Validates table and field against whitelist to prevent SQL injection
        """
        # SECURITY FIX: Validate table name against whitelist
        if table not in ALLOWED_ENCRYPTED_TABLES:
            logger.error(f"❌ SQL Injection attempt blocked: invalid table '{table}'")
            raise ValueError(f"Table '{table}' is not in the allowed encrypted tables list")

        # SECURITY FIX: Validate field name against whitelist for this table
        allowed_fields = ALLOWED_ENCRYPTED_FIELDS.get(table, frozenset())
        if field not in allowed_fields:
            logger.error(f"❌ SQL Injection attempt blocked: invalid field '{field}' for table '{table}'")
            raise ValueError(f"Field '{field}' is not in the allowed encrypted fields list for table '{table}'")

        conn = await self.db.get_connection()
        try:
            await conn.execute(
                f"UPDATE {table} SET {field} = $1, updated_at = CURRENT_TIMESTAMP WHERE id = $2",
                new_value, record_id
            )
        finally:
            await self.db.release_connection(conn)

    async def _complete_rotation(self, data_migrated: int) -> bool:
        """
        Завершить ротацию ключа

        Args:
            data_migrated: Количество перешифрованных записей
        """
        try:
            # Обновляем историю ключей
            rotation_record = {
                'version': self.key_history['current_version'] + 1,
                'timestamp': datetime.now().isoformat(),
                'data_migrated': data_migrated,
                'status': 'completed'
            }

            self.key_history['current_version'] += 1
            self.key_history['last_rotation'] = datetime.now().isoformat()
            self.key_history['next_rotation'] = (
                datetime.now() + self.rotation_interval
            ).isoformat()
            self.key_history['rotations'].append(rotation_record)
            self.key_history['encrypted_fields_count'] = data_migrated

            # BLOCKING FIX #14: Use async versions for non-blocking I/O
            await self._save_key_history_async(self.key_history)

            # Сохраняем новый ключ в файл
            await self._backup_new_key()

            logger.info(
                f"✅ Key rotation completed successfully. "
                f"Version: {self.key_history['current_version']}, "
                f"Data migrated: {data_migrated} fields"
            )

            return True

        except Exception as e:
            logger.error(f"Error completing rotation: {e}")
            return False

    def _backup_new_key_sync(self):
        """Сохранить резервную копию нового ключа (синхронная версия)"""
        try:
            key_file = os.getenv('ENCRYPTION_KEY_FILE', 'encryption.key')
            backup_file = f"{key_file}.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            # Сохраняем текущий ключ в бэкап
            if os.path.exists(key_file):
                with open(key_file, 'rb') as f:
                    old_key = f.read()
                with open(backup_file, 'wb') as f:
                    f.write(old_key)
                os.chmod(backup_file, 0o600)
                logger.info(f"💾 Old key backed up to {backup_file}")

            # Сохраняем новый ключ
            with open(key_file, 'wb') as f:
                f.write(self.encryption._master_key)
            os.chmod(key_file, 0o600)
            logger.info(f"🔑 New key saved to {key_file}")

        except Exception as e:
            logger.error(f"Error backing up key: {e}")

    async def _backup_new_key(self):
        """
        BLOCKING FIX #14: Асинхронная версия резервного копирования ключа.
        Использует run_in_executor для неблокирующего файлового I/O.
        """
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._backup_new_key_sync)

    async def manual_rotate(self) -> bool:
        """
        Ручная ротация ключей (для использования админами)

        Returns:
            True если ротация успешна
        """
        logger.info("🔧 Starting manual key rotation...")
        result = await self.rotate_keys_automatic()

        if result:
            logger.info("✅ Manual key rotation completed successfully")
        else:
            logger.error("❌ Manual key rotation failed")

        return result

    def get_rotation_status(self) -> Dict[str, Any]:
        """
        Получить статус ротации ключей

        Returns:
            Словарь со статусом
        """
        last_rotation = datetime.fromisoformat(self.key_history['last_rotation'])
        next_rotation = datetime.fromisoformat(self.key_history['next_rotation'])
        time_since_rotation = datetime.now() - last_rotation
        time_until_rotation = next_rotation - datetime.now()

        return {
            'current_version': self.key_history['current_version'],
            'last_rotation': last_rotation.strftime('%Y-%m-%d %H:%M:%S'),
            'next_rotation': next_rotation.strftime('%Y-%m-%d %H:%M:%S'),
            'days_since_rotation': time_since_rotation.days,
            'days_until_rotation': time_until_rotation.days,
            'rotation_needed': time_until_rotation.days <= 0,
            'warning': time_until_rotation.days <= self.warn_before.days,
            'total_rotations': len(self.key_history['rotations']),
            'encrypted_fields_count': self.key_history['encrypted_fields_count']
        }


# Глобальный экземпляр (инициализируется позже)
key_rotation_service: Optional[KeyRotationService] = None


async def initialize_key_rotation(
    encryption_service,
    database_service,
    rotation_interval_days: int = 90
) -> KeyRotationService:
    """
    Инициализировать сервис ротации ключей

    Args:
        encryption_service: Сервис шифрования
        database_service: Сервис базы данных
        rotation_interval_days: Интервал ротации в днях

    Returns:
        Экземпляр KeyRotationService
    """
    global key_rotation_service

    key_rotation_service = KeyRotationService(
        encryption_service=encryption_service,
        database_service=database_service,
        rotation_interval_days=rotation_interval_days
    )

    await key_rotation_service.start()

    logger.info("✅ Key rotation service initialized and started")
    return key_rotation_service


def get_key_rotation_service() -> Optional[KeyRotationService]:
    """Получить экземпляр сервиса ротации ключей"""
    return key_rotation_service
