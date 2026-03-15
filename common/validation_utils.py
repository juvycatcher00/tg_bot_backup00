#!/usr/bin/env python3
"""
Common validation utilities to reduce code duplication.

This module centralizes all validation logic used across the application
to ensure consistency and maintainability.
"""

import re
from typing import Tuple, Optional, Union, Any, List
from datetime import datetime, timedelta
from decimal import Decimal

from security_validator import SecurityValidator


class ValidationUtils:
    """
    Centralized validation utilities for the Telegram bot.

    Provides methods for validating various types of user input
    with consistent error handling and sanitization.
    """

    @staticmethod
    def validate_telegram_id(value: Union[str, int]) -> Tuple[bool, Optional[int], str]:
        """
        Validate Telegram user ID.

        Args:
            value: Input value to validate (string or integer)

        Returns:
            Tuple of (is_valid, telegram_id, error_message)

        Examples:
            >>> validate_telegram_id("123456789")
            (True, 123456789, "")
            >>> validate_telegram_id("-1")
            (False, None, "Telegram ID должен быть положительным числом")
        """
        return SecurityValidator.validate_telegram_id(value)

    @staticmethod
    def validate_username(username: str) -> Tuple[bool, str, str]:
        """
        Validate Telegram username.

        Args:
            username: Username to validate (with or without @)

        Returns:
            Tuple of (is_valid, cleaned_username, error_message)
        """
        if not username:
            return False, "", "Имя пользователя не может быть пустым"

        # Remove @ if present
        cleaned = username.lstrip('@').strip()

        # Validate with SecurityValidator
        is_valid, error = SecurityValidator.validate_username(cleaned)

        return is_valid, cleaned if is_valid else "", error

    @staticmethod
    def validate_nickname(nickname: str) -> Tuple[bool, str, str]:
        """
        Validate user nickname.

        Args:
            nickname: Nickname to validate

        Returns:
            Tuple of (is_valid, sanitized_nickname, error_message)
        """
        return SecurityValidator.validate_nickname(nickname)

    @staticmethod
    def validate_promocode(code: str) -> Tuple[bool, str, str]:
        """
        Validate promocode format.

        Args:
            code: Promocode to validate

        Returns:
            Tuple of (is_valid, normalized_code, error_message)
        """
        return SecurityValidator.validate_promocode(code)

    @staticmethod
    def validate_numeric_range(value: str,
                              min_val: int = 0,
                              max_val: int = 999999,
                              field_name: str = "значение") -> Tuple[bool, Optional[int], str]:
        """
        Validate numeric value within specified range.

        Args:
            value: String value to parse and validate
            min_val: Minimum allowed value
            max_val: Maximum allowed value
            field_name: Field name for error messages

        Returns:
            Tuple of (is_valid, parsed_value, error_message)
        """
        if not value:
            return False, None, f"{field_name} не может быть пустым"

        try:
            sanitized = SecurityValidator.sanitize_input(value.strip())
            number = int(sanitized)

            if number < min_val:
                return False, None, f"{field_name} не может быть меньше {min_val}"

            if number > max_val:
                return False, None, f"{field_name} не может быть больше {max_val}"

            return True, number, ""

        except (ValueError, TypeError):
            return False, None, f"{field_name} должно быть числом"

    @staticmethod
    def validate_price(value: str, min_price: float = 0.0,
                      max_price: float = 1000000.0) -> Tuple[bool, Optional[float], str]:
        """
        Validate price value.

        Args:
            value: Price string to validate
            min_price: Minimum allowed price
            max_price: Maximum allowed price

        Returns:
            Tuple of (is_valid, price, error_message)
        """
        if not value:
            return False, None, "Цена не может быть пустой"

        try:
            # Clean the value
            sanitized = SecurityValidator.sanitize_input(value.strip())
            # Remove common currency symbols
            cleaned = re.sub(r'[₽$€£¥₴₸]', '', sanitized).strip()
            # Replace comma with dot for decimal
            cleaned = cleaned.replace(',', '.')

            price = float(cleaned)

            if price < min_price:
                return False, None, f"Цена не может быть меньше {min_price}"

            if price > max_price:
                return False, None, f"Цена не может быть больше {max_price}"

            return True, price, ""

        except (ValueError, TypeError):
            return False, None, "Неверный формат цены"

    @staticmethod
    def validate_date(date_str: str,
                     min_date: Optional[datetime] = None,
                     max_date: Optional[datetime] = None) -> Tuple[bool, Optional[datetime], str]:
        """
        Validate date string.

        Args:
            date_str: Date string in format DD.MM.YYYY or YYYY-MM-DD
            min_date: Optional minimum allowed date
            max_date: Optional maximum allowed date

        Returns:
            Tuple of (is_valid, parsed_date, error_message)
        """
        if not date_str:
            return False, None, "Дата не может быть пустой"

        formats = [
            "%d.%m.%Y",
            "%Y-%m-%d",
            "%d/%m/%Y",
            "%Y/%m/%d"
        ]

        parsed_date = None
        for fmt in formats:
            try:
                parsed_date = datetime.strptime(date_str.strip(), fmt)
                break
            except ValueError:
                continue

        if not parsed_date:
            return False, None, "Неверный формат даты. Используйте ДД.ММ.ГГГГ"

        if min_date and parsed_date < min_date:
            return False, None, f"Дата не может быть раньше {min_date.strftime('%d.%m.%Y')}"

        if max_date and parsed_date > max_date:
            return False, None, f"Дата не может быть позже {max_date.strftime('%d.%m.%Y')}"

        return True, parsed_date, ""

    @staticmethod
    def validate_duration(value: str, unit: str = "days") -> Tuple[bool, Optional[int], str]:
        """
        Validate duration value.

        Args:
            value: Duration value as string
            unit: Unit of duration ('days', 'hours', 'minutes')

        Returns:
            Tuple of (is_valid, duration_value, error_message)
        """
        max_values = {
            'days': 365,
            'hours': 8760,  # 365 days
            'minutes': 525600  # 365 days
        }

        if unit not in max_values:
            return False, None, f"Неизвестная единица времени: {unit}"

        is_valid, duration, error = ValidationUtils.validate_numeric_range(
            value,
            min_val=1,
            max_val=max_values[unit],
            field_name="Длительность"
        )

        return is_valid, duration, error

    @staticmethod
    def validate_percentage(value: str) -> Tuple[bool, Optional[float], str]:
        """
        Validate percentage value (0-100).

        Args:
            value: Percentage value as string

        Returns:
            Tuple of (is_valid, percentage, error_message)
        """
        if not value:
            return False, None, "Процент не может быть пустым"

        try:
            sanitized = SecurityValidator.sanitize_input(value.strip())
            # Remove % sign if present
            cleaned = sanitized.rstrip('%').strip()
            percentage = float(cleaned)

            if percentage < 0:
                return False, None, "Процент не может быть отрицательным"

            if percentage > 100:
                return False, None, "Процент не может быть больше 100"

            return True, percentage, ""

        except (ValueError, TypeError):
            return False, None, "Неверный формат процента"

    @staticmethod
    def validate_email(email: str) -> Tuple[bool, str, str]:
        """
        Validate email address.

        Args:
            email: Email address to validate

        Returns:
            Tuple of (is_valid, normalized_email, error_message)
        """
        if not email:
            return False, "", "Email не может быть пустым"

        email = email.strip().lower()

        # Basic email regex
        email_pattern = re.compile(
            r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        )

        if not email_pattern.match(email):
            return False, "", "Неверный формат email"

        if len(email) > 254:  # RFC 5321
            return False, "", "Email слишком длинный"

        return True, email, ""

    @staticmethod
    def validate_phone(phone: str) -> Tuple[bool, str, str]:
        """
        Validate phone number.

        Args:
            phone: Phone number to validate

        Returns:
            Tuple of (is_valid, normalized_phone, error_message)
        """
        if not phone:
            return False, "", "Номер телефона не может быть пустым"

        # Remove all non-digits
        digits_only = re.sub(r'\D', '', phone)

        # Check length (10-15 digits is reasonable for international numbers)
        if len(digits_only) < 10:
            return False, "", "Номер телефона слишком короткий"

        if len(digits_only) > 15:
            return False, "", "Номер телефона слишком длинный"

        # Format as +X XXX XXX XXXX (generic international format)
        if digits_only.startswith('7') and len(digits_only) == 11:
            # Russian number
            formatted = f"+7 {digits_only[1:4]} {digits_only[4:7]} {digits_only[7:]}"
        elif digits_only.startswith('8') and len(digits_only) == 11:
            # Russian number with 8
            formatted = f"+7 {digits_only[1:4]} {digits_only[4:7]} {digits_only[7:]}"
        else:
            # Generic formatting
            formatted = f"+{digits_only}"

        return True, formatted, ""

    @staticmethod
    def validate_file_size(size_bytes: int,
                          max_size_mb: float = 10.0) -> Tuple[bool, str]:
        """
        Validate file size.

        Args:
            size_bytes: File size in bytes
            max_size_mb: Maximum allowed size in megabytes

        Returns:
            Tuple of (is_valid, error_message)
        """
        max_size_bytes = max_size_mb * 1024 * 1024

        if size_bytes <= 0:
            return False, "Неверный размер файла"

        if size_bytes > max_size_bytes:
            return False, f"Файл слишком большой (максимум {max_size_mb} МБ)"

        return True, ""

    @staticmethod
    def validate_list_input(value: str, separator: str = ",",
                           max_items: int = 100) -> Tuple[bool, List[str], str]:
        """
        Validate and parse list input.

        Args:
            value: String containing list items
            separator: Item separator
            max_items: Maximum allowed items

        Returns:
            Tuple of (is_valid, parsed_list, error_message)
        """
        if not value:
            return False, [], "Список не может быть пустым"

        items = [item.strip() for item in value.split(separator)]
        items = [item for item in items if item]  # Remove empty items

        if not items:
            return False, [], "Список не содержит элементов"

        if len(items) > max_items:
            return False, [], f"Слишком много элементов (максимум {max_items})"

        return True, items, ""


# Export convenience functions
validate_telegram_id = ValidationUtils.validate_telegram_id
validate_username = ValidationUtils.validate_username
validate_nickname = ValidationUtils.validate_nickname
validate_promocode = ValidationUtils.validate_promocode
validate_numeric_range = ValidationUtils.validate_numeric_range
validate_price = ValidationUtils.validate_price
validate_date = ValidationUtils.validate_date
validate_duration = ValidationUtils.validate_duration
validate_percentage = ValidationUtils.validate_percentage
validate_email = ValidationUtils.validate_email
validate_phone = ValidationUtils.validate_phone
validate_file_size = ValidationUtils.validate_file_size
validate_list_input = ValidationUtils.validate_list_input