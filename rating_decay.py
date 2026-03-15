#!/usr/bin/env python3
"""
Rating Decay System
Gradually decreases ratings for artists/producers with no recent activity
"""

import logging
from datetime import datetime

logger = logging.getLogger("rating_decay")

# Configuration
RATING_DECAY_FACTOR = 0.85  # 15% decay per hour (rating * 0.85)
RATING_MIN_THRESHOLD = 0.1  # Below this, set to 0


async def decay_inactive_ratings():
    """
    Decay ratings for artists/producers with no submissions in the last hour.
    Called every hour by scheduler.
    """
    try:
        from database_init import get_database
        db = await get_database()
        
        decay = RATING_DECAY_FACTOR
        min_thresh = RATING_MIN_THRESHOLD
        
        # Decay artist ratings - artists with no submissions in last hour
        await db.execute(f'''
            UPDATE artists 
            SET rating = CASE 
                WHEN rating * {decay} < {min_thresh} THEN 0 
                ELSE ROUND((rating * {decay})::numeric, 1) 
            END,
            rating_updated_at = NOW()
            WHERE rating > 0 
            AND id NOT IN (
                SELECT DISTINCT artist_id 
                FROM submissions 
                WHERE artist_id IS NOT NULL 
                AND created_at > NOW() - INTERVAL '1 hour'
            )
        ''')
        
        # Decay producer ratings - producers with no submissions in last hour
        await db.execute(f'''
            UPDATE producers 
            SET rating = CASE 
                WHEN rating * {decay} < {min_thresh} THEN 0 
                ELSE ROUND((rating * {decay})::numeric, 1) 
            END,
            rating_updated_at = NOW()
            WHERE rating > 0 
            AND id NOT IN (
                SELECT DISTINCT producer_id 
                FROM submissions 
                WHERE producer_id IS NOT NULL 
                AND created_at > NOW() - INTERVAL '1 hour'
            )
        ''')
        
        logger.info(f"Rating decay applied (factor: {decay})")
        print(f"✅ Rating decay applied at {datetime.now()}")
        
    except Exception as e:
        logger.error(f"Error decaying ratings: {e}")
        print(f"❌ Error decaying ratings: {e}")


async def reset_all_ratings():
    """Reset all ratings to 0 (manual reset)"""
    try:
        from database_init import get_database
        db = await get_database()
        
        await db.execute("UPDATE artists SET rating = 0, rating_updated_at = NOW()")
        await db.execute("UPDATE producers SET rating = 0, rating_updated_at = NOW()")
        
        print("✅ All ratings reset to 0")
        
    except Exception as e:
        print(f"❌ Error resetting ratings: {e}")
