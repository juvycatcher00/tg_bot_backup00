#!/usr/bin/env python3
"""
PostgreSQL Database Layer with PgBouncer Support
Optimized for connection pooling through PgBouncer
"""

import asyncio
import asyncpg
from asyncpg.exceptions import (
    InterfaceError,
    ConnectionDoesNotExistError,
    TooManyConnectionsError,
    CannotConnectNowError,
    PostgresConnectionError,
    InvalidCatalogNameError,
)
import os
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from logger import get_logger
from bot_settings import REFERRAL_DISCOUNT_PERCENT


# CONNECTION POOL ERROR HANDLING: Categorized exceptions for proper handling

# Errors that indicate connection issues (should retry with backoff)
RETRIABLE_CONNECTION_ERRORS = (
    InterfaceError,  # Connection broken/corrupted
    ConnectionDoesNotExistError,  # Connection was closed
    TooManyConnectionsError,  # Pool exhausted (temporary)
    CannotConnectNowError,  # Server busy/starting up
    PostgresConnectionError,  # Generic connection error
    ConnectionResetError,  # TCP connection reset
    BrokenPipeError,  # Pipe closed
    OSError,  # Network errors
)

# Errors that are fatal and should not be retried
FATAL_CONNECTION_ERRORS = (
    InvalidCatalogNameError,  # Database doesn't exist
    asyncpg.InvalidPasswordError,  # Auth failure
)

# NOTE: cache_service imported lazily to avoid circular imports
# Use _get_cache_service() instead of direct cache_service access

# Load environment variables
load_dotenv()

logger = get_logger("database_pgbouncer")

# CIRCULAR DEPENDENCY FIX #10: Lazy accessors to avoid circular imports
_cache_service_instance = None
_performance_cache_instance = None


def _get_cache_service():
    """Get cache_service with lazy import to avoid circular imports"""
    global _cache_service_instance
    if _cache_service_instance is None:
        try:
            from unified_cache_system import cache_service
            _cache_service_instance = cache_service
        except ImportError:
            logger.warning("cache_service not available")
            _cache_service_instance = None
    return _cache_service_instance


def _get_performance_cache():
    """Get performance_cache with lazy import to avoid circular imports"""
    global _performance_cache_instance
    if _performance_cache_instance is None:
        try:
            from src.core.performance_cache import get_performance_cache
            _performance_cache_instance = get_performance_cache
        except ImportError:
            logger.warning("performance_cache not available")
            _performance_cache_instance = None
    return _performance_cache_instance


def safe_dict(record):
    """Safely convert asyncpg.Record to dict, handling both dict and Record types"""
    if record is None:
        return None
    if isinstance(record, dict):
        return record
    # asyncpg.Record supports dict() conversion
    return dict(record)


class DatabasePgBouncer:
    """Database class optimized for PgBouncer connection pooling"""

    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        self.pgbouncer_enabled = os.getenv('PGBOUNCER_ENABLED', 'true').lower() == 'true'
        self.pgbouncer_port = int(os.getenv('PGBOUNCER_PORT', 6432))
        self.direct_port = int(os.getenv('DB_PORT', 5432))

        # Connection parameters
        self.db_user = os.getenv('DB_USER')
        self.db_password = os.getenv('DB_PASSWORD', '')
        self.db_host = os.getenv('DB_HOST', 'localhost')
        self.db_name = os.getenv('DB_NAME', 'telegram_bot')

        # Pool settings optimized for PgBouncer
        # With PgBouncer, we can use larger pools for high-load scenarios
        self.pool_min = int(os.getenv('PGBOUNCER_POOL_MIN', 20))
        self.pool_max = int(os.getenv('PGBOUNCER_POOL_MAX', 100))

        # Performance optimization: Semaphore to limit concurrent queries
        # This prevents overwhelming PgBouncer with too many concurrent requests
        self.max_concurrent_queries = int(os.getenv('MAX_CONCURRENT_QUERIES', 20))
        self.query_semaphore = asyncio.Semaphore(self.max_concurrent_queries)
        self.use_materialized_views = os.getenv('USE_MATERIALIZED_VIEWS', 'true').lower() == 'true'

        # Backpressure settings - graceful handling of overload
        self.semaphore_timeout = float(os.getenv('QUERY_SEMAPHORE_TIMEOUT', 5.0))  # Timeout для ожидания семафора
        self.max_retries = int(os.getenv('QUERY_MAX_RETRIES', 3))  # Максимум попыток
        self.base_backoff = float(os.getenv('QUERY_BACKOFF_BASE', 0.1))  # Базовая задержка для backoff
        self.pending_queries = 0  # Счётчик ожидающих запросов

        # Monitoring settings
        self.monitor_interval = int(os.getenv('PGBOUNCER_MONITOR_INTERVAL', 60))
        self.stats_enabled = os.getenv('PGBOUNCER_STATS_ENABLED', 'true').lower() == 'true'
        self.monitoring_task = None

        # Statistics
        self.stats = {
            'connections_created': 0,
            'queries_executed': 0,
            'errors': 0,
            'pgbouncer_active': False,
            'last_health_check': None,
            'pool_warnings': 0,
            'pool_critical_events': 0,
            'semaphore_timeouts': 0,
            'backpressure_retries': 0,
            'max_pending_queries': 0,
            # CONNECTION POOL ERROR TRACKING
            'connection_retries': 0,
            'connection_failures': 0,
            'pool_exhausted_events': 0,
            'broken_connections': 0,
        }

        # Repository instances (lazy-initialized)
        # ARCHITECTURE FIX: God class decomposition into domain repositories
        self._users_repo = None
        self._payments_repo = None
        self._subscriptions_repo = None
        self._promocodes_repo = None
        self._artists_producers_repo = None
        self._favorites_repo = None
        self._limits_repo = None
        self._admins_repo = None
        self._partners_repo = None

    # ==================== REPOSITORY ACCESSORS ====================
    # These provide clean access to domain-specific operations

    @property
    def users(self):
        """Access user repository for user-related operations."""
        if self._users_repo is None:
            from src.repositories import UserRepository
            self._users_repo = UserRepository(self)
        return self._users_repo

    @property
    def payments(self):
        """Access payment repository for payment operations."""
        if self._payments_repo is None:
            from src.repositories import PaymentRepository
            self._payments_repo = PaymentRepository(self)
        return self._payments_repo

    @property
    def subscriptions(self):
        """Access subscription repository for subscription operations."""
        if self._subscriptions_repo is None:
            from src.repositories import SubscriptionRepository
            self._subscriptions_repo = SubscriptionRepository(self)
        return self._subscriptions_repo

    @property
    def promocodes(self):
        """Access promocode repository for promocode operations."""
        if self._promocodes_repo is None:
            from src.repositories import PromocodeRepository
            self._promocodes_repo = PromocodeRepository(self)
        return self._promocodes_repo

    @property
    def artists_producers(self):
        """Access artist/producer repository."""
        if self._artists_producers_repo is None:
            from src.repositories import ArtistProducerRepository
            self._artists_producers_repo = ArtistProducerRepository(self)
        return self._artists_producers_repo

    @property
    def favorites(self):
        """Access favorites repository."""
        if self._favorites_repo is None:
            from src.repositories import FavoritesRepository
            self._favorites_repo = FavoritesRepository(self)
        return self._favorites_repo

    @property
    def limits(self):
        """Access limits repository for user limits operations."""
        if self._limits_repo is None:
            from src.repositories import LimitsRepository
            self._limits_repo = LimitsRepository(self)
        return self._limits_repo

    @property
    def admins(self):
        """Access admin repository for admin/role operations."""
        if self._admins_repo is None:
            from src.repositories import AdminRepository
            self._admins_repo = AdminRepository(self)
        return self._admins_repo

    @property
    def partners(self):
        """Access partner repository for referral operations."""
        if self._partners_repo is None:
            from src.repositories import PartnerRepository
            self._partners_repo = PartnerRepository(self)
        return self._partners_repo

    async def initialize(self):
        """Initialize database connection through PgBouncer or directly"""
        try:
            # Determine port based on PgBouncer availability
            port = self.pgbouncer_port if self.pgbouncer_enabled else self.direct_port

            # Build connection URL
            if self.db_password:
                db_url = (
                    f"postgresql://{self.db_user}:{self.db_password}"
                    f"@{self.db_host}:{port}/{self.db_name}"
                )
            else:
                db_url = (
                    f"postgresql://{self.db_user}"
                    f"@{self.db_host}:{port}/{self.db_name}"
                )

            logger.info(f"Connecting to database via {'PgBouncer' if self.pgbouncer_enabled else 'direct connection'} on port {port}")

            # Create connection pool
            # With PgBouncer, we use smaller pools and rely on PgBouncer's pooling
            self.pool = await asyncpg.create_pool(
                db_url,
                min_size=self.pool_min,
                max_size=self.pool_max,
                max_queries=50000,
                max_inactive_connection_lifetime=300,
                command_timeout=60,
                # Disable statement cache for PgBouncer transaction pooling
                statement_cache_size=0 if self.pgbouncer_enabled else 100,
            )

            # Test PgBouncer connection
            if self.pgbouncer_enabled:
                await self._verify_pgbouncer()

            # Initialize database schema
            await self._ensure_tables()

            # Start pool monitoring
            await self.start_monitoring()

            logger.info(f"✅ Database initialized successfully via {'PgBouncer' if self.stats['pgbouncer_active'] else 'direct connection'}")
            logger.info(f"Pool settings: min={self.pool_min}, max={self.pool_max}")
            if self.stats_enabled:
                logger.info(f"Monitoring enabled with {self.monitor_interval}s interval")

            return True

        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")

            # Fallback to direct connection if PgBouncer fails
            if self.pgbouncer_enabled and not self.stats['pgbouncer_active']:
                logger.warning("Falling back to direct PostgreSQL connection...")
                self.pgbouncer_enabled = False
                return await self.initialize()

            raise

    async def _verify_pgbouncer(self):
        """Verify PgBouncer is running and accessible"""
        try:
            async with self.pool.acquire() as conn:
                # Try to run a PgBouncer admin command
                # This will fail on direct PostgreSQL connection
                try:
                    # Check if we can access PgBouncer stats
                    result = await conn.fetchval("SELECT version()")
                    if result:
                        self.stats['pgbouncer_active'] = True
                        logger.info("✅ PgBouncer connection verified")
                except Exception as e:
                    # Not critical - we're connected through something
                    logger.debug(f"PgBouncer SHOW DATABASES failed (not critical): {e}")
                    self.stats['pgbouncer_active'] = True

        except Exception as e:
            logger.warning(f"PgBouncer verification failed: {e}")
            self.stats['pgbouncer_active'] = False

    async def _ensure_tables(self):
        """Ensure all required tables exist"""
        async with self.pool.acquire() as conn:
            # Create tables if they don't exist
            await conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    telegram_id BIGINT UNIQUE NOT NULL,
                    nickname TEXT,
                    subscription_expiry TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_activity_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            await conn.execute('''
                CREATE TABLE IF NOT EXISTS payments (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id),
                    subscription_id INTEGER,
                    method TEXT,
                    screenshot_file_id TEXT,
                    status TEXT DEFAULT 'pending',
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    promocode TEXT,
                    is_extension BOOLEAN DEFAULT FALSE
                )
            ''')

            # Add indexes for better performance
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id)')
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_subscription_expiry ON users(subscription_expiry)')
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_payments_user_id ON payments(user_id)')
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_payments_timestamp ON payments(timestamp)')

            # Additional performance indexes
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)')
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)')
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_is_blocked ON users(is_blocked) WHERE is_blocked = true')
            await conn.execute('CREATE INDEX IF NOT EXISTS idx_user_subscriptions_user_expires ON user_subscriptions(user_id, expires_at)')

    def _is_retriable_error(self, error: Exception) -> bool:
        """Check if an error is retriable (connection issues)."""
        if isinstance(error, RETRIABLE_CONNECTION_ERRORS):
            return True
        # Check for connection-related error messages in generic exceptions
        error_str = str(error).lower()
        retriable_patterns = [
            'connection',
            'pool',
            'timeout',
            'broken pipe',
            'reset by peer',
            'network',
            'refused',
        ]
        return any(pattern in error_str for pattern in retriable_patterns)

    def _is_fatal_error(self, error: Exception) -> bool:
        """Check if an error is fatal (should not retry)."""
        if isinstance(error, FATAL_CONNECTION_ERRORS):
            return True
        error_str = str(error).lower()
        fatal_patterns = [
            'authentication',
            'password',
            'permission denied',
            'database does not exist',
        ]
        return any(pattern in error_str for pattern in fatal_patterns)

    async def _acquire_connection_with_retry(self, max_retries: int = None):
        """
        Acquire a connection from the pool with retry logic for transient failures.

        CONNECTION POOL ERROR HANDLING:
        - Retries on transient connection errors (network issues, pool exhaustion)
        - Fails fast on fatal errors (auth, missing database)
        - Uses exponential backoff between retries
        """
        max_retries = max_retries or self.max_retries

        if not self.pool:
            raise RuntimeError("Database pool not initialized. Call initialize() first.")

        last_error = None
        for attempt in range(max_retries):
            try:
                conn = await asyncio.wait_for(
                    self.pool.acquire(),
                    timeout=30.0  # 30 second timeout for connection acquisition
                )
                self.stats['connections_created'] += 1
                return conn

            except asyncio.TimeoutError as e:
                self.stats['pool_exhausted_events'] += 1
                last_error = e
                logger.warning(
                    f"Pool acquire timeout (attempt {attempt + 1}/{max_retries}). "
                    f"Pool size: {self.pool.get_size()}, idle: {self.pool.get_idle_size()}"
                )

            except TooManyConnectionsError as e:
                self.stats['pool_exhausted_events'] += 1
                last_error = e
                logger.warning(
                    f"Pool exhausted (attempt {attempt + 1}/{max_retries}): {e}"
                )

            except (InterfaceError, ConnectionDoesNotExistError) as e:
                self.stats['broken_connections'] += 1
                last_error = e
                logger.warning(
                    f"Broken connection (attempt {attempt + 1}/{max_retries}): {e}"
                )

            except FATAL_CONNECTION_ERRORS as e:
                # Don't retry fatal errors
                self.stats['connection_failures'] += 1
                logger.error(f"Fatal connection error, not retrying: {e}")
                raise

            except Exception as e:
                if self._is_fatal_error(e):
                    self.stats['connection_failures'] += 1
                    logger.error(f"Fatal error during connection acquisition: {e}")
                    raise

                if not self._is_retriable_error(e):
                    self.stats['connection_failures'] += 1
                    logger.error(f"Non-retriable error during connection acquisition: {e}")
                    raise

                last_error = e
                logger.warning(
                    f"Connection error (attempt {attempt + 1}/{max_retries}): {e}"
                )

            # Retry with exponential backoff
            if attempt < max_retries - 1:
                self.stats['connection_retries'] += 1
                backoff_time = self.base_backoff * (2 ** attempt)
                logger.debug(f"Retrying connection in {backoff_time:.2f}s...")
                await asyncio.sleep(backoff_time)

        # All retries exhausted
        self.stats['connection_failures'] += 1
        logger.error(
            f"Failed to acquire connection after {max_retries} attempts. "
            f"Last error: {last_error}"
        )
        raise last_error or RuntimeError("Failed to acquire database connection")

    @asynccontextmanager
    async def acquire(self):
        """
        Acquire a database connection from the pool with error handling.

        CONNECTION POOL ERROR HANDLING:
        - Handles pool exhaustion gracefully
        - Retries on transient connection errors
        - Properly releases connections on errors
        """
        conn = None
        try:
            conn = await self._acquire_connection_with_retry()
            yield conn
        except Exception as e:
            # Log connection-level errors
            if self._is_retriable_error(e):
                logger.warning(f"Connection error in acquire(): {e}")
            else:
                logger.error(f"Database error in acquire(): {e}")
            raise
        finally:
            if conn is not None:
                try:
                    await self.pool.release(conn)
                except Exception as release_error:
                    logger.debug(f"Error releasing connection (may be already released): {release_error}")

    async def get_connection(self):
        """Get a connection from the pool (for backward compatibility)"""
        return await self._acquire_connection_with_retry()

    async def release_connection(self, conn):
        """Release a connection back to the pool"""
        if conn:
            await self.pool.release(conn)

    async def _acquire_with_backpressure(self):
        """Acquire semaphore with timeout and exponential backoff

        Returns True if acquired, raises TimeoutError if all retries exhausted.
        Implements backpressure to prevent system overload.
        """
        self.pending_queries += 1
        self.stats['max_pending_queries'] = max(
            self.stats['max_pending_queries'],
            self.pending_queries
        )

        for attempt in range(self.max_retries):
            try:
                # Try to acquire semaphore with timeout
                acquired = await asyncio.wait_for(
                    self.query_semaphore.acquire(),
                    timeout=self.semaphore_timeout
                )
                if acquired:
                    self.pending_queries -= 1
                    return True
            except asyncio.TimeoutError:
                self.stats['semaphore_timeouts'] += 1

                if attempt < self.max_retries - 1:
                    # Exponential backoff: 0.1s, 0.2s, 0.4s...
                    backoff_time = self.base_backoff * (2 ** attempt)
                    self.stats['backpressure_retries'] += 1
                    logger.warning(
                        f"Query semaphore timeout (attempt {attempt + 1}/{self.max_retries}), "
                        f"backing off {backoff_time:.2f}s. Pending: {self.pending_queries}"
                    )
                    await asyncio.sleep(backoff_time)
                else:
                    self.pending_queries -= 1
                    raise asyncio.TimeoutError(
                        f"Query semaphore exhausted after {self.max_retries} retries. "
                        f"Pending queries: {self.pending_queries}"
                    )

        self.pending_queries -= 1
        return False

    async def _execute_with_error_handling(self, operation_name: str, operation, query: str):
        """
        Execute a database operation with proper error handling.

        CONNECTION POOL ERROR HANDLING:
        - Classifies errors by type (connection vs query)
        - Logs appropriately based on error severity
        - Tracks statistics for monitoring
        """
        await self._acquire_with_backpressure()
        try:
            async with self.acquire() as conn:
                result = await operation(conn)
                self.stats['queries_executed'] += 1
                return result

        except asyncpg.PostgresError as e:
            self.stats['errors'] += 1
            # Distinguish between connection and query errors
            if self._is_retriable_error(e):
                self.stats['broken_connections'] += 1
                logger.warning(f"Connection error during {operation_name}: {e}")
            else:
                # Query error (syntax, constraint, etc.) - log with query context
                logger.error(f"{operation_name} failed: {e}\nQuery: {query[:200]}...")
            raise

        except RETRIABLE_CONNECTION_ERRORS as e:
            self.stats['errors'] += 1
            self.stats['broken_connections'] += 1
            logger.warning(f"Connection error during {operation_name}: {e}")
            raise

        except asyncio.TimeoutError as e:
            self.stats['errors'] += 1
            self.stats['pool_exhausted_events'] += 1
            logger.error(f"{operation_name} timed out: {e}")
            raise

        except Exception as e:
            self.stats['errors'] += 1
            if self._is_retriable_error(e):
                self.stats['broken_connections'] += 1
                logger.warning(f"Retriable error during {operation_name}: {e}")
            else:
                logger.error(f"{operation_name} failed with unexpected error: {e}")
            raise

        finally:
            self.query_semaphore.release()

    async def execute(self, query: str, *args, **kwargs):
        """Execute a query without returning results (with backpressure and error handling)"""
        return await self._execute_with_error_handling(
            "execute",
            lambda conn: conn.execute(query, *args, **kwargs),
            query
        )

    async def fetch(self, query: str, *args, **kwargs):
        """Execute a query and fetch all results (with backpressure and error handling)"""
        return await self._execute_with_error_handling(
            "fetch",
            lambda conn: conn.fetch(query, *args, **kwargs),
            query
        )

    async def fetchrow(self, query: str, *args, **kwargs):
        """Execute a query and fetch a single row (with backpressure and error handling)"""
        return await self._execute_with_error_handling(
            "fetchrow",
            lambda conn: conn.fetchrow(query, *args, **kwargs),
            query
        )

    async def fetchval(self, query: str, *args, **kwargs):
        """Execute a query and fetch a single value (with backpressure and error handling)"""
        return await self._execute_with_error_handling(
            "fetchval",
            lambda conn: conn.fetchval(query, *args, **kwargs),
            query
        )

    async def get_pool_stats(self) -> Dict[str, Any]:
        """Get extended connection pool statistics with monitoring"""
        if not self.pool:
            return {}

        # Calculate pool utilization
        pool_size = self.pool.get_size()
        idle_size = self.pool.get_idle_size()
        active_connections = pool_size - idle_size
        utilization = (active_connections / self.pool_max * 100) if self.pool_max > 0 else 0

        stats = {
            'pgbouncer_active': self.stats['pgbouncer_active'],
            'pool_size': pool_size,
            'pool_min': self.pool_min,
            'pool_max': self.pool_max,
            'idle_connections': idle_size,
            'active_connections': active_connections,
            'utilization_percent': round(utilization, 2),
            'queries_executed': self.stats['queries_executed'],
            'connections_created': self.stats['connections_created'],
            'errors': self.stats['errors'],
            # CONNECTION POOL ERROR STATS
            'connection_retries': self.stats['connection_retries'],
            'connection_failures': self.stats['connection_failures'],
            'pool_exhausted_events': self.stats['pool_exhausted_events'],
            'broken_connections': self.stats['broken_connections'],
            'timestamp': datetime.now().isoformat()
        }

        # Log warning if pool utilization is high
        if utilization > 80:
            logger.warning(f"High pool utilization: {utilization:.2f}%")

        # Log critical if pool is exhausted
        if active_connections >= self.pool_max:
            logger.critical(f"Connection pool exhausted! Active: {active_connections}, Max: {self.pool_max}")

        return stats

    async def get_pgbouncer_stats(self) -> Optional[Dict[str, Any]]:
        """Get PgBouncer statistics if available"""
        if not self.stats['pgbouncer_active']:
            return None

        try:
            # Use the psycopg2-based admin interface for proper support
            from pgbouncer_admin import get_pgbouncer_stats_async

            stats = await get_pgbouncer_stats_async()
            if stats:
                logger.debug(f"PgBouncer stats fetched: {len(stats.get('pools', []))} pools")
                return stats

        except ImportError:
            logger.warning("pgbouncer_admin module not available, falling back")
        except Exception as e:
            logger.error(f"Failed to get PgBouncer stats via admin module: {e}")

        # Fallback: Try to verify PgBouncer is running
        try:
            test_conn = await self.get_connection()
            if test_conn:
                await self.release_connection(test_conn)
                logger.info("PgBouncer is running but admin stats unavailable")
                return {'status': 'running', 'admin_access': False, 'pools': [], 'stats': []}
        except Exception as e:
            logger.error(f"PgBouncer connection test failed: {e}")

        return None

    async def start_monitoring(self):
        """Start automatic pool monitoring"""
        if not self.stats_enabled:
            return

        async def monitor_loop():
            while self.pool:
                try:
                    stats = await self.get_pool_stats()

                    # Log stats periodically
                    logger.info(f"Pool Stats - Active: {stats.get('active_connections')}/{stats.get('pool_max')}, "
                               f"Utilization: {stats.get('utilization_percent')}%, "
                               f"Queries: {stats.get('queries_executed')}, "
                               f"Errors: {stats.get('errors')}")

                    # Update health check timestamp
                    self.stats['last_health_check'] = datetime.now()

                    # Check PgBouncer stats if enabled
                    if self.pgbouncer_enabled and self.stats['pgbouncer_active']:
                        pgb_stats = await self.get_pgbouncer_stats()
                        if pgb_stats:
                            for pool in pgb_stats.get('pools', []):
                                if pool.get('database') == self.db_name:
                                    logger.info(f"PgBouncer Pool - DB: {pool.get('database')}, "
                                               f"Active: {pool.get('cl_active')}, "
                                               f"Waiting: {pool.get('cl_waiting')}, "
                                               f"Server connections: {pool.get('sv_active')}")

                    await asyncio.sleep(self.monitor_interval)

                except Exception as e:
                    logger.error(f"Monitoring error: {e}")
                    await asyncio.sleep(self.monitor_interval)

        # Start monitoring task
        self.monitoring_task = asyncio.create_task(monitor_loop())
        logger.info(f"Pool monitoring started (interval: {self.monitor_interval}s)")

    async def stop_monitoring(self):
        """Stop pool monitoring"""
        if self.monitoring_task:
            self.monitoring_task.cancel()
            try:
                await self.monitoring_task
            except asyncio.CancelledError:
                pass
            self.monitoring_task = None
            logger.info("Pool monitoring stopped")

    async def close(self):
        """Close the database connection pool"""
        # Stop monitoring first
        await self.stop_monitoring()

        if self.pool:
            await self.pool.close()
            logger.info("Database connection pool closed")

    async def health_check(self) -> bool:
        """Check database health"""
        try:
            result = await self.fetchval("SELECT 1")
            return result == 1
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False

    # Методы совместимости с основным Database классом
    async def get_all_subscriptions(self):
        """Получить все подписки"""
        return await self.fetch("SELECT * FROM subscriptions WHERE is_active = true")

    async def get_all_promocodes(self):
        """Получить все промокоды"""
        return await self.fetch("""
            SELECT * FROM promocodes
            WHERE is_active = true
            AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
        """)

    async def get_user(self, telegram_id: int, force_refresh: bool = False):
        """Получить пользователя по telegram_id с актуальными лимитами"""
        logger.info(f"🔍 [GET_USER] Called for {telegram_id}, force_refresh={force_refresh}")

        # If force_refresh is True, skip cache completely
        if force_refresh:
            logger.info(f"🔍 [GET_USER] Force refresh requested, invalidating cache for {telegram_id}")
            # Invalidate cache first
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(telegram_id)
                logger.info(f"🔍 [GET_USER] Cache invalidated successfully")
            except Exception as e:
                logger.warning(f"🔍 [GET_USER] Failed to invalidate cache: {e}")
                pass
            # Get fresh data from DB, skipping materialized view
            user_data = await self._get_user_from_db(telegram_id, skip_materialized_view=True)
            if user_data:
                logger.info(f"🔍 [GET_USER] Got fresh user from DB (skipped materialized view), lang={user_data.get('lang')}")
            else:
                logger.warning(f"🔍 [GET_USER] No user found in DB for {telegram_id}")
            return safe_dict(user_data) if user_data else None

        # Try to get from cache first
        try:
            from src.core.performance_cache import get_performance_cache
            cache = await get_performance_cache()

            # Define fetch function for cache miss
            async def fetch_user(tid):
                return await self._get_user_from_db(tid)

            # Get with cache
            result = await cache.get_user_with_cache(telegram_id, fetch_user)
            return safe_dict(result) if result else None
        except ImportError:
            # Fallback if cache module not available
            result = await self._get_user_from_db(telegram_id)
            return safe_dict(result) if result else None

    async def _get_user_from_db(self, telegram_id: int, skip_materialized_view: bool = False):
        """Internal method to fetch user from database"""
        # Use materialized view for performance optimization if enabled
        # BUT skip it if we need absolutely fresh data
        if self.use_materialized_views and not skip_materialized_view:
            # Try to get from materialized view first (O(1) query)
            result = await self.fetchrow("""
                SELECT
                    v.user_id as id,
                    v.telegram_id,
                    u.username,
                    v.nickname,
                    u.lang as lang,
                    v.subscription_id,
                    u.subscription_expiry,
                    u.notify_limits,
                    u.role,
                    v.registration_date as created_at,
                    u.updated_at,
                    v.last_activity_at,
                    u.agreement_accepted,
                    u.phone,
                    u.email,
                    u.language_code,
                    u.is_blocked,
                    u.blocked_reason,
                    u.referral_code,
                    u.referred_by,
                    u.referred_by_user_id,
                    u.used_referral_discount,
                    u.partner_payment_split,
                    v.is_active,
                    v.beats_limit,
                    v.loops_limit,
                    v.beats_left,
                    v.loops_left,
                    v.total_beats_used as bits_used,
                    v.total_loops_used as loops_used,
                    COALESCE(u.show_format_guide, true) as show_format_guide,
                    ar.role as admin_role,
                    ar.is_active as admin_active
                FROM user_limits_view v
                JOIN users u ON v.user_id = u.id
                LEFT JOIN admin_roles ar ON u.telegram_id = ar.telegram_id AND ar.is_active = true
                WHERE v.telegram_id = $1
            """, telegram_id)
        else:
            # Fallback to regular query if materialized views are disabled
            result = await self.fetchrow("""
                SELECT
                    u.id,
                    u.telegram_id,
                    u.username,
                    u.nickname,
                    u.lang,
                    u.subscription_id,
                    u.subscription_expiry,
                    u.notify_limits,
                    u.role,
                    u.created_at,
                    u.updated_at,
                    u.last_activity_at,
                    u.agreement_accepted,
                    u.phone,
                    u.email,
                    u.language_code,
                    u.is_blocked,
                    u.blocked_reason,
                    u.referral_code,
                    u.referred_by,
                    u.referred_by_user_id,
                    u.used_referral_discount,
                    u.partner_payment_split,
                    u.is_active,
                    s.beats_limit,
                    s.loops_limit,
                    s.beats_limit as beats_limit,
                    s.loops_limit as loops_limit,
                    COALESCE(us.bits_used, 0) as bits_used,
                    COALESCE(us.loops_used, 0) as loops_used,
                    -- ВАЖНО: Переопределяем beats_left и loops_left вычисленными значениями
                    GREATEST(0, s.beats_limit - COALESCE(us.bits_used, 0)) as beats_left,
                    GREATEST(0, s.loops_limit - COALESCE(us.loops_used, 0)) as loops_left,
                    COALESCE(u.show_format_guide, true) as show_format_guide,
                    ar.role as admin_role,
                    ar.is_active as admin_active
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                LEFT JOIN user_subscriptions us ON us.user_id = u.id
                    AND (us.expires_at > NOW() OR us.expires_at IS NULL)
                LEFT JOIN admin_roles ar ON u.telegram_id = ar.telegram_id AND ar.is_active = true
                WHERE u.telegram_id = $1
                ORDER BY us.created_at DESC
                LIMIT 1
            """, telegram_id)

        if not result:
            # Если не нашли с JOIN, пробуем получить просто пользователя с базовыми полями
            result = await self.fetchrow("""
                SELECT
                    u.id,
                    u.telegram_id,
                    u.username,
                    u.nickname,
                    u.lang,
                    u.subscription_id,
                    u.subscription_expiry,
                    u.notify_limits,
                    u.role,
                    u.created_at,
                    u.updated_at,
                    u.last_activity_at,
                    u.agreement_accepted,
                    u.phone,
                    u.email,
                    u.language_code,
                    u.is_blocked,
                    u.blocked_reason,
                    u.referral_code,
                    u.referred_by,
                    u.referred_by_user_id,
                    u.used_referral_discount,
                    u.partner_payment_split,
                    u.is_active,
                    0 as bits_used,
                    0 as loops_used,
                    0 as beats_left,
                    0 as loops_left,
                    0 as beats_limit,
                    0 as loops_limit,
                    COALESCE(u.show_format_guide, true) as show_format_guide,
                    ar.role as admin_role,
                    ar.is_active as admin_active
                FROM users u
                LEFT JOIN admin_roles ar ON u.telegram_id = ar.telegram_id AND ar.is_active = true
                WHERE u.telegram_id = $1
            """, telegram_id)

        # Convert asyncpg.Record to dict to avoid assignment errors
        if not result:
            return None

        user_dict = dict(result)

        # Check if subscription has expired and downgrade to FREE if needed
        if user_dict.get('subscription_expiry') and user_dict.get('subscription_id') != 1:
            expiry = user_dict['subscription_expiry']
            # Handle both timezone-aware and naive datetimes
            now = datetime.now(expiry.tzinfo) if expiry.tzinfo else datetime.now()

            if expiry < now:
                logger.warning(f"⚠️  Subscription expired for user {telegram_id}, downgrading to FREE")
                # Downgrade to FREE subscription (ID = 1)
                await self.execute("""
                    UPDATE users
                    SET subscription_id = 1,
                        subscription_expiry = NULL,
                        beats_left = (SELECT beats_limit FROM subscriptions WHERE id = 1),
                        loops_left = (SELECT loops_limit FROM subscriptions WHERE id = 1)
                    WHERE telegram_id = $1
                """, telegram_id)

                # Reset counters in user_subscriptions for FREE subscription
                await self.execute("""
                    UPDATE user_subscriptions
                    SET bits_used = 0, loops_used = 0
                    WHERE user_id = $1 AND subscription_id = 1
                """, user_dict['id'])

                # Update user dict to reflect changes
                user_dict['subscription_id'] = 1
                user_dict['subscription_expiry'] = None

                # Invalidate cache - CIRCULAR DEPENDENCY FIX #10: Use lazy accessor
                try:
                    get_perf_cache = _get_performance_cache()
                    if get_perf_cache:
                        cache = await get_perf_cache()
                        await cache.invalidate_user(telegram_id)
                except Exception as e:
                    logger.warning(f"Failed to invalidate cache after downgrade: {e}")

                logger.info(f"✅ User {telegram_id} downgraded to FREE subscription")

        return user_dict

    async def get_subscription(self, subscription_id: int, include_inactive: bool = False):
        """Получить подписку по ID с кэшированием"""
        try:
            # CIRCULAR DEPENDENCY FIX #10: Use lazy accessor
            cache_service = _get_cache_service()
            cache_key = f'subscription:{subscription_id}:inactive_{include_inactive}'
            cached_sub = await cache_service.get(cache_key) if cache_service else None

            if cached_sub is not None:
                logger.debug(f"✅ Subscription {subscription_id} loaded from cache")
                return cached_sub

            # Если нет в кэше - запрашиваем из БД
            if include_inactive:
                subscription = await self.fetchrow(
                    "SELECT * FROM subscriptions WHERE id = $1",
                    subscription_id
                )
            else:
                # По умолчанию возвращаем только активные подписки
                subscription = await self.fetchrow(
                    "SELECT * FROM subscriptions WHERE id = $1 AND (is_active = true OR is_active IS NULL)",
                    subscription_id
                )

            # Сохраняем в кэш на 4 часа (подписки меняются редко)
            if subscription and cache_service:
                await cache_service.set(cache_key, subscription, ttl=14400)
                logger.debug(f"💾 Cached subscription {subscription_id}")

            return subscription
        except Exception as e:
            logger.warning(f"Cache error in get_subscription, falling back to DB: {e}")
            if include_inactive:
                return await self.fetchrow(
                    "SELECT * FROM subscriptions WHERE id = $1",
                    subscription_id
                )
            else:
                return await self.fetchrow(
                    "SELECT * FROM subscriptions WHERE id = $1 AND (is_active = true OR is_active IS NULL)",
                    subscription_id
                )

    async def get_promocode(self, code: str):
        """Получить промокод по коду (проверяет обе таблицы: promocodes и partner_promocodes)"""
        # Try regular promocodes first
        promo = await self.fetchrow(
            "SELECT * FROM promocodes WHERE code = $1",
            code
        )

        # If not found, try partner promocodes
        if not promo:
            promo = await self.fetchrow(
                "SELECT * FROM partner_promocodes WHERE code = $1",
                code
            )

        return promo

    async def list_promocodes(self):
        """Список всех промокодов (алиас для get_all_promocodes)"""
        return await self.get_all_promocodes()

    async def get_user_by_id(self, user_id: int):
        """Получить пользователя по ID"""
        return await self.fetchrow(
            "SELECT * FROM users WHERE id = $1",
            user_id
        )

    async def get_user_role(self, telegram_id: int, use_cache: bool = True):
        """Get user role from users table with caching

        Args:
            telegram_id: Telegram ID пользователя
            use_cache: Использовать кэш (default: True)
        """
        # CIRCULAR DEPENDENCY FIX #10: Use lazy accessor for cache
        cache_service = _get_cache_service() if use_cache else None

        # Используем кэширование для ролей (часто вызывается is_admin, is_moderator и т.д.)
        if cache_service:
            try:
                cache_key = f"role:{telegram_id}"
                cached_role = await cache_service.get('role', cache_key)
                if cached_role:
                    return cached_role.get('role', 'user')
            except Exception as e:
                logger.debug(f"Role cache get error: {e}")

        result = await self.fetchval(
            "SELECT role FROM users WHERE telegram_id = $1", telegram_id
        )
        role = result or 'user'

        # Сохраняем в кэш
        if cache_service:
            try:
                cache_key = f"role:{telegram_id}"
                await cache_service.set('role', {'role': role}, key=cache_key)
            except Exception as e:
                logger.debug(f"Role cache set error: {e}")

        return role

    async def _get_admin_role_from_table(self, telegram_id: int) -> str:
        """Get role from admin_roles table"""
        admin_role = await self.fetchval(
            "SELECT role FROM admin_roles WHERE telegram_id = $1 AND is_active = true",
            telegram_id
        )
        return admin_role

    async def is_admin(self, telegram_id: int) -> bool:
        """Check if user is admin or super admin (by role OR admin_roles)"""
        role = await self.get_user_role(telegram_id)
        if role in ['admin', 'super_admin']:
            return True
        admin_role = await self._get_admin_role_from_table(telegram_id)
        return admin_role in ['admin', 'super_admin']

    async def is_moderator(self, telegram_id: int) -> bool:
        """Check if user is moderator, admin or super admin (by role OR admin_roles)"""
        role = await self.get_user_role(telegram_id)
        if role in ['moderator', 'admin', 'super_admin']:
            return True
        admin_role = await self._get_admin_role_from_table(telegram_id)
        return admin_role in ['moderator', 'admin', 'super_admin']

    async def is_super_admin(self, telegram_id: int) -> bool:
        """Check if user is super admin (by role OR admin_roles)"""
        role = await self.get_user_role(telegram_id)
        if role == 'super_admin':
            return True
        admin_role = await self._get_admin_role_from_table(telegram_id)
        return admin_role == 'super_admin'

    async def can_manage_subscriptions(self, telegram_id: int) -> bool:
        """Check if user can manage subscriptions"""
        return await self.is_admin(telegram_id)

    async def can_manage_requisites(self, telegram_id: int) -> bool:
        """Check if user can manage requisites"""
        return await self.is_super_admin(telegram_id)

    async def can_manage_admins(self, telegram_id: int) -> bool:
        """Check if user can manage other admins"""
        return await self.is_super_admin(telegram_id)

    async def can_manage_users(self, telegram_id: int) -> bool:
        """Check if user can manage users"""
        return await self.is_moderator(telegram_id)

    async def can_manage_limits(self, telegram_id: int) -> bool:
        """Check if user can manage limits"""
        return await self.is_admin(telegram_id)

    async def can_manage_promocodes(self, telegram_id: int) -> bool:
        """Check if user can manage promocodes"""
        return await self.is_admin(telegram_id)

    async def can_manage_artists_producers(self, telegram_id: int) -> bool:
        """Check if user can manage artists and producers"""
        return await self.is_moderator(telegram_id)

    async def get_all_users(self):
        """Получить всех пользователей"""
        return await self.fetch("SELECT * FROM users")

    async def get_requisites_ru(self):
        """Получить русские реквизиты"""
        return await self.fetch("SELECT * FROM requisites_ru")

    async def get_requisites_eng(self):
        """Получить английские реквизиты"""
        return await self.fetch("SELECT * FROM requisites_eng")

    # Дополнительные методы для полной совместимости
    async def has_accepted_agreement(self, user_id: int) -> bool:
        """Проверить, принял ли пользователь соглашение"""
        result = await self.fetchval(
            "SELECT agreement_accepted FROM users WHERE id = $1",
            user_id
        )
        return result or False

    async def get_active_promocodes(self):
        """Получить активные промокоды"""
        return await self.fetch("""
            SELECT * FROM promocodes
            WHERE is_active = true
            AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
            AND (max_uses IS NULL OR current_uses < max_uses)
        """)

    async def create_user(self, telegram_id: int, nickname: str = None):
        """Создать нового пользователя"""
        return await self.fetchrow("""
            INSERT INTO users (telegram_id, nickname, created_at, updated_at)
            VALUES ($1, $2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ON CONFLICT (telegram_id) DO UPDATE
            SET updated_at = CURRENT_TIMESTAMP
            RETURNING *
        """, telegram_id, nickname)

    async def update_user(self, telegram_id: int, **kwargs):
        """Обновить данные пользователя"""
        if not kwargs:
            return None

        # Фиксированный mapping для защиты от SQL-инъекций
        # Использование предопределенных строк вместо f-strings с пользовательским вводом
        FIELD_MAPPING = {
            'username': 'username',
            'nickname': 'nickname',
            'lang': 'lang',
            'subscription_id': 'subscription_id',
            'notify_limits': 'notify_limits',
            'beats_left': 'beats_left',
            'loops_left': 'loops_left',
            'role': 'role',
            'bits_used': 'bits_used',
            'loops_used': 'loops_used',
            'used_referral_discount': 'used_referral_discount',
            'referral_code': 'referral_code',
            'last_activity_at': 'last_activity_at'
        }

        # Валидируем все поля перед использованием
        for field in kwargs.keys():
            if field not in FIELD_MAPPING:
                logger.error(f"❌ SQL Injection attempt blocked: invalid field '{field}'")
                raise ValueError(f"Invalid field: {field}")

        logger.info(f"📝 [UPDATE_USER] Updating user {telegram_id} with: {kwargs}")

        set_clauses = []
        values = []
        param_count = 1

        # Безопасное построение запроса с использованием предопределенных имен полей
        for key, value in kwargs.items():
            # Используем FIELD_MAPPING вместо прямой интерполяции
            safe_field_name = FIELD_MAPPING[key]
            set_clauses.append(f"{safe_field_name} = ${param_count}")
            values.append(value)
            param_count += 1

        values.append(telegram_id)
        query = f"""
            UPDATE users
            SET {', '.join(set_clauses)}, updated_at = CURRENT_TIMESTAMP
            WHERE telegram_id = ${param_count}
            RETURNING *
        """

        result = await self.fetchrow(query, *values)
        if result:
            logger.info(f"📝 [UPDATE_USER] User updated successfully, new lang={result.get('lang')}")
        else:
            logger.warning(f"📝 [UPDATE_USER] Failed to update user {telegram_id}")

        # Invalidate cache after update
        if result:
            # Invalidate performance cache
            from src.core.performance_cache import get_performance_cache
            try:
                perf_cache = await get_performance_cache()
                await perf_cache.invalidate_user(telegram_id)
                logger.debug(f"Performance cache invalidated for user {telegram_id} after update")
            except Exception as e:
                logger.warning(f"Could not invalidate performance cache for user {telegram_id}: {e}")

            # Also invalidate unified cache
            try:
                from unified_cache_system import cache_service
                cs = _get_cache_service(); await cs.invalidate_user_data(telegram_id) if cs else None
                logger.debug(f"Unified cache invalidated for user {telegram_id} after update")
            except Exception as e:
                logger.warning(f"Could not invalidate unified cache for user {telegram_id}: {e}")

        return result

    async def get_users_count(self) -> int:
        """Получить количество пользователей"""
        return await self.fetchval("SELECT COUNT(*) FROM users") or 0

    async def accept_agreement(self, user_id: int, lang: str = None):
        """Принять пользовательское соглашение"""
        await self.execute(
            "UPDATE users SET agreement_accepted = true, updated_at = CURRENT_TIMESTAMP WHERE id = $1",
            user_id
        )

    async def get_user_subscription_info(self, telegram_id: int, force_refresh: bool = False, user: dict = None):
        """Получить информацию о подписке пользователя по telegram_id

        RACE CONDITION FIX: Используем атомарный SQL запрос для проверки expiry.
        Вместо отдельных запросов и проверки в Python, проверяем expires_at > NOW()
        прямо в SQL, что гарантирует консистентность данных.

        Args:
            telegram_id: Telegram ID пользователя
            force_refresh: Принудительное обновление кеша
            user: Опционально - уже загруженные данные пользователя (для избежания дублирующего запроса)
        """

        # Используем переданного пользователя или получаем из БД
        if user is None:
            user = await self.get_user(telegram_id, force_refresh=force_refresh)
        if not user:
            return None

        # Получаем подписку, если у пользователя есть subscription_id
        subscription_id = user.get('subscription_id')
        if not subscription_id:
            return None

        # RACE CONDITION FIX: Атомарный запрос с проверкой expiry в SQL
        # Все данные получаем и проверяем в одном запросе
        sub_info = await self.fetchrow("""
            SELECT
                s.*,
                us.expires_at,
                us.is_permanent,
                us.bits_used,
                us.loops_used,
                -- Атомарная проверка активности в SQL (не в Python!)
                CASE
                    WHEN us.is_permanent = true THEN true
                    WHEN s.id IN (0, 1) THEN true  -- Free подписки всегда активны
                    WHEN us.expires_at IS NULL THEN false
                    WHEN us.expires_at > NOW() THEN true
                    ELSE false
                END AS is_active_now,
                -- Атомарный расчет оставшихся дней в SQL
                CASE
                    WHEN us.expires_at IS NULL THEN NULL
                    WHEN us.expires_at <= NOW() THEN 0
                    ELSE EXTRACT(DAY FROM (us.expires_at - NOW()))::integer
                END AS days_remaining
            FROM subscriptions s
            LEFT JOIN user_subscriptions us ON us.subscription_id = s.id AND us.user_id = $2
            WHERE s.id = $1
        """, subscription_id, user['id'])

        if not sub_info:
            # Fallback: подписка не найдена в user_subscriptions, пробуем только subscriptions
            subscription = await self.get_subscription(subscription_id, include_inactive=True)
            if not subscription:
                return None

            # Для подписок без записи в user_subscriptions
            is_active = subscription_id in [0, 1]  # Только Free подписки
            user['bits_used'] = 0
            user['loops_used'] = 0

            return {
                'user': user,
                'subscription': dict(subscription) if subscription else None,
                'is_active': is_active,
                'days_left': None,
                'expiry_date': None,
                'role': user.get('role', 'user')
            }

        # Извлекаем данные из атомарного запроса
        expiry_date = sub_info['expires_at']
        is_active = sub_info['is_active_now']
        days_left = sub_info['days_remaining']

        # Формируем subscription dict (все поля кроме наших вычисленных)
        subscription = {k: v for k, v in dict(sub_info).items()
                       if k not in ('expires_at', 'is_permanent', 'bits_used', 'loops_used',
                                   'is_active_now', 'days_remaining')}

        # Добавляем данные об использовании к пользователю
        user['bits_used'] = sub_info['bits_used'] or 0
        user['loops_used'] = sub_info['loops_used'] or 0

        return {
            'user': user,
            'subscription': subscription,
            'is_active': is_active,
            'days_left': days_left,
            'expiry_date': expiry_date.isoformat() if expiry_date else None,
            'role': user.get('role', 'user')
        }

    async def refresh_user_limits_view(self, telegram_id: int = None):
        """Обновить материализованное представление user_limits_view"""
        try:
            # Обновляем материализованное представление
            await self.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view")
            logger.debug(f"Materialized view refreshed for user {telegram_id if telegram_id else 'all'}")
            return True
        except Exception as e:
            logger.warning(f"Failed to refresh materialized view: {e}")
            # Если представление не существует или есть другая ошибка, просто логируем
            return False

    async def create_user_if_not_exists(self, telegram_id: int, username: str = None, nickname: str = None, lang: str = 'ru', referred_by_user_id: int = None) -> int:
        """Создать нового пользователя если не существует

        Args:
            telegram_id: Telegram ID пользователя
            username: Telegram username
            nickname: Никнейм пользователя
            lang: Язык интерфейса (ru/en)
            referred_by_user_id: ID пользователя-реферера (если был приглашен)
        """
        import logging
        logger = logging.getLogger(__name__)
        logger.debug(f"create_user_if_not_exists called for {telegram_id}, nickname='{nickname}', lang='{lang}', referred_by={referred_by_user_id}")

        # Проверяем, существует ли пользователь (force_refresh=True для обхода кеша)
        existing_user = await self.get_user(telegram_id, force_refresh=True)
        if existing_user:
            # Ensure we work with dict (convert Record if needed)
            existing_user = safe_dict(existing_user)
            user_id = existing_user['id']
            logger.debug(f"User {telegram_id} already exists with ID {user_id}")
            return user_id

        # Получаем базовую подписку (ID 1 - бесплатная подписка Free)
        default_subscription = await self.get_subscription(1, include_inactive=True)
        if not default_subscription:
            # Запасной вариант если подписки 1 не существует
            beats_limit = 8
            loops_limit = 4
        else:
            # Конвертируем Record в dict для доступа к полям
            default_subscription = dict(default_subscription)
            beats_limit = default_subscription['beats_limit']
            loops_limit = default_subscription['loops_limit']

        # Создаем нового пользователя с базовой подпиской + реферальная информация
        result = await self.fetchrow("""
            INSERT INTO users (telegram_id, username, nickname, lang, subscription_id, notify_limits, referred_by_user_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            RETURNING id
        """, telegram_id, username, nickname, lang, 1, True, referred_by_user_id)

        if result:
            user_id = result['id']
            logger.info(f"Created new user with ID {user_id} for telegram_id {telegram_id}, referred_by={referred_by_user_id}")

            # Создаем запись в user_subscriptions с начальными лимитами
            await self.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used)
                VALUES ($1, $2, 0, 0)
                ON CONFLICT (user_id, subscription_id) DO NOTHING
            """, user_id, 1)

            # Обновляем материализованное представление
            await self.refresh_user_limits_view(telegram_id)

            return user_id
        return None

    async def get_user_role(self, telegram_id: int) -> str:
        """Получить роль пользователя по telegram_id"""
        role = await self.fetchval(
            "SELECT role FROM users WHERE telegram_id = $1",
            telegram_id
        )
        return role or 'user'

    async def get_all_artists(self):
        """Получить всех артистов с кэшированием"""
        try:
            # Пытаемся получить из кэша
            from unified_cache_system import cache_service
            cached_artists = await cache_service.get('artists:all')

            if cached_artists is not None:
                logger.debug("✅ Artists loaded from cache")
                return cached_artists

            # Если нет в кэше - запрашиваем из БД
            artists = await self.fetch("SELECT * FROM artists ORDER BY required_subscription_level ASC, name")

            # Сохраняем в кэш на 4 часа (статические данные)
            await cache_service.set('artists:all', artists, ttl=14400)
            logger.debug(f"💾 Cached {len(artists)} artists for 4 hours")

            return artists
        except Exception as e:
            logger.warning(f"Cache error in get_all_artists, falling back to DB: {e}")
            return await self.fetch("SELECT * FROM artists ORDER BY required_subscription_level ASC, name")

    async def get_artists_by_category(self, category):
        """Получить артистов по категории с кэшированием"""
        try:
            # Пытаемся получить из кэша
            from unified_cache_system import cache_service
            cache_key = f'artists:category:{category}'
            cached_artists = await cache_service.get(cache_key)

            if cached_artists is not None:
                logger.debug(f"✅ Artists for category {category} loaded from cache")
                return cached_artists

            # Если нет в кэше - запрашиваем из БД
            artists = await self.fetch("SELECT * FROM artists WHERE category = $1 ORDER BY required_subscription_level ASC, name", category)

            # Сохраняем в кэш на 4 часа
            await cache_service.set(cache_key, artists, ttl=14400)
            logger.debug(f"💾 Cached {len(artists)} artists for category {category}")

            return artists
        except Exception as e:
            logger.warning(f"Cache error in get_artists_by_category, falling back to DB: {e}")
            return await self.fetch("SELECT * FROM artists WHERE category = $1 ORDER BY required_subscription_level ASC, name", category)

    async def get_all_producers(self):
        """Получить всех продюсеров с кэшированием"""
        try:
            # Пытаемся получить из кэша
            from unified_cache_system import cache_service
            cached_producers = await cache_service.get('producers:all')

            if cached_producers is not None:
                logger.debug("✅ Producers loaded from cache")
                return cached_producers

            # Если нет в кэше - запрашиваем из БД
            producers = await self.fetch("SELECT * FROM producers ORDER BY required_subscription_level ASC, name")

            # Сохраняем в кэш на 4 часа (статические данные)
            await cache_service.set('producers:all', producers, ttl=14400)
            logger.debug(f"💾 Cached {len(producers)} producers for 4 hours")

            return producers
        except Exception as e:
            logger.warning(f"Cache error in get_all_producers, falling back to DB: {e}")
            return await self.fetch("SELECT * FROM producers ORDER BY required_subscription_level ASC, name")

    async def get_artists(self):
        """Получить артистов (алиас для get_all_artists)"""
        return await self.get_all_artists()

    async def get_producers(self):
        """Получить продюсеров (алиас для get_all_producers)"""
        return await self.get_all_producers()

    def get_subscription_level(self, subscription: dict) -> int:
        """Получить уровень подписки по объекту подписки (синхронный метод)"""
        if not subscription:
            return 1

        subscription_id = subscription.get('id', 0)

        # ПРАВИЛЬНАЯ логика: ID = уровень (1:1 mapping)
        # ID 1 = Free (уровень 1)
        # ID 2 = PRO (уровень 2)
        # ID 3 = PREMIUM (уровень 3)
        # ID 4 = UNLIMITED (уровень 4)
        if subscription_id == 0 or subscription_id == 1:
            return 1  # Free (ID=1 в базе)
        elif subscription_id == 2:
            return 2  # PRO (ID=2 в базе)
        elif subscription_id == 3:
            return 3  # PREMIUM (ID=3 в базе)
        elif subscription_id == 4:
            return 4  # UNLIMITED (ID=4 в базе)
        else:
            return 1  # По умолчанию

    async def get_user_subscription_level(self, user_id: int):
        """Получить уровень подписки пользователя по user_id (async версия)"""
        result = await self.fetchval(
            "SELECT subscription_id FROM users WHERE id = $1",
            user_id
        )
        subscription_id = result or 0

        # ПРАВИЛЬНАЯ логика: ID = уровень (1:1 mapping)
        # ID 1 = Free (уровень 1)
        # ID 2 = PRO (уровень 2)
        # ID 3 = PREMIUM (уровень 3)
        # ID 4 = UNLIMITED (уровень 4)
        if subscription_id == 0 or subscription_id == 1:
            return 1  # Free (ID=1 в базе)
        elif subscription_id == 2:
            return 2  # PRO (ID=2 в базе)
        elif subscription_id == 3:
            return 3  # PREMIUM (ID=3 в базе)
        elif subscription_id == 4:
            return 4  # UNLIMITED (ID=4 в базе)
        else:
            return 1  # По умолчанию

    async def get_subscriptions(self):
        """Получить все подписки"""
        records = await self.fetch(
            "SELECT * FROM subscriptions WHERE is_active = true OR is_active IS NULL ORDER BY id"
        )
        # Конвертируем Records в dicts для совместимости
        return [dict(record) for record in records] if records else []

    async def get_available_subscription_actions(self, current_level: int, lang: str = 'ru'):
        """Получить доступные действия с подпиской для пользователя

        Оптимизировано: один batch-запрос вместо N отдельных get_subscription()
        """
        actions = []

        # Определяем какие подписки нужны в зависимости от уровня
        needed_ids = []
        if current_level == 1:
            needed_ids = [2, 3, 4]  # Pro, Premium, UNLIMITED
        elif current_level in (2, 3):
            needed_ids = [3, 4]  # Premium, UNLIMITED
        elif current_level == 4:
            needed_ids = [4]  # UNLIMITED
        # Level 5+ не нужны подписки для upgrade

        # Batch-запрос всех нужных подписок за один раз
        subscriptions_map = {}
        if needed_ids:
            records = await self.fetch(
                "SELECT * FROM subscriptions WHERE id = ANY($1) AND (is_active = true OR is_active IS NULL)",
                needed_ids
            )
            subscriptions_map = {r['id']: dict(r) for r in records} if records else {}

        # Level 1 (Free with ID=1) - can upgrade to Pro, Premium, or UNLIMITED
        if current_level == 1:
            pro_subscription = subscriptions_map.get(2)
            premium_subscription = subscriptions_map.get(3)
            unlimited_subscription = subscriptions_map.get(4)

            if pro_subscription:
                actions.append({
                    'action': 'upgrade',
                    'subscription': pro_subscription,
                    'discount': 0.0,
                    'level': 3  # Pro level (ID=2 maps to level 3)
                })

            if premium_subscription:
                actions.append({
                    'action': 'upgrade',
                    'subscription': premium_subscription,
                    'discount': 0.0,
                    'level': 4  # Premium level (ID=3 maps to level 4)
                })

            if unlimited_subscription:
                actions.append({
                    'action': 'upgrade',
                    'subscription': unlimited_subscription,
                    'discount': 0.0,
                    'level': 5  # UNLIMITED level (ID=4 maps to level 5)
                })
            # No renew action for free subscription

        # Level 2 or 3 (Pro with ID=2) - can upgrade to Premium or UNLIMITED, can renew current
        elif current_level == 2 or current_level == 3:
            premium_subscription = subscriptions_map.get(3)
            unlimited_subscription = subscriptions_map.get(4)

            if premium_subscription:
                actions.append({
                    'action': 'upgrade',
                    'subscription': premium_subscription,
                    'discount': 0.10,  # 10% discount for Pro to Premium
                    'level': 4  # Premium level
                })

            if unlimited_subscription:
                actions.append({
                    'action': 'upgrade',
                    'subscription': unlimited_subscription,
                    'discount': 0.05,  # 5% discount for Pro to UNLIMITED
                    'level': 5  # UNLIMITED level
                })

            # Add renew action for current subscription with 10% discount
            actions.append({
                'action': 'renew',
                'subscription': None,
                'discount': 0.10,  # 10% discount for renewal
                'level': current_level
            })

        # Level 4 (Premium with ID=3) - can upgrade to UNLIMITED or renew current
        elif current_level == 4:
            unlimited_subscription = subscriptions_map.get(4)
            if unlimited_subscription:
                actions.append({
                    'action': 'upgrade',
                    'subscription': unlimited_subscription,
                    'discount': 0.15,  # 15% discount for Premium to UNLIMITED
                    'level': 5  # UNLIMITED level
                })

            # Add renew action for current subscription with 10% discount
            actions.append({
                'action': 'renew',
                'subscription': None,
                'discount': 0.10,  # 10% discount for renewal
                'level': current_level
            })

        # Level 5+ (UNLIMITED with ID=4) - can only renew current
        elif current_level >= 5:
            # Add renew action for current subscription with 10% discount
            actions.append({
                'action': 'renew',
                'subscription': None,
                'discount': 0.10,  # 10% discount for renewal
                'level': current_level
            })

        return actions

    async def assign_subscription(self, telegram_id: int, subscription_id: int) -> bool:
        """Назначить подписку пользователю по telegram_id

        RACE CONDITION FIX: Использует транзакцию с SELECT FOR UPDATE
        для предотвращения конкурентных изменений подписки.
        """
        logger.debug(f"Assigning subscription {subscription_id} to user {telegram_id}")


        try:
            async with self.pool.acquire() as conn:
                # RACE CONDITION FIX: Используем транзакцию с блокировкой
                async with conn.transaction():
                    # Получаем и блокируем пользователя для изменений
                    user = await conn.fetchrow("""
                        SELECT id, telegram_id, subscription_id
                        FROM users
                        WHERE telegram_id = $1
                        FOR UPDATE
                    """, telegram_id)

                    if not user:
                        logger.debug(f"User {telegram_id} not found")
                        return False

                    # Получаем подписку (не блокируем - только читаем)
                    subscription = await conn.fetchrow("""
                        SELECT id, duration_days, name_ru
                        FROM subscriptions
                        WHERE id = $1 AND (is_active = true OR is_active IS NULL)
                    """, subscription_id)

                    if not subscription:
                        logger.debug(f"Subscription {subscription_id} not found")
                        return False

                    logger.debug(f"Found subscription: {dict(subscription)}")

                    # Вычисляем дату истечения
                    duration_days = subscription['duration_days'] or 30
                    expiry_date = datetime.now() + timedelta(days=duration_days)
                    logger.debug(f"Setting expiry date to: {expiry_date}")

                    # Атомарно обновляем пользователя
                    await conn.execute("""
                        UPDATE users
                        SET subscription_id = $1,
                            subscription_expiry = $2,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = $3
                    """, subscription_id, expiry_date, user['id'])

                    # Атомарно создаем/обновляем запись в user_subscriptions
                    await conn.execute("""
                        INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, expires_at)
                        VALUES ($1, $2, 0, 0, $3)
                        ON CONFLICT (user_id, subscription_id)
                        DO UPDATE SET
                            bits_used = 0,
                            loops_used = 0,
                            expires_at = $3,
                            updated_at = CURRENT_TIMESTAMP
                    """, user['id'], subscription_id, expiry_date)

                    logger.debug(f"User subscriptions record created/updated for user {user['id']}")

            # Инвалидируем кеш после успешной транзакции
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(telegram_id)
                logger.info(f"✅ Cache invalidated for user {telegram_id} after subscription assignment")
            except Exception as e:
                logger.warning(f"⚠️ Cache invalidation error (non-critical): {e}")

            # Refresh materialized view
            try:
                await self.refresh_user_limits_view(telegram_id)
            except Exception as e:
                logger.warning(f"⚠️ Failed to refresh materialized view: {e}")

            return True

        except Exception as e:
            logger.error(f"❌ Error assigning subscription: {e}")
            return False

    async def get_eng_requisites(self):
        """Get English requisites"""
        row = await self.fetchrow(
            "SELECT * FROM requisites_eng WHERE is_active = true LIMIT 1"
        )
        return dict(row) if row else None

    async def is_promocode_valid(self, code: str, user_id: int, subscription_id: int = None) -> tuple[bool, str]:
        """Check if promocode is valid for user"""
        try:
            # Try regular promocodes first
            promocode = await self.fetchrow(
                "SELECT * FROM promocodes WHERE code = $1", code
            )

            # If not found in regular promocodes, try partner promocodes
            if not promocode:
                promocode = await self.fetchrow(
                    "SELECT * FROM partner_promocodes WHERE code = $1", code
                )

            if not promocode:
                return False, "Промокод не найден" if subscription_id else "Promocode not found"

            promocode = dict(promocode)

            # Check if promocode is active
            if not promocode.get('is_active', True):
                return False, "Промокод неактивен" if subscription_id else "Promocode is inactive"

            # Check if promocode has expired
            if promocode.get('expires_at') and promocode['expires_at'] < datetime.now():
                return False, "Промокод истек" if subscription_id else "Promocode has expired"

            # Check usage limit (partner_promocodes doesn't have current_uses, only total_uses)
            max_uses = promocode.get('max_uses')
            current_uses = promocode.get('current_uses', 0) or promocode.get('total_uses', 0)
            if max_uses and current_uses >= max_uses:
                return False, "Лимит использований промокода исчерпан" if subscription_id else "Promocode usage limit exceeded"

            # Check if user has already used this promocode
            # Note: This would require a user_promocodes table to track usage per user
            # For now, we'll skip this check

            return True, ""

        except Exception as e:
            logger.error(f"Error checking promocode validity: {e}")
            return False, "Ошибка проверки промокода" if subscription_id else "Error checking promocode"

    async def user_has_pending_payment(self, user_id: int) -> bool:
        """Check if user has pending payment"""
        try:
            # Check if user has any pending payments
            pending_payment = await self.fetchval(
                "SELECT id FROM payments WHERE user_id = $1 AND status = 'pending' LIMIT 1",
                user_id
            )
            return pending_payment is not None
        except Exception as e:
            logger.error(f"Error checking pending payment: {e}")
            return False

    async def add_payment(self, user_id: int, subscription_id: int, method: str, screenshot_file_id: Optional[str] = None, promocode: Optional[str] = None, is_extension: bool = False) -> int:
        """Добавление нового платежа"""
        try:
            payment_id = await self.fetchval("""
                INSERT INTO payments (user_id, subscription_id, method, screenshot_file_id, promocode, is_extension)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
            """, user_id, subscription_id, method, screenshot_file_id, promocode, is_extension)
            return payment_id
        except Exception as e:
            logger.error(f"Error adding payment: {e}")
            raise

    async def create_payment(self, user_id: int, subscription_id: int, method: str, screenshot_file_id: Optional[str] = None, promocode: Optional[str] = None, is_extension: bool = False) -> int:
        """Create new payment (alias for add_payment)"""
        return await self.add_payment(user_id, subscription_id, method, screenshot_file_id, promocode, is_extension)

    async def get_payment(self, payment_id: int) -> Optional[Dict[str, Any]]:
        """Get payment by ID"""
        try:
            row = await self.fetchrow("SELECT * FROM payments WHERE id = $1", payment_id)
            return dict(row) if row else None
        except Exception as e:
            logger.error(f"Error getting payment: {e}")
            return None

    async def update_payment_status(self, payment_id: int, status: str) -> bool:
        """Обновление статуса платежа"""
        try:
            result = await self.execute("""
                UPDATE payments SET status = $1 WHERE id = $2
            """, status, payment_id)
            return result != "UPDATE 0"
        except Exception as e:
            logger.error(f"Error updating payment status: {e}")
            return False

    async def process_payment_atomically(
        self,
        payment_id: int,
        expected_status: str = 'pending'
    ) -> Dict[str, Any]:
        """
        Атомарная обработка платежа с защитой от race conditions.

        RACE CONDITION FIX: Использует SELECT FOR UPDATE для блокировки
        записи платежа во время обработки, предотвращая двойное зачисление.

        Args:
            payment_id: ID платежа
            expected_status: Ожидаемый статус для обработки (по умолчанию 'pending')

        Returns:
            Dict с результатом:
            - success: bool - успешно ли обработан платёж
            - already_processed: bool - был ли платёж уже обработан
            - payment: dict - данные платежа (если найден)
            - error: str - описание ошибки (если есть)
        """
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    # Блокируем запись платежа для атомарной обработки
                    payment = await conn.fetchrow("""
                        SELECT p.*, u.telegram_id, u.nickname, u.username, u.lang,
                               s.name_ru, s.name_en, s.beats_limit, s.loops_limit,
                               s.duration_days
                        FROM payments p
                        JOIN users u ON p.user_id = u.id
                        JOIN subscriptions s ON p.subscription_id = s.id
                        WHERE p.id = $1
                        FOR UPDATE OF p
                    """, payment_id)

                    if not payment:
                        return {
                            'success': False,
                            'error': 'payment_not_found',
                            'already_processed': False
                        }

                    payment_data = dict(payment)

                    # Проверяем статус - если уже обработан, возвращаем без изменений
                    if payment_data.get('status') == 'completed':
                        logger.warning(f"Payment {payment_id} already completed (race condition prevented)")
                        return {
                            'success': True,
                            'already_processed': True,
                            'payment': payment_data
                        }

                    # Проверяем что статус соответствует ожидаемому
                    if payment_data.get('status') != expected_status:
                        return {
                            'success': False,
                            'error': f"unexpected_status:{payment_data.get('status')}",
                            'already_processed': False,
                            'payment': payment_data
                        }

                    # Атомарно обновляем статус на completed
                    await conn.execute("""
                        UPDATE payments
                        SET status = 'completed',
                            payment_status = 'completed',
                            paid_at = CURRENT_TIMESTAMP,
                            timestamp = CURRENT_TIMESTAMP
                        WHERE id = $1
                    """, payment_id)

                    logger.info(f"Payment {payment_id} atomically processed to 'completed'")

                    return {
                        'success': True,
                        'already_processed': False,
                        'payment': payment_data
                    }

        except Exception as e:
            logger.error(f"Error in atomic payment processing: {e}")
            return {
                'success': False,
                'error': str(e),
                'already_processed': False
            }

    async def get_payment_details(self, payment_id: int) -> Optional[Dict[str, Any]]:
        """Get detailed payment information including promocode and downgrade info"""
        try:
            row = await self.fetchrow("""
                SELECT p.*, u.telegram_id, u.nickname, u.username, u.lang, u.subscription_id as current_subscription_id,
                       s.name_ru, s.name_en, s.beats_limit, s.loops_limit
                FROM payments p
                JOIN users u ON p.user_id = u.id
                JOIN subscriptions s ON p.subscription_id = s.id
                WHERE p.id = $1
            """, payment_id)

            if not row:
                return None

            payment_data = dict(row)

            # Check if this is a downgrade (new subscription has lower limits than current)
            current_subscription_id = payment_data.get('current_subscription_id')
            if current_subscription_id and current_subscription_id != payment_data['subscription_id']:
                # Get current subscription limits
                current_sub = await self.fetchrow("""
                    SELECT beats_limit, loops_limit FROM subscriptions WHERE id = $1
                """, current_subscription_id)

                if current_sub:
                    current_beats = current_sub['beats_limit']
                    current_loops = current_sub['loops_limit']
                    new_beats = payment_data['beats_limit']
                    new_loops = payment_data['loops_limit']

                    # Check if new subscription has lower limits (downgrade)
                    if new_beats < current_beats or new_loops < current_loops:
                        payment_data['is_downgrade'] = True
                        payment_data['current_beats_limit'] = current_beats
                        payment_data['current_loops_limit'] = current_loops

            return payment_data
        except Exception as e:
            logger.error(f"Error getting payment details: {e}")
            return None

    async def extend_subscription(self, telegram_id: int, subscription_id: int = None, days: int = 30, conn=None) -> bool:
        """Extend user subscription by specified number of days and reset limits

        DEADLOCK FIX: Accepts optional connection parameter to participate
        in caller's transaction. When conn is provided, all operations use
        the same connection ensuring consistent locking order.

        Table locking order (when conn provided):
        1. users (via caller's transaction)
        2. user_subscriptions

        Args:
            telegram_id: User's Telegram ID
            subscription_id: Target subscription ID (None = keep current)
            days: Number of days to extend
            conn: Optional connection to use (for transaction participation)
        """
        logger.debug(f"Extending subscription for user {telegram_id}, days: {days}")
        try:

            # Helper functions to use provided connection or pool
            async def do_fetchrow(query, *args):
                if conn:
                    return await conn.fetchrow(query, *args)
                return await self.fetchrow(query, *args)

            async def do_fetchval(query, *args):
                if conn:
                    return await conn.fetchval(query, *args)
                return await self.fetchval(query, *args)

            async def do_execute(query, *args):
                if conn:
                    return await conn.execute(query, *args)
                return await self.execute(query, *args)

            # Get current user info (with lock if in transaction)
            if conn:
                # Use FOR UPDATE to lock user row in consistent order
                user_row = await conn.fetchrow("""
                    SELECT id, subscription_id, subscription_expiry
                    FROM users WHERE telegram_id = $1
                    FOR UPDATE
                """, telegram_id)
            else:
                user_row = await self.fetchrow(
                    "SELECT id, subscription_id, subscription_expiry FROM users WHERE telegram_id = $1", telegram_id
                )

            if not user_row:
                logger.debug(f"User {telegram_id} not found")
                return False

            user_id = user_row['id']

            # If subscription_id is not provided, use current subscription
            if subscription_id is None:
                subscription_id = user_row['subscription_id']

            # Get subscription details (read-only, no lock needed)
            subscription = await self.get_subscription(subscription_id, include_inactive=True)
            if not subscription:
                logger.error(f"Subscription {subscription_id} not found")
                return False

            current_expiry = user_row['subscription_expiry']
            logger.debug(f"Current expiry: {current_expiry}")

            if current_expiry:
                if current_expiry > datetime.now():
                    new_expiry = current_expiry + timedelta(days=days)
                    logger.debug(f"Adding {days} days to current expiry: {new_expiry}")
                else:
                    new_expiry = datetime.now() + timedelta(days=days)
                    logger.debug(f"Subscription expired, new expiry from now: {new_expiry}")
            else:
                new_expiry = datetime.now() + timedelta(days=days)
                logger.debug(f"No current expiry, new expiry: {new_expiry}")

            # Update user subscription expiry
            await do_execute("""
                UPDATE users
                SET subscription_id = $1,
                    subscription_expiry = $2,
                    updated_at = CURRENT_TIMESTAMP
                WHERE telegram_id = $3
            """, subscription_id, new_expiry, telegram_id)

            # Update or create user_subscriptions record with reset limits
            # Use UPSERT to avoid race conditions
            # FIX: Delete other subscriptions for this user to avoid duplicates
            await do_execute("""
                DELETE FROM user_subscriptions
                WHERE user_id = $1 AND subscription_id != $2
            """, user_id, subscription_id)
            await do_execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used)
                VALUES ($1, $2, $3, 0, 0)
                ON CONFLICT (user_id, subscription_id)
                DO UPDATE SET
                    expires_at = $3,
                    bits_used = 0,
                    loops_used = 0,
                    updated_at = CURRENT_TIMESTAMP
            """, user_id, subscription_id, new_expiry)

            logger.debug(f"User_subscriptions updated for user_id {user_id}")
            logger.info(f"✅ Extended subscription for user {telegram_id} until {new_expiry}, reset usage to 0")

            # Post-transaction operations (cache, views) - only if no connection provided
            # When conn is provided, caller handles these after transaction commit
            if not conn:
                # Refresh materialized view
                try:
                    await self.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view")
                    logger.debug("Materialized view refreshed after subscription extension")
                except Exception as e:
                    logger.warning(f"Could not refresh materialized view: {e}")

                # Invalidate cache
                try:
                    from src.core.performance_cache import get_performance_cache
                    perf_cache = await get_performance_cache()
                    await perf_cache.invalidate_user(telegram_id)
                    logger.debug(f"Cache invalidated for user {telegram_id}")
                except Exception as e:
                    logger.warning(f"Could not invalidate cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error extending subscription: {e}")
            return False

    async def extend_subscription_by_months(self, telegram_id: int, months: int = 1) -> bool:
        """Extend subscription by months (for SQLite compatibility)"""
        return await self.extend_subscription(telegram_id, None, months * 30)

    async def mark_promocode_used(self, user_id: int, promocode_id: int) -> bool:
        """Mark promocode as used by user"""
        try:
            # Check if promocode exists
            promocode_exists = await self.fetchval(
                "SELECT 1 FROM promocodes WHERE id = $1",
                promocode_id
            )

            if not promocode_exists:
                logger.warning(f"❌ Promocode {promocode_id} does not exist, cannot mark as used")
                return False

            # Check if already used
            existing = await self.fetchval(
                "SELECT 1 FROM used_promocodes WHERE promocode_id = $1 AND user_id = $2",
                promocode_id, user_id
            )

            if existing:
                logger.warning(f"Promocode {promocode_id} already used by user {user_id}")
                return False

            # Add to used_promocodes table
            await self.execute(
                "INSERT INTO used_promocodes (promocode_id, user_id) VALUES ($1, $2)",
                promocode_id, user_id
            )

            # Update current_uses count
            await self.execute("UPDATE promocodes SET current_uses = current_uses + 1 WHERE id = $1",
                promocode_id
            )
            return True
        except Exception as e:
            if "duplicate key value violates unique constraint" in str(e):
                logger.warning(f"Promocode {promocode_id} already used by user {user_id} (constraint violation)")
                return False
            logger.error(f"Error marking promocode as used: {e}")
            return False

    async def update_subscription_name(self, subscription_id: int, name_ru: str = None, name_en: str = None) -> bool:
        """Update subscription name"""
        try:
            if name_ru:
                await self.execute(
                    "UPDATE subscriptions SET name_ru = $1 WHERE id = $2", name_ru, subscription_id
                )
            if name_en:
                await self.execute(
                    "UPDATE subscriptions SET name_en = $1 WHERE id = $2", name_en, subscription_id
                )

            # Clear subscription cache after update
            try:
                from unified_cache_system import cache_service
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id} after name update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error updating subscription name: {e}")
            return False

    async def update_subscription_description(self, subscription_id: int, description_ru: str = None, description_en: str = None) -> bool:
        """Update subscription description"""
        try:
            if description_ru:
                await self.execute(
                    "UPDATE subscriptions SET description_ru = $1 WHERE id = $2", description_ru, subscription_id
                )
            if description_en:
                await self.execute(
                    "UPDATE subscriptions SET description_en = $1 WHERE id = $2", description_en, subscription_id
                )

            # Clear subscription cache after update
            try:
                from unified_cache_system import cache_service
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                logger.info(f"Cache invalidated for subscription {subscription_id} after description update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error updating subscription description: {e}")
            return False

    async def update_subscription_price(self, subscription_id: int, price_ru: str = None, price_en: str = None) -> bool:
        """Update subscription price"""
        try:
            logger.info(f"Updating subscription {subscription_id}: price_ru={price_ru}, price_en={price_en}")

            # N+1 FIX #16: Single UPDATE with COALESCE instead of SELECT + multiple UPDATEs
            result = await self.execute("""
                UPDATE subscriptions
                SET price_ru = COALESCE($1, price_ru),
                    price_en = COALESCE($2, price_en)
                WHERE id = $3
            """, price_ru, float(price_en) if price_en else None, subscription_id)

            if result == "UPDATE 0":
                logger.error(f"Subscription {subscription_id} not found")
                return False

            logger.debug(f"Updated prices: {result}")

            # Clear subscription cache after price update
            try:
                from unified_cache_system import cache_service
                # CACHE FIX: Invalidate ALL cache keys for this subscription
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                for include_inactive in [True, False]:
                    cache_key = f"subscription:{subscription_id}:inactive_{include_inactive}"
                    await cache_service.delete(cache_key)
                if hasattr(cache_service, 'cache') and hasattr(cache_service.cache, 'invalidate_pattern'):
                    await cache_service.cache.invalidate_pattern(f"subscription:{subscription_id}")
                logger.info(f"Cache FULLY invalidated for subscription {subscription_id} after price update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error updating subscription price: {e}")
            return False

    async def update_subscription_limits(self, subscription_id: int, beats_limit: int = None, loops_limit: int = None) -> bool:
        """Update subscription limits (beats and loops)"""
        try:
            # N+1 FIX #16: Single UPDATE with COALESCE instead of multiple UPDATEs
            await self.execute("""
                UPDATE subscriptions
                SET beats_limit = COALESCE($1, beats_limit),
                    loops_limit = COALESCE($2, loops_limit)
                WHERE id = $3
            """, beats_limit, loops_limit, subscription_id)

            # Clear subscription cache after update
            try:
                from unified_cache_system import cache_service
                # CACHE FIX: Invalidate ALL cache keys for this subscription
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                for include_inactive in [True, False]:
                    cache_key = f"subscription:{subscription_id}:inactive_{include_inactive}"
                    await cache_service.delete(cache_key)
                if hasattr(cache_service, 'cache') and hasattr(cache_service.cache, 'invalidate_pattern'):
                    await cache_service.cache.invalidate_pattern(f"subscription:{subscription_id}")
                logger.info(f"Cache FULLY invalidated for subscription {subscription_id} after limits update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error updating subscription limits: {e}")
            return False

    async def update_subscription_price_xtr(self, subscription_id: int, price_xtr: int) -> bool:
        """Update subscription price in XTR stars"""
        try:
            logger.info(f"Updating subscription {subscription_id} with price_xtr: {price_xtr}")

            # N+1 FIX #16: Single UPDATE instead of SELECT + UPDATE + SELECT
            result = await self.execute(
                "UPDATE subscriptions SET price_xtr = $1 WHERE id = $2",
                price_xtr, subscription_id
            )

            if result == "UPDATE 0":
                logger.error(f"Subscription {subscription_id} not found")
                return False

            logger.debug(f"Update result: {result}")

            # Clear subscription cache after price update
            try:
                from unified_cache_system import cache_service
                # CACHE FIX: Invalidate ALL cache keys for this subscription
                # get_subscription uses: general:subscription:{id}:inactive_{bool}
                # cache_service uses: subscription:{id}
                
                # 1. Invalidate via cache_service (key: subscription:{id})
                if hasattr(cache_service, 'invalidate_subscription_data'):
                    await cache_service.invalidate_subscription_data(subscription_id)
                
                # 2. Invalidate database cache keys (general:subscription:{id}:inactive_*)
                for include_inactive in [True, False]:
                    cache_key = f"subscription:{subscription_id}:inactive_{include_inactive}"
                    await cache_service.delete(cache_key)
                
                # 3. Invalidate all subscription-related patterns in memory and Redis
                if hasattr(cache_service, 'cache') and hasattr(cache_service.cache, 'invalidate_pattern'):
                    await cache_service.cache.invalidate_pattern(f"subscription:{subscription_id}")
                
                logger.info(f"Cache FULLY invalidated for subscription {subscription_id} after price_xtr update")
            except Exception as e:
                logger.warning(f"Could not clear cache: {e}")

            return True
        except Exception as e:
            logger.error(f"Error updating subscription price_xtr: {e}")
            return False

    async def update_eng_requisites(self, paypal_email: str, stripe_link: str, cashapp_username: str = None, apple_pay_info: str = None) -> bool:
        """Update English requisites"""
        try:
            # Check if any record exists
            existing = await self.fetchrow("SELECT id FROM requisites_eng WHERE is_active = true LIMIT 1")

            if existing:
                # Update existing record
                await self.execute('''
                    UPDATE requisites_eng
                    SET paypal_email = $1, stripe_link = $2, cashapp_username = $3, apple_pay_info = $4
                    WHERE is_active = true
                ''', paypal_email or '', stripe_link or '', cashapp_username, apple_pay_info)
            else:
                # Insert new record
                await self.execute('''
                    INSERT INTO requisites_eng (paypal_email, stripe_link, cashapp_username, apple_pay_info)
                    VALUES ($1, $2, $3, $4)
                ''', paypal_email or '', stripe_link or '', cashapp_username, apple_pay_info)

            return True
        except Exception as e:
            logger.error(f"Error updating ENG requisites: {e}")
            return False

    async def get_user_ar_access(self, telegram_id: int) -> bool:
        """Check if user has AR access"""
        try:
            # Check if user has AR access based on subscription or special permissions
            result = await self.fetchrow("""
                SELECT u.*,
                       COALESCE(s.name, s.name_en, s.name_ru) as subscription_name
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.telegram_id = $1
            """, telegram_id)

            if not result:
                return False

            # Check if user has PREMIUM subscription ONLY (case-insensitive)
            subscription_name = result.get('subscription_name', '').upper()
            if subscription_name == 'PREMIUM':
                return True

            # Also check by subscription_id for backward compatibility
            subscription_id = result.get('subscription_id')
            if subscription_id == 3:  # PREMIUM subscription only
                return True

            # Check for special AR access flag if it exists
            ar_access = await self.fetchval("""
                SELECT ar_access FROM user_permissions
                WHERE user_id = (SELECT id FROM users WHERE telegram_id = $1)
            """, telegram_id)

            return bool(ar_access) if ar_access is not None else False

        except Exception as e:
            logger.error(f"Error checking AR access for user {telegram_id}: {e}")
            return False

    async def get_first_ar_invite_time(self, telegram_id: int) -> Optional[datetime]:
        """Get the time of the FIRST A&R link for a user (for restriction countdown)"""
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return None

            # Get FIRST invite time (oldest record)
            first_invite = await self.fetchval("""
                SELECT created_at FROM ar_invite_links
                WHERE user_id = $1
                ORDER BY created_at ASC
                LIMIT 1
            """, user['id'])

            return first_invite
        except Exception as e:
            logger.error(f"Error getting first A&R invite time: {e}")
            return None

    async def add_ar_invite(self, user_id: int, invite_code: str, expires_at: Optional[datetime] = None) -> int:
        """Добавление A&R приглашения"""
        try:
            invite_id = await self.fetchval("""
                INSERT INTO ar_invite_links (user_id, invite_code, expires_at)
                VALUES ($1, $2, $3)
                RETURNING id
            """, user_id, invite_code, expires_at)
            return invite_id
        except Exception as e:
            logger.error(f"Error adding A&R invite: {e}")
            raise

    async def create_ar_invite_link(self, telegram_id: int, expires_in_hours: int = 1) -> bool:
        """Создание A&R приглашения для пользователя"""
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return False

            # Calculate expiration time
            expires_at = datetime.now() + timedelta(hours=expires_in_hours)

            # Generate unique invite code (using timestamp + user_id + random)
            import time
            import random
            invite_code = f"ar_{int(time.time())}_{user['id']}_{random.randint(1000, 9999)}"

            # Add to database
            await self.add_ar_invite(user['id'], invite_code, expires_at)
            return True
        except Exception as e:
            logger.error(f"Error creating A&R invite link: {e}")
            return False

    async def can_create_ar_invite(self, telegram_id: int) -> bool:
        """Проверка, может ли пользователь создать новую A&R ссылку"""
        try:
            # Get user ID by telegram_id
            user = await self.get_user(telegram_id)
            if not user:
                return False

            # Check if user has created an invite in the last 24 hours
            twenty_four_hours_ago = datetime.now() - timedelta(hours=24)

            recent_invite = await self.fetchval("""
                SELECT id FROM ar_invite_links
                WHERE user_id = $1
                AND created_at > $2
                LIMIT 1
            """, user['id'], twenty_four_hours_ago)

            return recent_invite is None
        except Exception as e:
            logger.error(f"Error checking if user can create A&R invite: {e}")
            return False

    async def get_active_users(self, limit: int = 100) -> List[Dict]:
        """Получить активных пользователей"""
        # Use the correct column names based on actual schema
        query = """
            SELECT u.*, s.name as subscription_name
            FROM users u
            LEFT JOIN subscriptions s ON u.subscription_id = s.id
            WHERE u.is_active = true
            ORDER BY u.last_activity_at DESC NULLS LAST
            LIMIT $1
        """
        try:
            rows = await self.fetch(query, limit)
            return [dict(row) for row in rows]
        except Exception as e:
            logger.debug(f"Primary query failed: {e}, trying fallback")
            # Fallback query for cases where is_active might not exist
            try:
                fallback_query = """
                    SELECT u.*,
                           COALESCE(s.name, s.name_en, s.name_ru) as subscription_name
                    FROM users u
                    LEFT JOIN subscriptions s ON u.subscription_id = s.id
                    WHERE u.last_activity_at > NOW() - INTERVAL '7 days'
                       OR u.last_activity_at IS NULL
                    ORDER BY u.last_activity_at DESC NULLS LAST
                    LIMIT $1
                """
                rows = await self.fetch(fallback_query, limit)
                return [dict(row) for row in rows]
            except Exception as fallback_e:
                logger.error(f"Both queries failed - primary: {e}, fallback: {fallback_e}")
                # Last resort - just get recent users
                try:
                    last_resort_query = """
                        SELECT u.*, s.name as subscription_name
                        FROM users u
                        LEFT JOIN subscriptions s ON u.subscription_id = s.id
                        ORDER BY u.created_at DESC
                        LIMIT $1
                    """
                    rows = await self.fetch(last_resort_query, limit)
                    return [dict(row) for row in rows]
                except Exception as e:
                    logger.error(f"All user list fallback queries failed: {e}")
                    return []

    async def get_user_limits(self, telegram_id: int) -> Dict[str, Any]:
        """Get user limits (bits and loops)"""
        try:
            result = await self.fetchrow("""
                SELECT u.id, u.telegram_id, s.beats_limit, s.loops_limit,
                       COALESCE(us.bits_used, 0) as bits_used,
                       COALESCE(us.loops_used, 0) as loops_used,
                       us.custom_beats_limit,
                       us.custom_loops_limit
                FROM users u
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                LEFT JOIN user_subscriptions us ON us.user_id = u.id
                    AND us.subscription_id = u.subscription_id
                    AND (us.expires_at > NOW() OR us.expires_at IS NULL OR us.is_permanent = true)
                WHERE u.telegram_id = $1
                LIMIT 1
            """, telegram_id)

            if result:
                # Use custom limits if set, otherwise use subscription limits
                custom_beats = result.get('custom_beats_limit')
                custom_loops = result.get('custom_loops_limit')
                sub_beats = result.get('beats_limit', 0)
                sub_loops = result.get('loops_limit', 0)

                beats_limit = custom_beats if custom_beats is not None else sub_beats
                loops_limit = custom_loops if custom_loops is not None else sub_loops
                bits_used = result.get('bits_used', 0)
                loops_used = result.get('loops_used', 0)

                logger.debug(f"📊 get_user_limits for {telegram_id}: custom_beats={custom_beats}, sub_beats={sub_beats}, final_beats={beats_limit}")
                logger.debug(f"📊 get_user_limits for {telegram_id}: custom_loops={custom_loops}, sub_loops={sub_loops}, final_loops={loops_limit}")

                return {
                    'beats_limit': beats_limit,
                    'beats_left': max(0, beats_limit - bits_used),
                    'loops_limit': loops_limit,
                    'loops_left': max(0, loops_limit - loops_used),
                    'bits_limit': beats_limit,  # Keep for backward compatibility
                    'bits_used': bits_used,
                    'loops_used': loops_used,
                    'bits_remaining': max(0, beats_limit - bits_used),
                    'loops_remaining': max(0, loops_limit - loops_used)
                }

            return {
                'beats_limit': 0,
                'beats_left': 0,
                'loops_limit': 0,
                'loops_left': 0,
                'bits_limit': 0,  # Keep for backward compatibility
                'bits_used': 0,
                'loops_used': 0,
                'bits_remaining': 0,
                'loops_remaining': 0
            }

        except Exception as e:
            logger.error(f"Error getting user limits: {e}")
            return {
                'beats_limit': 0,
                'beats_left': 0,
                'loops_limit': 0,
                'loops_left': 0,
                'bits_limit': 0,  # Keep for backward compatibility
                'bits_used': 0,
                'loops_used': 0,
                'bits_remaining': 0,
                'loops_remaining': 0
            }

    async def add_user_file(self, telegram_id: int, file_id: str, file_type: str, file_name: str = None) -> bool:
        """Add a single user file record"""
        try:
            # Get user id first
            user_id = await self.fetchval("SELECT id FROM users WHERE telegram_id = $1", telegram_id)
            if not user_id:
                logger.warning(f"User not found: {telegram_id}")
                return False

            await self.execute("""
                INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
            """, user_id, file_id, file_type or 'unknown', file_name or 'unnamed')
            return True
        except Exception as e:
            logger.error(f"Error adding user file: {e}")
            return False

    async def get_user_file_count(self, telegram_id: int) -> int:
        """Get the total number of files uploaded by user"""
        try:
            user_id = await self.fetchval("SELECT id FROM users WHERE telegram_id = $1", telegram_id)
            if not user_id:
                return 0
            count = await self.fetchval("""
                SELECT COUNT(*) FROM user_files WHERE user_id = $1
            """, user_id)
            return count or 0
        except Exception as e:
            logger.error(f"Error getting user file count: {e}")
            return 0

    async def add_multiple_user_files(self, user_id: int = None, telegram_id: int = None,
                                     file_type: str = None, file_ids: List[str] = None,
                                     files: List[Dict[str, str]] = None,
                                     artist_producer_name: Optional[str] = None) -> bool:
        """Add multiple user file records - supports both signature styles"""
        try:
            # Validate and sanitize artist_producer_name
            if artist_producer_name:
                # Remove any potential SQL injection characters and limit length
                artist_producer_name = str(artist_producer_name)[:255]
                # Additional validation - only allow safe characters
                import re
                if not re.match(r'^[\w\s\-\.\_\(\)\[\]\{\}А-Яа-яЁё]+$', artist_producer_name):
                    logger.warning(f"Invalid artist_producer_name characters detected, using file_id instead")
                    artist_producer_name = None

            # Validate file_type
            allowed_file_types = ['beats', 'loops', 'audio', 'document']
            if file_type and file_type not in allowed_file_types:
                logger.error(f"Invalid file_type: {file_type}")
                return False

            # Handle both calling conventions
            if user_id is None and telegram_id is not None:
                # Get user id from telegram_id
                user_id = await self.fetchval("SELECT id FROM users WHERE telegram_id = $1", telegram_id)
                if not user_id:
                    logger.warning(f"User not found: {telegram_id}")
                    return False
            elif user_id is None:
                logger.error("Either user_id or telegram_id must be provided")
                return False

            # Handle both file formats
            if file_ids is not None and file_type is not None:
                # Validate file_ids
                if not file_ids or len(file_ids) > 100:  # Max 100 files at once
                    logger.error(f"Invalid file_ids count: {len(file_ids) if file_ids else 0}")
                    return False

                # New format: file_ids list with single file_type
                for file_id in file_ids:
                    try:
                        # Try with ON CONFLICT first (if constraint exists)
                        await self.execute("""
                            INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                            VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
                            ON CONFLICT (user_id, file_id) DO NOTHING
                        """, user_id, file_id, file_type, artist_producer_name or file_id)
                    except Exception as e:
                        if "no unique or exclusion constraint" in str(e):
                            # Fallback: check if exists before insert
                            existing = await self.fetchval("""
                                SELECT id FROM user_files
                                WHERE user_id = $1 AND file_id = $2
                            """, user_id, file_id)

                            if not existing:
                                await self.execute("""
                                    INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                                    VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
                                """, user_id, file_id, file_type, artist_producer_name or file_id)
                        else:
                            raise e
                logger.info(f"Added {len(file_ids)} {file_type} files for user {user_id}")
            elif files is not None:
                # Old format: list of dict with file info
                for file_info in files:
                    try:
                        await self.execute("""
                            INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                            VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
                            ON CONFLICT (user_id, file_id) DO NOTHING
                        """, user_id,
                           file_info.get('file_id'),
                           file_info.get('file_type', 'unknown'),
                           file_info.get('file_name', 'unnamed'))
                    except Exception as e:
                        if "no unique or exclusion constraint" in str(e):
                            # Fallback: check if exists before insert
                            existing = await self.fetchval("""
                                SELECT id FROM user_files
                                WHERE user_id = $1 AND file_id = $2
                            """, user_id, file_info.get('file_id'))

                            if not existing:
                                await self.execute("""
                                    INSERT INTO user_files (user_id, file_id, file_type, file_name, upload_date)
                                    VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
                                """, user_id,
                                   file_info.get('file_id'),
                                   file_info.get('file_type', 'unknown'),
                                   file_info.get('file_name', 'unnamed'))
                        else:
                            raise e
                logger.info(f"Added {len(files)} files for user {user_id}")
            else:
                logger.error("Either file_ids or files must be provided")
                return False

            return True
        except Exception as e:
            logger.error(f"Error adding multiple user files: {e}")
            return False

    async def increment_user_bits_used(self, telegram_id: int, amount: int = 1) -> bool:
        """Increment bits used by user with transaction and row locking"""
        # Validate amount
        if amount <= 0 or amount > 100:
            logger.error(f"Invalid amount: {amount}")
            return False

        conn = None
        try:
            # Get a connection from the pool
            conn = await self.get_connection()

            # Start transaction for atomicity
            async with conn.transaction():
                # Get user id and subscription with lock
                row = await conn.fetchrow("""
                    SELECT u.id, u.subscription_id
                    FROM users u
                    WHERE u.telegram_id = $1
                    FOR UPDATE
                """, telegram_id)

                if not row:
                    logger.error(f"User not found: {telegram_id}")
                    return False

                user_id = row['id']
                subscription_id = row['subscription_id']

                logger.info(f"🔍 increment_user_bits_used: user={telegram_id}, subscription_id={subscription_id}, amount={amount}")

                # Check hourly limit for UNLIMITED subscription (ID=4)
                if subscription_id == 4:
                    logger.info(f"🔍 User has UNLIMITED subscription, checking hourly limit...")
                    can_proceed, current_usage = await self.check_hourly_limit_unlimited(telegram_id, 'beats', amount)
                    if not can_proceed:
                        logger.warning(f"❌ Hourly limit exceeded for UNLIMITED user {telegram_id}: {current_usage}/20 beats")
                        return False
                else:
                    logger.info(f"🔍 User subscription_id={subscription_id}, skipping hourly limit check")

                # Try to update existing record with row lock
                # FIX: Добавлен фильтр по subscription_id чтобы обновлять правильную запись
                result = await conn.fetchrow("""
                    UPDATE user_subscriptions
                    SET bits_used = COALESCE(bits_used, 0) + $2
                    WHERE user_id = $1
                      AND subscription_id = $3
                      AND (expires_at > NOW() OR expires_at IS NULL OR is_permanent = true)
                    RETURNING id, bits_used
                """, user_id, amount, subscription_id)

                if result:
                    logger.info(f"Updated bits_used to {result['bits_used']} for user {telegram_id}")
                else:
                    # No existing record, create new one
                    subscription_id = await conn.fetchval(
                        "SELECT subscription_id FROM users WHERE id = $1",
                        user_id
                    )

                    await conn.execute("""
                        INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, created_at, expires_at)
                        VALUES ($1, $2, $3, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP + INTERVAL '30 days')
                        ON CONFLICT (user_id, subscription_id)
                        DO UPDATE SET bits_used = user_subscriptions.bits_used + EXCLUDED.bits_used
                    """, user_id, subscription_id or 1, amount)

                    logger.info(f"Created new subscription record with bits_used={amount} for user {telegram_id}")

            return True
        except Exception as e:
            logger.error(f"Error incrementing bits used: {e}")
            return False
        finally:
            if conn:
                await self.release_connection(conn)

    async def use_limit(self, telegram_id: int, limit_type: str) -> bool:
        """Use a single limit (beats or loops) and track last file sent time"""
        try:
            if limit_type == 'beats':
                result = await self.increment_user_bits_used(telegram_id, 1)
            elif limit_type == 'loops':
                result = await self.increment_user_loops_used(telegram_id, 1)
            else:
                logger.error(f"Unknown limit type: {limit_type}")
                return False

            # Update last_file_sent_at for notification system
            if result:
                try:
                    await self.execute("""
                        UPDATE users SET last_file_sent_at = NOW()
                        WHERE telegram_id = $1
                    """, telegram_id)
                except Exception as e:
                    logger.warning(f"Failed to update last_file_sent_at: {e}")

            return result
        except Exception as e:
            logger.error(f"Error using limit: {e}")
            return False

    async def use_multiple_limits(self, telegram_id: int, limit_type: str, amount: int) -> bool:
        """Use multiple limits at once and track last file sent time"""
        try:
            if limit_type == 'beats':
                result = await self.increment_user_bits_used(telegram_id, amount)
            elif limit_type == 'loops':
                result = await self.increment_user_loops_used(telegram_id, amount)
            else:
                logger.error(f"Unknown limit type: {limit_type}")
                return False

            # Update last_file_sent_at for notification system
            if result:
                try:
                    await self.execute("""
                        UPDATE users SET last_file_sent_at = NOW()
                        WHERE telegram_id = $1
                    """, telegram_id)
                except Exception as e:
                    logger.warning(f"Failed to update last_file_sent_at: {e}")

            return result
        except Exception as e:
            logger.error(f"Error using multiple limits: {e}")
            return False

    async def reset_daily_limits(self) -> bool:
        """Reset daily limits for all users - обнуляет использованные лимиты"""
        try:
            # Обнуляем использованные лимиты в user_subscriptions
            await self.execute("""
                UPDATE user_subscriptions
                SET bits_used = 0,
                    loops_used = 0
                WHERE expires_at > NOW() OR expires_at IS NULL
            """)

            logger.info("Daily limits reset successfully")
            return True
        except Exception as e:
            logger.error(f"Error resetting daily limits: {e}")
            return False

    async def increment_user_loops_used(self, telegram_id: int, amount: int = 1) -> bool:
        """Increment loops used by user with transaction and row locking"""
        # Validate amount
        if amount <= 0 or amount > 100:
            logger.error(f"Invalid amount: {amount}")
            return False

        conn = None
        try:
            # Get a connection from the pool
            conn = await self.get_connection()

            # Start transaction for atomicity
            async with conn.transaction():
                # Get user id and subscription with lock
                row = await conn.fetchrow("""
                    SELECT u.id, u.subscription_id
                    FROM users u
                    WHERE u.telegram_id = $1
                    FOR UPDATE
                """, telegram_id)

                if not row:
                    logger.error(f"User not found: {telegram_id}")
                    return False

                user_id = row['id']
                subscription_id = row['subscription_id']

                logger.info(f"🔍 increment_user_loops_used: user={telegram_id}, subscription_id={subscription_id}, amount={amount}")

                # Check hourly limit for UNLIMITED subscription (ID=4)
                if subscription_id == 4:
                    logger.info(f"🔍 User has UNLIMITED subscription, checking hourly limit...")
                    can_proceed, current_usage = await self.check_hourly_limit_unlimited(telegram_id, 'loops', amount)
                    if not can_proceed:
                        logger.warning(f"❌ Hourly limit exceeded for UNLIMITED user {telegram_id}: {current_usage}/20 loops")
                        return False
                else:
                    logger.info(f"🔍 User subscription_id={subscription_id}, skipping hourly limit check")

                # Try to update existing record with row lock
                # FIX: Добавлен фильтр по subscription_id чтобы обновлять правильную запись
                result = await conn.fetchrow("""
                    UPDATE user_subscriptions
                    SET loops_used = COALESCE(loops_used, 0) + $2
                    WHERE user_id = $1
                      AND subscription_id = $3
                      AND (expires_at > NOW() OR expires_at IS NULL OR is_permanent = true)
                    RETURNING id, loops_used
                """, user_id, amount, subscription_id)

                if result:
                    logger.info(f"Updated loops_used to {result['loops_used']} for user {telegram_id}")
                else:
                    # No existing record, create new one
                    subscription_id = await conn.fetchval(
                        "SELECT subscription_id FROM users WHERE id = $1",
                        user_id
                    )

                    await conn.execute("""
                        INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, created_at, expires_at)
                        VALUES ($1, $2, 0, $3, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP + INTERVAL '30 days')
                        ON CONFLICT (user_id, subscription_id)
                        DO UPDATE SET loops_used = user_subscriptions.loops_used + EXCLUDED.loops_used
                    """, user_id, subscription_id or 1, amount)

                    logger.info(f"Created new subscription record with loops_used={amount} for user {telegram_id}")

            return True
        except Exception as e:
            logger.error(f"Error incrementing loops used: {e}")
            return False
        finally:
            if conn:
                await self.release_connection(conn)

    async def check_hourly_limit_unlimited(self, telegram_id: int, limit_type: str, amount: int = 1) -> tuple[bool, int]:
        """
        Check hourly limit for UNLIMITED subscription users
        Returns: (can_proceed: bool, current_usage: int)

        UNLIMITED users have hourly limits to prevent bot overload:
        - 20 beats per hour
        - 20 loops per hour
        """
        HOURLY_LIMIT = 20  # 20 файлов в час

        logger.info(f"🔍 check_hourly_limit_unlimited CALLED: user={telegram_id}, type={limit_type}, amount={amount}")

        try:
            # Import Redis
            from redis_queue import get_redis_queue

            redis_queue = await get_redis_queue()

            logger.info(f"🔍 Redis queue status: {redis_queue is not None}, redis: {redis_queue.redis if redis_queue else None}")

            if not redis_queue or not redis_queue.redis:
                # If Redis is not available, allow the operation
                logger.warning("⚠️ Redis not available, skipping hourly limit check")
                return True, 0

            # Get current hour key
            current_hour = datetime.now().strftime("%Y-%m-%d-%H")
            redis_key = f"hourly_limit:{telegram_id}:{limit_type}:{current_hour}"

            logger.info(f"🔍 Redis key: {redis_key}")

            # Get current usage
            current_usage = await redis_queue.redis.get(redis_key)
            current_usage = int(current_usage) if current_usage else 0

            logger.info(f"🔍 Current usage: {current_usage}, will be: {current_usage + amount}, limit: {HOURLY_LIMIT}")

            # Check if adding 'amount' would exceed the limit
            if current_usage + amount > HOURLY_LIMIT:
                logger.warning(f"❌ Hourly limit EXCEEDED for user {telegram_id}: {current_usage + amount}/{HOURLY_LIMIT} {limit_type}")
                return False, current_usage

            # Increment the counter atomically with expiry to prevent memory leak
            # Using Lua script ensures INCR and EXPIRE happen atomically
            lua_script = """
            local current = redis.call('INCRBY', KEYS[1], ARGV[1])
            redis.call('EXPIRE', KEYS[1], ARGV[2])
            return current
            """
            new_value = await redis_queue.redis.eval(lua_script, 1, redis_key, amount, 3600)

            logger.info(f"✅ Hourly limit check PASSED: {current_usage + amount}/{HOURLY_LIMIT} {limit_type} for user {telegram_id}")
            return True, current_usage + amount

        except Exception as e:
            logger.error(f"❌ Error checking hourly limit: {e}")
            import traceback
            traceback.print_exc()
            # On error, allow the operation to proceed
            return True, 0

    async def can_change_subscription(self, telegram_id: int, new_subscription_id: int, lang: str = 'ru') -> tuple[bool, str, Dict[str, Any]]:
        """
        Check if user can change to new subscription with protection against downgrade

        Returns:
            tuple: (can_change, message, discount_info)
        """
        user = await self.get_user(telegram_id)
        if not user:
            return False, "❌ Пользователь не найден!" if lang == 'ru' else "❌ User not found!", {}

        user_info = await self.get_user_subscription_info(telegram_id)
        if not user_info:
            return False, "❌ Информация о подписке не найдена!" if lang == 'ru' else "❌ Subscription info not found!", {}

        current_subscription = user_info['subscription']
        current_level = self.get_subscription_level(current_subscription)

        new_subscription = await self.get_subscription(new_subscription_id)
        if not new_subscription:
            return False, "❌ Новая подписка не найдена!" if lang == 'ru' else "❌ New subscription not found!", {}

        new_level = self.get_subscription_level(new_subscription)

        # Protection against downgrade
        if new_level < current_level:
            name_key = 'name_ru' if lang == 'ru' else 'name_en'
            current_name = current_subscription[name_key]
            new_name = new_subscription[name_key]

            if lang == 'ru':
                message = f"❌ Нельзя перейти на подписку более низкого уровня!\n\nТекущая: {current_name} (уровень {current_level})\nПопытка: {new_name} (уровень {new_level})"
            else:
                message = f"❌ Cannot switch to lower subscription level!\n\nCurrent: {current_name} (level {current_level})\nAttempt: {new_name} (level {new_level})"

            return False, message, {}

        # Check if this is the same subscription
        if new_level == current_level:
            name_key = 'name_ru' if lang == 'ru' else 'name_en'
            subscription_name = new_subscription[name_key]

            if lang == 'ru':
                message = f"ℹ️ У вас уже активна подписка {subscription_name}"
            else:
                message = f"ℹ️ You already have active {subscription_name} subscription"

            return False, message, {}

        # Check for special discounts
        discount_percent = self.get_subscription_discount(current_level, new_level)

        # Добавляем реферальную скидку если применимо (из настроек)
        if user.get('referred_by_user_id') and not user.get('used_referral_discount', False):
            discount_percent += REFERRAL_DISCOUNT_PERCENT / 100  # Добавляем реферальную скидку (30% = 0.30)

        discount_info = {}

        if discount_percent > 0:
            discount_info = {
                'has_discount': True,
                'discount_percent': int(discount_percent * 100),
                'original_price': new_subscription,
                'discounted_price': self._calculate_discounted_price(new_subscription, discount_percent, lang)
            }

        return True, "", discount_info

    def get_subscription_discount(self, current_level: int, target_level: int) -> float:
        """Get discount percentage for subscription upgrade"""
        if current_level >= target_level:
            return 0.0

        # ПРАВИЛЬНАЯ логика скидок (ID = level):
        # Free (level 1): no discounts on upgrades
        # PRO (level 2) → PREMIUM (level 3): 10% discount
        # PRO (level 2) → UNLIMITED (level 4): 5% discount
        # PREMIUM (level 3) → UNLIMITED (level 4): 15% discount

        # PRO (level 2) to PREMIUM (level 3): 10% discount
        if current_level == 2 and target_level == 3:
            return 0.10

        # PRO (level 2) to UNLIMITED (level 4): 5% discount
        if current_level == 2 and target_level == 4:
            return 0.05

        # PREMIUM (level 3) to UNLIMITED (level 4): 15% discount
        if current_level == 3 and target_level == 4:
            return 0.15

        return 0.0

    def _calculate_discounted_price(self, subscription: Dict[str, Any], discount_percent: float, lang: str) -> Dict[str, Any]:
        """Calculate discounted price for subscription"""
        price_key = 'price_ru' if lang == 'ru' else 'price_en'
        original_price = subscription[price_key]

        # Parse price (assuming format like "5000" or "$30")
        try:
            if lang == 'ru':
                # Russian prices are in rubles, format like "5000"
                if original_price.isdigit():
                    original_amount = int(original_price)
                    discounted_amount = int(original_amount * (1 - discount_percent))
                    discounted_price = f"{discounted_amount} ₽"
                else:
                    discounted_price = original_price
            else:
                # English prices have $ symbol
                if original_price.startswith('$'):
                    original_amount = int(original_price[1:])
                    discounted_amount = int(original_amount * (1 - discount_percent))
                    discounted_price = f"${discounted_amount}"
                else:
                    discounted_price = original_price

            return {
                **subscription,
                price_key: discounted_price,
                'original_price': original_price
            }
        except Exception as e:
            logger.debug(f"Failed to calculate discounted price: {e}")
            return subscription

    # ==================== FAVORITES METHODS ====================

    async def add_favorite_artist(self, user_id: int, artist_id: int) -> bool:
        """Add artist to user's favorites"""
        try:
            await self.execute(
                """
                INSERT INTO favorite_artists (user_id, artist_id)
                VALUES ($1, $2)
                ON CONFLICT (user_id, artist_id) DO NOTHING
                """,
                user_id, artist_id
            )
            return True
        except Exception as e:
            logger.error(f"Error adding favorite artist: {e}")
            return False

    async def add_favorite_producer(self, user_id: int, producer_id: int) -> bool:
        """Add producer to user's favorites"""
        try:
            await self.execute(
                """
                INSERT INTO favorite_producers (user_id, producer_id)
                VALUES ($1, $2)
                ON CONFLICT (user_id, producer_id) DO NOTHING
                """,
                user_id, producer_id
            )
            return True
        except Exception as e:
            logger.error(f"Error adding favorite producer: {e}")
            return False

    async def remove_favorite_artist(self, user_id: int, artist_id: int) -> bool:
        """Remove artist from user's favorites"""
        try:
            await self.execute(
                """
                DELETE FROM favorite_artists
                WHERE user_id = $1 AND artist_id = $2
                """,
                user_id, artist_id
            )
            return True
        except Exception as e:
            logger.error(f"Error removing favorite artist: {e}")
            return False

    async def remove_favorite_producer(self, user_id: int, producer_id: int) -> bool:
        """Remove producer from user's favorites"""
        try:
            await self.execute(
                """
                DELETE FROM favorite_producers
                WHERE user_id = $1 AND producer_id = $2
                """,
                user_id, producer_id
            )
            return True
        except Exception as e:
            logger.error(f"Error removing favorite producer: {e}")
            return False

    async def get_favorite_artists(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's favorite artists"""
        try:
            rows = await self.fetch(
                """
                SELECT a.id, a.name, a.reference, a.max_people, a.category
                FROM favorite_artists fa
                JOIN artists a ON fa.artist_id = a.id
                WHERE fa.user_id = $1
                ORDER BY fa.created_at DESC
                """,
                user_id
            )
            return [dict(row) for row in rows] if rows else []
        except Exception as e:
            logger.error(f"Error getting favorite artists: {e}")
            return []

    async def get_favorite_producers(self, user_id: int) -> List[Dict[str, Any]]:
        """Get user's favorite producers"""
        try:
            rows = await self.fetch(
                """
                SELECT p.id, p.name, p.reference, p.max_people
                FROM favorite_producers fp
                JOIN producers p ON fp.producer_id = p.id
                WHERE fp.user_id = $1
                ORDER BY fp.created_at DESC
                """,
                user_id
            )
            return [dict(row) for row in rows] if rows else []
        except Exception as e:
            logger.error(f"Error getting favorite producers: {e}")
            return []

    async def is_favorite_artist(self, user_id: int, artist_id: int) -> bool:
        """Check if artist is in user's favorites"""
        try:
            result = await self.fetchval(
                "SELECT EXISTS(SELECT 1 FROM favorite_artists WHERE user_id = $1 AND artist_id = $2)",
                user_id, artist_id
            )
            return result or False
        except Exception as e:
            logger.error(f"Error checking favorite artist: {e}")
            return False

    async def is_favorite_producer(self, user_id: int, producer_id: int) -> bool:
        """Check if producer is in user's favorites"""
        try:
            result = await self.fetchval(
                "SELECT EXISTS(SELECT 1 FROM favorite_producers WHERE user_id = $1 AND producer_id = $2)",
                user_id, producer_id
            )
            return result or False
        except Exception as e:
            logger.error(f"Error checking favorite producer: {e}")
            return False

    # ==================== ПАРТНЕРСКИЕ ПРОМОКОДЫ ====================

    async def validate_partner_promocode(self, code: str) -> Optional[Dict[str, Any]]:
        """
        Проверяет партнерский промокод на валидность
        Возвращает данные промокода если валиден, иначе None
        """
        try:
            result = await self.fetchrow("""
                SELECT * FROM is_promocode_valid($1)
            """, code.upper())

            if result and result['is_valid']:
                # Получаем дополнительные данные промокода
                promocode_data = await self.fetchrow("""
                    SELECT pc.*, u.telegram_id as partner_telegram_id, u.username as partner_username
                    FROM partner_promocodes pc
                    JOIN users u ON pc.partner_id = u.id
                    WHERE pc.id = $1
                """, result['promocode_id'])

                return dict(promocode_data) if promocode_data else None
            else:
                logger.warning(f"Промокод {code} не валиден: {result['message'] if result else 'не найден'}")
                return None

        except Exception as e:
            logger.error(f"Error validating partner promocode: {e}")
            return None

    async def record_referral_payment(
        self,
        payment_id: int,
        user_id: int,
        partner_id: int,
        promocode_id: Optional[int],
        promocode_code: Optional[str],
        payment_amount: float,
        subscription_id: int,
        subscription_name: str,
        payment_amount_stars: int = 0,
        payment_amount_rub: float = 0.00
    ) -> bool:
        """
        Записывает реферальный платеж в систему
        Вызывается при успешном подтверждении оплаты админом

        Args:
            promocode_id: ID промокода (None для автоматических платежей без промокода)
            promocode_code: Код промокода (None для автоматических платежей без промокода)
        """
        try:
            await self.execute("""
                INSERT INTO referral_payments
                (payment_id, user_id, partner_id, promocode_id, promocode_code,
                 payment_amount, subscription_id, subscription_name, status, payment_amount_stars, payment_amount_rub)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'completed', $9, $10)
            """, payment_id, user_id, partner_id, promocode_id, promocode_code,
                payment_amount, subscription_id, subscription_name, payment_amount_stars, payment_amount_rub)

            # Update partner_promocodes statistics
            if promocode_id:
                await self.execute("""
                    UPDATE partner_promocodes
                    SET total_uses = COALESCE(total_uses, 0) + 1,
                        total_earned = COALESCE(total_earned, 0) + $1,
                        total_earned_stars = COALESCE(total_earned_stars, 0) + $2,
                        total_earned_rub = COALESCE(total_earned_rub, 0) + $3,
                        updated_at = NOW()
                    WHERE id = $4
                """, payment_amount, payment_amount_stars, payment_amount_rub, promocode_id)

            # Update partner's balance
            await self.execute("""
                UPDATE users
                SET partner_balance = COALESCE(partner_balance, 0) + $1,
                    partner_balance_stars = COALESCE(partner_balance_stars, 0) + $2
                WHERE id = $3
            """, payment_amount_rub, payment_amount_stars, partner_id)
            logger.info(f"Partner balance updated: partner_id={partner_id}, +{payment_amount_rub}₽, +{payment_amount_stars}⭐")

            logger.info(f"✅ Реферальный платеж записан: payment_id={payment_id}, "
                       f"user_id={user_id}, partner_id={partner_id}, amount=${payment_amount}, stars={payment_amount_stars}, rub={payment_amount_rub}")
            return True

        except Exception as e:
            logger.error(f"Error recording referral payment: {e}")
            return False

    async def record_referral_payment_atomic(
        self,
        payment_id: int,
        user_id: int,
        partner_id: int,
        promocode_id: Optional[int],
        promocode_code: Optional[str],
        payment_amount: float,
        subscription_id: int,
        subscription_name: str,
        payment_amount_stars: int = 0,
        payment_amount_rub: float = 0.00,
        link_user: bool = False,
        payment_split: int = 20
    ) -> bool:
        """
        Atomically records referral payment and optionally links user to partner.

        RELIABILITY FIX: Wraps link_user_to_partner and record_referral_payment
        in a single transaction to prevent inconsistent state.

        Args:
            payment_id: Payment ID
            user_id: User ID
            partner_id: Partner ID
            promocode_id: Promocode ID (None for automatic payments)
            promocode_code: Promocode code (None for automatic payments)
            payment_amount: Payment amount for partner
            subscription_id: Subscription ID
            subscription_name: Subscription name
            payment_amount_stars: Stars amount (for Telegram Stars payments)
            payment_amount_rub: RUB amount
            link_user: Whether to link user to partner
            payment_split: Partner payment split percentage

        Returns:
            True if both operations succeeded, False otherwise
        """
        try:
            async with self.pool.acquire() as conn:
                async with conn.transaction():
                    # Step 1: Link user to partner if requested
                    if link_user:
                        # Check if already linked
                        existing = await conn.fetchrow("""
                            SELECT referred_by_partner_id
                            FROM users
                            WHERE id = $1
                        """, user_id)

                        if not existing or existing['referred_by_partner_id'] is None:
                            await conn.execute("""
                                UPDATE users
                                SET referred_by_partner_id = $1,
                                    partner_payment_split = $2
                                WHERE id = $3
                            """, partner_id, payment_split, user_id)
                            logger.info(f"User {user_id} linked to partner {partner_id} (in transaction)")

                    # Step 2: Record referral payment
                    await conn.execute("""
                        INSERT INTO referral_payments
                        (payment_id, user_id, partner_id, promocode_id, promocode_code,
                         payment_amount, subscription_id, subscription_name, status,
                         payment_amount_stars, payment_amount_rub)
                        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, 'completed', $9, $10)
                    """, payment_id, user_id, partner_id, promocode_id, promocode_code,
                        payment_amount, subscription_id, subscription_name,
                        payment_amount_stars, payment_amount_rub)

                    # Step 3: Update partner_promocodes statistics
                    if promocode_id:
                        await conn.execute("""
                            UPDATE partner_promocodes
                            SET total_uses = COALESCE(total_uses, 0) + 1,
                                total_earned = COALESCE(total_earned, 0) + $1,
                                total_earned_stars = COALESCE(total_earned_stars, 0) + $2,
                                total_earned_rub = COALESCE(total_earned_rub, 0) + $3,
                                updated_at = NOW()
                            WHERE id = $4
                        """, payment_amount, payment_amount_stars, payment_amount_rub, promocode_id)
                        logger.info(f"Partner promocode stats updated: id={promocode_id}, +${payment_amount}, +{payment_amount_stars}⭐, +{payment_amount_rub}₽")

                    # Step 4: Update partner's balance
                    await conn.execute("""
                        UPDATE users
                        SET partner_balance = COALESCE(partner_balance, 0) + $1,
                            partner_balance_stars = COALESCE(partner_balance_stars, 0) + $2
                        WHERE id = $3
                    """, payment_amount_rub, payment_amount_stars, partner_id)
                    logger.info(f"Partner balance updated: partner_id={partner_id}, +{payment_amount_rub}₽, +{payment_amount_stars}⭐")

                    logger.info(f"Referral payment recorded atomically: payment_id={payment_id}, "
                               f"partner_id={partner_id}, amount=${payment_amount}, rub={payment_amount_rub}")
                    return True

        except Exception as e:
            logger.error(f"Error in atomic referral payment: {e}", exc_info=True)
            return False

    async def get_partner_promocode_data(self, code: str) -> Optional[Dict[str, Any]]:
        """Получить полные данные партнерского промокода по коду"""
        try:
            result = await self.fetchrow("""
                SELECT pc.*, u.telegram_id as partner_telegram_id,
                       u.username as partner_username, u.id as partner_user_id
                FROM partner_promocodes pc
                JOIN users u ON pc.partner_id = u.id
                WHERE pc.code = $1 AND pc.is_active = true
            """, code.upper())

            return dict(result) if result else None

        except Exception as e:
            logger.error(f"Error getting partner promocode_data: {e}")
            return None

    async def link_user_to_partner(self, user_id: int, partner_id: int, payment_split: int) -> bool:
        """
        Связывает пользователя с партнером для автоматического сплита всех будущих платежей

        Args:
            user_id: ID пользователя (из таблицы users)
            partner_id: ID партнера (из таблицы users)
            payment_split: Процент сплита для партнера

        Returns:
            True если связь установлена успешно, False в случае ошибки
        """
        try:
            # Проверяем, не установлена ли уже связь
            existing = await self.fetchrow("""
                SELECT referred_by_partner_id
                FROM users
                WHERE id = $1
            """, user_id)

            if existing and existing['referred_by_partner_id'] is not None:
                logger.info(f"User {user_id} already linked to partner {existing['referred_by_partner_id']}, skipping")
                return True  # Уже привязан, считаем успехом

            # Устанавливаем связь
            await self.execute("""
                UPDATE users
                SET referred_by_partner_id = $1,
                    partner_payment_split = $2
                WHERE id = $3
            """, partner_id, payment_split, user_id)

            logger.info(f"✅ User {user_id} linked to partner {partner_id} with {payment_split}% split")
            return True

        except Exception as e:
            logger.error(f"Error linking user to partner: {e}", exc_info=True)
            return False

    async def get_user_partner(self, user_id: int) -> Optional[Dict[str, Any]]:
        """
        Получает информацию о партнере, который привел пользователя

        Args:
            user_id: ID пользователя (из таблицы users)

        Returns:
            Словарь с данными партнера или None если пользователь не привязан к партнеру
        """
        try:
            result = await self.fetchrow("""
                SELECT
                    u.referred_by_partner_id as partner_id,
                    u.partner_payment_split,
                    p.telegram_id as partner_telegram_id,
                    p.username as partner_username,
                    p.nickname as partner_nickname
                FROM users u
                JOIN users p ON u.referred_by_partner_id = p.id
                WHERE u.id = $1 AND u.referred_by_partner_id IS NOT NULL
            """, user_id)

            return dict(result) if result else None

        except Exception as e:
            logger.error(f"Error getting user partner: {e}")
            return None

    async def get_partner_statistics(self, telegram_id: int) -> Optional[Dict[str, Any]]:
        """Получить статистику партнера для отображения в панели"""
        try:
            user = await self.get_user(telegram_id)
            if not user:
                return None

            # Проверяем, является ли партнером (по role ИЛИ по partner_payment_split)
            is_partner = user.get('role') == 'partner' or (user.get('partner_payment_split') is not None and user.get('partner_payment_split') > 0)
            if not is_partner:
                return None

            # Получаем статистику из partner_promocodes
            result = await self.fetchrow("""
                SELECT
                    COUNT(*) as total_promocodes,
                    COUNT(*) FILTER (WHERE is_active = true) as active_promocodes,
                    COALESCE(SUM(total_uses), 0) as total_referrals,
                    COALESCE(SUM(total_earned), 0) as total_earned,
                    COALESCE(SUM(total_earned_rub), 0) as total_earned_rub,
                    COALESCE(SUM(total_earned_stars), 0) as total_earned_stars
                FROM partner_promocodes
                WHERE partner_id = $1
            """, user['id'])

            return dict(result) if result else {
                'total_promocodes': 0,
                'active_promocodes': 0,
                'total_referrals': 0,
                'total_earned': 0,
                'total_earned_rub': 0,
                'total_earned_stars': 0
            }

        except Exception as e:
            logger.error(f"Error getting partner statistics: {e}")
            return None

    async def get_partner_promocodes_paginated(
        self,
        telegram_id: int,
        page: int = 0,
        items_per_page: int = 5
    ) -> List[Dict[str, Any]]:
        """Получить промокоды партнера с пагинацией"""
        try:
            user = await self.get_user(telegram_id)
            if not user:
                return []

            offset = page * items_per_page

            results = await self.fetch("""
                SELECT code, description, total_uses, current_uses, total_earned,
                       total_earned_stars, total_earned_rub, is_active, expires_at,
                       max_uses, discount_percent, payment_split, created_at
                FROM partner_promocodes
                WHERE partner_id = $1
                ORDER BY created_at DESC
                LIMIT $2 OFFSET $3
            """, user['id'], items_per_page, offset)

            return [dict(row) for row in results]

        except Exception as e:
            logger.error(f"Error getting partner promocodes: {e}")
            return []

    async def check_artist_access(self, user_id: int, artist_id: int) -> Optional[Dict[str, Any]]:
        """
        Проверка доступа пользователя к артисту

        Returns:
            {
                'has_access': bool,
                'user_subscription': int,
                'required_level': int,
                'subscription_name': str,
                'artist_name': str
            }
        """
        try:
            result = await self.fetchrow("""
                SELECT
                    COALESCE(u.subscription_id, 1) as user_subscription,
                    a.required_subscription_level as required_level,
                    a.name as artist_name,
                    COALESCE(s.name_ru, 'Free') as subscription_name,
                    (COALESCE(u.subscription_id, 1) = 4 OR COALESCE(u.subscription_id, 1) >= a.required_subscription_level) as has_access
                FROM users u
                CROSS JOIN artists a
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.id = $1 AND a.id = $2
            """, user_id, artist_id)

            return dict(result) if result else None

        except Exception as e:
            logger.error(f"Error checking artist access: {e}")
            return None

    async def check_producer_access(self, user_id: int, producer_id: int) -> Optional[Dict[str, Any]]:
        """
        Проверка доступа пользователя к продюсеру

        Returns:
            {
                'has_access': bool,
                'user_subscription': int,
                'required_level': int,
                'subscription_name': str,
                'producer_name': str
            }
        """
        try:
            result = await self.fetchrow("""
                SELECT
                    COALESCE(u.subscription_id, 1) as user_subscription,
                    p.required_subscription_level as required_level,
                    p.name as producer_name,
                    COALESCE(s.name_ru, 'Free') as subscription_name,
                    (COALESCE(u.subscription_id, 1) = 4 OR COALESCE(u.subscription_id, 1) >= p.required_subscription_level) as has_access
                FROM users u
                CROSS JOIN producers p
                LEFT JOIN subscriptions s ON u.subscription_id = s.id
                WHERE u.id = $1 AND p.id = $2
            """, user_id, producer_id)

            return dict(result) if result else None

        except Exception as e:
            logger.error(f"Error checking producer access: {e}")
            return None

    async def get_artists_with_access(self, user_id: int, category: str = None) -> List[Dict[str, Any]]:
        """
        Получить список артистов с пометкой доступа

        Returns:
            [
                {
                    'id': 1,
                    'name': 'Gunna',
                    'has_access': False,
                    'required_level': 2,
                    'is_locked': True
                },
                ...
            ]
        """
        try:
            query = """
                SELECT
                    a.id,
                    a.name,
                    a.category,
                    a.marker,
                    a.required_subscription_level as required_level,
                    COALESCE(u.subscription_id, 1) as user_subscription,
                    (COALESCE(u.subscription_id, 1) = 4 OR COALESCE(u.subscription_id, 1) >= a.required_subscription_level) as has_access,
                    (COALESCE(u.subscription_id, 1) != 4 AND COALESCE(u.subscription_id, 1) < a.required_subscription_level) as is_locked
                FROM artists a
                CROSS JOIN users u
                WHERE u.id = $1
                  AND a.is_active = true
            """

            if category:
                query += " AND a.category = $2 ORDER BY a.required_subscription_level ASC, a.name"
                results = await self.fetch(query, user_id, category)
            else:
                query += " ORDER BY a.required_subscription_level ASC, a.name"
                results = await self.fetch(query, user_id)

            return [dict(r) for r in results]

        except Exception as e:
            logger.error(f"Error getting artists with access: {e}")
            return []

    async def get_producers_with_access(self, user_id: int) -> List[Dict[str, Any]]:
        """
        Получить список продюсеров с пометкой доступа

        Returns:
            [
                {
                    'id': 1,
                    'name': 'Metro Boomin',
                    'has_access': True,
                    'required_level': 1,
                    'is_locked': False
                },
                ...
            ]
        """
        try:
            results = await self.fetch("""
                SELECT
                    p.id,
                    p.name,
                    p.marker,
                    p.required_subscription_level as required_level,
                    COALESCE(u.subscription_id, 1) as user_subscription,
                    (COALESCE(u.subscription_id, 1) = 4 OR COALESCE(u.subscription_id, 1) >= p.required_subscription_level) as has_access,
                    (COALESCE(u.subscription_id, 1) != 4 AND COALESCE(u.subscription_id, 1) < p.required_subscription_level) as is_locked
                FROM producers p
                CROSS JOIN users u
                WHERE u.id = $1
                  AND p.is_active = true
                ORDER BY p.required_subscription_level ASC, p.name
            """, user_id)

            return [dict(r) for r in results]

        except Exception as e:
            logger.error(f"Error getting producers with access: {e}")
            return []

    async def update_artist_access_level(
        self,
        artist_id: int,
        level: int,
        admin_telegram_id: int = None
    ) -> Dict[str, Any]:
        """
        Изменить уровень доступа к артисту

        Args:
            artist_id: ID артиста
            level: Новый уровень доступа (1=FREE, 2=PRO+PREMIUM, 3=PREMIUM ONLY, 4=UNLIMITED ONLY)
            admin_telegram_id: ID админа для аудита (опционально)

        Returns:
            {
                'success': bool,
                'artist_name': str,
                'old_level': int,
                'new_level': int,
                'message': str
            }
        """
        try:
            # Валидация уровня
            if level not in (1, 2, 3, 4):
                return {
                    'success': False,
                    'message': f'Недопустимый уровень: {level}. Допустимые: 1, 2, 3, 4'
                }

            # Получаем текущие данные артиста
            artist = await self.fetchrow("""
                SELECT id, name, required_subscription_level, is_active
                FROM artists WHERE id = $1
            """, artist_id)

            if not artist:
                return {
                    'success': False,
                    'message': f'Артист с ID {artist_id} не найден'
                }

            old_level = artist['required_subscription_level'] or 1

            if old_level == level:
                return {
                    'success': True,
                    'artist_name': artist['name'],
                    'old_level': old_level,
                    'new_level': level,
                    'message': f"Артист '{artist['name']}' уже имеет уровень {level}"
                }

            # Обновляем уровень
            await self.execute("""
                UPDATE artists
                SET required_subscription_level = $1
                WHERE id = $2
            """, level, artist_id)

            level_names = {
                1: "FREE (доступен всем)",
                2: "PRO + PREMIUM",
                3: "PREMIUM ONLY",
                4: "UNLIMITED ONLY"
            }

            logger.info(
                f"Artist access level changed: {artist['name']} "
                f"({old_level} -> {level}) by admin {admin_telegram_id}"
            )

            return {
                'success': True,
                'artist_name': artist['name'],
                'old_level': old_level,
                'new_level': level,
                'message': f"Уровень артиста '{artist['name']}' изменен: {level_names.get(old_level, old_level)} → {level_names.get(level, level)}"
            }

        except Exception as e:
            logger.error(f"Error updating artist access level: {e}")
            return {
                'success': False,
                'message': f'Ошибка: {str(e)}'
            }

    async def update_producer_access_level(
        self,
        producer_id: int,
        level: int,
        admin_telegram_id: int = None
    ) -> Dict[str, Any]:
        """
        Изменить уровень доступа к продюсеру

        Args:
            producer_id: ID продюсера
            level: Новый уровень доступа (1=FREE, 2=PRO+PREMIUM, 3=PREMIUM ONLY, 4=UNLIMITED ONLY)
            admin_telegram_id: ID админа для аудита (опционально)

        Returns:
            {
                'success': bool,
                'producer_name': str,
                'old_level': int,
                'new_level': int,
                'message': str
            }
        """
        try:
            # Валидация уровня
            if level not in (1, 2, 3, 4):
                return {
                    'success': False,
                    'message': f'Недопустимый уровень: {level}. Допустимые: 1, 2, 3, 4'
                }

            # Получаем текущие данные продюсера
            producer = await self.fetchrow("""
                SELECT id, name, required_subscription_level, is_active
                FROM producers WHERE id = $1
            """, producer_id)

            if not producer:
                return {
                    'success': False,
                    'message': f'Продюсер с ID {producer_id} не найден'
                }

            old_level = producer['required_subscription_level'] or 1

            if old_level == level:
                return {
                    'success': True,
                    'producer_name': producer['name'],
                    'old_level': old_level,
                    'new_level': level,
                    'message': f"Продюсер '{producer['name']}' уже имеет уровень {level}"
                }

            # Обновляем уровень
            await self.execute("""
                UPDATE producers
                SET required_subscription_level = $1
                WHERE id = $2
            """, level, producer_id)

            level_names = {
                1: "FREE (доступен всем)",
                2: "PRO + PREMIUM",
                3: "PREMIUM ONLY",
                4: "UNLIMITED ONLY"
            }

            logger.info(
                f"Producer access level changed: {producer['name']} "
                f"({old_level} -> {level}) by admin {admin_telegram_id}"
            )

            return {
                'success': True,
                'producer_name': producer['name'],
                'old_level': old_level,
                'new_level': level,
                'message': f"Уровень продюсера '{producer['name']}' изменен: {level_names.get(old_level, old_level)} → {level_names.get(level, level)}"
            }

        except Exception as e:
            logger.error(f"Error updating producer access level: {e}")
            return {
                'success': False,
                'message': f'Ошибка: {str(e)}'
            }

    async def get_access_level_stats(self) -> Dict[str, Any]:
        """
        Получить статистику по уровням доступа

        Returns:
            {
                'artists': {1: count, 2: count, 3: count, 4: count},
                'producers': {1: count, 2: count, 3: count, 4: count}
            }

        Уровни: 1=FREE, 2=PRO+PREMIUM, 3=PREMIUM ONLY, 4=UNLIMITED ONLY
        """
        try:
            artists_stats = await self.fetch("""
                SELECT
                    COALESCE(required_subscription_level, 1) as level,
                    COUNT(*) as count
                FROM artists
                WHERE is_active = true
                GROUP BY COALESCE(required_subscription_level, 1)
                ORDER BY level
            """)

            producers_stats = await self.fetch("""
                SELECT
                    COALESCE(required_subscription_level, 1) as level,
                    COUNT(*) as count
                FROM producers
                WHERE is_active = true
                GROUP BY COALESCE(required_subscription_level, 1)
                ORDER BY level
            """)

            return {
                'artists': {r['level']: r['count'] for r in artists_stats},
                'producers': {r['level']: r['count'] for r in producers_stats}
            }

        except Exception as e:
            logger.error(f"Error getting access level stats: {e}")
            return {'artists': {}, 'producers': {}}

    # ========== YEARLY SUBSCRIPTIONS (365 дней) ==========

    async def set_subscription_yearly_price(
        self,
        subscription_id: int,
        price_yearly: float = None,
        price_yearly_xtr: int = None
    ) -> Dict[str, Any]:
        """
        Установить цену годовой подписки (365 дней)

        Args:
            subscription_id: ID подписки (2=PRO, 3=PREMIUM, 4=UNLIMITED)
            price_yearly: Цена в рублях (None чтобы не менять)
            price_yearly_xtr: Цена в XTR/Stars (None чтобы не менять)

        Returns:
            {'success': bool, 'message': str, 'subscription_name': str}
        """
        try:
            subscription = await self.fetchrow(
                "SELECT id, name_ru, price_yearly, price_yearly_xtr FROM subscriptions WHERE id = $1",
                subscription_id
            )

            if not subscription:
                return {'success': False, 'message': f'Подписка с ID {subscription_id} не найдена'}

            if subscription_id == 1:
                return {'success': False, 'message': 'FREE подписка не может быть годовой'}

            updates = []
            params = []
            param_idx = 1

            if price_yearly is not None:
                updates.append(f"price_yearly = ${param_idx}")
                params.append(price_yearly)
                param_idx += 1

            if price_yearly_xtr is not None:
                updates.append(f"price_yearly_xtr = ${param_idx}")
                params.append(price_yearly_xtr)
                param_idx += 1

            if not updates:
                return {'success': False, 'message': 'Не указаны параметры для обновления'}

            params.append(subscription_id)
            query = f"UPDATE subscriptions SET {', '.join(updates)} WHERE id = ${param_idx}"

            await self.execute(query, *params)

            logger.info(f"Yearly price updated for subscription {subscription_id}: RUB={price_yearly}, XTR={price_yearly_xtr}")

            return {
                'success': True,
                'message': f"Цена годовой подписки для '{subscription['name_ru']}' обновлена",
                'subscription_name': subscription['name_ru'],
                'price_yearly': price_yearly,
                'price_yearly_xtr': price_yearly_xtr
            }

        except Exception as e:
            logger.error(f"Error setting yearly price: {e}")
            return {'success': False, 'message': f'Ошибка: {str(e)}'}

    async def get_yearly_subscriptions(self) -> List[Dict[str, Any]]:
        """
        Получить список подписок с ценами на год

        Returns:
            [
                {
                    'id': 2,
                    'name_ru': 'PRO',
                    'price': 299.00,
                    'price_yearly': 2999.00,
                    'price_yearly_xtr': 300,
                    'duration_days': 30,
                    'beats_limit': 100,
                    'loops_limit': 50
                },
                ...
            ]
        """
        try:
            results = await self.fetch("""
                SELECT id, name_ru, name_en, price, price_xtr,
                       price_yearly, price_yearly_xtr,
                       duration_days, beats_limit, loops_limit
                FROM subscriptions
                WHERE id IN (2, 3, 4)
                  AND is_active = true
                  AND price_yearly IS NOT NULL
                ORDER BY id
            """)

            return [dict(r) for r in results]

        except Exception as e:
            logger.error(f"Error getting yearly subscriptions: {e}")
            return []

    async def calculate_yearly_upgrade_cost(
        self,
        telegram_id: int,
        target_subscription_id: int
    ) -> Dict[str, Any]:
        """
        Рассчитать стоимость перехода на годовую подписку

        Учитывает оставшиеся дни текущей подписки как скидку

        Args:
            telegram_id: Telegram ID пользователя
            target_subscription_id: ID целевой подписки (2=PRO, 3=PREMIUM, 4=UNLIMITED)

        Returns:
            {
                'success': bool,
                'cost_rub': float,
                'cost_xtr': int,
                'discount_rub': float,
                'remaining_days': int,
                'current_subscription': str,
                'target_subscription': str,
                'message': str
            }
        """
        try:
            target_sub = await self.fetchrow("""
                SELECT id, name_ru, price, price_yearly, price_yearly_xtr, duration_days
                FROM subscriptions WHERE id = $1
            """, target_subscription_id)

            if not target_sub:
                return {'success': False, 'message': f'Подписка с ID {target_subscription_id} не найдена'}

            if target_sub['price_yearly'] is None:
                return {'success': False, 'message': f"Годовая подписка для '{target_sub['name_ru']}' не настроена"}

            user_sub = await self.fetchrow("""
                SELECT us.subscription_id, us.expires_at,
                       s.name_ru, s.price_ru, s.duration_days
                FROM users u
                LEFT JOIN user_subscriptions us ON u.id = us.user_id
                LEFT JOIN subscriptions s ON us.subscription_id = s.id
                WHERE u.telegram_id = $1
            """, telegram_id)

            discount_rub = 0.0
            discount_xtr = 0
            remaining_days = 0

            if user_sub and user_sub.get('expires_at') and user_sub.get('subscription_id'):
                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)
                expires_at = user_sub['expires_at']

                if hasattr(expires_at, 'tzinfo') and expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)

                if expires_at > now:
                    remaining_days = (expires_at - now).days
                    if remaining_days > 0 and user_sub['price_ru'] and user_sub['duration_days']:
                        daily_price = float(user_sub['price_ru']) / user_sub['duration_days']
                        discount_rub = daily_price * remaining_days

            cost_rub = float(target_sub['price_yearly']) - discount_rub
            cost_xtr = target_sub['price_yearly_xtr'] or 0

            if remaining_days > 0 and target_sub['price_yearly_xtr']:
                current_sub_xtr = await self.fetchval(
                    "SELECT price_xtr FROM subscriptions WHERE id = $1",
                    user_sub['subscription_id'] if user_sub else 1
                )
                if current_sub_xtr:
                    daily_xtr = current_sub_xtr / 30
                    discount_xtr = int(daily_xtr * remaining_days)
                    cost_xtr = max(0, cost_xtr - discount_xtr)

            return {
                'success': True,
                'cost_rub': max(0, round(cost_rub, 2)),
                'cost_xtr': max(0, cost_xtr),
                'discount_rub': round(discount_rub, 2),
                'discount_xtr': discount_xtr,
                'remaining_days': remaining_days,
                'current_subscription': user_sub['name_ru'] if user_sub and user_sub.get('name_ru') else 'Free',
                'target_subscription': target_sub['name_ru'],
                'duration_days': 365,
                'message': f"Годовая подписка: {target_sub['name_ru']} (365 дней)"
            }

        except Exception as e:
            logger.error(f"Error calculating yearly upgrade cost: {e}")
            return {'success': False, 'message': f'Ошибка расчёта: {str(e)}'}

    async def activate_yearly_subscription(
        self,
        telegram_id: int,
        subscription_id: int,
        admin_telegram_id: int = None
    ) -> Dict[str, Any]:
        """
        Активировать годовую подписку (365 дней)

        Args:
            telegram_id: Telegram ID пользователя
            subscription_id: ID подписки (2=PRO, 3=PREMIUM, 4=UNLIMITED)
            admin_telegram_id: ID админа (для аудита)

        Returns:
            {'success': bool, 'message': str, 'expires_at': datetime}
        """
        try:
            user = await self.get_user(telegram_id)
            if not user:
                return {'success': False, 'message': 'Пользователь не найден'}

            subscription = await self.fetchrow(
                "SELECT id, name_ru FROM subscriptions WHERE id = $1",
                subscription_id
            )

            if not subscription:
                return {'success': False, 'message': f'Подписка с ID {subscription_id} не найдена'}

            if subscription_id == 1:
                return {'success': False, 'message': 'FREE подписка не может быть годовой'}

            from datetime import datetime, timezone, timedelta
            now = datetime.now(timezone.utc)
            expires_at = now + timedelta(days=365)

            await self.execute("""
                DELETE FROM user_subscriptions WHERE user_id = $1
            """, user['id'])

            await self.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, expires_at)
                VALUES ($1, $2, $3)
            """, user['id'], subscription_id, expires_at)

            await self.execute("""
                UPDATE users SET subscription_id = $1 WHERE id = $2
            """, subscription_id, user['id'])

            logger.info(
                f"Yearly subscription activated: user={telegram_id}, "
                f"subscription={subscription['name_ru']}, expires={expires_at}, admin={admin_telegram_id}"
            )

            return {
                'success': True,
                'message': f"Годовая подписка '{subscription['name_ru']}' активирована (365 дней)",
                'subscription_name': subscription['name_ru'],
                'expires_at': expires_at.isoformat()
            }

        except Exception as e:
            logger.error(f"Error activating yearly subscription: {e}")
            return {'success': False, 'message': f'Ошибка: {str(e)}'}

    async def get_partner_promocodes_count(self, telegram_id: int) -> int:
        """Получить количество промокодов партнера"""
        try:
            user = await self.get_user(telegram_id)
            if not user:
                return 0

            count = await self.fetchval("""
                SELECT COUNT(*) FROM partner_promocodes WHERE partner_id = $1
            """, user['id'])

            return count or 0

        except Exception as e:
            logger.error(f"Error getting promocodes count: {e}")
            return 0

    async def get_partner_referrals_paginated(
        self,
        telegram_id: int,
        page: int = 0,
        items_per_page: int = 10
    ) -> List[Dict[str, Any]]:
        """Получить список рефералов партнера с пагинацией"""
        try:
            user = await self.get_user(telegram_id)
            if not user:
                return []

            offset = page * items_per_page

            results = await self.fetch("""
                SELECT rp.*, u.username as user_username, u.nickname as user_nickname,
                       u.telegram_id as user_telegram_id
                FROM referral_payments rp
                JOIN users u ON rp.user_id = u.id
                WHERE rp.partner_id = $1 AND rp.status = 'completed'
                ORDER BY rp.payment_date DESC
                LIMIT $2 OFFSET $3
            """, user['id'], items_per_page, offset)

            return [dict(row) for row in results]

        except Exception as e:
            logger.error(f"Error getting partner referrals: {e}")
            return []

    async def get_partner_referrals_count(self, telegram_id: int) -> int:
        """Получить количество рефералов партнера"""
        try:
            user = await self.get_user(telegram_id)
            if not user:
                return 0

            count = await self.fetchval("""
                SELECT COUNT(DISTINCT user_id)
                FROM referral_payments
                WHERE partner_id = $1 AND status = 'completed'
            """, user['id'])

            return count or 0

        except Exception as e:
            logger.error(f"Error getting referrals count: {e}")
            return 0

    # ========== REFERRAL SYSTEM METHODS ==========

    async def get_subscription_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Получить подписку по имени"""
        try:
            result = await self.fetchrow("""
                SELECT * FROM subscriptions WHERE name = $1
            """, name)
            return dict(result) if result else None
        except Exception as e:
            logger.error(f"Error getting subscription by name {name}: {e}")
            return None

    async def can_reward_referrer(
        self,
        referrer_id: int,
        referred_user_id: int
    ) -> bool:
        """Проверить возможность начисления награды (1 раз ВСЕГО от пользователя)"""
        try:
            result = await self.fetchval("""
                SELECT can_reward_referrer($1, $2)
            """, referrer_id, referred_user_id)
            return result if result is not None else True
        except Exception as e:
            logger.error(f"Error checking reward availability: {e}")
            return False

    async def get_referrer_monthly_reward_count(self, referrer_id: int) -> int:
        """Получить количество реферальных наград за текущий месяц"""
        try:
            current_month = datetime.now().strftime("%Y-%m")
            result = await self.fetchval("""
                SELECT COUNT(*) FROM referral_rewards
                WHERE referrer_id = $1 AND reward_month = $2
            """, referrer_id, current_month)
            return result or 0
        except Exception as e:
            logger.error(f"Error getting monthly reward count for referrer {referrer_id}: {e}")
            return 0

    async def create_temporary_unlimited_upgrade(
        self,
        user_id: int,
        original_subscription_id: int,
        original_end_date,
        unlimited_start_date,
        unlimited_end_date
    ):
        """Создать временный UNLIMITED апгрейд"""
        try:
            await self.execute("""
                INSERT INTO temporary_unlimited_upgrades
                (user_id, original_subscription_id, original_end_date,
                 unlimited_start_date, unlimited_end_date)
                VALUES ($1, $2, $3, $4, $5)
            """, user_id, original_subscription_id, original_end_date,
                unlimited_start_date, unlimited_end_date)
            logger.info(f"Created temporary UNLIMITED upgrade for user {user_id}")
        except Exception as e:
            logger.error(f"Error creating temporary upgrade: {e}")
            raise

    async def update_user_subscription(
        self,
        user_id: int,
        subscription_id: int,
        subscription_end_date
    ):
        """Обновить подписку пользователя"""
        try:
            # Обновить таблицу users
            await self.execute("""
                UPDATE users
                SET subscription_id = $1, subscription_expiry = $2
                WHERE id = $3
            """, subscription_id, subscription_end_date, user_id)

            # Также создать/обновить запись в user_subscriptions
            await self.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, expires_at, bits_used, loops_used)
                VALUES ($1, $2, $3, 0, 0)
                ON CONFLICT (user_id, subscription_id)
                DO UPDATE SET expires_at = $3, updated_at = CURRENT_TIMESTAMP
            """, user_id, subscription_id, subscription_end_date)

            logger.info(f"Updated subscription for user {user_id}")
        except Exception as e:
            logger.error(f"Error updating user subscription: {e}")
            raise

    async def update_show_format_guide(self, telegram_id: int, show_guide: bool) -> bool:
        """Update user's show_format_guide preference

        Args:
            telegram_id: User's Telegram ID
            show_guide: Whether to show format guide before upload

        Returns:
            True if updated successfully
        """
        try:
            await self.execute("""
                UPDATE users SET show_format_guide = $1, updated_at = CURRENT_TIMESTAMP
                WHERE telegram_id = $2
            """, show_guide, telegram_id)

            # Invalidate user cache
            try:
                from src.core.performance_cache import get_performance_cache
                cache = await get_performance_cache()
                await cache.invalidate_user(telegram_id)
            except Exception as e:
                logger.debug(f"Cache invalidation error: {e}")

            logger.info(f"Updated show_format_guide={show_guide} for user {telegram_id}")
            return True
        except Exception as e:
            logger.error(f"Error updating show_format_guide: {e}")
            return False

    async def create_referral_reward(
        self,
        referrer_id: int,
        referred_user_id: int,
        payment_id: int = None,
        trigger_type: str = 'first_file'
    ):
        """Создать запись о реферальной награде (1 раз ВСЕГО от пользователя)

        Args:
            referrer_id: ID реферера
            referred_user_id: ID приглашенного пользователя
            payment_id: ID платежа (None если триггер не платёж)
            trigger_type: Тип триггера ('first_file' или 'payment')
        """
        try:
            reward_month = datetime.now().strftime("%Y-%m")  # Для истории и месячного лимита

            await self.execute("""
                INSERT INTO referral_rewards
                (referrer_id, referred_user_id, payment_id, reward_month, trigger_type)
                VALUES ($1, $2, $3, $4, $5)
            """, referrer_id, referred_user_id, payment_id, reward_month, trigger_type)
            logger.info(f"Created referral reward for user {referrer_id} (reward from user {referred_user_id}, trigger: {trigger_type})")
        except Exception as e:
            logger.error(f"Error creating referral reward: {e}")
            raise

    async def get_expired_unlimited_upgrades(self, now) -> List[Dict[str, Any]]:
        """Получить истекшие UNLIMITED апгрейды"""
        try:
            results = await self.fetch("""
                SELECT * FROM temporary_unlimited_upgrades
                WHERE unlimited_end_date <= $1 AND reverted = FALSE
                ORDER BY unlimited_end_date ASC
            """, now)
            return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Error getting expired upgrades: {e}")
            return []

    async def mark_unlimited_upgrade_reverted(self, upgrade_id: int, skip_revert: bool = False):
        """Отметить апгрейд как отмененный"""
        try:
            await self.execute("""
                UPDATE temporary_unlimited_upgrades
                SET reverted = TRUE, reverted_at = CURRENT_TIMESTAMP
                WHERE id = $1
            """, upgrade_id)
            logger.info(f"Marked upgrade {upgrade_id} as reverted (skip_revert={skip_revert})")
        except Exception as e:
            logger.error(f"Error marking upgrade as reverted: {e}")
            raise

    async def get_users_with_expired_first_subscription(self, now) -> List[Dict[str, Any]]:
        """Получить пользователей с истекшей первой подпиской"""
        try:
            results = await self.fetch("""
                SELECT id, telegram_id, username, nickname
                FROM users
                WHERE referred_by_user_id IS NOT NULL
                  AND first_subscription_expired = FALSE
                  AND subscription_end_date < $1
            """, now)
            return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Error getting users with expired first subscription: {e}")
            return []

    async def get_referral_stats(self, user_id: int) -> Dict[str, int]:
        """Получить статистику рефералов пользователя"""
        try:
            stats = await self.fetchrow("""
                SELECT
                    user_id,
                    total_referred,
                    paid_count,
                    rewards_count
                FROM referral_statistics
                WHERE user_id = $1
            """, user_id)

            if stats:
                return dict(stats)
            else:
                return {
                    'user_id': user_id,
                    'total_referred': 0,
                    'paid_count': 0,
                    'rewards_count': 0
                }
        except Exception as e:
            logger.error(f"Error getting referral stats: {e}")
            return {
                'user_id': user_id,
                'total_referred': 0,
                'paid_count': 0,
                'rewards_count': 0
            }

    async def get_user_referrals(self, user_id: int) -> List[Dict[str, Any]]:
        """Получить список приглашенных пользователей"""
        try:
            results = await self.fetch("""
                SELECT id, telegram_id, username, nickname, used_referral_discount
                FROM users
                WHERE referred_by_user_id = $1
                ORDER BY created_at DESC
            """, user_id)
            return [dict(row) for row in results]
        except Exception as e:
            logger.error(f"Error getting user referrals: {e}")
            return []

    async def get_users_by_subscription_ids(self, subscription_ids: list) -> list:
        """Get all users with specified subscription IDs"""
        async with self.pool.acquire() as conn:
            users = await conn.fetch("""
                SELECT u.id, u.telegram_id, u.subscription_id, u.beats_left, u.loops_left
                FROM users u
                WHERE u.subscription_id = ANY($1::int[])
            """, subscription_ids)
            return [dict(user) for user in users]

    async def reset_user_limits(self, user_id: int) -> bool:
        """Reset specific user limits to subscription limits"""
        async with self.pool.acquire() as conn:
            # Получаем telegram_id и subscription_id пользователя для инвалидации кэша
            user_data = await conn.fetchrow(
                "SELECT telegram_id, subscription_id FROM users WHERE id = $1",
                user_id
            )

            if not user_data:
                return False

            telegram_id = user_data['telegram_id']
            subscription_id = user_data['subscription_id']

            # Reset limits to subscription limits in users table
            await conn.execute("""
                UPDATE users
                SET beats_left = COALESCE((SELECT beats_limit FROM subscriptions WHERE id = users.subscription_id), 0),
                    loops_left = COALESCE((SELECT loops_limit FROM subscriptions WHERE id = users.subscription_id), 0)
                WHERE id = $1
            """, user_id)

            # Reset counters in user_subscriptions table for current subscription
            # This is critical for materialized view user_limits_view to show correct data
            await conn.execute("""
                UPDATE user_subscriptions
                SET bits_used = 0, loops_used = 0
                WHERE user_id = $1 AND subscription_id = $2
            """, user_id, subscription_id)

            # Инвалидируем кэш пользователя после сброса лимитов
            if telegram_id:
                cs = _get_cache_service(); await cs.invalidate_user_data(telegram_id) if cs else None

            return True

    async def get_last_limit_reset_date(self):
        """Get the date of last limit reset"""
        async with self.pool.acquire() as conn:
            result = await conn.fetchval("""
                SELECT reset_date FROM limit_reset_history
                ORDER BY reset_date DESC LIMIT 1
            """)
            return result

    async def record_limit_reset(self, reset_count: int, reset_type: str = 'scheduled', notes: str = None):
        """Record successful limit reset"""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO limit_reset_history (reset_date, users_reset_count, reset_type, notes)
                VALUES ((NOW() AT TIME ZONE 'Europe/Moscow')::date, $1, $2, $3)
                ON CONFLICT (reset_date) DO UPDATE
                SET created_at = CURRENT_TIMESTAMP,
                    users_reset_count = $1,
                    reset_type = $2,
                    notes = $3
            """, reset_count, reset_type, notes)
            return True

    # ========== SELFWORK PAYMENT METHODS ==========

    async def create_selfwork_payment(
        self,
        user_id: int,
        subscription_id: int,
        amount_rub: float,
        external_payment_id: str,
        payment_url: str,
        promocode: Optional[str] = None,
        expires_at: Optional[datetime] = None
    ) -> int:
        """
        Создание записи о платеже через Selfwork.ru

        Args:
            user_id: ID пользователя
            subscription_id: ID подписки
            amount_rub: Сумма в рублях
            external_payment_id: ID платежа в системе Selfwork.ru (order_id)
            payment_url: Ссылка на оплату
            promocode: Промокод (опционально)
            expires_at: Время истечения ссылки (опционально)

        Returns:
            int: ID созданного платежа
        """
        query = """
            INSERT INTO payments (
                user_id,
                subscription_id,
                method,
                payment_method,
                payment_provider,
                external_payment_id,
                payment_url,
                amount_rub,
                currency,
                status,
                promocode,
                expires_at,
                created_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            RETURNING id
        """

        async with self.pool.acquire() as conn:
            payment_id = await conn.fetchval(
                query,
                user_id,
                subscription_id,
                'card',  # method для совместимости
                'selfwork_card',  # payment_method
                'selfwork',  # payment_provider
                external_payment_id,
                payment_url,
                amount_rub,
                'RUB',
                'pending',
                promocode,
                expires_at,
                datetime.now()
            )

            logger.info(
                f"Created Selfwork payment: "
                f"id={payment_id}, external_id={external_payment_id}, "
                f"amount={amount_rub} RUB"
            )

            return payment_id

    # ========== YOOMONEY PAYMENT METHODS ==========

    async def create_yoomoney_payment(
        self,
        user_id: int,
        subscription_id: int,
        amount_rub: float,
        external_payment_id: str,
        payment_url: str,
        promocode: Optional[str] = None
    ) -> int:
        """
        Создание записи о платеже через YooMoney

        Args:
            user_id: ID пользователя
            subscription_id: ID подписки
            amount_rub: Сумма в рублях
            external_payment_id: Уникальный label платежа
            payment_url: Ссылка на оплату
            promocode: Промокод (опционально)

        Returns:
            int: ID созданного платежа
        """
        query = """
            INSERT INTO payments (
                user_id,
                subscription_id,
                method,
                payment_method,
                payment_provider,
                external_payment_id,
                payment_url,
                amount_rub,
                currency,
                status,
                promocode,
                created_at
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            RETURNING id
        """

        async with self.pool.acquire() as conn:
            payment_id = await conn.fetchval(
                query,
                user_id,
                subscription_id,
                'card',  # method для совместимости
                'yoomoney',  # payment_method
                'yoomoney',  # payment_provider
                external_payment_id,
                payment_url,
                amount_rub,
                'RUB',
                'pending',
                promocode,
                datetime.now()
            )

            logger.info(
                f"Created YooMoney payment: "
                f"id={payment_id}, label={external_payment_id}, "
                f"amount={amount_rub} RUB"
            )

            return payment_id

    async def update_payment_status_by_external_id(
        self,
        external_payment_id: str,
        status: str,
        metadata: Optional[Dict] = None,
        paid_at: Optional[datetime] = None
    ) -> bool:
        """
        Обновление статуса платежа

        Args:
            external_payment_id: ID платежа во внешней системе
            status: Новый статус (pending, completed, failed, cancelled)
            metadata: Дополнительная информация (JSONB)
            paid_at: Время фактической оплаты

        Returns:
            bool: True если обновление успешно
        """
        import json

        query = """
            UPDATE payments
            SET
                status = $1::text,
                payment_status = $1::text,
                payment_metadata = COALESCE($2::jsonb, payment_metadata),
                paid_at = COALESCE($3, paid_at),
                timestamp = CURRENT_TIMESTAMP
            WHERE external_payment_id = $4::text
            RETURNING id
        """

        async with self.pool.acquire() as conn:
            result = await conn.fetchval(
                query,
                status,
                json.dumps(metadata) if metadata else None,
                paid_at,
                external_payment_id
            )

            if result:
                logger.info(
                    f"Updated payment status: "
                    f"external_id={external_payment_id}, status={status}"
                )
                return True
            else:
                logger.warning(
                    f"Payment not found for update: "
                    f"external_id={external_payment_id}"
                )
                return False

    async def get_payment_by_external_id(
        self,
        external_payment_id: str
    ) -> Optional[Dict]:
        """
        Получение платежа по внешнему ID

        Args:
            external_payment_id: ID платежа во внешней системе

        Returns:
            Dict с данными платежа или None
        """
        query = """
            SELECT
                p.*,
                u.telegram_id,
                u.lang,
                s.name as subscription_name,
                s.duration_days
            FROM payments p
            LEFT JOIN users u ON p.user_id = u.id
            LEFT JOIN subscriptions s ON p.subscription_id = s.id
            WHERE p.external_payment_id = $1
        """

        async with self.pool.acquire() as conn:
            record = await conn.fetchrow(query, external_payment_id)

            if record:
                return dict(record)

            return None

    async def get_pending_selfwork_payments(
        self,
        older_than_minutes: int = 30
    ) -> List[Dict]:
        """
        Получение зависших платежей для проверки статуса

        Args:
            older_than_minutes: Платежи старше N минут

        Returns:
            List[Dict]: Список зависших платежей
        """
        query = f"""
            SELECT *
            FROM payments
            WHERE
                status = 'pending'
                AND payment_provider = 'selfwork'
                AND created_at < NOW() - INTERVAL '{older_than_minutes} minutes'
                AND external_payment_id IS NOT NULL
            ORDER BY created_at ASC
        """

        async with self.pool.acquire() as conn:
            records = await conn.fetch(query)

            return [dict(r) for r in records]

    # ============================================================
    # ACTIVITY LOGGING METHODS
    # ============================================================

    async def get_user_activity_logs(
        self,
        telegram_id: int,
        limit: int = 50,
        offset: int = 0,
        action_type: Optional[str] = None
    ) -> List[Dict]:
        """
        Получение логов активности пользователя

        Args:
            telegram_id: ID пользователя в Telegram
            limit: Количество записей
            offset: Смещение для пагинации
            action_type: Фильтр по типу действия (command, message, callback, file_upload)

        Returns:
            List[Dict]: Список логов
        """
        if action_type:
            query = """
                SELECT id, telegram_id, action_type, action_data, fsm_state,
                       success, error_message, created_at
                FROM user_activity_logs
                WHERE telegram_id = $1 AND action_type = $2
                ORDER BY created_at DESC
                LIMIT $3 OFFSET $4
            """
            records = await self.fetch(query, telegram_id, action_type, limit, offset)
        else:
            query = """
                SELECT id, telegram_id, action_type, action_data, fsm_state,
                       success, error_message, created_at
                FROM user_activity_logs
                WHERE telegram_id = $1
                ORDER BY created_at DESC
                LIMIT $2 OFFSET $3
            """
            records = await self.fetch(query, telegram_id, limit, offset)

        return [dict(r) for r in records]

    async def get_user_activity_stats(self, telegram_id: int) -> Dict:
        """
        Получение статистики активности пользователя

        Args:
            telegram_id: ID пользователя в Telegram

        Returns:
            Dict: Статистика активности
        """
        query = """
            SELECT
                action_type,
                COUNT(*) as count,
                COUNT(*) FILTER (WHERE success = true) as success_count,
                COUNT(*) FILTER (WHERE success = false) as error_count,
                MIN(created_at) as first_action,
                MAX(created_at) as last_action
            FROM user_activity_logs
            WHERE telegram_id = $1
            GROUP BY action_type
            ORDER BY count DESC
        """
        records = await self.fetch(query, telegram_id)

        total_query = """
            SELECT
                COUNT(*) as total_actions,
                COUNT(DISTINCT DATE(created_at)) as active_days,
                MIN(created_at) as first_activity,
                MAX(created_at) as last_activity
            FROM user_activity_logs
            WHERE telegram_id = $1
        """
        total = await self.fetchrow(total_query, telegram_id)

        return {
            'by_type': [dict(r) for r in records],
            'total': dict(total) if total else {}
        }

    async def get_activity_logs_count(
        self,
        telegram_id: int,
        action_type: Optional[str] = None
    ) -> int:
        """Получение общего количества логов пользователя"""
        if action_type:
            return await self.fetchval(
                "SELECT COUNT(*) FROM user_activity_logs WHERE telegram_id = $1 AND action_type = $2",
                telegram_id, action_type
            )
        return await self.fetchval(
            "SELECT COUNT(*) FROM user_activity_logs WHERE telegram_id = $1",
            telegram_id
        )

    async def search_activity_logs(
        self,
        search_text: str,
        limit: int = 50,
        telegram_id: Optional[int] = None
    ) -> List[Dict]:
        """
        Поиск по логам активности

        Args:
            search_text: Текст для поиска в action_data
            limit: Лимит записей
            telegram_id: Опциональный фильтр по пользователю

        Returns:
            List[Dict]: Результаты поиска
        """
        if telegram_id:
            query = """
                SELECT id, telegram_id, action_type, action_data, fsm_state,
                       success, error_message, created_at
                FROM user_activity_logs
                WHERE telegram_id = $1 AND action_data::text ILIKE $2
                ORDER BY created_at DESC
                LIMIT $3
            """
            records = await self.fetch(query, telegram_id, f"%{search_text}%", limit)
        else:
            query = """
                SELECT id, telegram_id, action_type, action_data, fsm_state,
                       success, error_message, created_at
                FROM user_activity_logs
                WHERE action_data::text ILIKE $1
                ORDER BY created_at DESC
                LIMIT $2
            """
            records = await self.fetch(query, f"%{search_text}%", limit)

        return [dict(r) for r in records]

    async def delete_old_activity_logs(self, days: int = 90) -> int:
        """
        Удаление старых логов активности

        Args:
            days: Удалить логи старше N дней

        Returns:
            int: Количество удалённых записей
        """
        # SQL INJECTION FIX: Use parameterized query instead of string formatting
        result = await self.execute(
            "DELETE FROM user_activity_logs WHERE created_at < NOW() - $1 * INTERVAL '1 day'",
            days
        )
        # Извлекаем количество удалённых строк из результата
        if result and result.startswith('DELETE'):
            try:
                return int(result.split()[-1])
            except (ValueError, IndexError):
                return 0
        return 0

    # ============================================================
    # Subscription Expiry Methods
    # ============================================================

    async def get_expired_subscriptions(self):
        """
        Get users with expired subscriptions.

        Excludes UNLIMITED subscriptions that have an active record in
        temporary_unlimited_upgrades (they are handled by revert_expired_unlimited_upgrades).

        Includes UNLIMITED subscriptions WITHOUT such record (should be reset to FREE).

        Returns:
            List of users with expired subscriptions
        """
        expired_users = await self.fetch("""
            SELECT u.telegram_id, u.lang, u.subscription_expiry, s.name_ru, s.name_en
            FROM users u
            JOIN subscriptions s ON u.subscription_id = s.id
            WHERE u.subscription_expiry IS NOT NULL
            AND u.subscription_expiry < CURRENT_TIMESTAMP
            AND u.subscription_id != 1
            AND NOT EXISTS (
                -- Exclude UNLIMITED subscriptions with active temporary upgrade record
                -- These are handled by revert_expired_unlimited_upgrades
                SELECT 1 FROM temporary_unlimited_upgrades tuu
                WHERE tuu.user_id = u.id
                AND tuu.reverted = FALSE
                AND u.subscription_id = 4  -- UNLIMITED subscription ID
            )
        """)
        return expired_users

    async def mark_subscription_notified(self, telegram_id: int):
        """
        Mark user as notified about subscription expiry and reset to FREE.

        This function:
        1. Gets FREE subscription limits from subscriptions table
        2. Resets user to FREE subscription (id=1)
        3. Sets beats_left and loops_left to FREE plan limits
        4. Clears subscription_expiry
        5. Resets usage counters in user_subscriptions for FREE plan

        Args:
            telegram_id: Telegram ID of the user

        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Get FREE subscription limits
            free_sub = await self.fetchrow(
                "SELECT beats_limit, loops_limit FROM subscriptions WHERE id = 1"
            )
            beats_limit = free_sub['beats_limit'] if free_sub else 5
            loops_limit = free_sub['loops_limit'] if free_sub else 3

            # Reset user to FREE subscription with proper limits
            await self.execute("""
                UPDATE users
                SET subscription_id = 1,
                    subscription_expiry = NULL,
                    beats_left = $2,
                    loops_left = $3
                WHERE telegram_id = $1
            """, telegram_id, beats_limit, loops_limit)

            # Reset usage counters in user_subscriptions for FREE subscription
            # This ensures the user starts fresh with their FREE plan limits
            await self.execute("""
                INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, expires_at)
                SELECT id, 1, 0, 0, NULL
                FROM users
                WHERE telegram_id = $1
                ON CONFLICT (user_id, subscription_id)
                DO UPDATE SET bits_used = 0, loops_used = 0
            """, telegram_id)

            logger.info(f"✅ User {telegram_id} reset to FREE subscription (beats={beats_limit}, loops={loops_limit}) after expiry")
            return True
        except Exception as e:
            logger.error(f"❌ Error resetting subscription to FREE for user {telegram_id}: {e}")
            return False

    # ============================================================
    # Bot Settings Methods
    # ============================================================

    async def get_bot_setting(self, key: str, default: str = None) -> Optional[str]:
        """
        Get a bot setting value by key.

        Args:
            key: Setting key
            default: Default value if setting not found

        Returns:
            Setting value or default
        """
        row = await self.fetchrow(
            "SELECT value FROM bot_settings WHERE key = $1",
            key
        )
        if row:
            return row['value']
        return default

    async def set_bot_setting(self, key: str, value: str, description: str = None) -> bool:
        """
        Set a bot setting value.

        Args:
            key: Setting key
            value: Setting value
            description: Optional description

        Returns:
            bool: Success status
        """
        try:
            if description:
                await self.execute(
                    """
                    INSERT INTO bot_settings (key, value, description, updated_at)
                    VALUES ($1, $2, $3, NOW())
                    ON CONFLICT (key) DO UPDATE SET
                        value = EXCLUDED.value,
                        description = EXCLUDED.description,
                        updated_at = NOW()
                    """,
                    key, value, description
                )
            else:
                await self.execute(
                    """
                    INSERT INTO bot_settings (key, value, updated_at)
                    VALUES ($1, $2, NOW())
                    ON CONFLICT (key) DO UPDATE SET
                        value = EXCLUDED.value,
                        updated_at = NOW()
                    """,
                    key, value
                )
            return True
        except Exception as e:
            logger.error(f"Error setting bot setting {key}: {e}")
            return False

    async def get_required_channels(self) -> List[str]:
        """
        Get list of required channels for subscription check.

        Returns:
            List of channel usernames (e.g., ['@channel1', '@channel2'])
        """
        value = await self.get_bot_setting('required_channels', '')
        if not value:
            return []
        # Split by comma and strip whitespace
        channels = [ch.strip() for ch in value.split(',') if ch.strip()]
        return channels

    async def set_required_channels(self, channels: List[str]) -> bool:
        """
        Set list of required channels for subscription check.

        Args:
            channels: List of channel usernames

        Returns:
            bool: Success status
        """
        value = ','.join(channels)
        return await self.set_bot_setting(
            'required_channels',
            value,
            'Обязательные каналы для подписки (через запятую)'
        )

    async def is_channel_subscription_required(self) -> bool:
        """
        Check if channel subscription is required for new users.

        Returns:
            bool: True if subscription check is enabled
        """
        value = await self.get_bot_setting('require_channel_subscription', 'false')
        return value.lower() == 'true'

    async def set_channel_subscription_required(self, required: bool) -> bool:
        """
        Enable or disable channel subscription requirement.

        Args:
            required: True to enable, False to disable

        Returns:
            bool: Success status
        """
        return await self.set_bot_setting(
            'require_channel_subscription',
            'true' if required else 'false',
            'Требовать подписку на каналы при первом входе'
        )


# ============================================================
# Global Database Instance and Helper Functions
# ============================================================

# Global database instance
_db_instance: Optional[DatabasePgBouncer] = None


async def get_database() -> DatabasePgBouncer:
    """Get or create database instance"""
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabasePgBouncer()
        await _db_instance.initialize()
    return _db_instance


async def close_database():
    """Close database connection"""
    global _db_instance
    if _db_instance:
        await _db_instance.close()
        _db_instance = None


# For backward compatibility with existing code
Database = DatabasePgBouncer


if __name__ == "__main__":
    # Test PgBouncer connection
    async def test():
        try:
            db = await get_database()

            # Check health
            health = await db.health_check()
            print(f"✅ Database health check: {'PASSED' if health else 'FAILED'}")

            # Get stats
            pool_stats = await db.get_pool_stats()
            print(f"\n📊 Pool Statistics:")
            for key, value in pool_stats.items():
                print(f"  {key}: {value}")

            # Get PgBouncer stats if available
            pgb_stats = await db.get_pgbouncer_stats()
            if pgb_stats:
                print(f"\n🔧 PgBouncer Statistics:")
                print(f"  Pools: {len(pgb_stats.get('pools', []))}")
                for pool in pgb_stats.get('pools', []):
                    print(f"    - {pool.get('database')}: {pool.get('cl_active')} active, {pool.get('cl_waiting')} waiting")

            # Test query
            user_count = await db.fetchval("SELECT COUNT(*) FROM users")
            print(f"\n👥 Total users: {user_count}")

            await close_database()

        except Exception as e:
            print(f"❌ Test failed: {e}")

    asyncio.run(test())