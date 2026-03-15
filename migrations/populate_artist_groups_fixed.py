#!/usr/bin/env python3
"""
Populate artist_groups table with artist-to-group mappings
"""

import asyncio
import asyncpg
import os
from typing import Dict, List, Tuple

# Import artist mappings from the original file
import sys
sys.path.insert(0, '/Users/juvycatcher/Desktop/main_bot/migrations')
from populate_artist_groups import ARTIST_MAPPINGS, ARTIST_ALIASES

async def main():
    """Main migration function"""
    # Database connection parameters from environment
    DB_CONFIG = {
        'host': os.getenv('DB_HOST', 'localhost'),
        'port': int(os.getenv('DB_PORT', '5432')),
        'database': os.getenv('DB_NAME', 'telegram_bot'),
        'user': os.getenv('DB_USER', ''),
        'password': os.getenv('DB_PASSWORD', '')
    }

    print("Connecting to database...")
    conn = await asyncpg.connect(**DB_CONFIG)

    try:
        # Clear existing data
        print("Clearing existing artist_groups data...")
        await conn.execute("TRUNCATE TABLE artist_groups CASCADE")

        # Prepare batch insert data
        insert_data = []

        # Process main artists
        for artist_name, group_id in ARTIST_MAPPINGS.items():
            artist_name_lower = artist_name.lower()
            insert_data.append((
                artist_name,
                artist_name_lower,
                group_id,
                'artist',  # group_type
                True  # is_active
            ))

        # Process aliases - map to the same group IDs
        for alias, original_name in ARTIST_ALIASES.items():
            if original_name in ARTIST_MAPPINGS:
                group_id = ARTIST_MAPPINGS[original_name]
                insert_data.append((
                    alias,
                    alias.lower(),
                    group_id,
                    'artist',
                    True
                ))

        # Batch insert
        print(f"Inserting {len(insert_data)} artist-group mappings...")

        await conn.executemany("""
            INSERT INTO artist_groups (artist_name, artist_name_lower, group_id, group_type, is_active)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (artist_name_lower, group_id) DO UPDATE
            SET artist_name = EXCLUDED.artist_name,
                is_active = EXCLUDED.is_active,
                updated_at = CURRENT_TIMESTAMP
        """, insert_data)

        print(f"Successfully inserted {len(insert_data)} mappings")

        # Show statistics
        stats = await conn.fetchrow("""
            SELECT
                COUNT(DISTINCT artist_name_lower) as unique_artists,
                COUNT(DISTINCT group_id) as unique_groups,
                COUNT(*) as total_mappings
            FROM artist_groups
            WHERE is_active = true
        """)

        print(f"\nStatistics:")
        print(f"- Unique artist names: {stats['unique_artists']}")
        print(f"- Unique groups: {stats['unique_groups']}")
        print(f"- Total mappings: {stats['total_mappings']}")

        print("\n✅ Migration completed successfully!")

    except Exception as e:
        print(f"❌ Error during migration: {e}")
        raise
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(main())
