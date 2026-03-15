#!/usr/bin/env python3
"""
Materialized View Refresh Service
Automatically refreshes materialized views for optimal performance
"""

import asyncio
import asyncpg
from datetime import datetime
from typing import Optional
import os
from logger import get_logger

logger = get_logger("materialized_view_refresh")


class MaterializedViewRefreshService:
    """Service for refreshing materialized views periodically"""

    def __init__(self):
        self.running = False
        self.refresh_task = None
        self.refresh_interval = int(os.getenv('MATERIALIZED_VIEW_REFRESH_INTERVAL', 300))  # 5 minutes default
        # Check if PgBouncer is enabled
        use_pgbouncer = os.getenv('PGBOUNCER_ENABLED', 'true').lower() == 'true'
        port = int(os.getenv('PGBOUNCER_PORT', 6432)) if use_pgbouncer else int(os.getenv('DB_PORT', 5432))

        self.db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': port,
            'user': os.getenv('DB_USER'),
            'password': os.getenv('DB_PASSWORD', ''),
            'database': os.getenv('DB_NAME', 'telegram_bot')
        }
        self.stats = {
            'refresh_count': 0,
            'last_refresh': None,
            'total_time_ms': 0,
            'errors': 0
        }

    async def refresh_user_limits_view(self) -> bool:
        """Refresh the user_limits_view materialized view"""
        conn = None
        try:
            start_time = asyncio.get_event_loop().time()

            # Connect directly to PgBouncer
            conn = await asyncpg.connect(**self.db_config)

            # Use CONCURRENTLY to avoid locking reads
            await conn.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view")

            # Update statistics
            elapsed_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self.stats['refresh_count'] += 1
            self.stats['last_refresh'] = datetime.now()
            self.stats['total_time_ms'] += elapsed_ms

            logger.info(f"✅ Materialized view refreshed in {elapsed_ms:.2f}ms")
            return True

        except Exception as e:
            self.stats['errors'] += 1
            logger.error(f"Failed to refresh materialized view: {e}")
            return False
        finally:
            if conn:
                await conn.close()

    async def refresh_loop(self):
        """Main refresh loop"""
        logger.info(f"🔄 Starting materialized view refresh service (interval: {self.refresh_interval}s)")

        while self.running:
            try:
                # Refresh the view
                success = await self.refresh_user_limits_view()

                if success:
                    logger.debug(f"📊 Refresh stats: {self.stats}")

                # Wait for next refresh
                await asyncio.sleep(self.refresh_interval)

            except asyncio.CancelledError:
                logger.info("Refresh loop cancelled")
                break
            except Exception as e:
                logger.error(f"Unexpected error in refresh loop: {e}")
                await asyncio.sleep(60)  # Wait 1 minute on error

    async def start(self):
        """Start the refresh service"""
        if self.running:
            logger.warning("Refresh service already running")
            return

        self.running = True
        self.refresh_task = asyncio.create_task(self.refresh_loop())
        logger.info("✅ Materialized view refresh service started")

    async def stop(self):
        """Stop the refresh service"""
        if not self.running:
            return

        self.running = False

        if self.refresh_task:
            self.refresh_task.cancel()
            try:
                await self.refresh_task
            except asyncio.CancelledError:
                pass

        logger.info(f"🛑 Refresh service stopped. Total refreshes: {self.stats['refresh_count']}")

    def get_stats(self) -> dict:
        """Get refresh statistics"""
        return {
            **self.stats,
            'avg_refresh_time_ms': (
                self.stats['total_time_ms'] / self.stats['refresh_count']
                if self.stats['refresh_count'] > 0 else 0
            ),
            'running': self.running
        }


# Global instance
_refresh_service: Optional[MaterializedViewRefreshService] = None


async def initialize_refresh_service():
    """Initialize the global refresh service"""
    global _refresh_service

    if _refresh_service is None:
        _refresh_service = MaterializedViewRefreshService()
        await _refresh_service.start()

    return _refresh_service


async def get_refresh_service() -> MaterializedViewRefreshService:
    """Get the global refresh service instance"""
    global _refresh_service

    if _refresh_service is None:
        _refresh_service = await initialize_refresh_service()

    return _refresh_service


async def stop_refresh_service():
    """Stop the global refresh service"""
    global _refresh_service

    if _refresh_service:
        await _refresh_service.stop()
        _refresh_service = None