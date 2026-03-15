#!/usr/bin/env python3
"""
Batch operations for improved performance
Reduces database round trips and improves throughput
"""

import asyncio
import uuid
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
from logger import get_logger

logger = get_logger("batch_operations")


class BatchProcessor:
    """Process database operations in batches for better performance"""

    def __init__(self, batch_size: int = 100, flush_interval: float = 0.5):
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self.pending_operations = defaultdict(list)
        self.flush_task = None
        self.stats = {
            'batches_processed': 0,
            'operations_processed': 0,
            'time_saved_ms': 0
        }

    async def start(self):
        """Start the batch processor"""
        if not self.flush_task:
            self.flush_task = asyncio.create_task(self._flush_loop())
            logger.info("✅ Batch processor started")

    async def stop(self):
        """Stop the batch processor"""
        if self.flush_task:
            self.flush_task.cancel()
            try:
                await self.flush_task
            except asyncio.CancelledError:
                pass
            # Flush remaining operations
            await self._flush_all()
            logger.info(f"🛑 Batch processor stopped. Stats: {self.stats}")

    async def _flush_loop(self):
        """Periodically flush pending operations"""
        while True:
            await asyncio.sleep(self.flush_interval)
            await self._flush_all()

    async def _flush_all(self):
        """Flush all pending operations"""
        for operation_type, operations in self.pending_operations.items():
            if operations:
                await self._execute_batch(operation_type, operations)
                operations.clear()

    async def _execute_batch(self, operation_type: str, operations: List):
        """Execute a batch of operations"""
        start_time = asyncio.get_event_loop().time()

        try:
            if operation_type == 'update_limits':
                await self._batch_update_limits(operations)
            elif operation_type == 'add_files':
                await self._batch_add_files(operations)
            elif operation_type == 'log_activity':
                await self._batch_log_activity(operations)

            elapsed_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self.stats['batches_processed'] += 1
            self.stats['operations_processed'] += len(operations)
            self.stats['time_saved_ms'] += elapsed_ms * (len(operations) - 1)

            logger.debug(f"Batch executed: {operation_type}, {len(operations)} ops in {elapsed_ms:.2f}ms")
        except Exception as e:
            logger.error(f"Batch execution failed: {operation_type}, error: {e}")

    async def add_limit_update(self, user_id: int, limit_type: str, amount: int):
        """Add a limit update to the batch"""
        self.pending_operations['update_limits'].append({
            'user_id': user_id,
            'limit_type': limit_type,
            'amount': amount
        })

        # Auto-flush if batch size reached
        if len(self.pending_operations['update_limits']) >= self.batch_size:
            await self._execute_batch('update_limits', self.pending_operations['update_limits'])
            self.pending_operations['update_limits'].clear()

    async def _batch_update_limits(self, operations: List[Dict]):
        """Execute batch limit updates"""
        from database_init import get_database
        db = await get_database()

        # Group by limit type for efficient updates
        beats_updates = []
        loops_updates = []

        for op in operations:
            if op['limit_type'] == 'beats':
                beats_updates.append((op['user_id'], op['amount']))
            else:
                loops_updates.append((op['user_id'], op['amount']))

        # Batch update beats
        if beats_updates:
            await db.executemany("""
                UPDATE user_subscriptions
                SET bits_used = bits_used + $2
                WHERE user_id = $1
                  AND (expires_at > NOW() OR expires_at IS NULL)
            """, beats_updates)

        # Batch update loops
        if loops_updates:
            await db.executemany("""
                UPDATE user_subscriptions
                SET loops_used = loops_used + $2
                WHERE user_id = $1
                  AND (expires_at > NOW() OR expires_at IS NULL)
            """, loops_updates)

    async def add_files_batch(self, files_data: List[Tuple[int, str, str, str]]):
        """Add multiple files in batch"""
        self.pending_operations['add_files'].extend(files_data)

        if len(self.pending_operations['add_files']) >= self.batch_size:
            await self._execute_batch('add_files', self.pending_operations['add_files'])
            self.pending_operations['add_files'].clear()

    async def _batch_add_files(self, files_data: List):
        """Execute batch file additions"""
        from database_init import get_database
        db = await get_database()

        # Use COPY for maximum performance with large batches
        if len(files_data) > 1000:
            # For very large batches, use COPY
            await self._copy_files(db, files_data)
        else:
            # For smaller batches, use executemany
            await db.executemany("""
                INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
                ON CONFLICT (user_id, file_id) DO NOTHING
            """, files_data)

    async def _copy_files(self, db, files_data):
        """
        Use COPY for very fast bulk inserts

        Security: Uses regular table with unique name instead of TEMP TABLE
        to ensure compatibility with PgBouncer transaction pooling mode.
        """
        # Generate unique table name to avoid conflicts in PgBouncer transaction mode
        table_name = f"batch_user_files_{uuid.uuid4().hex}"

        try:
            # Create regular table with unique name (PgBouncer compatible)
            await db.execute(f"""
                CREATE TABLE {table_name} (
                    user_id INTEGER,
                    file_id TEXT,
                    file_type TEXT,
                    file_name TEXT
                )
            """)

            # Copy data to table
            await db.copy_records_to_table(
                table_name,
                records=files_data,
                columns=['user_id', 'file_id', 'file_type', 'file_name']
            )

            # Insert from table with conflict resolution
            await db.execute(f"""
                INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                SELECT user_id, file_id, file_type, file_name, CURRENT_TIMESTAMP
                FROM {table_name}
                ON CONFLICT (user_id, file_id) DO NOTHING
            """)

        finally:
            # Always clean up: drop the table even if an error occurred
            try:
                await db.execute(f"DROP TABLE IF EXISTS {table_name}")
            except Exception as e:
                logger.error(f"Failed to cleanup batch table {table_name}: {e}")

    async def log_activity_batch(self, activities: List[Dict]):
        """Log multiple activities in batch"""
        self.pending_operations['log_activity'].extend(activities)

        if len(self.pending_operations['log_activity']) >= self.batch_size:
            await self._execute_batch('log_activity', self.pending_operations['log_activity'])
            self.pending_operations['log_activity'].clear()

    async def _batch_log_activity(self, activities: List[Dict]):
        """Execute batch activity logging"""
        from database_init import get_database
        db = await get_database()

        # Update last_activity_at for multiple users at once
        user_ids = list(set(a['user_id'] for a in activities))

        if user_ids:
            await db.execute("""
                UPDATE users
                SET last_activity_at = CURRENT_TIMESTAMP
                WHERE id = ANY($1::int[])
            """, user_ids)


# Global batch processor instance
_batch_processor: Optional[BatchProcessor] = None


async def get_batch_processor() -> BatchProcessor:
    """Get or create batch processor instance"""
    global _batch_processor

    if _batch_processor is None:
        _batch_processor = BatchProcessor(
            batch_size=100,
            flush_interval=0.5
        )
        await _batch_processor.start()

    return _batch_processor


async def stop_batch_processor():
    """Stop the batch processor"""
    global _batch_processor

    if _batch_processor:
        await _batch_processor.stop()
        _batch_processor = None


# Optimized batch queries
async def batch_get_users(telegram_ids: List[int]) -> Dict[int, Dict]:
    """Get multiple users in one query"""
    from database_init import get_database
    db = await get_database()

    if not telegram_ids:
        return {}

    # Use materialized view for batch query
    rows = await db.fetch("""
        SELECT * FROM user_limits_view
        WHERE telegram_id = ANY($1::bigint[])
    """, telegram_ids)

    return {row['telegram_id']: dict(row) for row in rows}


async def batch_check_limits(user_ids: List[int]) -> Dict[int, Tuple[int, int]]:
    """Check limits for multiple users at once"""
    from database_init import get_database
    db = await get_database()

    if not user_ids:
        return {}

    rows = await db.fetch("""
        SELECT
            u.telegram_id,
            COALESCE(v.beats_left, 0) as beats_left,
            COALESCE(v.loops_left, 0) as loops_left
        FROM users u
        LEFT JOIN user_limits_view v ON u.telegram_id = v.telegram_id
        WHERE u.id = ANY($1::int[])
    """, user_ids)

    return {
        row['telegram_id']: (row['beats_left'], row['loops_left'])
        for row in rows
    }


# =============================================================================
# N+1 FIX #18: Additional batch utilities for common N+1 patterns
# =============================================================================

async def batch_fetch_by_ids(
    db,
    table: str,
    ids: List[int],
    id_column: str = 'id',
    columns: str = '*'
) -> Dict[int, Dict[str, Any]]:
    """
    N+1 FIX #18: Fetch multiple records by IDs in a single query.

    Instead of:
        for id in ids:
            row = await db.fetchrow("SELECT * FROM users WHERE id = $1", id)

    Use:
        users = await batch_fetch_by_ids(db, 'users', ids)
    """
    if not ids:
        return {}

    unique_ids = list(set(ids))

    try:
        rows = await db.fetch(f"""
            SELECT {columns}
            FROM {table}
            WHERE {id_column} = ANY($1)
        """, unique_ids)

        return {row[id_column]: dict(row) for row in rows}

    except Exception as e:
        logger.error(f"batch_fetch_by_ids error: {e}")
        return {}


async def batch_fetch_subscriptions(db, subscription_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    """N+1 FIX #18: Fetch multiple subscriptions by IDs."""
    return await batch_fetch_by_ids(db, 'subscriptions', subscription_ids, 'id')


async def batch_reset_user_limits(db, user_ids: List[int]) -> int:
    """
    N+1 FIX #18: Reset limits for multiple users in a single query.

    Instead of:
        for user_id in user_ids:
            await db.reset_user_limits(user_id)  # N queries!

    Use:
        await batch_reset_user_limits(db, user_ids)  # 1 query!
    """
    if not user_ids:
        return 0

    try:
        await db.execute("""
            UPDATE user_subscriptions
            SET bits_used = 0,
                loops_used = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ANY($1)
        """, list(user_ids))

        logger.info(f"Batch reset limits for {len(user_ids)} users")
        return len(user_ids)

    except Exception as e:
        logger.error(f"batch_reset_user_limits error: {e}")
        return 0


async def prefetch_related(
    db,
    records: List[Dict[str, Any]],
    relations: Dict[str, Dict[str, str]]
) -> List[Dict[str, Any]]:
    """
    N+1 FIX #18: Prefetch related records to avoid N+1 queries.

    Args:
        db: Database connection
        records: List of main records
        relations: Dict of {
            'relation_name': {
                'table': 'related_table',
                'local_key': 'foreign_key_column',
                'foreign_key': 'id'
            }
        }

    Example:
        # Instead of N+1:
        for upgrade in upgrades:
            user = await db.get_user(upgrade['user_id'])  # N queries!

        # Use prefetch:
        upgrades = await prefetch_related(db, upgrades, {
            'user': {'table': 'users', 'local_key': 'user_id', 'foreign_key': 'id'},
            'subscription': {'table': 'subscriptions', 'local_key': 'subscription_id', 'foreign_key': 'id'}
        })
        # Now each upgrade has 'user' and 'subscription' attached (2 queries total!)
    """
    if not records:
        return records

    # Convert to dicts if needed
    records = [dict(r) if hasattr(r, 'items') else r for r in records]

    for relation_name, config in relations.items():
        # Collect all foreign keys
        foreign_keys = list(set(
            r[config['local_key']]
            for r in records
            if r.get(config['local_key'])
        ))

        if not foreign_keys:
            continue

        # Fetch all related records in one query
        related = await batch_fetch_by_ids(
            db,
            config['table'],
            foreign_keys,
            config['foreign_key']
        )

        # Attach to records
        for record in records:
            fk = record.get(config['local_key'])
            record[relation_name] = related.get(fk) if fk else None

    return records


async def batch_send_messages(
    bot,
    messages: List[Dict[str, Any]],
    max_concurrent: int = 10
) -> Dict[int, bool]:
    """
    N+1 FIX #18: Send messages to multiple users concurrently.

    Instead of:
        for user in users:
            await bot.send_message(user['telegram_id'], text)  # Sequential!

    Use:
        results = await batch_send_messages(bot, [
            {'chat_id': u['telegram_id'], 'text': text} for u in users
        ])  # Concurrent!
    """
    results = {}
    semaphore = asyncio.Semaphore(max_concurrent)

    async def send_one(msg: Dict[str, Any]) -> Tuple[int, bool]:
        chat_id = msg['chat_id']
        async with semaphore:
            try:
                await bot.send_message(
                    chat_id=chat_id,
                    text=msg['text'],
                    parse_mode=msg.get('parse_mode', 'HTML'),
                    reply_markup=msg.get('reply_markup')
                )
                return (chat_id, True)
            except Exception as e:
                logger.debug(f"Failed to send to {chat_id}: {e}")
                return (chat_id, False)

    # Run all sends concurrently with semaphore limiting
    tasks = [send_one(msg) for msg in messages]
    completed = await asyncio.gather(*tasks, return_exceptions=True)

    for result in completed:
        if isinstance(result, tuple):
            results[result[0]] = result[1]

    success_count = sum(1 for v in results.values() if v)
    logger.info(f"Batch sent {success_count}/{len(messages)} messages")

    return results