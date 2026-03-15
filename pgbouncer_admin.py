#!/usr/bin/env python3
"""
PgBouncer Admin Utility using psycopg2
Provides access to PgBouncer admin statistics
"""

import psycopg2
import psycopg2.extras
import os
from typing import Dict, List, Optional, Any
from datetime import datetime
from dotenv import load_dotenv
from logger import get_logger

load_dotenv()
logger = get_logger("pgbouncer_admin")


class PgBouncerAdmin:
    """PgBouncer admin interface using psycopg2"""

    def __init__(self):
        self.db_user = os.getenv('DB_USER', 'juvycatcher')
        self.db_password = os.getenv('DB_PASSWORD', '')
        self.db_host = os.getenv('DB_HOST', 'localhost')
        self.pgbouncer_port = int(os.getenv('PGBOUNCER_PORT', 6432))

    def connect(self):
        """Connect to PgBouncer admin database"""
        try:
            conn_params = {
                'host': self.db_host,
                'port': self.pgbouncer_port,
                'database': 'pgbouncer',
                'user': self.db_user
            }

            if self.db_password:
                conn_params['password'] = self.db_password

            conn = psycopg2.connect(**conn_params)
            # PgBouncer admin console doesn't support transactions
            conn.set_session(autocommit=True)
            return conn

        except Exception as e:
            # Silently fail if admin access is not configured
            logger.debug(f"PgBouncer admin not available: {e}")
            return None

    def get_pool_stats(self) -> Optional[Dict[str, Any]]:
        """Get comprehensive pool statistics"""
        conn = self.connect()
        if not conn:
            return None

        try:
            cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)

            # Get pools information
            cur.execute("SHOW POOLS;")
            pools_raw = cur.fetchall()
            pools = []

            for row in pools_raw:
                pool = dict(row)
                # Calculate utilization
                cl_active = pool.get('cl_active', 0) or 0
                pool_size = pool.get('pool_size', 0) or 0
                cl_waiting = pool.get('cl_waiting', 0) or 0

                if pool_size > 0:
                    utilization = (cl_active / pool_size) * 100
                else:
                    utilization = 0

                pools.append({
                    'database': pool.get('database'),
                    'user': pool.get('user'),
                    'cl_active': cl_active,
                    'cl_waiting': cl_waiting,
                    'cl_cancel_req': pool.get('cl_cancel_req', 0),
                    'sv_active': pool.get('sv_active', 0),
                    'sv_idle': pool.get('sv_idle', 0),
                    'sv_used': pool.get('sv_used', 0),
                    'sv_tested': pool.get('sv_tested', 0),
                    'sv_login': pool.get('sv_login', 0),
                    'maxwait': pool.get('maxwait', 0),
                    'maxwait_us': pool.get('maxwait_us', 0),
                    'pool_mode': pool.get('pool_mode'),
                    'pool_size': pool_size,
                    'utilization_percent': round(utilization, 2)
                })

            # Get statistics
            cur.execute("SHOW STATS;")
            stats_raw = cur.fetchall()
            stats = []

            for row in stats_raw:
                stat = dict(row)
                stats.append({
                    'database': stat.get('database'),
                    'total_xact_count': stat.get('total_xact_count', 0),
                    'total_query_count': stat.get('total_query_count', 0),
                    'total_received': stat.get('total_received', 0),
                    'total_sent': stat.get('total_sent', 0),
                    'total_xact_time': stat.get('total_xact_time', 0),
                    'total_query_time': stat.get('total_query_time', 0),
                    'total_wait_time': stat.get('total_wait_time', 0),
                    'avg_xact_count': stat.get('avg_xact_count', 0),
                    'avg_query_count': stat.get('avg_query_count', 0),
                    'avg_recv': stat.get('avg_recv', 0),
                    'avg_sent': stat.get('avg_sent', 0),
                    'avg_xact_time': stat.get('avg_xact_time', 0),
                    'avg_query_time': stat.get('avg_query_time', 0),
                    'avg_wait_time': stat.get('avg_wait_time', 0)
                })

            # Get databases
            cur.execute("SHOW DATABASES;")
            databases_raw = cur.fetchall()
            databases = []

            for row in databases_raw:
                db = dict(row)
                databases.append({
                    'name': db.get('name'),
                    'host': db.get('host'),
                    'port': db.get('port'),
                    'database': db.get('database'),
                    'pool_size': db.get('pool_size', 0),
                    'min_pool_size': db.get('min_pool_size', 0),
                    'reserve_pool': db.get('reserve_pool', 0),
                    'pool_mode': db.get('pool_mode'),
                    'max_connections': db.get('max_connections', 0),
                    'current_connections': db.get('current_connections', 0),
                    'paused': db.get('paused', 0),
                    'disabled': db.get('disabled', 0)
                })

            cur.close()
            conn.close()

            return {
                'timestamp': datetime.now().isoformat(),
                'pools': pools,
                'stats': stats,
                'databases': databases,
                'status': 'connected'
            }

        except Exception as e:
            logger.error(f"Error fetching PgBouncer stats: {e}")
            if conn:
                conn.close()
            return None

    def get_clients(self) -> Optional[List[Dict]]:
        """Get client connections"""
        conn = self.connect()
        if not conn:
            return None

        try:
            cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
            cur.execute("SHOW CLIENTS;")
            clients_raw = cur.fetchall()
            clients = [dict(row) for row in clients_raw]
            cur.close()
            conn.close()
            return clients

        except Exception as e:
            logger.error(f"Error fetching clients: {e}")
            if conn:
                conn.close()
            return None

    def get_servers(self) -> Optional[List[Dict]]:
        """Get server connections"""
        conn = self.connect()
        if not conn:
            return None

        try:
            cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
            cur.execute("SHOW SERVERS;")
            servers_raw = cur.fetchall()
            servers = [dict(row) for row in servers_raw]
            cur.close()
            conn.close()
            return servers

        except Exception as e:
            logger.error(f"Error fetching servers: {e}")
            if conn:
                conn.close()
            return None

    def reload_config(self) -> bool:
        """Reload PgBouncer configuration"""
        conn = self.connect()
        if not conn:
            return False

        try:
            cur = conn.cursor()
            cur.execute("RELOAD;")
            cur.close()
            conn.close()
            logger.info("PgBouncer configuration reloaded")
            return True

        except Exception as e:
            logger.error(f"Error reloading config: {e}")
            if conn:
                conn.close()
            return False

    def pause_database(self, dbname: str) -> bool:
        """Pause a database"""
        conn = self.connect()
        if not conn:
            return False

        try:
            cur = conn.cursor()
            cur.execute(f"PAUSE {dbname};")
            cur.close()
            conn.close()
            logger.info(f"Database {dbname} paused")
            return True

        except Exception as e:
            logger.error(f"Error pausing database: {e}")
            if conn:
                conn.close()
            return False

    def resume_database(self, dbname: str) -> bool:
        """Resume a database"""
        conn = self.connect()
        if not conn:
            return False

        try:
            cur = conn.cursor()
            cur.execute(f"RESUME {dbname};")
            cur.close()
            conn.close()
            logger.info(f"Database {dbname} resumed")
            return True

        except Exception as e:
            logger.error(f"Error resuming database: {e}")
            if conn:
                conn.close()
            return False

    def get_summary(self) -> Dict[str, Any]:
        """Get summary statistics"""
        stats = self.get_pool_stats()
        if not stats:
            return {'error': 'Could not fetch stats'}

        summary = {
            'timestamp': stats['timestamp'],
            'total_pools': len(stats['pools']),
            'total_active_clients': 0,
            'total_waiting_clients': 0,
            'total_active_servers': 0,
            'databases': {}
        }

        for pool in stats['pools']:
            summary['total_active_clients'] += pool['cl_active']
            summary['total_waiting_clients'] += pool['cl_waiting']
            summary['total_active_servers'] += pool['sv_active']

            db_name = pool['database']
            if db_name not in summary['databases']:
                summary['databases'][db_name] = {
                    'pools': 0,
                    'active_clients': 0,
                    'waiting_clients': 0,
                    'utilization': 0
                }

            summary['databases'][db_name]['pools'] += 1
            summary['databases'][db_name]['active_clients'] += pool['cl_active']
            summary['databases'][db_name]['waiting_clients'] += pool['cl_waiting']

            # Calculate average utilization
            if pool['pool_size'] > 0:
                current_util = pool['utilization_percent']
                prev_util = summary['databases'][db_name]['utilization']
                pool_count = summary['databases'][db_name]['pools']
                summary['databases'][db_name]['utilization'] = (
                    (prev_util * (pool_count - 1) + current_util) / pool_count
                )

        return summary


# Singleton instance
pgbouncer_admin = PgBouncerAdmin()


# Async wrapper for use in async code
async def get_pgbouncer_stats_async() -> Optional[Dict[str, Any]]:
    """Async wrapper for getting PgBouncer stats"""
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, pgbouncer_admin.get_pool_stats)


async def get_pgbouncer_summary_async() -> Dict[str, Any]:
    """Async wrapper for getting PgBouncer summary"""
    import asyncio
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, pgbouncer_admin.get_summary)


if __name__ == "__main__":
    # Test the admin interface
    admin = PgBouncerAdmin()
    stats = admin.get_pool_stats()

    if stats:
        print("✅ PgBouncer Admin Interface Working!")
        print(f"\nTimestamp: {stats['timestamp']}")
        print(f"Status: {stats['status']}")
        print(f"Total pools: {len(stats['pools'])}")
        print(f"Total databases: {len(stats['databases'])}")

        summary = admin.get_summary()
        print("\n=== Summary ===")
        print(f"Active clients: {summary['total_active_clients']}")
        print(f"Waiting clients: {summary['total_waiting_clients']}")
        print(f"Active servers: {summary['total_active_servers']}")
    else:
        print("❌ Could not connect to PgBouncer admin")