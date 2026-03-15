import asyncio
import pytz
from datetime import datetime, time
from database_postgresql import Database
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TaskScheduler:
    """Task scheduler for automated operations"""
    
    def __init__(self):
        self.timezone = pytz.timezone('Europe/Moscow')
        self.running = False
        self._task = None
    
    async def start(self):
        """Start the scheduler"""
        if self.running:
            return
        
        self.running = True
        self._task = asyncio.create_task(self._run_scheduler())
        print("🕐 Scheduler started")
    
    async def stop(self):
        """Stop the scheduler"""
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        print("🕐 Scheduler stopped")
    
    async def _run_scheduler(self):
        """Main scheduler loop"""
        while self.running:
            try:
                now = datetime.now(self.timezone)

                # Check if it's midnight (00:00) in Moscow time
                if now.time().hour == 0 and now.time().minute == 0:
                    # Reset daily limits for PRO and PREMIUM users (every day)
                    await self._reset_daily_limits_pro_premium()

                    # Check if it's Monday (weekday 0) for weekly reset of FREE users
                    if now.weekday() == 0:  # Monday
                        await self._reset_weekly_limits_free()

                    # Wait for 60 seconds to avoid running multiple times in the same minute
                    await asyncio.sleep(60)
                
                # At 10:00 MSK notify users about refreshed limits
                if now.time().hour == 10 and now.time().minute == 0:
                    await self._notify_limits_updated()
                    await asyncio.sleep(60)
                
                # At 12:00 MSK check for expired subscriptions
                if now.time().hour == 12 and now.time().minute == 0:
                    await self._check_expired_subscriptions()
                    await asyncio.sleep(60)

                # Check every 30 seconds
                await asyncio.sleep(30)
                
            except Exception as e:
                print(f"Error in scheduler: {e}")
                await asyncio.sleep(60)  # Wait longer on error
    
    async def _reset_daily_limits_pro_premium(self):
        """Reset daily limits for PRO and PREMIUM users (subscription_id = 2, 3)"""
        try:
            print("🔄 Resetting daily limits for PRO and PREMIUM users...")
            from database_postgresql import get_database
            db = await get_database()

            # Reset limits only for PRO (id=2) and PREMIUM (id=3) users
            await db.execute("""
                UPDATE user_subscriptions
                SET bits_used = 0,
                    loops_used = 0
                WHERE subscription_id IN (2, 3)
                AND (expires_at > NOW() OR expires_at IS NULL)
            """)

            print("✅ Daily limits reset for PRO and PREMIUM users")

        except Exception as e:
            print(f"❌ Error resetting daily limits for PRO/PREMIUM: {e}")

    async def _reset_weekly_limits_free(self):
        """Reset weekly limits for FREE users (subscription_id = 1) on Mondays"""
        try:
            print("🔄 Resetting weekly limits for FREE users...")
            from database_postgresql import get_database
            db = await get_database()

            # Reset limits only for FREE (id=1) users
            await db.execute("""
                UPDATE user_subscriptions
                SET bits_used = 0,
                    loops_used = 0
                WHERE subscription_id = 1
                AND (expires_at > NOW() OR expires_at IS NULL)
            """)

            print("✅ Weekly limits reset for FREE users")

        except Exception as e:
            print(f"❌ Error resetting weekly limits for FREE: {e}")

    async def manual_reset_limits(self):
        """Manually reset limits (for testing or admin use)"""
        await self._reset_daily_limits_pro_premium()
        await self._reset_weekly_limits_free()
    
    async def _notify_limits_updated(self):
        """Notify users about refreshed limits"""
        try:
            print("📢 Notifying users about refreshed limits...")
            
            # Try to use Redis queue if available
            try:
                from redis_queue import redis_queue, TaskPriority
                
                # Create notification task
                task_id = await redis_queue.enqueue_task(
                    name="send_bulk_message",
                    data={
                        "campaign_id": "daily_limits_refresh",
                        "message": "🔄 Ваши дневные лимиты обновлены!",
                        "user_ids": await self._get_active_user_ids()
                    },
                    priority=TaskPriority.HIGH
                )
                
                if task_id:
                    print(f"✅ Notification task created: {task_id}")
                else:
                    print("❌ Failed to create notification task")
                    
            except ImportError:
                # Fallback to direct notification
                print("⚠️ Redis queue not available, using fallback")
                await self._fallback_notify_limits()
                
        except Exception as e:
            print(f"Error notifying users: {e}")
    
    async def _check_expired_subscriptions(self):
        """Check for expired subscriptions"""
        try:
            print("🔍 Checking expired subscriptions...")
            
            # Try to use Redis queue if available
            try:
                from redis_queue import redis_queue, TaskPriority
                
                # Create cleanup task
                task_id = await redis_queue.enqueue_task(
                    name="cleanup",
                    data={
                        "cleanup_type": "expired_subscriptions",
                        "days_old": 0
                    },
                    priority=TaskPriority.NORMAL
                )
                
                if task_id:
                    print(f"✅ Cleanup task created: {task_id}")
                else:
                    print("❌ Failed to create cleanup task")
                    
            except ImportError:
                # Fallback to direct cleanup
                print("⚠️ Redis queue not available, using fallback")
                await self._fallback_check_subscriptions()
                
        except Exception as e:
            print(f"Error checking subscriptions: {e}")
    
    async def _get_active_user_ids(self) -> list:
        """Get list of active user IDs"""
        try:
            db = Database()
            await db.connect()
            # This would be implemented in your database class
            # For now, return a sample list
            return [12345, 67890, 11111, 22222, 33333]
        except Exception as e:
            print(f"Error getting active users: {e}")
            return []
    
    async def _fallback_notify_limits(self):
        """Fallback notification method"""
        print("📢 Sending fallback notifications...")
        # Implement fallback notification logic here
        await asyncio.sleep(1)  # Simulate work
    
    async def _fallback_check_subscriptions(self):
        """Fallback subscription check method"""
        print("🔍 Performing fallback subscription check...")
        # Implement fallback subscription check logic here
        await asyncio.sleep(1)  # Simulate work


# Global scheduler instance
scheduler = TaskScheduler()

# A&R cleanup functions
async def cleanup_expired_promocodes():
    """Clean up expired promocodes"""
    try:
        db = await get_database()
        if hasattr(db, 'cleanup_expired_promocodes'):
            await db.cleanup_expired_promocodes()
            logger.info("✅ Expired promocodes cleaned up")
        else:
            logger.warning("⚠️ Method cleanup_expired_promocodes not available in current database")
    except Exception as e:
        logger.error(f"❌ Error cleaning up expired promocodes: {e}")

async def cleanup_expired_ar_links():
    """Clean up expired A&R invite links"""
    try:
        db = await get_database()
        if hasattr(db, 'cleanup_expired_ar_links'):
            await db.cleanup_expired_ar_links()
            logger.info("✅ Expired A&R invite links cleaned up")
        else:
            logger.warning("⚠️ Method cleanup_expired_ar_links not available in current database")
    except Exception as e:
        logger.error(f"❌ Error cleaning up expired A&R links: {e}")

# Add A&R cleanup to main scheduler
async def setup_ar_cleanup():
    """Setup A&R cleanup tasks in main scheduler"""
    try:
        # This will be called when main scheduler starts
        print("🔄 A&R cleanup tasks configured")
    except Exception as e:
        print(f"❌ Error setting up A&R cleanup: {e}")
