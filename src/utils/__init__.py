"""
Utility modules for the Telegram bot.
"""

from .file_validator import (
    FileValidator,
    FileType,
    FileValidationResult,
    FileNameValidationResult,
    mp3_validator,
    audio_validator,
    validate_mp3_file,
    quick_validate_mp3,
    validate_file_name
)

from .cache_utils import (
    clear_user_cache,
    invalidate_user_data,
    get_cached_user_data
)

from .error_utils import (
    with_error_handling,
    handle_handler_error,
    handler_error_context,
    is_benign_error,
    HandlerErrorContext
)

from .callback_parser import (
    safe_split,
    safe_int,
    safe_extract_id,
    safe_extract_part,
    parse_callback_with_id,
    validate_callback_format
)

__all__ = [
    # File validation
    'FileValidator',
    'FileType',
    'FileValidationResult',
    'FileNameValidationResult',
    'mp3_validator',
    'audio_validator',
    'validate_mp3_file',
    'quick_validate_mp3',
    'validate_file_name',
    # Cache utilities
    'clear_user_cache',
    'invalidate_user_data',
    'get_cached_user_data',
    # Error utilities
    'with_error_handling',
    'handle_handler_error',
    'handler_error_context',
    'is_benign_error',
    'HandlerErrorContext',
    # Callback parsing
    'safe_split',
    'safe_int',
    'safe_extract_id',
    'safe_extract_part',
    'parse_callback_with_id',
    'validate_callback_format',
]
