#!/usr/bin/env python3
"""
Скрипт для генерации мастер-ключа шифрования
"""

import os
import base64
import argparse
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pathlib import Path
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def generate_encryption_key(output_file: str = "encryption.key",
                           env_file: str = ".env",
                           add_to_env: bool = False) -> None:
    """
    Генерация нового ключа шифрования

    Args:
        output_file: Путь к файлу для сохранения ключа
        env_file: Путь к .env файлу
        add_to_env: Добавить ключ в .env файл
    """

    # Генерируем новый 256-битный ключ
    key = AESGCM.generate_key(bit_length=256)
    key_base64 = base64.b64encode(key).decode('utf-8')

    # Сохраняем ключ в файл
    output_path = Path(output_file)
    output_path.write_bytes(key)
    os.chmod(output_file, 0o600)  # Только владелец может читать

    print(f"✅ Ключ шифрования сохранен в: {output_file}")
    print(f"   Размер: 256 бит (32 байта)")
    print(f"   Base64: {key_base64}")

    # Добавляем в .env если нужно
    if add_to_env:
        env_path = Path(env_file)

        if env_path.exists():
            # Читаем существующий .env
            content = env_path.read_text()

            # Проверяем, есть ли уже ключ
            if 'ENCRYPTION_MASTER_KEY=' in content:
                print(f"⚠️  ENCRYPTION_MASTER_KEY уже существует в {env_file}")
                response = input("Заменить существующий ключ? (y/n): ")
                if response.lower() != 'y':
                    return

                # Заменяем существующий ключ
                lines = content.split('\n')
                for i, line in enumerate(lines):
                    if line.startswith('ENCRYPTION_MASTER_KEY='):
                        lines[i] = f'ENCRYPTION_MASTER_KEY={key_base64}'
                        break
                content = '\n'.join(lines)
            else:
                # Добавляем новый ключ
                content += f"\n# Encryption master key (generated)\nENCRYPTION_MASTER_KEY={key_base64}\n"

            env_path.write_text(content)
            print(f"✅ Ключ добавлен в {env_file}")
        else:
            # Создаем новый .env
            env_content = f"""# Encryption Configuration
ENCRYPTION_MASTER_KEY={key_base64}
ENCRYPTION_KEY_FILE={output_file}
ENCRYPTION_AUDIT_ENABLED=true
ENCRYPTION_KEY_ROTATION_DAYS=90
"""
            env_path.write_text(env_content)
            print(f"✅ Создан новый {env_file} с ключом шифрования")

    print("\n🔐 Рекомендации по безопасности:")
    print("   1. Храните ключ в безопасном месте")
    print("   2. Создайте резервную копию ключа")
    print("   3. Не коммитьте ключ в git репозиторий")
    print("   4. Используйте системы управления секретами (Vault, AWS KMS)")
    print("   5. Регулярно ротируйте ключи (каждые 90 дней)")


def verify_key(key_file: str) -> None:
    """
    Проверка существующего ключа шифрования

    Args:
        key_file: Путь к файлу с ключом
    """
    try:
        key_path = Path(key_file)
        if not key_path.exists():
            print(f"❌ Файл ключа не найден: {key_file}")
            return

        key_bytes = key_path.read_bytes()

        # Проверяем размер ключа
        if len(key_bytes) == 32:
            print(f"✅ Ключ валиден (256 бит)")
            print(f"   Файл: {key_file}")
            print(f"   Base64: {base64.b64encode(key_bytes).decode('utf-8')}")

            # Проверяем права доступа
            stat_info = os.stat(key_file)
            mode = oct(stat_info.st_mode)[-3:]
            if mode != '600':
                print(f"⚠️  Небезопасные права доступа: {mode}")
                print(f"   Рекомендуется: chmod 600 {key_file}")
        else:
            print(f"❌ Неверный размер ключа: {len(key_bytes)} байт (должно быть 32)")

    except Exception as e:
        print(f"❌ Ошибка при проверке ключа: {e}")


def rotate_key(old_key_file: str, new_key_file: str = None) -> None:
    """
    Ротация ключа шифрования

    Args:
        old_key_file: Путь к старому ключу
        new_key_file: Путь для нового ключа
    """
    if new_key_file is None:
        new_key_file = f"{old_key_file}.new"

    # Генерируем новый ключ
    new_key = AESGCM.generate_key(bit_length=256)

    # Сохраняем старый ключ
    old_path = Path(old_key_file)
    if old_path.exists():
        backup_file = f"{old_key_file}.backup"
        old_path.rename(backup_file)
        print(f"✅ Старый ключ сохранен в: {backup_file}")

    # Сохраняем новый ключ
    new_path = Path(new_key_file)
    new_path.write_bytes(new_key)
    os.chmod(new_key_file, 0o600)

    print(f"✅ Новый ключ сохранен в: {new_key_file}")
    print(f"   Base64: {base64.b64encode(new_key).decode('utf-8')}")
    print("\n⚠️  Важно:")
    print("   1. Перешифруйте все данные новым ключом")
    print("   2. Обновите конфигурацию приложения")
    print("   3. Удалите старый ключ после миграции")


def main():
    parser = argparse.ArgumentParser(description='Управление ключами шифрования')
    parser.add_argument('command', choices=['generate', 'verify', 'rotate'],
                       help='Команда для выполнения')
    parser.add_argument('-f', '--file', default='encryption.key',
                       help='Путь к файлу ключа')
    parser.add_argument('-e', '--env', default='.env',
                       help='Путь к .env файлу')
    parser.add_argument('--add-to-env', action='store_true',
                       help='Добавить ключ в .env файл')

    args = parser.parse_args()

    if args.command == 'generate':
        generate_encryption_key(args.file, args.env, args.add_to_env)
    elif args.command == 'verify':
        verify_key(args.file)
    elif args.command == 'rotate':
        rotate_key(args.file)


if __name__ == '__main__':
    main()