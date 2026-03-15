#!/usr/bin/env python3
"""
Dead Letter Queue (DLQ) for Failed Webhooks

Stores webhooks that failed processing for later analysis and retry.
Uses PostgreSQL for persistence with automatic cleanup of old entries.

Features:
- Persistent storage of failed webhooks
- Configurable retry attempts
- Automatic cleanup of old entries
- Metrics for monitoring
- Admin API for manual retry/inspection
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, asdict
from enum import Enum

logger = logging.getLogger(__name__)


class DLQStatus(str, Enum):
    """Status of DLQ entry."""
    PENDING = "pending"  # Waiting for retry
    RETRYING = "retrying"  # Currently being retried
    RESOLVED = "resolved"  # Successfully processed after retry
    FAILED = "failed"  # Max retries exceeded
    DISCARDED = "discarded"  # Manually discarded


@dataclass
class DLQEntry:
    """Dead Letter Queue entry."""
    id: Optional[int] = None
    provider: str = ""
    webhook_path: str = ""
    payload: Dict[str, Any] = None
    headers: Dict[str, str] = None
    error_message: str = ""
    error_type: str = ""
    status: str = DLQStatus.PENDING
    retry_count: int = 0
    max_retries: int = 3
    created_at: datetime = None
    updated_at: datetime = None
    next_retry_at: datetime = None
    resolved_at: datetime = None

    def __post_init__(self):
        if self.payload is None:
            self.payload = {}
        if self.headers is None:
            self.headers = {}
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.updated_at is None:
            self.updated_at = datetime.now()


class DeadLetterQueue:
    """
    Dead Letter Queue manager for failed webhooks.

    Usage:
        dlq = DeadLetterQueue()
        await dlq.initialize(db_pool)

        # Add failed webhook
        await dlq.add_failed_webhook(
            provider="aaio",
            webhook_path="/webhook/aaio",
            payload={"order_id": "123"},
            error=exception
        )

        # Get pending entries for retry
        entries = await dlq.get_pending_entries(limit=10)

        # Mark as resolved
        await dlq.mark_resolved(entry_id)
    """

    def __init__(self, max_retries: int = 3, retention_days: int = 30):
        self.pool = None
        self.max_retries = max_retries
        self.retention_days = retention_days
        self._cleanup_task: Optional[asyncio.Task] = None
        self._retry_task: Optional[asyncio.Task] = None
        self._initialized = False

        # Retry handlers by provider
        self._retry_handlers: Dict[str, callable] = {}

    async def initialize(self, pool) -> None:
        """Initialize DLQ with database pool and create table if needed."""
        self.pool = pool
        await self._ensure_table()
        self._initialized = True
        logger.info("Dead Letter Queue initialized")

    async def _ensure_table(self) -> None:
        """Create DLQ table if it doesn't exist."""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS webhook_dlq (
                    id SERIAL PRIMARY KEY,
                    provider VARCHAR(50) NOT NULL,
                    webhook_path VARCHAR(255) NOT NULL,
                    payload JSONB NOT NULL DEFAULT '{}',
                    headers JSONB NOT NULL DEFAULT '{}',
                    error_message TEXT,
                    error_type VARCHAR(255),
                    status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    max_retries INTEGER NOT NULL DEFAULT 3,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    next_retry_at TIMESTAMP,
                    resolved_at TIMESTAMP,

                    -- Indexes for common queries
                    CONSTRAINT valid_status CHECK (status IN ('pending', 'retrying', 'resolved', 'failed', 'discarded'))
                );

                CREATE INDEX IF NOT EXISTS idx_dlq_status ON webhook_dlq(status);
                CREATE INDEX IF NOT EXISTS idx_dlq_provider ON webhook_dlq(provider);
                CREATE INDEX IF NOT EXISTS idx_dlq_next_retry ON webhook_dlq(next_retry_at) WHERE status = 'pending';
                CREATE INDEX IF NOT EXISTS idx_dlq_created_at ON webhook_dlq(created_at);
            """)
            logger.info("DLQ table ensured")

    async def add_failed_webhook(
        self,
        provider: str,
        webhook_path: str,
        payload: Dict[str, Any],
        error: Exception,
        headers: Optional[Dict[str, str]] = None
    ) -> int:
        """
        Add a failed webhook to the DLQ.

        Args:
            provider: Payment provider name (e.g., 'aaio', 'cryptocloud')
            webhook_path: URL path of the webhook
            payload: Webhook payload data
            error: Exception that caused the failure
            headers: HTTP headers (optional, sensitive ones should be filtered)

        Returns:
            ID of the created DLQ entry
        """
        if not self._initialized:
            logger.warning("DLQ not initialized, cannot add entry")
            return -1

        # Calculate next retry time with exponential backoff
        # First retry after 5 min, then 15 min, then 45 min
        next_retry_at = datetime.now() + timedelta(minutes=5)

        # Filter sensitive headers
        safe_headers = self._filter_sensitive_headers(headers or {})

        try:
            async with self.pool.acquire() as conn:
                entry_id = await conn.fetchval("""
                    INSERT INTO webhook_dlq
                    (provider, webhook_path, payload, headers, error_message, error_type,
                     status, max_retries, next_retry_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                    RETURNING id
                """,
                    provider,
                    webhook_path,
                    json.dumps(payload),
                    json.dumps(safe_headers),
                    str(error)[:1000],  # Limit error message length
                    type(error).__name__,
                    DLQStatus.PENDING,
                    self.max_retries,
                    next_retry_at
                )

                logger.info(
                    f"DLQ: Added failed webhook - provider={provider}, "
                    f"path={webhook_path}, error={type(error).__name__}, id={entry_id}"
                )

                # Update metrics
                self._record_metric('added', provider)

                return entry_id

        except Exception as e:
            logger.error(f"DLQ: Failed to add entry: {e}")
            return -1

    def _filter_sensitive_headers(self, headers: Dict[str, str]) -> Dict[str, str]:
        """Filter out sensitive headers before storing."""
        sensitive_keys = {'authorization', 'x-api-key', 'cookie', 'x-secret'}
        return {
            k: '[REDACTED]' if k.lower() in sensitive_keys else v
            for k, v in headers.items()
        }

    async def get_pending_entries(self, limit: int = 10) -> List[DLQEntry]:
        """Get entries pending retry."""
        if not self._initialized:
            return []

        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT * FROM webhook_dlq
                    WHERE status = 'pending'
                      AND (next_retry_at IS NULL OR next_retry_at <= NOW())
                      AND retry_count < max_retries
                    ORDER BY created_at ASC
                    LIMIT $1
                """, limit)

                return [self._row_to_entry(row) for row in rows]

        except Exception as e:
            logger.error(f"DLQ: Failed to get pending entries: {e}")
            return []

    async def get_entry(self, entry_id: int) -> Optional[DLQEntry]:
        """Get a specific DLQ entry by ID."""
        if not self._initialized:
            return None

        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(
                    "SELECT * FROM webhook_dlq WHERE id = $1",
                    entry_id
                )
                return self._row_to_entry(row) if row else None

        except Exception as e:
            logger.error(f"DLQ: Failed to get entry {entry_id}: {e}")
            return None

    async def get_entries_by_provider(
        self,
        provider: str,
        status: Optional[str] = None,
        limit: int = 50
    ) -> List[DLQEntry]:
        """Get entries for a specific provider."""
        if not self._initialized:
            return []

        try:
            async with self.pool.acquire() as conn:
                if status:
                    rows = await conn.fetch("""
                        SELECT * FROM webhook_dlq
                        WHERE provider = $1 AND status = $2
                        ORDER BY created_at DESC
                        LIMIT $3
                    """, provider, status, limit)
                else:
                    rows = await conn.fetch("""
                        SELECT * FROM webhook_dlq
                        WHERE provider = $1
                        ORDER BY created_at DESC
                        LIMIT $2
                    """, provider, limit)

                return [self._row_to_entry(row) for row in rows]

        except Exception as e:
            logger.error(f"DLQ: Failed to get entries for {provider}: {e}")
            return []

    async def mark_retrying(self, entry_id: int) -> bool:
        """Mark entry as currently being retried."""
        return await self._update_status(entry_id, DLQStatus.RETRYING)

    async def mark_resolved(self, entry_id: int) -> bool:
        """Mark entry as successfully resolved."""
        if not self._initialized:
            return False

        try:
            async with self.pool.acquire() as conn:
                await conn.execute("""
                    UPDATE webhook_dlq
                    SET status = $1, resolved_at = NOW(), updated_at = NOW()
                    WHERE id = $2
                """, DLQStatus.RESOLVED, entry_id)

                logger.info(f"DLQ: Entry {entry_id} resolved")
                self._record_metric('resolved', '')
                return True

        except Exception as e:
            logger.error(f"DLQ: Failed to mark entry {entry_id} resolved: {e}")
            return False

    async def mark_retry_failed(self, entry_id: int, error: Exception) -> bool:
        """Mark a retry attempt as failed and schedule next retry or mark as failed."""
        if not self._initialized:
            return False

        try:
            async with self.pool.acquire() as conn:
                # Get current state
                row = await conn.fetchrow(
                    "SELECT retry_count, max_retries FROM webhook_dlq WHERE id = $1",
                    entry_id
                )
                if not row:
                    return False

                new_retry_count = row['retry_count'] + 1

                if new_retry_count >= row['max_retries']:
                    # Max retries exceeded - mark as failed
                    await conn.execute("""
                        UPDATE webhook_dlq
                        SET status = $1, retry_count = $2,
                            error_message = $3, updated_at = NOW()
                        WHERE id = $4
                    """, DLQStatus.FAILED, new_retry_count, str(error)[:1000], entry_id)

                    logger.warning(f"DLQ: Entry {entry_id} failed after {new_retry_count} retries")
                    self._record_metric('exhausted', '')
                else:
                    # Schedule next retry with exponential backoff
                    # 5min, 15min, 45min, etc.
                    backoff_minutes = 5 * (3 ** new_retry_count)
                    next_retry = datetime.now() + timedelta(minutes=backoff_minutes)

                    await conn.execute("""
                        UPDATE webhook_dlq
                        SET status = $1, retry_count = $2, next_retry_at = $3,
                            error_message = $4, updated_at = NOW()
                        WHERE id = $5
                    """, DLQStatus.PENDING, new_retry_count, next_retry,
                        str(error)[:1000], entry_id)

                    logger.info(
                        f"DLQ: Entry {entry_id} retry {new_retry_count} failed, "
                        f"next retry at {next_retry}"
                    )
                    self._record_metric('retry_failed', '')

                return True

        except Exception as e:
            logger.error(f"DLQ: Failed to update retry status for {entry_id}: {e}")
            return False

    async def discard(self, entry_id: int) -> bool:
        """Manually discard an entry (admin action)."""
        return await self._update_status(entry_id, DLQStatus.DISCARDED)

    async def _update_status(self, entry_id: int, status: str) -> bool:
        """Update entry status."""
        if not self._initialized:
            return False

        try:
            async with self.pool.acquire() as conn:
                await conn.execute("""
                    UPDATE webhook_dlq
                    SET status = $1, updated_at = NOW()
                    WHERE id = $2
                """, status, entry_id)
                return True

        except Exception as e:
            logger.error(f"DLQ: Failed to update status for {entry_id}: {e}")
            return False

    async def cleanup_old_entries(self) -> int:
        """Remove resolved/discarded entries older than retention period."""
        if not self._initialized:
            return 0

        try:
            cutoff = datetime.now() - timedelta(days=self.retention_days)

            async with self.pool.acquire() as conn:
                result = await conn.execute("""
                    DELETE FROM webhook_dlq
                    WHERE status IN ('resolved', 'discarded', 'failed')
                      AND created_at < $1
                """, cutoff)

                deleted = int(result.split()[-1]) if result else 0
                if deleted > 0:
                    logger.info(f"DLQ: Cleaned up {deleted} old entries")
                return deleted

        except Exception as e:
            logger.error(f"DLQ: Cleanup failed: {e}")
            return 0

    async def get_stats(self) -> Dict[str, Any]:
        """Get DLQ statistics."""
        if not self._initialized:
            return {}

        try:
            async with self.pool.acquire() as conn:
                # Count by status
                status_counts = await conn.fetch("""
                    SELECT status, COUNT(*) as count
                    FROM webhook_dlq
                    GROUP BY status
                """)

                # Count by provider
                provider_counts = await conn.fetch("""
                    SELECT provider, COUNT(*) as count
                    FROM webhook_dlq
                    WHERE status = 'pending'
                    GROUP BY provider
                """)

                # Oldest pending entry
                oldest = await conn.fetchval("""
                    SELECT MIN(created_at)
                    FROM webhook_dlq
                    WHERE status = 'pending'
                """)

                return {
                    'by_status': {row['status']: row['count'] for row in status_counts},
                    'pending_by_provider': {row['provider']: row['count'] for row in provider_counts},
                    'oldest_pending': oldest.isoformat() if oldest else None,
                    'retention_days': self.retention_days,
                    'max_retries': self.max_retries
                }

        except Exception as e:
            logger.error(f"DLQ: Failed to get stats: {e}")
            return {}

    def register_retry_handler(self, provider: str, handler: callable) -> None:
        """Register a retry handler for a specific provider."""
        self._retry_handlers[provider] = handler
        logger.info(f"DLQ: Retry handler registered for {provider}")

    async def start_background_tasks(self) -> None:
        """Start background cleanup and retry tasks."""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(
                self._cleanup_loop(),
                name="dlq_cleanup"
            )

        if self._retry_task is None or self._retry_task.done():
            self._retry_task = asyncio.create_task(
                self._retry_loop(),
                name="dlq_retry"
            )

        logger.info("DLQ background tasks started")

    async def stop_background_tasks(self) -> None:
        """Stop background tasks."""
        for task in [self._cleanup_task, self._retry_task]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        logger.info("DLQ background tasks stopped")

    async def _cleanup_loop(self) -> None:
        """Periodic cleanup of old entries."""
        while True:
            try:
                await asyncio.sleep(3600)  # Run every hour
                await self.cleanup_old_entries()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"DLQ cleanup loop error: {e}")
                await asyncio.sleep(60)

    async def _retry_loop(self) -> None:
        """Periodic retry of pending entries."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute
                await self._process_pending_retries()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"DLQ retry loop error: {e}")
                await asyncio.sleep(60)

    async def _process_pending_retries(self) -> None:
        """Process pending entries that are due for retry."""
        entries = await self.get_pending_entries(limit=5)

        for entry in entries:
            handler = self._retry_handlers.get(entry.provider)
            if not handler:
                logger.warning(f"DLQ: No retry handler for provider {entry.provider}")
                continue

            try:
                await self.mark_retrying(entry.id)
                success = await handler(entry.payload)

                if success:
                    await self.mark_resolved(entry.id)
                else:
                    await self.mark_retry_failed(entry.id, Exception("Handler returned False"))

            except Exception as e:
                logger.error(f"DLQ: Retry failed for entry {entry.id}: {e}")
                await self.mark_retry_failed(entry.id, e)

    def _row_to_entry(self, row) -> DLQEntry:
        """Convert database row to DLQEntry."""
        return DLQEntry(
            id=row['id'],
            provider=row['provider'],
            webhook_path=row['webhook_path'],
            payload=row['payload'] if isinstance(row['payload'], dict) else json.loads(row['payload'] or '{}'),
            headers=row['headers'] if isinstance(row['headers'], dict) else json.loads(row['headers'] or '{}'),
            error_message=row['error_message'],
            error_type=row['error_type'],
            status=row['status'],
            retry_count=row['retry_count'],
            max_retries=row['max_retries'],
            created_at=row['created_at'],
            updated_at=row['updated_at'],
            next_retry_at=row['next_retry_at'],
            resolved_at=row['resolved_at']
        )

    def _record_metric(self, action: str, provider: str) -> None:
        """Record DLQ metric."""
        try:
            from prometheus_client import Counter
            # Lazy init counter
            if not hasattr(self, '_dlq_counter'):
                self._dlq_counter = Counter(
                    'webhook_dlq_operations_total',
                    'Dead Letter Queue operations',
                    ['action', 'provider']
                )
            self._dlq_counter.labels(action=action, provider=provider).inc()
        except ImportError:
            pass


# Global DLQ instance
webhook_dlq = DeadLetterQueue()


async def initialize_dlq(pool) -> DeadLetterQueue:
    """Initialize the global DLQ instance."""
    await webhook_dlq.initialize(pool)
    return webhook_dlq


async def shutdown_dlq() -> None:
    """Shutdown the DLQ gracefully."""
    await webhook_dlq.stop_background_tasks()
    logger.info("Dead Letter Queue shutdown complete")
