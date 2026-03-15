#!/usr/bin/env python3
"""
Populate artist_groups table with artist-to-group mappings
"""

import asyncio
import asyncpg
from pathlib import Path
from typing import Dict, List, Tuple

# Artist to Group ID mappings
ARTIST_MAPPINGS = {
    # US/International Artists
    "163ONMYNECK": 3390034694,
    "5eb": 3291607199,
    "Apollo Red": 3271782580,
    "AUGUST": 3416159802,
    "BUSHIDO ZHO": 3458611544,
    "Baby Melo": 3463774270,
    "Baby drill": 3405758020,
    "Baby money": 3363213408,
    "Bay Swag": 3173161619,
    "Blac Youngsta": 3329653343,
    "Bleu": 3290087037,
    "Bossman Dlow": 3339586794,
    "DDG": 3325163956,
    "Dc The Don": 3280455129,
    "Deathtoricky": 3359948828,
    "Dej Loaf": 3453466094,
    "Destroy Lonely": 3444226285,
    "Dom Corleo": 3283435220,
    "Doodie Lo": 3492215559,
    "Doomee": 3332237092,
    "Drippinsopretty": 3412818862,
    "EBK Jaaybo": 3429287483,
    "El Snappo": 3354922685,
    "Est Gee": 3493861418,
    "Fakemink": 3303380147,
    "Freemyswag": 3407718624,
    "French Montana": 3328368799,
    "Gunna": 3331585097,
    "Hardrock": 3248731379,
    "Henny Hermes": 3450565379,
    "Hunxho": 3495389726,
    "Hurricane Wisdom": 3321178915,
    "J.I.": 3390111868,
    "Jack Harlow": 3190955372,
    "Jontae": 3377465285,
    "Jordan Adetunji": 3461827052,
    "K Suave": 3387264411,
    "Kap G": 3378135582,
    "Lil 50": 3415963671,
    "Lil Dann": 3371135721,
    "Lil Mabu": 3311452123,
    "Lil Poppa": 3461678065,
    "Lil Rye": 3368299958,
    "Lil Tony": 3384820593,
    "Lil Tracy": 3471011709,
    "Luh Kel": 3363381037,
    "Maxon Margiela": 3431394073,
    "Money Man": 3347881464,
    "Nettspend": 3223553716,
    "PEEZY": 3204454274,
    "Peysoh": 3293350361,
    "Polo G": 3389670406,
    "Quin Nfn": 3232688583,
    "Raqbaby": 3401756577,
    "Rocco": 3477597171,
    "Sahbabii": 3142850061,
    "Sauce Walka": 3249243810,
    "Shordie Shordie": 3459302245,
    "Shvfty": 3407955919,
    "Sixzino": 3328822858,
    "Skilla Baby": 3384261791,
    "Skrilla": 3470791830,
    "Slayr": 3398053368,
    "SleazyWorld Go": 3235100349,
    "Smiley": 3380802683,
    "Snupebandz": 3306650492,
    "Strick": 3327943623,
    "Swae Lee": 3364517843,
    "T-Shyne": 3411553707,
    "Tana": 3209832260,
    "Tjay": 3424360676,
    "Trigga500k": 3312555587,
    "Trippie Redd": 3305052550,
    "Untiljapan": 3400352636,
    "Vonoff 1700": 3457230721,
    "Woodboy Gee": 3356029618,
    "Xaviersobased": 3425650471,
    "YASMI": 3476867893,
    "YN Jay": 3465873740,
    "YTB Fatt": 3470105702,
    "Young Thug": 3408373096,
    "Yung Bans": 3432965835,
    "Zzz": 3443640672,

    # Russian Artists
    "5opka": 3487676118,
    "Code80": 3334227415,
    "Czar": 3310537733,
    "FRESCO": 3488164799,
    "LOVV66": 3410050882,
    "OG BUDA": 3497477888,
    "Pastor Napas": 3374849617,
    "SAPA13": 3389796527,
    "SAUCEBABY": 3445507085,
    "SODA LUV": 3298676452,
    "I61": 3398762455,
    "Jone$ Grifa": 3319609500,
    "Voskresenskii": 3486473625,
    "TVETH": 3341348686,
    "Thomas Mraz": 3412846639,
    "YUNGWAY": 3365491063,
    "АК-47": 3432434436,
    "Джиган": 3307830747,
    "Джон Гарик": 3406308651,
    "Жак-Энтони": 3387045587,
    "Крип-а-Крип": 3353184483,
    "Магнум Opus": 3320571210,
    "Молодой Калуга": 3442148109,
    "Молодой Платон": 2813543633,
    "Орден": 3451458965,
    "Триагрутрика": 3406898724,
    "ЦИНК УРОДОВ": 3241710876,
}

# Alternative spellings and variations (lowercase mappings)
ARTIST_ALIASES = {
    # Common variations for US artists
    "163 on my neck": "163ONMYNECK",
    "dc the don": "Dc The Don",
    "deathtoricky": "Deathtoricky",
    "ebk jaaybo": "EBK Jaaybo",
    "lil50": "Lil 50",
    "lil mabu": "Lil Mabu",
    "lil poppa": "Lil Poppa",
    "sleazyworld go": "SleazyWorld Go",
    "vonoff1700": "Vonoff 1700",
    "xaviersobased": "Xaviersobased",
    "ytb fatt": "YTB Fatt",
    "yn jay": "YN Jay",

    # Russian variations (Latin transliterations)
    "ak-47": "АК-47",
    "ak47": "АК-47",
    "dzhigan": "Джиган",
    "djigan": "Джиган",
    "john garik": "Джон Гарик",
    "jon garik": "Джон Гарик",
    "zhak-entoni": "Жак-Энтони",
    "zhak entoni": "Жак-Энтони",
    "krip-a-krip": "Крип-а-Крип",
    "krip a krip": "Крип-а-Крип",
    "magnum opus": "Магнум Opus",
    "molodoy kaluga": "Молодой Калуга",
    "molodoy platon": "Молодой Платон",
    "orden": "Орден",
    "triagrutrika": "Триагрутрика",
    "cink urodov": "ЦИНК УРОДОВ",
    "zink urodov": "ЦИНК УРОДОВ",
}

async def create_tables(conn: asyncpg.Connection):
    """Create tables if they don't exist"""
    # RESOURCE LEAK FIX: Use context manager and relative path
    sql_file = Path(__file__).parent / 'add_artist_groups.sql'
    with open(sql_file, 'r', encoding='utf-8') as f:
        await conn.execute(f.read())

async def populate_artist_groups(conn: asyncpg.Connection):
    """Populate artist_groups table"""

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

async def main():
    """Main migration function"""
    # Database connection parameters from environment
    import os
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
        # Create tables
        print("Creating tables...")
        await create_tables(conn)

        # Populate data
        print("Populating artist groups...")
        await populate_artist_groups(conn)

        print("\n✅ Migration completed successfully!")

    except Exception as e:
        print(f"❌ Error during migration: {e}")
        raise
    finally:
        await conn.close()

if __name__ == "__main__":
    asyncio.run(main())