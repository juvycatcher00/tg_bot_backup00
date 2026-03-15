"""
Оптимизированный сервис планировщика задач
Исправляет проблемы с памятью и логикой уведомлений
"""

import asyncio
import pytz
from datetime import datetime, time
from typing import List, Dict, Any
import logging

from database_init import get_database
from src.services.message_service import MessageService
# REFERRAL SYSTEM DISABLED
# from src.services.referral_service import referral_service
from config import config
from utilities.rating import reset_monthly_ratings, recalculate_all_ratings as update_all_ratings

logger = logging.getLogger(__name__)


class SchedulerService:
    """Оптимизированный планировщик задач"""

    def __init__(self):
        self.timezone = pytz.timezone('Europe/Moscow')
        self.running = False
        self._task = None
        self.message_service = MessageService()

        # Переиспользуемый экземпляр Bot для предотвращения утечек памяти
        self._bot = None

        # Флаги для предотвращения повторного выполнения в ту же минуту
        self._last_daily_reset = None
        self._last_weekly_reset = None
        self._last_notification = None
        self._last_expiry_check = None
        self._last_unlimited_revert = None  # Для откатов UNLIMITED
        self._last_first_sub_check = None  # Для проверки истечения первой подписки
        self._last_monthly_rating_reset = None  # Для месячного сброса рейтингов
        self._last_hourly_rating_update = None  # Для ежечасного обновления рейтингов
        # Notification system flags
        self._last_unused_limits_check = None  # Для проверки неиспользованных лимитов
        self._last_inactivity_check = None  # Для проверки неактивных пользователей
        self._last_broadcast_check = None  # Для обработки рассылок
    
    async def _get_bot(self):
        """Получить или создать экземпляр Bot (переиспользование для предотвращения утечек)"""
        if self._bot is None:
            from aiogram import Bot
            self._bot = Bot(token=config.BOT_TOKEN)
        return self._bot

    async def _check_and_execute_missed_resets(self):
        """Проверка и выполнение пропущенных сбросов при запуске бота

        Этот метод вызывается при старте планировщика и проверяет:
        - Был ли сброс лимитов сегодня
        - Если нет - выполняет пропущенный сброс
        """
        try:
            logger.info("🔍 Checking for missed limit resets...")

            now = datetime.now(self.timezone)
            today = now.date()

            db = await get_database()
            last_reset_date = await db.get_last_limit_reset_date()

            if last_reset_date is None:
                # Первый запуск - никогда не было сброса
                logger.warning("⚠️  No reset history found - this is the first run")
                logger.info("🔄 Executing initial limit reset...")
                await self._reset_daily_limits(reset_type='missed', notes='Initial reset on first bot start')
                logger.info("✅ Initial limit reset completed")

            elif last_reset_date < today:
                # Последний сброс был НЕ сегодня - пропущенный сброс
                days_missed = (today - last_reset_date).days
                logger.warning(f"⚠️  Detected missed limit reset! Last reset: {last_reset_date}, Today: {today} ({days_missed} days ago)")
                logger.info("🔄 Executing missed limit reset...")
                await self._reset_daily_limits(reset_type='missed', notes=f'Missed reset recovery - {days_missed} days')
                logger.info("✅ Missed limit reset completed")

            else:
                # Сброс уже был сегодня
                logger.info(f"✅ Limit reset already executed today ({today}). No missed resets detected.")

        except Exception as e:
            logger.error(f"Error checking missed resets: {e}", exc_info=True)

    async def start(self):
        """Запуск планировщика"""
        if self.running:
            logger.warning("Scheduler is already running")
            return

        self.running = True

        # ✅ Проверка пропущенных сбросов при старте
        await self._check_and_execute_missed_resets()

        self._task = asyncio.create_task(self._run_scheduler())
        logger.info("🕐 Scheduler started")
    
    async def stop(self):
        """Остановка планировщика"""
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        # Закрываем Bot при остановке
        if self._bot is not None:
            await self._bot.session.close()
            self._bot = None

        logger.info("🕐 Scheduler stopped")
    
    async def _run_scheduler(self):
        """Основной цикл планировщика с оптимизированной логикой"""
        while self.running:
            try:
                now = datetime.now(self.timezone)
                current_minute = now.replace(second=0, microsecond=0)
                
                # Ежедневный сброс лимитов в 00:00 МСК для пользователей с ограниченными подписками (Free, PRO, PREMIUM)
                # UNLIMITED не участвует, так как лимиты безлимитные
                if (now.hour == 0 and now.minute == 0 and
                    self._last_daily_reset != current_minute):
                    await self._reset_daily_limits()
                    self._last_daily_reset = current_minute

                # Месячный сброс рейтингов артистов/продюсеров (1-е число каждого месяца в 00:05 МСК)
                if (now.day == 1 and now.hour == 0 and now.minute == 5 and
                    self._last_monthly_rating_reset != current_minute):
                    await self._reset_monthly_ratings()
                    self._last_monthly_rating_reset = current_minute

                # Ежечасное обновление рейтингов артистов и продюсеров (каждый час в :00)
                if (now.minute == 0 and
                    self._last_hourly_rating_update != current_minute):
                    await self._update_hourly_ratings()
                    self._last_hourly_rating_update = current_minute

                # ========== NOTIFICATION SYSTEM ==========
                # Уведомления "Лимиты обновлены!" в 10:00 МСК
                if (now.hour == 10 and now.minute == 0 and
                    self._last_notification != current_minute):
                    await self._send_limits_updated_notifications()
                    self._last_notification = current_minute

                # Напоминание о неиспользованных лимитах (каждый час)
                if (now.minute == 30 and  # В :30 каждого часа
                    self._last_unused_limits_check != current_minute):
                    await self._check_unused_limits()
                    self._last_unused_limits_check = current_minute

                # Напоминание о неактивности в 11:00 МСК
                if (now.hour == 11 and now.minute == 0 and
                    self._last_inactivity_check != current_minute):
                    await self._check_inactive_users()
                    self._last_inactivity_check = current_minute

                # Обработка запланированных рассылок (каждые 5 минут)
                if (now.minute % 5 == 0 and
                    self._last_broadcast_check != current_minute):
                    await self._process_scheduled_broadcasts()
                    self._last_broadcast_check = current_minute

                # Проверка истекших подписок в 12:00 МСК
                if (now.hour == 12 and now.minute == 0 and
                    self._last_expiry_check != current_minute):
                    await self._check_expired_subscriptions()
                    self._last_expiry_check = current_minute

                # ========== REFERRAL SYSTEM DISABLED ==========
                # ========== РЕФЕРАЛЬНАЯ СИСТЕМА ОТКЛЮЧЕНА ==========
                # # Откат истекших UNLIMITED апгрейдов (каждый час)
                # if (now.minute == 0 and
                #     self._last_unlimited_revert != current_minute):
                #     await self._revert_expired_unlimited_upgrades()
                #     self._last_unlimited_revert = current_minute
                #
                # # Проверка истечения первой подписки для разблокировки промокодов (13:00 МСК)
                # if (now.hour == 13 and now.minute == 0 and
                #     self._last_first_sub_check != current_minute):
                #     await self._check_first_subscription_expiry()
                #     self._last_first_sub_check = current_minute

                # Очистка истекших данных каждые 6 часов
                if now.hour % 6 == 0 and now.minute == 0:
                    await self._cleanup_expired_data()
                
                # Проверяем каждые 30 секунд
                await asyncio.sleep(30)
                
            except Exception as e:
                logger.error(f"Error in scheduler: {e}")
                await asyncio.sleep(60)  # Увеличиваем интервал при ошибке
    
    async def _reset_daily_limits(self, reset_type: str = 'scheduled', notes: str = None):
        """Ежедневный сброс лимитов для подписок с ограниченными лимитами (Free, PRO, PREMIUM)

        Args:
            reset_type: Тип сброса ('scheduled', 'missed', 'manual')
            notes: Дополнительные заметки о сбросе

        Note: UNLIMITED (ID=4) не участвует в обновлении, так как лимиты безлимитные
        """
        try:
            logger.info(f"🔄 Resetting daily limits for users with limited subscriptions... (type: {reset_type})")
            db = await get_database()

            # Получаем пользователей с ограниченными подписками (ID 1, 2, 3)
            # ID 1 - Free, ID 2 - PRO, ID 3 - PREMIUM
            # ID 4 - UNLIMITED - НЕ ВКЛЮЧЕН (безлимитные лимиты не требуют обновления)
            all_users = await db.get_users_by_subscription_ids([1, 2, 3])

            reset_count = 0

            for user in all_users:
                try:
                    # Reset user limits by setting them to subscription limits
                    user_id = user.get('id') or user.get('user_id')
                    if user_id:
                        success = await db.reset_user_limits(user_id)
                        if success:
                            reset_count += 1
                except Exception as e:
                    logger.error(f"Error resetting limits for user {user.get('telegram_id', 'unknown')}: {e}")

            # Записываем результат в историю сбросов
            try:
                await db.record_limit_reset(reset_count, reset_type, notes)
                logger.info(f"✅ Daily limits reset for {reset_count} users (Free, PRO, PREMIUM). UNLIMITED users excluded.")
                logger.info(f"📝 Reset recorded in history: type={reset_type}, count={reset_count}")
            except Exception as e:
                logger.error(f"Error recording reset to history: {e}")
                # Не прерываем выполнение, если запись в историю не удалась
                logger.info(f"✅ Daily limits reset for {reset_count} users (Free, PRO, PREMIUM). UNLIMITED users excluded.")

        except Exception as e:
            logger.error(f"Error in daily limits reset: {e}")
    
    # DEPRECATED: Еженедельный сброс больше не используется - теперь все подписки обновляются ежедневно
    # async def _reset_weekly_limits(self):
    #     """Еженедельный сброс лимитов для бесплатных пользователей (понедельник)"""
    #     try:
    #         logger.info("🔄 Resetting weekly limits for free users...")
    #         db = await get_database()
    #
    #         # Получаем пользователей с бесплатной подпиской (ID = 1)
    #         if hasattr(db, 'get_users_by_subscription_id'):
    #             free_users = await db.get_users_by_subscription_id(1)
    #         else:
    #             # Fallback для старых версий БД
    #             all_users = await db.get_all_users_with_subscriptions()
    #             free_users = [u for u in all_users if u.get('subscription_id') == 1]
    #
    #         reset_count = 0
    #
    #         for user in free_users:
    #             try:
    #                 # Reset user limits by setting them to subscription limits
    #                 user_id = user.get('id') or user.get('user_id')
    #                 if user_id:
    #                     success = await db.reset_user_limits(user_id)
    #                     if success:
    #                         reset_count += 1
    #             except Exception as e:
    #                 logger.error(f"Error resetting weekly limits for user {user.get('telegram_id', 'unknown')}: {e}")
    #
    #         logger.info(f"✅ Weekly limits reset for {reset_count} free users")
    #
    #     except Exception as e:
    #         logger.error(f"Error in weekly limits reset: {e}")
    
    async def _notify_limits_updated(self):
        """Уведомления о обновлении лимитов для пользователей, которые включили уведомления"""
        try:
            from aiogram import Bot
            
            logger.info("🔔 Sending limit update notifications...")
            db = await get_database()
            
            # Получаем пользователей, которые хотят получать уведомления
            if hasattr(db, 'get_users_for_limit_notification'):
                users = await db.get_users_for_limit_notification()
            else:
                # Fallback
                all_users = await db.get_all_users()
                users = [u for u in all_users if u.get('notify_limits', False)]
            
            if not users:
                logger.info("No users to notify about limit updates")
                return
            
            notification_count = 0

            # Переиспользуем экземпляр бота для предотвращения утечек памяти
            bot = await self._get_bot()
            for user in users:
                try:
                    lang = user.get('lang', 'ru')
                    text = (
                        "🔔 Ежедневные лимиты обновлены. Удачных отправок!"
                        if lang == 'ru' else
                        "🔔 Daily limits have been refreshed. Have a great day!"
                    )

                    success = await self.message_service.send_notification(
                        bot, user['telegram_id'], text
                    )
                    if success:
                        notification_count += 1

                except Exception as e:
                    logger.error(f"Error notifying user {user['telegram_id']}: {e}")
            
            logger.info(f"✅ Sent limit update notifications to {notification_count} users")
            
        except Exception as e:
            logger.error(f"Error sending limit notifications: {e}")
    
    async def _check_expired_subscriptions(self):
        """Проверка истекших подписок и отправка уведомлений"""
        try:
            from aiogram import Bot
            from src.keyboards.inline_keyboards import renew_subscription_keyboard
            
            logger.info("🔍 Checking for expired subscriptions...")
            db = await get_database()
            
            # Получаем пользователей с истекшими подписками
            expired_users = await db.get_expired_subscriptions()
            if not expired_users:
                logger.info("✅ No expired subscriptions found")
                return
            
            notification_count = 0

            # Переиспользуем экземпляр бота для предотвращения утечек памяти
            bot = await self._get_bot()
            for user in expired_users:
                try:
                    lang = user.get('lang', 'ru')
                    sub_name = user.get('name_ru') if lang == 'ru' else user.get('name_en', 'subscription')

                    text = (
                        f"❌ Ваша подписка {sub_name} истекла!\n\n"
                        f"Вы переведены на бесплатный тариф FREE.\n\n"
                        f"Нажмите кнопку ниже для продления:"
                        if lang == 'ru' else
                        f"❌ Your {sub_name} subscription has expired!\n\n"
                        f"You have been switched to the FREE plan.\n\n"
                        f"Click the button below to renew:"
                    )

                    # Сначала сбрасываем на FREE, потом отправляем уведомление
                    await db.mark_subscription_notified(user['telegram_id'])

                    success = await self.message_service.send_notification(
                        bot, user['telegram_id'], text,
                        reply_markup=renew_subscription_keyboard(lang)
                    )

                    if success:
                        notification_count += 1

                except Exception as e:
                    logger.error(f"Error notifying user {user['telegram_id']} about expiry: {e}")
            
            logger.info(f"✅ Notified {notification_count} users about expired subscriptions")
            
        except Exception as e:
            logger.error(f"Error checking expired subscriptions: {e}")
    
    # REFERRAL SYSTEM DISABLED
    # async def _revert_expired_unlimited_upgrades(self):
    #     """Откат истекших UNLIMITED апгрейдов (каждый час)
    #
    #     Восстанавливает оригинальные подписки пользователям, у которых истек
    #     период временного UNLIMITED (реферальная награда).
    #     """
    #     try:
    #         logger.info("🎁 [REFERRAL] Checking for expired UNLIMITED upgrades...")
    #
    #         if referral_service:
    #             await referral_service.revert_expired_unlimited_upgrades()
    #             logger.info("✅ [REFERRAL] Expired UNLIMITED upgrades check completed")
    #         else:
    #             logger.warning("🎁 [REFERRAL] referral_service not initialized, skipping")
    #
    #     except Exception as e:
    #         logger.error(f"🎁 [REFERRAL] Error reverting expired UNLIMITED upgrades: {e}", exc_info=True)
    #
    # async def _check_first_subscription_expiry(self):
    #     """Проверка истечения первой подписки для разблокировки промокодов (13:00 МСК)
    #
    #     Отмечает пользователей у которых истекла первая подписка и разблокирует
    #     возможность использования промокодов партнеров.
    #     """
    #     try:
    #         logger.info("🎁 [REFERRAL] Checking for expired first subscriptions...")
    #
    #         if referral_service:
    #             await referral_service.check_first_subscription_expiry()
    #             logger.info("✅ [REFERRAL] First subscription expiry check completed")
    #         else:
    #             logger.warning("🎁 [REFERRAL] referral_service not initialized, skipping")
    #
    #     except Exception as e:
    #         logger.error(f"🎁 [REFERRAL] Error checking first subscription expiry: {e}", exc_info=True)

    async def _cleanup_expired_data(self):
        """Очистка истекших данных (промокоды, ссылки A&R и т.д.)"""
        try:
            logger.info("🧹 Cleaning up expired data...")
            db = await get_database()

            cleanup_count = 0

            # Очистка истекших промокодов
            if hasattr(db, 'cleanup_expired_promocodes'):
                result = await db.cleanup_expired_promocodes()
                if result:
                    cleanup_count += 1
                    logger.info("✅ Expired promocodes cleaned up")

            # Очистка истекших A&R ссылок
            if hasattr(db, 'cleanup_expired_ar_links'):
                result = await db.cleanup_expired_ar_links()
                if result:
                    cleanup_count += 1
                    logger.info("✅ Expired A&R links cleaned up")

            # Очистка старых временных файлов
            if hasattr(db, 'cleanup_old_temp_files'):
                result = await db.cleanup_old_temp_files()
                if result:
                    cleanup_count += 1
                    logger.info("✅ Old temp files cleaned up")

            if cleanup_count > 0:
                logger.info(f"✅ Cleanup completed: {cleanup_count} operations")

        except Exception as e:
            logger.error(f"Error in data cleanup: {e}")
    
    async def manual_reset_limits(self):
        """Ручной сброс лимитов (для тестирования или администрирования)"""
        logger.info("🔧 Manual limits reset triggered")
        await self._reset_daily_limits()
    
    async def manual_notify_users(self):
        """Ручная отправка уведомлений (для тестирования)"""
        logger.info("🔧 Manual notification triggered")
        await self._notify_limits_updated()

    async def _reset_monthly_ratings(self):
        """Месячный сброс рейтингов артистов и продюсеров (1-е число месяца в 00:05 МСК)"""
        try:
            logger.info("🎯 Resetting monthly artist/producer ratings...")
            await reset_monthly_ratings()
            logger.info("✅ Monthly rating reset completed successfully")
        except Exception as e:
            logger.error(f"Error resetting monthly ratings: {e}", exc_info=True)

    async def _update_hourly_ratings(self):
        """Ежечасное обновление рейтингов артистов и продюсеров"""
        try:
            logger.info("📊 Updating hourly artist/producer ratings...")
            stats = await update_all_ratings()
            logger.info(f"✅ Hourly rating update completed: "
                       f"{stats['artists_updated']}/{stats['total_artists']} artists, "
                       f"{stats['producers_updated']}/{stats['total_producers']} producers "
                       f"({stats['errors']} errors)")
        except Exception as e:
            logger.error(f"Error updating hourly ratings: {e}", exc_info=True)

    # ========== NOTIFICATION SYSTEM METHODS ==========

    async def _send_limits_updated_notifications(self):
        """Отправка уведомлений 'Лимиты обновлены!' (10:00 МСК)"""
        try:
            from src.services.notification_service import notification_service
            bot = await self._get_bot()
            count = await notification_service.send_limits_updated_notifications(bot)
            logger.info(f"📢 Limits updated notifications sent to {count} users")
        except Exception as e:
            logger.error(f"Error sending limits_updated notifications: {e}", exc_info=True)

    async def _check_unused_limits(self):
        """Проверка и отправка напоминаний о неиспользованных лимитах"""
        try:
            from src.services.notification_service import notification_service
            bot = await self._get_bot()
            count = await notification_service.send_unused_limits_reminders(bot)
            if count > 0:
                logger.info(f"📢 Unused limits reminders sent to {count} users")
        except Exception as e:
            logger.error(f"Error checking unused limits: {e}", exc_info=True)

    async def _check_inactive_users(self):
        """Проверка неактивных пользователей и отправка напоминаний (11:00 МСК)"""
        try:
            from src.services.notification_service import notification_service
            bot = await self._get_bot()
            count = await notification_service.send_inactivity_reminders(bot)
            logger.info(f"📢 Inactivity reminders sent to {count} users")
        except Exception as e:
            logger.error(f"Error checking inactive users: {e}", exc_info=True)

    async def _process_scheduled_broadcasts(self):
        """Обработка запланированных рассылок (каждые 5 минут)"""
        try:
            from src.services.notification_service import notification_service
            bot = await self._get_bot()
            count = await notification_service.process_scheduled_broadcasts(bot)
            if count > 0:
                logger.info(f"📢 Processed {count} scheduled broadcasts")
        except Exception as e:
            logger.error(f"Error processing scheduled broadcasts: {e}", exc_info=True)


# Глобальный экземпляр планировщика
scheduler_service = SchedulerService()
