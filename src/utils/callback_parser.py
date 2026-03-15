"""
Safe callback data parsing utilities.

Provides safe methods to parse callback_data from Telegram inline buttons
without raising unhandled exceptions.
"""

import logging
from typing import Optional, List, Tuple, Any

logger = logging.getLogger(__name__)


def safe_split(data: str, delimiter: str = "_", min_parts: int = 1) -> Optional[List[str]]:
    """
    Safely split callback data.

    Args:
        data: The callback data string
        delimiter: The delimiter to split on
        min_parts: Minimum number of parts expected

    Returns:
        List of parts or None if parsing failed
    """
    if not data:
        return None

    try:
        parts = data.split(delimiter)
        if len(parts) < min_parts:
            logger.warning(f"Callback data has insufficient parts: {data[:50]}...")
            return None
        return parts
    except Exception as e:
        logger.error(f"Error splitting callback data: {e}")
        return None


def safe_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    """
    Safely convert value to integer.

    Args:
        value: The value to convert
        default: Default value if conversion fails

    Returns:
        Integer value or default
    """
    if value is None:
        return default

    try:
        return int(value)
    except (ValueError, TypeError) as e:
        logger.warning(f"Failed to convert to int: {value} - {e}")
        return default


def safe_extract_id(data: str, prefix: str) -> Optional[int]:
    """
    Safely extract ID from callback data with prefix.

    Example:
        safe_extract_id("artist_123", "artist_") -> 123
        safe_extract_id("select_artist_456", "select_artist_") -> 456

    Args:
        data: The callback data string
        prefix: The prefix to remove

    Returns:
        Extracted integer ID or None
    """
    if not data or not prefix:
        return None

    try:
        if not data.startswith(prefix):
            logger.warning(f"Callback data doesn't start with expected prefix: {prefix}")
            return None

        id_str = data[len(prefix):]
        return int(id_str)
    except (ValueError, IndexError) as e:
        logger.warning(f"Failed to extract ID from callback: {data[:50]}... - {e}")
        return None


def safe_extract_part(data: str, delimiter: str, index: int, as_int: bool = False) -> Optional[Any]:
    """
    Safely extract a specific part from callback data.

    Example:
        safe_extract_part("action_type_123", "_", 2, as_int=True) -> 123
        safe_extract_part("action_type_value", "_", 2) -> "value"

    Args:
        data: The callback data string
        delimiter: The delimiter to split on
        index: The index of the part to extract
        as_int: Whether to convert to integer

    Returns:
        Extracted value or None
    """
    if not data:
        return None

    try:
        parts = data.split(delimiter)
        if index < 0:
            # Support negative indexing
            if abs(index) > len(parts):
                return None
        elif index >= len(parts):
            logger.warning(f"Index {index} out of range for callback: {data[:50]}...")
            return None

        value = parts[index]

        if as_int:
            return int(value)
        return value
    except (ValueError, IndexError) as e:
        logger.warning(f"Failed to extract part from callback: {data[:50]}... - {e}")
        return None


def parse_callback_with_id(
    data: str,
    expected_prefix: str,
    id_position: int = -1
) -> Tuple[bool, Optional[int]]:
    """
    Parse callback data that ends with an ID.

    Example:
        parse_callback_with_id("artist_select_123", "artist_select_") -> (True, 123)
        parse_callback_with_id("artist_select_abc", "artist_select_") -> (False, None)

    Args:
        data: The callback data string
        expected_prefix: Expected prefix (or partial match)
        id_position: Position of ID in split (-1 for last)

    Returns:
        Tuple of (success, id)
    """
    if not data:
        return False, None

    try:
        # Try to extract by position first
        parts = data.split("_")
        if not parts:
            return False, None

        id_str = parts[id_position]
        entity_id = int(id_str)
        return True, entity_id
    except (ValueError, IndexError) as e:
        logger.debug(f"Failed to parse callback with ID: {data[:50]}... - {e}")
        return False, None


def validate_callback_format(
    data: str,
    pattern_parts: List[str],
    strict: bool = False
) -> bool:
    """
    Validate callback data matches expected format.

    Example:
        validate_callback_format("artist_select_123", ["artist", "select", "*"]) -> True
        "*" matches any value

    Args:
        data: The callback data string
        pattern_parts: Expected parts (* for wildcard)
        strict: If True, exact number of parts required

    Returns:
        True if valid
    """
    if not data:
        return False

    try:
        parts = data.split("_")

        if strict and len(parts) != len(pattern_parts):
            return False

        if len(parts) < len(pattern_parts):
            return False

        for i, expected in enumerate(pattern_parts):
            if expected == "*":
                continue
            if parts[i] != expected:
                return False

        return True
    except Exception:
        return False
