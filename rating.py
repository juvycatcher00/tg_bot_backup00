#!/usr/bin/env python3
"""
Artist/Producer Rating System with Exponential Decay and Diversity Bonus
Calculates difficulty ratings based on submission competition with time decay
"""

import math
import asyncio
from datetime import datetime
from typing import Optional, Tuple, Dict
from database_init import get_database
from logger import get_logger

logger = get_logger("rating")

# Rating configuration
RATING_CONFIG = {
    'LAMBDA': 0.15,           # Decay coefficient (0.1-0.3)
                              # 0.1 = slow decay, 0.3 = fast decay

    'DIVERSITY_WEIGHT': 0.3,  # Diversity bonus weight (0-1)
                              # 0 = no bonus, 1 = maximum bonus

    'TIMEZONE_OFFSET': 3      # Moscow timezone (+3)
}

# CONCURRENCY FIX #14: Added asyncio.Lock for thread-safe cache access
# MEMORY FIX #15: Added max size eviction policy to prevent unbounded growth
# RACE CONDITION FIX #17: Added per-key locks to prevent concurrent calculations
# RACE CONDITION FIX #13: Fixed lock cleanup race with reference counting
# Rating cache to avoid recalculating frequently
_rating_cache = {}
_cache_ttl = 300  # 5 minutes
_cache_max_size = 500  # Maximum number of cached ratings
_cache_lock = asyncio.Lock()  # Thread-safe access to _rating_cache
_calculation_locks = {}  # Per-key locks: {key: (lock, ref_count)}
_calculation_locks_lock = asyncio.Lock()  # Lock for managing per-key locks


class _LockContext:
    """
    RACE CONDITION FIX #13: Context manager for safe lock acquisition with reference counting.
    Ensures locks are not cleaned up while in use.
    """
    def __init__(self, cache_key: str):
        self.cache_key = cache_key
        self.lock = None

    async def __aenter__(self):
        async with _calculation_locks_lock:
            if self.cache_key not in _calculation_locks:
                _calculation_locks[self.cache_key] = (asyncio.Lock(), 0)
            lock, ref_count = _calculation_locks[self.cache_key]
            _calculation_locks[self.cache_key] = (lock, ref_count + 1)
            self.lock = lock
        await self.lock.acquire()
        return self.lock

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        self.lock.release()
        async with _calculation_locks_lock:
            if self.cache_key in _calculation_locks:
                lock, ref_count = _calculation_locks[self.cache_key]
                _calculation_locks[self.cache_key] = (lock, ref_count - 1)
        return False


def _get_calculation_lock(cache_key: str) -> _LockContext:
    """
    RACE CONDITION FIX #13: Get a lock context for a specific cache key.
    Returns a context manager that handles reference counting.
    """
    return _LockContext(cache_key)


async def _cleanup_calculation_locks():
    """
    RACE CONDITION FIX #13: Remove unused calculation locks to prevent memory leaks.
    Only removes locks with zero reference count that are not locked.
    """
    async with _calculation_locks_lock:
        keys_to_remove = []
        for key, (lock, ref_count) in _calculation_locks.items():
            # Only remove if ref_count is 0, not in cache, and not locked
            if ref_count <= 0 and key not in _rating_cache and not lock.locked():
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del _calculation_locks[key]


async def _evict_expired_cache_entries():
    """
    MEMORY FIX #15: Evict expired and oldest entries from cache.
    Called periodically to prevent memory leaks.
    """
    now = datetime.now()
    expired_keys = []

    # Find expired entries
    for key, (data, cached_at) in _rating_cache.items():
        if (now - cached_at).total_seconds() >= _cache_ttl:
            expired_keys.append(key)

    # Remove expired entries
    for key in expired_keys:
        del _rating_cache[key]

    # If still over max size, remove oldest entries
    if len(_rating_cache) > _cache_max_size:
        # Sort by timestamp and remove oldest
        sorted_entries = sorted(_rating_cache.items(), key=lambda x: x[1][1])
        entries_to_remove = len(_rating_cache) - _cache_max_size
        for key, _ in sorted_entries[:entries_to_remove]:
            del _rating_cache[key]

    # RACE CONDITION FIX #17: Cleanup unused calculation locks
    await _cleanup_calculation_locks()


async def calculate_artist_rating(artist_id: int) -> Dict:
    """
    Calculate rating for an artist with exponential decay and diversity bonus

    Rating scale 0-10 based on percentage of active users:
    - 0: No submissions
    - 1: <= 5% of active users
    - 2: <= 10%
    - 3: <= 20%
    - 4: <= 30%
    - 5: <= 40%
    - 6: <= 50%
    - 7: <= 60%
    - 8: <= 75%
    - 9: <= 90%
    - 10: > 90%

    Args:
        artist_id: ID of the artist

    Returns:
        Dictionary with rating data including:
        - rating: Rating from 0 to 10
        - emoji: Visual indicator
        - weighted_score: Score with time decay applied
        - unique_users: Number of unique submitters
        - total_submissions: Total number of submissions
        - percentage: Percentage of active users
        - diversity_bonus: Bonus multiplier for diversity
    """
    # RACE CONDITION FIX #17: Use per-key lock to prevent concurrent calculations
    cache_key = f"artist_{artist_id}"

    # Quick cache check first (without calculation lock)
    async with _cache_lock:
        # MEMORY FIX #15: Periodically evict expired entries
        if len(_rating_cache) > _cache_max_size // 2:
            await _evict_expired_cache_entries()

        if cache_key in _rating_cache:
            cached_data, cached_at = _rating_cache[cache_key]
            if (datetime.now() - cached_at).total_seconds() < _cache_ttl:
                return cached_data

    # RACE CONDITION FIX #13: Use context manager with reference counting
    async with _get_calculation_lock(cache_key):
        # Double-check cache after acquiring lock (another coroutine might have populated it)
        async with _cache_lock:
            if cache_key in _rating_cache:
                cached_data, cached_at = _rating_cache[cache_key]
                if (datetime.now() - cached_at).total_seconds() < _cache_ttl:
                    return cached_data

        db = await get_database()

        # Parameters
        LAMBDA = RATING_CONFIG['LAMBDA']
        DIVERSITY_WEIGHT = RATING_CONFIG['DIVERSITY_WEIGHT']

        # Use current time without timezone adjustment for DB queries
        # month_start should be first day of current month in server time
        current_time = datetime.now()
        month_start = current_time.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        try:
            # PERFORMANCE FIX: Calculate aggregates in SQL instead of loading all rows
            # This prevents N+1 problem and reduces memory usage
            stats = await db.fetchrow("""
                SELECT
                    COUNT(*) as total_count,
                    COUNT(DISTINCT user_id) as unique_count,
                    COALESCE(SUM(
                        EXP($3 * EXTRACT(EPOCH FROM (created_at - $4)) / 86400)
                    ), 0) as weighted_sum
                FROM submissions
                WHERE artist_id = $1
                AND created_at >= $2
            """, artist_id, month_start, -LAMBDA, current_time)

            total_count = stats['total_count'] or 0
            unique_count = stats['unique_count'] or 0
            weighted_sum = float(stats['weighted_sum'] or 0)

            if total_count == 0:
                result = {
                    'rating': 0,
                    'emoji': '❄️',
                    'weighted_score': 0.0,
                    'unique_users': 0,
                    'total_submissions': 0,
                    'percentage': 0.0,
                    'diversity_bonus': 1.0
                }
                async with _cache_lock:
                    _rating_cache[cache_key] = (result, datetime.now())

                # Update database
                await db.execute("""
                    UPDATE artists
                    SET rating = $1, rating_updated_at = $2
                    WHERE id = $3
                """, 0, datetime.now(), artist_id)

                return result

            # Diversity ratio: unique_users / sqrt(total_submissions)
            # This gives bonus for diversity without penalizing high volume
            diversity_ratio = unique_count / math.sqrt(total_count) if total_count > 0 else 0
            diversity_bonus = 1 + (diversity_ratio * DIVERSITY_WEIGHT)

            # Final weighted score
            final_score = weighted_sum * diversity_bonus

            # Get active users count
            active_users = await db.fetchval("""
                SELECT COUNT(*)
                FROM users
                WHERE is_active = true
                AND is_blocked = false
            """)

            # Calculate percentage of active users reached
            percentage = (final_score / active_users * 100) if active_users > 0 else 0

            # Determine rating (0-10) based on percentage
            if percentage == 0:
                rating = 0
            elif percentage <= 5:
                rating = 1
            elif percentage <= 10:
                rating = 2
            elif percentage <= 20:
                rating = 3
            elif percentage <= 30:
                rating = 4
            elif percentage <= 40:
                rating = 5
            elif percentage <= 50:
                rating = 6
            elif percentage <= 60:
                rating = 7
            elif percentage <= 75:
                rating = 8
            elif percentage <= 90:
                rating = 9
            else:
                rating = 10

            # Determine emoji
            if rating <= 1:
                emoji = "❄️"  # Cold/Inactive
            elif rating <= 7:
                emoji = "🔥"  # Hot/Active
            else:
                emoji = "⚠️"  # Warning/Extremely Popular

            result = {
                'rating': rating,
                'emoji': emoji,
                'weighted_score': round(final_score, 2),
                'unique_users': unique_count,
                'total_submissions': total_count,
                'percentage': round(percentage, 2),
                'diversity_bonus': round(diversity_bonus, 2)
            }

            # CONCURRENCY FIX #14: Thread-safe cache write
            async with _cache_lock:
                _rating_cache[cache_key] = (result, datetime.now())

            # Update database
            await db.execute("""
                UPDATE artists
                SET rating = $1, rating_updated_at = $2
                WHERE id = $3
            """, rating, datetime.now(), artist_id)

            logger.info(f"Artist {artist_id} rating calculated: {rating}/10 {emoji} "
                       f"(weighted: {final_score:.2f}, unique: {unique_count}/{total_count}, "
                       f"diversity: {diversity_bonus:.2f}x, percentage: {percentage:.2f}%)")

            return result

        except Exception as e:
            logger.error(f"Error calculating artist rating: {e}")
            return {
                'rating': 0,
                'emoji': '❄️',
                'weighted_score': 0.0,
                'unique_users': 0,
                'total_submissions': 0,
                'percentage': 0.0,
                'diversity_bonus': 1.0
            }


async def calculate_producer_rating(producer_id: int) -> Dict:
    """
    Calculate rating for a producer with exponential decay and diversity bonus

    Same rating scale as calculate_artist_rating

    Args:
        producer_id: ID of the producer

    Returns:
        Dictionary with rating data
    """
    # RACE CONDITION FIX #17: Use per-key lock to prevent concurrent calculations
    cache_key = f"producer_{producer_id}"

    # Quick cache check first (without calculation lock)
    async with _cache_lock:
        if cache_key in _rating_cache:
            cached_data, cached_at = _rating_cache[cache_key]
            if (datetime.now() - cached_at).total_seconds() < _cache_ttl:
                return cached_data

    # RACE CONDITION FIX #13: Use context manager with reference counting
    async with _get_calculation_lock(cache_key):
        # Double-check cache after acquiring lock (another coroutine might have populated it)
        async with _cache_lock:
            if cache_key in _rating_cache:
                cached_data, cached_at = _rating_cache[cache_key]
                if (datetime.now() - cached_at).total_seconds() < _cache_ttl:
                    return cached_data

        db = await get_database()

        # Parameters
        LAMBDA = RATING_CONFIG['LAMBDA']
        DIVERSITY_WEIGHT = RATING_CONFIG['DIVERSITY_WEIGHT']

        # Use current time without timezone adjustment for DB queries
        # month_start should be first day of current month in server time
        current_time = datetime.now()
        month_start = current_time.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        try:
            # PERFORMANCE FIX: Calculate aggregates in SQL instead of loading all rows
            # This prevents N+1 problem and reduces memory usage
            stats = await db.fetchrow("""
                SELECT
                    COUNT(*) as total_count,
                    COUNT(DISTINCT user_id) as unique_count,
                    COALESCE(SUM(
                        EXP($3 * EXTRACT(EPOCH FROM (created_at - $4)) / 86400)
                    ), 0) as weighted_sum
                FROM submissions
                WHERE producer_id = $1
                AND created_at >= $2
            """, producer_id, month_start, -LAMBDA, current_time)

            total_count = stats['total_count'] or 0
            unique_count = stats['unique_count'] or 0
            weighted_sum = float(stats['weighted_sum'] or 0)

            if total_count == 0:
                result = {
                    'rating': 0,
                    'emoji': '❄️',
                    'weighted_score': 0.0,
                    'unique_users': 0,
                    'total_submissions': 0,
                    'percentage': 0.0,
                    'diversity_bonus': 1.0
                }
                async with _cache_lock:
                    _rating_cache[cache_key] = (result, datetime.now())

                # Update database
                await db.execute("""
                    UPDATE producers
                    SET rating = $1, rating_updated_at = $2
                    WHERE id = $3
                """, 0, datetime.now(), producer_id)

                return result

            # Diversity ratio: unique_users / sqrt(total_submissions)
            diversity_ratio = unique_count / math.sqrt(total_count) if total_count > 0 else 0
            diversity_bonus = 1 + (diversity_ratio * DIVERSITY_WEIGHT)

            # Final weighted score
            final_score = weighted_sum * diversity_bonus

            # Get active users count
            active_users = await db.fetchval("""
                SELECT COUNT(*)
                FROM users
                WHERE is_active = true
                AND is_blocked = false
            """)

            # Calculate percentage of active users reached
            percentage = (final_score / active_users * 100) if active_users > 0 else 0

            # Determine rating (0-10) based on percentage
            if percentage == 0:
                rating = 0
            elif percentage <= 5:
                rating = 1
            elif percentage <= 10:
                rating = 2
            elif percentage <= 20:
                rating = 3
            elif percentage <= 30:
                rating = 4
            elif percentage <= 40:
                rating = 5
            elif percentage <= 50:
                rating = 6
            elif percentage <= 60:
                rating = 7
            elif percentage <= 75:
                rating = 8
            elif percentage <= 90:
                rating = 9
            else:
                rating = 10

            # Determine emoji
            if rating <= 1:
                emoji = "❄️"  # Cold/Inactive
            elif rating <= 7:
                emoji = "🔥"  # Hot/Active
            else:
                emoji = "⚠️"  # Warning/Extremely Popular

            result = {
                'rating': rating,
                'emoji': emoji,
                'weighted_score': round(final_score, 2),
                'unique_users': unique_count,
                'total_submissions': total_count,
                'percentage': round(percentage, 2),
                'diversity_bonus': round(diversity_bonus, 2)
            }

            # CONCURRENCY FIX #14: Thread-safe cache write
            async with _cache_lock:
                _rating_cache[cache_key] = (result, datetime.now())

            # Update database
            await db.execute("""
                UPDATE producers
                SET rating = $1, rating_updated_at = $2
                WHERE id = $3
            """, rating, datetime.now(), producer_id)

            logger.info(f"Producer {producer_id} rating calculated: {rating}/10 {emoji} "
                       f"(weighted: {final_score:.2f}, unique: {unique_count}/{total_count}, "
                       f"diversity: {diversity_bonus:.2f}x, percentage: {percentage:.2f}%)")

            return result

        except Exception as e:
            logger.error(f"Error calculating producer rating: {e}")
            return {
                'rating': 0,
                'emoji': '❄️',
                'weighted_score': 0.0,
                'unique_users': 0,
                'total_submissions': 0,
                'percentage': 0.0,
                'diversity_bonus': 1.0
            }


async def record_submission(user_id: int, artist_id: Optional[int] = None,
                           producer_id: Optional[int] = None) -> bool:
    """
    Record a submission from a user to an artist or producer

    Args:
        user_id: Telegram ID of the user
        artist_id: ID of the artist (if submitting to artist)
        producer_id: ID of the producer (if submitting to producer)

    Returns:
        True if recorded successfully, False otherwise
    """
    if not artist_id and not producer_id:
        logger.error("Either artist_id or producer_id must be provided")
        return False

    if artist_id and producer_id:
        logger.error("Cannot submit to both artist and producer simultaneously")
        return False

    db = await get_database()

    try:
        # Get internal user ID from telegram_id
        internal_user_id = await db.fetchval("""
            SELECT id FROM users WHERE telegram_id = $1
        """, user_id)

        if not internal_user_id:
            logger.error(f"User {user_id} not found in database")
            return False

        # Insert submission record
        await db.execute("""
            INSERT INTO submissions (user_id, artist_id, producer_id, created_at)
            VALUES ($1, $2, $3, $4)
        """, internal_user_id, artist_id, producer_id, datetime.now())

        # CONCURRENCY FIX #14: Thread-safe cache invalidation
        async with _cache_lock:
            if artist_id:
                cache_key = f"artist_{artist_id}"
                if cache_key in _rating_cache:
                    del _rating_cache[cache_key]
                logger.info(f"Recorded submission: user {user_id} -> artist {artist_id}")
            else:
                cache_key = f"producer_{producer_id}"
                if cache_key in _rating_cache:
                    del _rating_cache[cache_key]
                logger.info(f"Recorded submission: user {user_id} -> producer {producer_id}")

        return True

    except Exception as e:
        logger.error(f"Error recording submission: {e}")
        return False


async def reset_monthly_ratings():
    """
    Reset ratings at the start of each month
    This should be called by the scheduler on the 1st of each month
    """
    db = await get_database()

    try:
        # Clear submissions from previous months
        now = datetime.now()
        month_start = datetime(now.year, now.month, 1)

        deleted = await db.execute("""
            DELETE FROM submissions
            WHERE created_at < $1
        """, month_start)

        # Reset all ratings to 0
        await db.execute("UPDATE artists SET rating = 0.0, rating_updated_at = $1", now)
        await db.execute("UPDATE producers SET rating = 0.0, rating_updated_at = $1", now)

        # RACE CONDITION FIX #17: Clear cache with lock
        async with _cache_lock:
            _rating_cache.clear()
        # Also cleanup calculation locks
        await _cleanup_calculation_locks()

        logger.info(f"Monthly rating reset completed. Deleted {deleted} old submissions.")

    except Exception as e:
        logger.error(f"Error resetting monthly ratings: {e}")


async def get_rating_display(rating: float, lang: str = 'ru') -> Tuple[str, str]:
    """
    Convert numeric rating to display format

    Args:
        rating: Numeric rating from 0.0 to 10.0
        lang: Language code ('ru' or 'en')

    Returns:
        Tuple of (emoji, description)
    """
    import logging
    logging.info(f"🔍 get_rating_display called with rating={rating}, lang='{lang}'")
    if rating <= 2:
        emoji = "❄️"
        description = "Очень Низкая" if lang == 'ru' else "Very Low"
    elif rating <= 4:
        emoji = "🌀"
        description = "Низкая" if lang == 'ru' else "Low"
    elif rating <= 6:
        emoji = "⚡"
        description = "Средняя" if lang == 'ru' else "Medium"
    elif rating <= 8:
        emoji = "🔥"
        description = "Высокая" if lang == 'ru' else "High"
    elif rating < 9:
        emoji = "💥"
        description = "Очень Высокая" if lang == 'ru' else "Very High"
    else:
        emoji = "🌟"
        description = "Экстремальная" if lang == 'ru' else "Extreme"

    return emoji, description

async def get_top_rated_artists(limit: int = 10) -> list:
    """
    Get top rated artists (highest competition)

    Args:
        limit: Number of artists to return

    Returns:
        List of artist records with ratings
    """
    db = await get_database()

    try:
        results = await db.fetch("""
            SELECT id, name, telegram_username, rating, rating_updated_at
            FROM artists
            WHERE rating > 0
            ORDER BY rating DESC, rating_updated_at DESC
            LIMIT $1
        """, limit)

        return results

    except Exception as e:
        logger.error(f"Error getting top rated artists: {e}")
        return []


async def get_top_rated_producers(limit: int = 10) -> list:
    """
    Get top rated producers (highest competition)

    Args:
        limit: Number of producers to return

    Returns:
        List of producer records with ratings
    """
    db = await get_database()

    try:
        results = await db.fetch("""
            SELECT id, name, telegram_username, rating, rating_updated_at
            FROM producers
            WHERE rating > 0
            ORDER BY rating DESC, rating_updated_at DESC
            LIMIT $1
        """, limit)

        return results

    except Exception as e:
        logger.error(f"Error getting top rated producers: {e}")
        return []


async def format_artist_card_with_rating(artist: dict, lang: str = 'ru') -> str:
    """
    Format artist card with rating display

    Args:
        artist: Artist record from database
        lang: Language ('ru' or 'en')

    Returns:
        Formatted text with rating
    """
    # Calculate fresh rating
    rating_data = await calculate_artist_rating(artist['id'])
    rating = rating_data['rating']
    emoji = rating_data['emoji']
    emoji_display, description = await get_rating_display(rating, lang)

    # Get base card text
    name = artist.get('name', 'Unknown')
    username = artist.get('telegram_username', '')

    if lang == 'ru':
        card = f"🎤 **{name}**\n"
        if username:
            card += f"Telegram: @{username}\n"
        card += f"\n{emoji} **Сложность:** {rating}/10 - {description}"
    else:
        card = f"🎤 **{name}**\n"
        if username:
            card += f"Telegram: @{username}\n"
        card += f"\n{emoji} **Difficulty:** {rating}/10 - {description}"

    return card


async def format_producer_card_with_rating(producer: dict, lang: str = 'ru') -> str:
    """
    Format producer card with rating display

    Args:
        producer: Producer record from database
        lang: Language ('ru' or 'en')

    Returns:
        Formatted text with rating
    """
    # Calculate fresh rating
    rating_data = await calculate_producer_rating(producer['id'])
    rating = rating_data['rating']
    emoji = rating_data['emoji']
    emoji_display, description = await get_rating_display(rating, lang)

    # Get base card text
    name = producer.get('name', 'Unknown')
    username = producer.get('telegram_username', '')

    if lang == 'ru':
        card = f"🎹 **{name}**\n"
        if username:
            card += f"Telegram: @{username}\n"
        card += f"\n{emoji} **Сложность:** {rating}/10 - {description}"
    else:
        card = f"🎹 **{name}**\n"
        if username:
            card += f"Telegram: @{username}\n"
        card += f"\n{emoji} **Difficulty:** {rating}/10 - {description}"

    return card


async def get_artists_with_ratings() -> list:
    """
    Get all artists with calculated ratings sorted by rating

    Returns:
        List of artist records with ratings
    """
    db = await get_database()

    try:
        # Get all active artists
        artists = await db.fetch("""
            SELECT id, name, rating, rating_updated_at
            FROM artists
            WHERE is_active = true
            ORDER BY rating DESC, name ASC
        """)

        # Calculate fresh ratings for all artists
        result = []
        for artist in artists:
            # Calculate fresh rating
            rating_data = await calculate_artist_rating(artist['id'])

            # Add to result
            result.append({
                'id': artist['id'],
                'name': artist['name'],
                'rating': rating_data['rating'],
                'emoji': rating_data['emoji']
            })

        # Sort by rating descending
        result.sort(key=lambda x: x['rating'], reverse=True)

        return result

    except Exception as e:
        logger.error(f"Error getting artists with ratings: {e}")
        return []


async def get_producers_with_ratings() -> list:
    """
    Get all producers with calculated ratings sorted by rating

    Returns:
        List of producer records with ratings
    """
    db = await get_database()

    try:
        # Get all active producers
        producers = await db.fetch("""
            SELECT id, name, rating, rating_updated_at
            FROM producers
            WHERE is_active = true
            ORDER BY rating DESC, name ASC
        """)

        # Calculate fresh ratings for all producers
        result = []
        for producer in producers:
            # Calculate fresh rating
            rating_data = await calculate_producer_rating(producer['id'])

            # Add to result
            result.append({
                'id': producer['id'],
                'name': producer['name'],
                'rating': rating_data['rating'],
                'emoji': rating_data['emoji']
            })

        # Sort by rating descending
        result.sort(key=lambda x: x['rating'], reverse=True)

        return result

    except Exception as e:
        logger.error(f"Error getting producers with ratings: {e}")
        return []


async def update_all_ratings() -> dict:
    """
    Update ratings for all active artists and producers
    This function should be called periodically (e.g., every hour) to keep ratings fresh

    Returns:
        Dictionary with update statistics:
        - artists_updated: Number of artists with non-zero ratings
        - producers_updated: Number of producers with non-zero ratings
        - total_artists: Total number of active artists
        - total_producers: Total number of active producers
        - errors: Number of errors encountered
    """
    db = await get_database()

    stats = {
        'artists_updated': 0,
        'producers_updated': 0,
        'total_artists': 0,
        'total_producers': 0,
        'errors': 0
    }

    try:
        # Update all artists
        artists = await db.fetch("""
            SELECT id FROM artists WHERE is_active = true
        """)

        stats['total_artists'] = len(artists)
        logger.info(f"Updating ratings for {len(artists)} active artists...")

        for artist in artists:
            try:
                rating_data = await calculate_artist_rating(artist['id'])
                if rating_data['rating'] > 0:
                    stats['artists_updated'] += 1
            except Exception as e:
                logger.error(f"Error updating rating for artist {artist['id']}: {e}")
                stats['errors'] += 1

        # Update all producers
        producers = await db.fetch("""
            SELECT id FROM producers WHERE is_active = true
        """)

        stats['total_producers'] = len(producers)
        logger.info(f"Updating ratings for {len(producers)} active producers...")

        for producer in producers:
            try:
                rating_data = await calculate_producer_rating(producer['id'])
                if rating_data['rating'] > 0:
                    stats['producers_updated'] += 1
            except Exception as e:
                logger.error(f"Error updating rating for producer {producer['id']}: {e}")
                stats['errors'] += 1

        logger.info(f"Rating update completed: {stats['artists_updated']}/{stats['total_artists']} artists, "
                   f"{stats['producers_updated']}/{stats['total_producers']} producers updated "
                   f"({stats['errors']} errors)")

        return stats

    except Exception as e:
        logger.error(f"Error in update_all_ratings: {e}")
        stats['errors'] += 1
        return stats
