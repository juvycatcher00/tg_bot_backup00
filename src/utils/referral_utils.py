"""
Referral Utilities - Генерация и декодирование реферальных кодов
Утилиты для работы с реферальной системой
"""

import base64
from typing import Optional
import logging

logger = logging.getLogger(__name__)


def generate_referral_code(telegram_id: int) -> str:
    """
    Генерация уникального реферального кода

    Args:
        telegram_id: Telegram ID пользователя

    Returns:
        Реферальный код вида REFODExNjU1NTYyNzE

    Example:
        >>> generate_referral_code(8165556271)
        'REFODExNjU1NTYyNzE'
    """
    try:
        # Конвертируем telegram_id в строку и кодируем в base64
        code = base64.urlsafe_b64encode(str(telegram_id).encode()).decode()

        # Убираем padding (=) для более короткого кода
        code = code.rstrip('=')

        # Добавляем префикс REF
        return f"REF{code}"

    except Exception as e:
        logger.error(f"Error generating referral code for telegram_id {telegram_id}: {e}")
        raise


def decode_referral_code(code: str) -> Optional[int]:
    """
    Декодирование реферального кода в telegram_id

    Args:
        code: Реферальный код (например, REFODExNjU1NTYyNzE)

    Returns:
        Telegram ID или None если код невалидный

    Example:
        >>> decode_referral_code('REFODExNjU1NTYyNzE')
        8165556271

        >>> decode_referral_code('INVALID')
        None
    """
    if not code or not isinstance(code, str):
        logger.warning(f"Invalid referral code type: {type(code)}")
        return None

    # Проверка префикса
    if not code.startswith("REF"):
        logger.warning(f"Referral code missing REF prefix: {code}")
        return None

    try:
        # Убираем префикс REF
        encoded = code[3:]

        # Добавляем padding для base64 (если необходимо)
        padding = 4 - (len(encoded) % 4)
        if padding != 4:
            encoded += '=' * padding

        # Декодируем из base64
        telegram_id_str = base64.urlsafe_b64decode(encoded).decode('utf-8')

        # Конвертируем в int
        telegram_id = int(telegram_id_str)

        return telegram_id

    except (ValueError, UnicodeDecodeError, base64.binascii.Error) as e:
        logger.warning(f"Failed to decode referral code {code}: {e}")
        return None

    except Exception as e:
        logger.error(f"Unexpected error decoding referral code {code}: {e}")
        return None


def get_referral_link(bot_username: str, referral_code: str) -> str:
    """
    Получить полную реферальную ссылку

    Args:
        bot_username: Username бота (без @)
        referral_code: Реферальный код

    Returns:
        Ссылка вида https://t.me/botname?start=REFxxx

    Example:
        >>> get_referral_link('jc_anr_bot', 'REFODExNjU1NTYyNzE')
        'https://t.me/jc_anr_bot?start=REFODExNjU1NTYyNzE'
    """
    # Убрать @ если есть
    bot_username = bot_username.lstrip('@')

    return f"https://t.me/{bot_username}?start={referral_code}"


def validate_referral_code(code: str, user_telegram_id: int) -> tuple[bool, Optional[str]]:
    """
    Валидация реферального кода

    Args:
        code: Реферальный код
        user_telegram_id: Telegram ID текущего пользователя

    Returns:
        Tuple (is_valid, error_message)

    Example:
        >>> validate_referral_code('REFODExNjU1NTYyNzE', 123456789)
        (True, None)

        >>> validate_referral_code('INVALID', 123456789)
        (False, 'Invalid code format')
    """
    # Проверка формата
    if not code or not code.startswith("REF"):
        return False, "Invalid code format"

    # Декодирование
    referrer_telegram_id = decode_referral_code(code)
    if referrer_telegram_id is None:
        return False, "Failed to decode referral code"

    # Проверка на самореферал
    if referrer_telegram_id == user_telegram_id:
        return False, "Cannot use your own referral code"

    return True, None


# ========== ТЕСТЫ (для разработки) ==========

if __name__ == "__main__":
    # Тестирование генерации и декодирования
    print("🧪 Testing Referral Utils\n")

    test_ids = [8165556271, 123456789, 1, 999999999999]

    for telegram_id in test_ids:
        code = generate_referral_code(telegram_id)
        decoded_id = decode_referral_code(code)

        status = "✅" if decoded_id == telegram_id else "❌"
        print(f"{status} ID: {telegram_id}")
        print(f"   Code: {code}")
        print(f"   Decoded: {decoded_id}")
        print()

    # Тестирование невалидных кодов
    print("🧪 Testing Invalid Codes\n")
    invalid_codes = ["INVALID", "REF", "", "REF123ABC", None, 12345]

    for code in invalid_codes:
        decoded = decode_referral_code(code)
        print(f"Code: {code!r} → {decoded}")

    print("\n🧪 Testing Referral Links\n")
    code = generate_referral_code(8165556271)
    link = get_referral_link("jc_anr_bot", code)
    print(f"Link: {link}")
