#!/usr/bin/env python3
"""
File Validator Module
Validates uploaded files by checking magic bytes (file signatures)
to prevent malicious file uploads with fake extensions.

Security: Validates actual file content, not just metadata from Telegram.
"""

import logging
import re
from typing import Optional, Tuple, Dict, Any, List
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class FileType(Enum):
    """Supported file types"""
    MP3 = "mp3"
    WAV = "wav"
    FLAC = "flac"
    OGG = "ogg"
    M4A = "m4a"
    AAC = "aac"
    UNKNOWN = "unknown"


@dataclass
class FileValidationResult:
    """Result of file validation"""
    is_valid: bool
    detected_type: FileType
    mime_type: str
    error_message: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


# Magic bytes signatures for audio files
# Format: (offset, magic_bytes, file_type, mime_type)
AUDIO_SIGNATURES = [
    # MP3 - ID3v2 tag
    (0, b'ID3', FileType.MP3, 'audio/mpeg'),
    # MP3 - Frame sync (MPEG Audio Layer 3)
    (0, b'\xff\xfb', FileType.MP3, 'audio/mpeg'),
    (0, b'\xff\xfa', FileType.MP3, 'audio/mpeg'),
    (0, b'\xff\xf3', FileType.MP3, 'audio/mpeg'),
    (0, b'\xff\xf2', FileType.MP3, 'audio/mpeg'),
    # WAV - RIFF....WAVE
    (0, b'RIFF', FileType.WAV, 'audio/wav'),
    # FLAC
    (0, b'fLaC', FileType.FLAC, 'audio/flac'),
    # OGG Vorbis
    (0, b'OggS', FileType.OGG, 'audio/ogg'),
    # M4A/AAC - ftyp atom
    (4, b'ftyp', FileType.M4A, 'audio/mp4'),
    # AAC ADTS
    (0, b'\xff\xf1', FileType.AAC, 'audio/aac'),
    (0, b'\xff\xf9', FileType.AAC, 'audio/aac'),
]

# Dangerous file signatures to block
DANGEROUS_SIGNATURES = [
    # Executables
    (0, b'MZ', 'Windows executable (PE)'),
    (0, b'\x7fELF', 'Linux executable (ELF)'),
    (0, b'\xca\xfe\xba\xbe', 'macOS executable (Mach-O)'),
    (0, b'\xfe\xed\xfa\xce', 'macOS executable (Mach-O 32-bit)'),
    (0, b'\xfe\xed\xfa\xcf', 'macOS executable (Mach-O 64-bit)'),
    # Scripts
    (0, b'#!/', 'Shell script'),
    (0, b'#!', 'Script'),
    # Archives (may contain malware)
    (0, b'PK\x03\x04', 'ZIP archive'),
    (0, b'PK\x05\x06', 'ZIP archive (empty)'),
    (0, b'\x1f\x8b', 'GZIP archive'),
    (0, b'BZ', 'BZIP archive'),
    (0, b'\x52\x61\x72\x21', 'RAR archive'),
    (0, b'7z\xbc\xaf', '7-Zip archive'),
    # Documents with macros
    (0, b'\xd0\xcf\x11\xe0', 'Microsoft Office (OLE)'),
    # PDF
    (0, b'%PDF', 'PDF document'),
    # HTML/XML
    (0, b'<!DOCTYPE', 'HTML document'),
    (0, b'<html', 'HTML document'),
    (0, b'<?xml', 'XML document'),
    (0, b'<script', 'JavaScript'),
]

# Maximum file sizes
MAX_FILE_SIZES = {
    FileType.MP3: 50 * 1024 * 1024,   # 50 MB
    FileType.WAV: 100 * 1024 * 1024,  # 100 MB
    FileType.FLAC: 100 * 1024 * 1024, # 100 MB
    FileType.OGG: 50 * 1024 * 1024,   # 50 MB
    FileType.M4A: 50 * 1024 * 1024,   # 50 MB
    FileType.AAC: 50 * 1024 * 1024,   # 50 MB
}

DEFAULT_MAX_SIZE = 50 * 1024 * 1024  # 50 MB


class FileValidator:
    """
    Validates files by checking magic bytes and content.

    Security features:
    - Magic byte validation (not just extension)
    - Dangerous file detection
    - Size limits
    - MIME type verification
    """

    def __init__(
        self,
        allowed_types: list[FileType] = None,
        max_size: int = None,
        block_dangerous: bool = True
    ):
        """
        Initialize validator.

        Args:
            allowed_types: List of allowed file types (default: [MP3])
            max_size: Maximum file size in bytes (default: 50MB)
            block_dangerous: Block dangerous file types (default: True)
        """
        self.allowed_types = allowed_types or [FileType.MP3]
        self.max_size = max_size or DEFAULT_MAX_SIZE
        self.block_dangerous = block_dangerous

    def detect_file_type(self, content: bytes) -> Tuple[FileType, str]:
        """
        Detect file type by magic bytes.

        Args:
            content: File content (at least first 32 bytes)

        Returns:
            Tuple of (FileType, mime_type)
        """
        if len(content) < 12:
            return FileType.UNKNOWN, 'application/octet-stream'

        # Check audio signatures
        for offset, magic, file_type, mime_type in AUDIO_SIGNATURES:
            if len(content) > offset + len(magic):
                if content[offset:offset + len(magic)] == magic:
                    # Additional check for WAV: verify WAVE marker
                    if file_type == FileType.WAV:
                        if len(content) >= 12 and content[8:12] == b'WAVE':
                            return file_type, mime_type
                    else:
                        return file_type, mime_type

        return FileType.UNKNOWN, 'application/octet-stream'

    def is_dangerous_file(self, content: bytes) -> Tuple[bool, Optional[str]]:
        """
        Check if file contains dangerous signatures.

        Args:
            content: File content (first 32 bytes minimum)

        Returns:
            Tuple of (is_dangerous, description)
        """
        if not self.block_dangerous:
            return False, None

        for offset, magic, description in DANGEROUS_SIGNATURES:
            if len(content) > offset + len(magic):
                if content[offset:offset + len(magic)] == magic:
                    logger.warning(f"Dangerous file detected: {description}")
                    return True, description

        return False, None

    def validate_content(
        self,
        content: bytes,
        filename: Optional[str] = None,
        claimed_mime: Optional[str] = None
    ) -> FileValidationResult:
        """
        Validate file content.

        Args:
            content: File content
            filename: Original filename (optional)
            claimed_mime: MIME type claimed by client (optional)

        Returns:
            FileValidationResult with validation details
        """
        # Check size
        if len(content) > self.max_size:
            return FileValidationResult(
                is_valid=False,
                detected_type=FileType.UNKNOWN,
                mime_type='',
                error_message=f"File too large: {len(content)} bytes (max: {self.max_size})"
            )

        # Check for dangerous files
        is_dangerous, danger_desc = self.is_dangerous_file(content)
        if is_dangerous:
            return FileValidationResult(
                is_valid=False,
                detected_type=FileType.UNKNOWN,
                mime_type='',
                error_message=f"Dangerous file type blocked: {danger_desc}",
                details={'dangerous_type': danger_desc}
            )

        # Detect actual file type
        detected_type, detected_mime = self.detect_file_type(content)

        # Check if type is allowed
        if detected_type not in self.allowed_types:
            allowed_names = [t.value for t in self.allowed_types]
            return FileValidationResult(
                is_valid=False,
                detected_type=detected_type,
                mime_type=detected_mime,
                error_message=f"File type '{detected_type.value}' not allowed. Allowed: {allowed_names}",
                details={
                    'detected': detected_type.value,
                    'allowed': allowed_names
                }
            )

        # Check for MIME type mismatch (warning only, not blocking)
        mime_mismatch = False
        if claimed_mime and claimed_mime != detected_mime:
            logger.warning(
                f"MIME type mismatch: claimed={claimed_mime}, detected={detected_mime}"
            )
            mime_mismatch = True

        # Check extension mismatch (warning only)
        ext_mismatch = False
        if filename:
            ext = filename.lower().split('.')[-1] if '.' in filename else ''
            expected_ext = detected_type.value
            if ext != expected_ext:
                logger.warning(
                    f"Extension mismatch: file={ext}, detected={expected_ext}"
                )
                ext_mismatch = True

        return FileValidationResult(
            is_valid=True,
            detected_type=detected_type,
            mime_type=detected_mime,
            details={
                'size': len(content),
                'mime_mismatch': mime_mismatch,
                'extension_mismatch': ext_mismatch,
                'filename': filename
            }
        )

    async def validate_telegram_file(
        self,
        bot,
        file_id: str,
        filename: Optional[str] = None,
        claimed_mime: Optional[str] = None,
        file_size: Optional[int] = None
    ) -> FileValidationResult:
        """
        Validate a file from Telegram by downloading and checking content.

        Args:
            bot: Telegram bot instance
            file_id: Telegram file_id
            filename: Original filename
            claimed_mime: MIME type from Telegram
            file_size: File size from Telegram

        Returns:
            FileValidationResult
        """
        try:
            # Quick size check before downloading
            if file_size and file_size > self.max_size:
                return FileValidationResult(
                    is_valid=False,
                    detected_type=FileType.UNKNOWN,
                    mime_type='',
                    error_message=f"File too large: {file_size} bytes (max: {self.max_size})"
                )

            # Get file info from Telegram
            file = await bot.get_file(file_id)

            # Download only first 32KB for validation (magic bytes are at the start)
            # This saves bandwidth for large files
            from io import BytesIO
            buffer = BytesIO()

            # Download file
            await bot.download_file(file.file_path, buffer)
            content = buffer.getvalue()

            # For large files, we only need the header for validation
            # But we downloaded the full file, so we validate with full content
            return self.validate_content(content, filename, claimed_mime)

        except Exception as e:
            logger.error(f"Error validating Telegram file: {e}")
            return FileValidationResult(
                is_valid=False,
                detected_type=FileType.UNKNOWN,
                mime_type='',
                error_message=f"Validation error: {str(e)}"
            )


# Pre-configured validators
mp3_validator = FileValidator(
    allowed_types=[FileType.MP3],
    max_size=50 * 1024 * 1024,
    block_dangerous=True
)

audio_validator = FileValidator(
    allowed_types=[FileType.MP3, FileType.WAV, FileType.FLAC, FileType.OGG, FileType.M4A],
    max_size=100 * 1024 * 1024,
    block_dangerous=True
)


async def validate_mp3_file(
    bot,
    file_id: str,
    filename: Optional[str] = None,
    claimed_mime: Optional[str] = None,
    file_size: Optional[int] = None
) -> FileValidationResult:
    """
    Convenience function to validate MP3 files.

    Args:
        bot: Telegram bot instance
        file_id: Telegram file_id
        filename: Original filename
        claimed_mime: MIME type from Telegram
        file_size: File size from Telegram

    Returns:
        FileValidationResult
    """
    return await mp3_validator.validate_telegram_file(
        bot, file_id, filename, claimed_mime, file_size
    )


def quick_validate_mp3(content_header: bytes) -> bool:
    """
    Quick validation using only file header (first 32 bytes).
    Useful for quick checks without downloading entire file.

    Args:
        content_header: First 32 bytes of file content

    Returns:
        True if file appears to be MP3
    """
    if len(content_header) < 3:
        return False

    # Check for ID3 tag
    if content_header[:3] == b'ID3':
        return True

    # Check for MP3 frame sync
    if content_header[:2] in (b'\xff\xfb', b'\xff\xfa', b'\xff\xf3', b'\xff\xf2'):
        return True

    return False


# ============================================================================
# FILE NAME VALIDATION
# ============================================================================

@dataclass
class FileNameValidationResult:
    """Result of file name validation"""
    is_valid: bool
    errors: List[str]  # List of error keys: 'missing_bpm', 'missing_mention', 'missing_name'
    extracted_bpm: Optional[int] = None
    extracted_mentions: List[str] = None
    extracted_name: Optional[str] = None
    extracted_key: Optional[str] = None  # Musical key/tonality (e.g., "Am", "C#m", "F Major")

    def __post_init__(self):
        if self.extracted_mentions is None:
            self.extracted_mentions = []


def validate_file_name(filename: str) -> FileNameValidationResult:
    """
    Validate file name format for beat uploads.

    Required format: name BPM @nickname [x @nickname]
    Examples:
        - Midnight Vibes 140bpm @producer.mp3
        - Dark Trap 128 bpm @prod1 x @prod2.mp3

    Args:
        filename: The file name to validate (with or without .mp3 extension)

    Returns:
        FileNameValidationResult with validation details
    """
    errors = []
    extracted_bpm = None
    extracted_mentions = []
    extracted_name = None

    # Remove .mp3 extension if present (case insensitive)
    name_without_ext = filename
    if filename.lower().endswith('.mp3'):
        name_without_ext = filename[:-4]

    # Normalize: remove extra spaces
    name_clean = ' '.join(name_without_ext.split())

    # 1. Check for BPM pattern (case insensitive)
    # Matches: 140bpm, 140 bpm, 140BPM, 140 BPM, or just 140 (2-3 digits)
    # First try with "bpm" suffix
    bpm_with_suffix = r'(\d{2,3})\s*bpm'
    bpm_match = re.search(bpm_with_suffix, name_clean, re.IGNORECASE)

    if bpm_match:
        extracted_bpm = int(bpm_match.group(1))
    else:
        # Try standalone 2-3 digit number (typical BPM range: 60-250)
        # Use word boundaries to avoid matching parts of longer numbers
        bpm_standalone = r'(?<!\d)(\d{2,3})(?!\d)'
        standalone_matches = re.findall(bpm_standalone, name_clean)

        # Filter to reasonable BPM range (60-250)
        valid_bpms = [int(m) for m in standalone_matches if 60 <= int(m) <= 250]

        if valid_bpms:
            # Take the first valid BPM found
            extracted_bpm = valid_bpms[0]
        else:
            errors.append('missing_bpm')

    # 2. Check for @ mentions
    # Matches: @nickname (alphanumeric and underscores)
    mention_pattern = r'@([a-zA-Z0-9_]+)'
    mentions = re.findall(mention_pattern, name_clean)

    if mentions:
        extracted_mentions = mentions
    else:
        errors.append('missing_mention')

    # 2.1. Check for collaborators without @ (e.g., "x whydah" instead of "x @whydah")
    # Pattern: "x" followed by a word that is NOT preceded by @
    # This catches cases like "@producer x someone" where "someone" should have @
    collab_without_at_pattern = r'\bx\s+(?!@)([a-zA-Z][a-zA-Z0-9_]*)\b'
    collab_without_at = re.findall(collab_without_at_pattern, name_clean, re.IGNORECASE)

    if collab_without_at:
        # Found collaborator names without @ - this is an error
        if 'missing_mention' not in errors:
            errors.append('missing_mention')
        logger.debug(f"Found collaborators without @: {collab_without_at}")

    # 2.5. Extract musical key/tonality (optional, not required)
    # Matches: Am, A#m, Bbmin, C Major, Dsharp minor, E flat maj, F#, Gb, etc.
    # Pattern: Note (A-G) + optional accidental (#/b/sharp/flat) + optional mode (min/minor/m/maj/major)
    # IMPORTANT: Must NOT be preceded by @ (to avoid matching @Am as key)
    key_pattern = r'(?<!@)\b([A-G])\s*(?:(#|b|sharp|flat))?\s*(min(?:or)?|maj(?:or)?|m(?![a-z]))?\b'
    key_match = re.search(key_pattern, name_clean, re.IGNORECASE)
    extracted_key = None
    if key_match:
        note = key_match.group(1).upper()
        accidental = key_match.group(2)
        mode = key_match.group(3)

        # Only consider it a valid key if it has accidental OR mode specified
        # (to avoid false positives like single letters A, B, C, etc.)
        if accidental or mode:
            # Build key string
            if accidental:
                if accidental.lower() in ('#', 'sharp'):
                    note += '#'
                elif accidental.lower() in ('b', 'flat'):
                    note += 'b'

            if mode:
                mode_lower = mode.lower()
                if mode_lower in ('min', 'minor', 'm'):
                    note += 'm'
                elif mode_lower in ('maj', 'major'):
                    note += ' Major'

            extracted_key = note

    # 3. Check for beat name (text before BPM and mentions)
    # Remove BPM and mentions to see what's left
    temp_name = name_clean

    # Remove BPM pattern (with suffix first, then standalone numbers in BPM range)
    temp_name = re.sub(bpm_with_suffix, '', temp_name, flags=re.IGNORECASE)
    # Remove standalone BPM numbers (60-250 range)
    if extracted_bpm:
        temp_name = re.sub(rf'(?<!\d){extracted_bpm}(?!\d)', '', temp_name)

    # Remove musical key/tonality pattern
    temp_name = re.sub(key_pattern, '', temp_name, flags=re.IGNORECASE)

    # Remove @ mentions
    temp_name = re.sub(r'@[a-zA-Z0-9_]+', '', temp_name)

    # Clean up multiple spaces first
    temp_name = ' '.join(temp_name.split())

    # Remove 'x' separator for collabs (standalone x between/around producers)
    # Repeat until no more changes (handles multiple x in a row)
    prev_name = None
    while prev_name != temp_name:
        prev_name = temp_name
        temp_name = re.sub(r'\s+x\s+', ' ', temp_name, flags=re.IGNORECASE)  # " x "
        temp_name = re.sub(r'\s+x$', '', temp_name, flags=re.IGNORECASE)     # trailing " x"
        temp_name = re.sub(r'^x\s+', '', temp_name, flags=re.IGNORECASE)     # leading "x "
        temp_name = temp_name.strip()

    # Final clean up
    temp_name = ' '.join(temp_name.split()).strip()

    if temp_name:
        extracted_name = temp_name
    else:
        errors.append('missing_name')

    is_valid = len(errors) == 0

    if not is_valid:
        logger.debug(
            f"File name validation failed: {filename} | "
            f"errors={errors}, bpm={extracted_bpm}, mentions={extracted_mentions}, name={extracted_name}, key={extracted_key}"
        )

    return FileNameValidationResult(
        is_valid=is_valid,
        errors=errors,
        extracted_bpm=extracted_bpm,
        extracted_mentions=extracted_mentions,
        extracted_name=extracted_name,
        extracted_key=extracted_key
    )
