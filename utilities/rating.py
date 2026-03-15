#!/usr/bin/env python3
"""
Artist/Producer Rating System with Exponential Decay and Diversity Bonus
Calculates difficulty ratings based on submission competition with time decay
"""

import math
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple, Dict
from database_init import get_database
from logger import get_logger

logger = get_logger("rating")

# Rating configuration
RATING_CONFIG = {
    'LAMBDA': 0.6,            # Decay coefficient (0.1-0.8)
                              # 0.1 = slow decay (10 days to 37%)
                              # 0.4 = fast decay (2.5 days to 37%)
                              # 0.6 = very fast decay (1.5 days to 37%)
                              # Higher values = faster rating decay over time

    'DIVERSITY_WEIGHT': 0.3,  # Diversity bonus weight (0-1)
                              # 0 = no bonus, 1 = maximum bonus

    'TIMEZONE_OFFSET': 3      # Moscow timezone (+3)
}

# Rating cache - использует unified_cache_system для persistence и shared доступа
# UPDATED 2026-01-04: Миграция с локального dict на Redis-backed кэш
_cache_ttl = 300  # 5 minutes


async def _get_cached_rating(cache_key: str) -> Optional[Dict]:
    """Get rating from unified cache"""
    try:
        from unified_cache_system import cache_service
        cached = await cache_service.get('rating', cache_key)
        if cached:
            return cached
    except Exception as e:
        logger.debug(f"Rating cache get error: {e}")
    return None


async def _set_cached_rating(cache_key: str, data: Dict) -> None:
    """Set rating in unified cache"""
    try:
        from unified_cache_system import cache_service
        await cache_service.set('rating', data, key=cache_key)
    except Exception as e:
        logger.debug(f"Rating cache set error: {e}")


async def _invalidate_cached_rating(cache_key: str) -> None:
    """Invalidate rating in unified cache"""
    try:
        from unified_cache_system import cache_service
        await cache_service.delete('rating', cache_key)
    except Exception as e:
        logger.debug(f"Rating cache delete error: {e}")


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
    # Check unified cache (Redis-backed)
    cache_key = f"artist_{artist_id}"
    cached_data = await _get_cached_rating(cache_key)
    if cached_data:
        return cached_data

    db = await get_database()

    # Parameters
    LAMBDA = RATING_CONFIG['LAMBDA']
    DIVERSITY_WEIGHT = RATING_CONFIG['DIVERSITY_WEIGHT']

    # Use current time without timezone for DB compatibility
    current_time = datetime.now()
    month_start = current_time.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    try:
        # Get submissions with user_id and timestamp
        submissions = await db.fetch("""
            SELECT user_id, created_at
            FROM submissions
            WHERE artist_id = $1
            AND created_at >= $2
            ORDER BY created_at DESC
        """, artist_id, month_start)

        if not submissions:
            result = {
                'rating': 0,
                'emoji': '❄️',
                'weighted_score': 0.0,
                'unique_users': 0,
                'total_submissions': 0,
                'percentage': 0.0,
                'diversity_bonus': 1.0
            }
            await _set_cached_rating(cache_key, result)

            # Update database
            await db.execute("""
                UPDATE artists
                SET rating = $1, rating_updated_at = $2
                WHERE id = $3
            """, 0, datetime.now(), artist_id)

            return result

        # Calculate weighted score with exponential time decay
        weighted_sum = 0.0
        unique_users = set()

        for sub in submissions:
            # Time decay (exponential)
            hours_ago = (current_time - sub['created_at']).total_seconds() / 3600
            time_weight = math.exp(-LAMBDA * hours_ago / 24)  # Decay by days

            weighted_sum += time_weight
            unique_users.add(sub['user_id'])

        # Diversity bonus calculation
        unique_count = len(unique_users)
        total_count = len(submissions)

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
        if percentage < 0.5:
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

        # Determine emoji based on new scheme
        if rating <= 2:
            emoji = "❄️"  # Очень Низкая (0-2)
        elif rating <= 4:
            emoji = "🌀"  # Низкая (2-4)
        elif rating <= 6:
            emoji = "⚡"  # Средняя (4-6)
        elif rating <= 8:
            emoji = "🔥"  # Высокая (6-8)
        elif rating < 9:
            emoji = "💥"  # Очень Высокая (8-9)
        else:
            emoji = "🌟"  # Экстремальная (9-10)

        result = {
            'rating': rating,
            'emoji': emoji,
            'weighted_score': round(final_score, 2),
            'unique_users': unique_count,
            'total_submissions': total_count,
            'percentage': round(percentage, 2),
            'diversity_bonus': round(diversity_bonus, 2)
        }

        # Update cache
        await _set_cached_rating(cache_key, result)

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
    # Check unified cache (Redis-backed)
    cache_key = f"producer_{producer_id}"
    cached_data = await _get_cached_rating(cache_key)
    if cached_data:
        return cached_data

    db = await get_database()

    # Parameters
    LAMBDA = RATING_CONFIG['LAMBDA']
    DIVERSITY_WEIGHT = RATING_CONFIG['DIVERSITY_WEIGHT']

    # Use current time without timezone for DB compatibility
    current_time = datetime.now()
    month_start = current_time.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    try:
        # Get submissions with user_id and timestamp
        submissions = await db.fetch("""
            SELECT user_id, created_at
            FROM submissions
            WHERE producer_id = $1
            AND created_at >= $2
            ORDER BY created_at DESC
        """, producer_id, month_start)

        if not submissions:
            result = {
                'rating': 0,
                'emoji': '❄️',
                'weighted_score': 0.0,
                'unique_users': 0,
                'total_submissions': 0,
                'percentage': 0.0,
                'diversity_bonus': 1.0
            }
            await _set_cached_rating(cache_key, result)

            # Update database
            await db.execute("""
                UPDATE producers
                SET rating = $1, rating_updated_at = $2
                WHERE id = $3
            """, 0, datetime.now(), producer_id)

            return result

        # Calculate weighted score with exponential time decay
        weighted_sum = 0.0
        unique_users = set()

        for sub in submissions:
            # Time decay (exponential)
            hours_ago = (current_time - sub['created_at']).total_seconds() / 3600
            time_weight = math.exp(-LAMBDA * hours_ago / 24)  # Decay by days

            weighted_sum += time_weight
            unique_users.add(sub['user_id'])

        # Diversity bonus calculation
        unique_count = len(unique_users)
        total_count = len(submissions)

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
        if percentage < 0.5:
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

        # Determine emoji based on new scheme
        if rating <= 2:
            emoji = "❄️"  # Очень Низкая (0-2)
        elif rating <= 4:
            emoji = "🌀"  # Низкая (2-4)
        elif rating <= 6:
            emoji = "⚡"  # Средняя (4-6)
        elif rating <= 8:
            emoji = "🔥"  # Высокая (6-8)
        elif rating < 9:
            emoji = "💥"  # Очень Высокая (8-9)
        else:
            emoji = "🌟"  # Экстремальная (9-10)

        result = {
            'rating': rating,
            'emoji': emoji,
            'weighted_score': round(final_score, 2),
            'unique_users': unique_count,
            'total_submissions': total_count,
            'percentage': round(percentage, 2),
            'diversity_bonus': round(diversity_bonus, 2)
        }

        # Update cache
        await _set_cached_rating(cache_key, result)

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

        # Invalidate unified cache for this artist/producer
        if artist_id:
            cache_key = f"artist_{artist_id}"
            await _invalidate_cached_rating(cache_key)
            logger.info(f"Recorded submission: user {user_id} -> artist {artist_id}")
        else:
            cache_key = f"producer_{producer_id}"
            await _invalidate_cached_rating(cache_key)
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

        # Clear cache
        _rating_cache.clear()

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
            WHERE rating >= 0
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
            WHERE rating >= 0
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


async def recalculate_all_ratings() -> Dict:
    """
    Periodic task to recalculate all artist and producer ratings

    This ensures that ratings decay naturally over time even if no one
    views the rating page or makes new submissions.

    Should be called every few hours by the scheduler.

    Returns:
        Dictionary with update statistics
    """
    stats = {
        'artists_updated': 0,
        'producers_updated': 0,
        'total_artists': 0,
        'total_producers': 0,
        'errors': 0
    }

    try:
        logger.info("🔄 Starting periodic rating recalculation...")

        db = await get_database()

        # Get all active artists
        artists = await db.fetch("""
            SELECT id, name FROM artists WHERE is_active = true
        """)

        # Get all active producers
        producers = await db.fetch("""
            SELECT id, name FROM producers WHERE is_active = true
        """)

        stats['total_artists'] = len(artists)
        stats['total_producers'] = len(producers)

        # Recalculate all artist ratings
        for artist in artists:
            try:
                rating_data = await calculate_artist_rating(artist['id'])
                if rating_data['rating'] > 0:
                    stats['artists_updated'] += 1
            except Exception as e:
                logger.error(f"Error recalculating rating for artist {artist['name']}: {e}")
                stats['errors'] += 1

        # Recalculate all producer ratings
        for producer in producers:
            try:
                rating_data = await calculate_producer_rating(producer['id'])
                if rating_data['rating'] > 0:
                    stats['producers_updated'] += 1
            except Exception as e:
                logger.error(f"Error recalculating rating for producer {producer['name']}: {e}")
                stats['errors'] += 1

        logger.info(f"✅ Periodic rating recalculation completed: "
                   f"{stats['artists_updated']}/{stats['total_artists']} artists, "
                   f"{stats['producers_updated']}/{stats['total_producers']} producers updated "
                   f"({stats['errors']} errors)")

        return stats

    except Exception as e:
        logger.error(f"Error in periodic rating recalculation: {e}")
        stats['errors'] += 1
        return stats
