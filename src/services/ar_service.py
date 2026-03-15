#!/usr/bin/env python3
"""
A&R Beat Packs Service
Handles beat/loop pack management, file parsing, and delivery
"""

import re
import logging
import asyncio
from typing import Optional, List, Dict, Any, Tuple
from io import BytesIO

from aiogram import Bot
from aiogram.types import BufferedInputFile

from database_postgresql_pgbouncer import get_database

logger = logging.getLogger(__name__)


def parse_beat_filename(filename: str) -> Dict[str, Any]:
    """
    Parse beat filename to extract name and BPM.

    Examples:
    - "Mental 140bpm.mp3" → {"name": "Mental", "bpm": 140, "extension": "mp3"}
    - "Smooth Vibes 128 BPM.wav" → {"name": "Smooth Vibes", "bpm": 128, "extension": "wav"}
    - "Night_Drive_145bpm_tagged.mp3" → {"name": "Night Drive", "bpm": 145, "extension": "mp3"}

    Args:
        filename: Original filename

    Returns:
        Dict with parsed name, bpm, and extension
    """
    # Extract extension
    ext_match = re.search(r'\.([a-zA-Z0-9]+)$', filename)
    extension = ext_match.group(1).lower() if ext_match else None

    # Remove extension for parsing
    name = re.sub(r'\.[a-zA-Z0-9]+$', '', filename)

    # Try to find BPM patterns
    bpm = None
    bpm_match = None

    # Pattern 1: "140bpm", "140 bpm", "140BPM"
    bpm_match = re.search(r'[\s_\-]?(\d{2,3})\s*bpm', name, re.IGNORECASE)

    if not bpm_match:
        # Pattern 2: "_140_" or "-140-" in the middle
        bpm_match = re.search(r'[\s_\-](\d{2,3})[\s_\-]', name)

    if not bpm_match:
        # Pattern 3: Numbers 60-200 at the end
        bpm_match = re.search(r'[\s_\-](\d{2,3})$', name)
        if bpm_match:
            potential_bpm = int(bpm_match.group(1))
            if not (60 <= potential_bpm <= 200):
                bpm_match = None

    if bpm_match:
        bpm = int(bpm_match.group(1))
        # Validate BPM range
        if not (60 <= bpm <= 200):
            bpm = None
            bpm_match = None

    # Extract beat name (everything before BPM)
    if bpm_match:
        beat_name = name[:bpm_match.start()].strip()
    else:
        beat_name = name

    # Clean up the name
    beat_name = re.sub(r'[\s_\-]+$', '', beat_name)  # Remove trailing separators
    beat_name = re.sub(r'_', ' ', beat_name)  # Replace underscores with spaces
    beat_name = re.sub(r'-', ' ', beat_name)  # Replace hyphens with spaces
    beat_name = re.sub(r'\s+', ' ', beat_name)  # Normalize spaces
    beat_name = beat_name.strip()

    # Remove common suffixes like "tagged", "prod", etc.
    beat_name = re.sub(r'\s*(tagged|prod|produced|by|x|feat).*$', '', beat_name, flags=re.IGNORECASE)
    beat_name = beat_name.strip()

    return {
        "name": beat_name or "Unknown",
        "bpm": bpm,
        "extension": extension
    }


def format_output_filename(beat_name: str, bpm: Optional[int], nickname: str, producer_tag: str = "@22jc") -> str:
    """
    Format the output filename for sending to user.

    Template: *Name Of Beat* *BPM @22jc x @nickname

    Args:
        beat_name: Parsed beat name
        bpm: BPM value (can be None)
        nickname: User's nickname (without @)
        producer_tag: Producer tag (default @22jc)

    Returns:
        Formatted filename without extension
    """
    # Clean nickname (remove @ if present)
    nickname = nickname.lstrip('@')

    if bpm:
        return f"{beat_name} {bpm}BPM {producer_tag} x @{nickname}"
    else:
        return f"{beat_name} {producer_tag} x @{nickname}"


class ARService:
    """Service for A&R Beat Packs operations"""

    def __init__(self):
        self.db = None

    async def _get_db(self):
        """Get database connection"""
        if self.db is None:
            self.db = await get_database()
        return self.db

    # ==================== Sections ====================

    async def get_sections(self, content_type: str = 'beats') -> List[Dict]:
        """Get all active sections for content type"""
        db = await self._get_db()
        rows = await db.fetch("""
            SELECT id, name, description, sort_order
            FROM ar_sections
            WHERE content_type = $1 AND is_active = true
            ORDER BY sort_order
        """, content_type)
        return [dict(r) for r in rows]

    async def get_section(self, section_id: int) -> Optional[Dict]:
        """Get section by ID"""
        db = await self._get_db()
        row = await db.fetchrow("""
            SELECT id, name, description, content_type, sort_order
            FROM ar_sections
            WHERE id = $1
        """, section_id)
        return dict(row) if row else None

    # ==================== Categories ====================

    async def get_categories(self, section_id: int) -> List[Dict]:
        """Get all active categories for a section"""
        db = await self._get_db()
        rows = await db.fetch("""
            SELECT id, name, description, sort_order
            FROM ar_categories
            WHERE section_id = $1 AND is_active = true
            ORDER BY sort_order
        """, section_id)
        return [dict(r) for r in rows]

    async def get_category(self, category_id: int) -> Optional[Dict]:
        """Get category by ID with section info"""
        db = await self._get_db()
        row = await db.fetchrow("""
            SELECT c.id, c.name, c.description, c.section_id, s.name as section_name, s.content_type
            FROM ar_categories c
            JOIN ar_sections s ON c.section_id = s.id
            WHERE c.id = $1
        """, category_id)
        return dict(row) if row else None

    # ==================== Packs ====================

    async def get_packs(self, category_id: int) -> List[Dict]:
        """Get all active packs for a category"""
        db = await self._get_db()
        rows = await db.fetch("""
            SELECT p.id, p.name, p.release_date,
                   (SELECT COUNT(*) FROM ar_pack_files WHERE pack_id = p.id) as files_count
            FROM ar_packs p
            WHERE p.category_id = $1 AND p.is_active = true
            ORDER BY p.release_date DESC, p.created_at DESC
        """, category_id)
        return [dict(r) for r in rows]

    async def get_pack(self, pack_id: int) -> Optional[Dict]:
        """Get pack by ID with full info"""
        db = await self._get_db()
        row = await db.fetchrow("""
            SELECT p.id, p.name, p.release_date, p.category_id,
                   c.name as category_name, s.name as section_name, s.content_type,
                   (SELECT COUNT(*) FROM ar_pack_files WHERE pack_id = p.id) as files_count
            FROM ar_packs p
            JOIN ar_categories c ON p.category_id = c.id
            JOIN ar_sections s ON c.section_id = s.id
            WHERE p.id = $1
        """, pack_id)
        return dict(row) if row else None

    async def create_pack(self, category_id: int, name: str, created_by: int) -> int:
        """Create a new pack"""
        db = await self._get_db()
        pack_id = await db.fetchval("""
            INSERT INTO ar_packs (category_id, name, release_date, created_by)
            VALUES ($1, $2, CURRENT_DATE, $3)
            RETURNING id
        """, category_id, name, created_by)
        return pack_id

    async def delete_pack(self, pack_id: int) -> bool:
        """Delete a pack and all related records (files, downloads)"""
        db = await self._get_db()

        # Delete related downloads first (foreign key constraint)
        await db.execute("""
            DELETE FROM ar_downloads WHERE pack_id = $1
        """, pack_id)

        # Delete pack files
        await db.execute("""
            DELETE FROM ar_pack_files WHERE pack_id = $1
        """, pack_id)

        # Delete the pack itself
        result = await db.execute("""
            DELETE FROM ar_packs WHERE id = $1
        """, pack_id)
        return 'DELETE 1' in result

    # ==================== Pack Files ====================

    async def get_pack_files(self, pack_id: int) -> List[Dict]:
        """Get all files in a pack"""
        db = await self._get_db()
        rows = await db.fetch("""
            SELECT id, file_id, original_name, parsed_name, bpm, file_extension, sort_order
            FROM ar_pack_files
            WHERE pack_id = $1
            ORDER BY sort_order
        """, pack_id)
        return [dict(r) for r in rows]

    async def add_pack_file(
        self,
        pack_id: int,
        file_id: str,
        original_name: str,
        parsed_name: str,
        bpm: Optional[int],
        file_extension: str
    ) -> int:
        """Add a file to a pack"""
        db = await self._get_db()

        # Get next sort order
        max_order = await db.fetchval("""
            SELECT COALESCE(MAX(sort_order), 0) FROM ar_pack_files WHERE pack_id = $1
        """, pack_id)

        file_record_id = await db.fetchval("""
            INSERT INTO ar_pack_files (pack_id, file_id, original_name, parsed_name, bpm, file_extension, sort_order)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id
        """, pack_id, file_id, original_name, parsed_name, bpm, file_extension, max_order + 1)

        return file_record_id

    async def update_pack_file(self, file_record_id: int, parsed_name: str, bpm: Optional[int]) -> bool:
        """Update a pack file's parsed name and BPM"""
        db = await self._get_db()
        result = await db.execute("""
            UPDATE ar_pack_files
            SET parsed_name = $1, bpm = $2
            WHERE id = $3
        """, parsed_name, bpm, file_record_id)
        return 'UPDATE 1' in result

    async def delete_pack_file(self, file_record_id: int) -> bool:
        """Delete a file from a pack"""
        db = await self._get_db()
        result = await db.execute("""
            DELETE FROM ar_pack_files WHERE id = $1
        """, file_record_id)
        return 'DELETE 1' in result

    # ==================== Downloads ====================

    async def record_download(self, user_id: int, pack_id: int, nickname: str, files_count: int):
        """Record a download in history"""
        db = await self._get_db()
        await db.execute("""
            INSERT INTO ar_downloads (user_id, pack_id, nickname, files_count)
            VALUES ($1, $2, $3, $4)
        """, user_id, pack_id, nickname, files_count)

    async def get_user_downloads(self, user_id: int, limit: int = 10) -> List[Dict]:
        """Get user's download history"""
        db = await self._get_db()
        rows = await db.fetch("""
            SELECT d.id, d.nickname, d.files_count, d.downloaded_at,
                   p.name as pack_name, c.name as category_name
            FROM ar_downloads d
            JOIN ar_packs p ON d.pack_id = p.id
            JOIN ar_categories c ON p.category_id = c.id
            WHERE d.user_id = $1
            ORDER BY d.downloaded_at DESC
            LIMIT $2
        """, user_id, limit)
        return [dict(r) for r in rows]

    # ==================== File Delivery ====================

    async def send_pack_to_user(
        self,
        bot: Bot,
        user_id: int,
        telegram_id: int,
        pack_id: int,
        nickname: str,
        producer_tag: str = "@22jc"
    ) -> Tuple[bool, int, str]:
        """
        Download pack files from Telegram, rename them, and send to user.

        Args:
            bot: Telegram bot instance
            user_id: Database user ID
            telegram_id: Telegram user ID
            pack_id: Pack ID to send
            nickname: User's nickname for filename
            producer_tag: Producer tag (default @22jc)

        Returns:
            Tuple of (success, files_sent_count, error_message)
        """
        try:
            files = await self.get_pack_files(pack_id)

            if not files:
                return False, 0, "Pack is empty"

            sent_count = 0

            for file in files:
                try:
                    # Format the new filename
                    new_filename = format_output_filename(
                        file['parsed_name'],
                        file['bpm'],
                        nickname,
                        producer_tag
                    )

                    # Add extension
                    if file['file_extension']:
                        new_filename = f"{new_filename}.{file['file_extension']}"

                    logger.info(f"📤 Sending file with name: {new_filename}")
                    logger.info(f"📤 Parsed name: {file['parsed_name']}, BPM: {file['bpm']}, Nickname: {nickname}")

                    # Download file from Telegram
                    file_info = await bot.get_file(file['file_id'])
                    file_bytes = await bot.download_file(file_info.file_path)

                    # Read bytes
                    content = file_bytes.read() if hasattr(file_bytes, 'read') else file_bytes

                    # Send with new filename
                    input_file = BufferedInputFile(content, filename=new_filename)

                    # Determine send method based on extension
                    ext = file['file_extension'].lower() if file['file_extension'] else ''

                    if ext in ['mp3', 'wav', 'flac', 'm4a', 'ogg']:
                        # Format title: "Name Of Beat BPM" or just "Name Of Beat"
                        if file['bpm']:
                            audio_title = f"{file['parsed_name']} {file['bpm']}BPM"
                        else:
                            audio_title = file['parsed_name']

                        # Format performer: "@22jc x @nickname"
                        clean_nickname = nickname.lstrip('@')
                        audio_performer = f"{producer_tag} x @{clean_nickname}"

                        await bot.send_audio(
                            chat_id=telegram_id,
                            audio=input_file,
                            title=audio_title,
                            performer=audio_performer
                        )
                    else:
                        await bot.send_document(
                            chat_id=telegram_id,
                            document=input_file
                        )

                    sent_count += 1

                    # Anti-flood delay
                    if sent_count < len(files):
                        await asyncio.sleep(0.5)

                except Exception as e:
                    logger.error(f"Error sending file {file['id']}: {e}")
                    continue

            # Record download
            if sent_count > 0:
                await self.record_download(user_id, pack_id, nickname, sent_count)

            return True, sent_count, ""

        except Exception as e:
            logger.error(f"Error sending pack {pack_id} to user {telegram_id}: {e}")
            return False, 0, str(e)

    # ==================== Statistics ====================

    async def get_pack_stats(self, pack_id: int) -> Dict:
        """Get statistics for a pack"""
        db = await self._get_db()

        downloads = await db.fetchval("""
            SELECT COUNT(*) FROM ar_downloads WHERE pack_id = $1
        """, pack_id)

        unique_users = await db.fetchval("""
            SELECT COUNT(DISTINCT user_id) FROM ar_downloads WHERE pack_id = $1
        """, pack_id)

        return {
            "total_downloads": downloads,
            "unique_users": unique_users
        }

    async def get_global_stats(self) -> Dict:
        """Get global A&R statistics"""
        db = await self._get_db()

        total_packs = await db.fetchval("SELECT COUNT(*) FROM ar_packs WHERE is_active = true")
        total_files = await db.fetchval("SELECT COUNT(*) FROM ar_pack_files")
        total_downloads = await db.fetchval("SELECT COUNT(*) FROM ar_downloads")

        return {
            "total_packs": total_packs,
            "total_files": total_files,
            "total_downloads": total_downloads
        }


# Singleton instance
_ar_service: Optional[ARService] = None


def get_ar_service() -> ARService:
    """Get ARService singleton instance"""
    global _ar_service
    if _ar_service is None:
        _ar_service = ARService()
    return _ar_service
