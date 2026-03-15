import asyncio
import sys
import time
import logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from config import config
from logger import get_logger, log_performance
from database_postgresql import Database, get_database
from database_init import init_database, close_database, check_database_health  # Используем созданный модуль
from src.services.scheduler_service import scheduler_service
from src.services.cache_invalidation_service import cache_invalidation_service
# REFERRAL SYSTEM DISABLED
# from src.services.referral_service import init_referral_service
from health_check import start_health_checker, stop_health_checker
from chat_history_manager import chat_manager
# Импорт унифицированного middleware
from unified_middleware import setup_unified_middleware
from bot_lock import bot_lock
from unified_cache_system import initialize_unified_cache
from enhanced_circuit_breaker import initialize_circuit_breakers
from enhanced_rate_limiter import start_enhanced_cleanup_task
from simplified_session_manager import cleanup_expired_sessions
from setup_security import setup_security_middleware

# Импорт новых улучшенных компонентов
from error_handler import error_handler, shutdown_manager, ErrorCategory, ErrorSeverity
# postgresql_connection_manager удален - используем встроенную логику подключения

# Импорт упрощенной системы мониторинга
# Импортируем новые компоненты для мониторинга
from src.core.metrics import metrics_collector
from src.core.metrics_server import start_metrics_server
from src.core.audit_logger import initialize_audit_logger, AuditAction

# Импорт Bot Metrics Middleware для автоматического сбора метрик
from src.middleware.metrics_middleware import setup_metrics_middleware
from src.middleware.activity_logging_middleware import setup_activity_logging_middleware
from src.services.metrics_collector import start_metrics_collector

from integrated_monitoring_simple import (
    initialize_integrated_monitoring,
    get_integrated_monitoring,
    log_user_action,
    log_database_operation,
    log_payment,
    log_security_event,
    log_performance,
    log_admin_action,
    handle_error as monitoring_handle_error,
    get_system_status,
    health_check,
    run_database_optimization
)

# Import handlers directly
import src.handlers.registration_handlers
import src.handlers.user  # Modular user handlers (refactored from user_handlers.py)
import src.handlers.subscription_handlers
# TEMPORARILY DISABLED ADMIN PANELS
# import src.handlers.admin_handlers_new
# import src.handlers.admin_handlers  # Old admin handlers for promocode functionality
import src.handlers.payment_handlers
import src.handlers.stars_payment_handlers
import src.handlers.card_payment_handlers  # НОВЫЙ: Selfwork.ru card payments
import src.handlers.crypto_aaio_payment_handlers  # CryptoCloud + Aaio payments
import src.handlers.yoomoney_payment_handlers  # YooMoney payments
# import src.handlers.superadmin_command  # REMOVED: Security vulnerability - hardcoded superadmin command
import src.handlers.partner_handlers
from src.handlers.admin.moderation import ModerationHandler

# Import specific handlers that need to be registered
from src.handlers.subscription_handlers import handle_promocode_input

# ========== REFERRAL SYSTEM ==========
# Import referral handler router separately to avoid __init__.py import issues
from src.handlers.referral_handler import router as referral_router

# Import specific functions

# Import stars payment handlers
from src.handlers.stars_payment_handlers import (
    pay_with_stars, enter_stars_promocode, handle_stars_promocode_input,
    cancel_stars_promocode, proceed_with_stars_promocode, create_stars_invoice,
    back_from_stars_invoice, pre_checkout_query_handler, successful_payment_handler,
    back_to_subscription_from_promocode
)

# SECURITY FIX #11: Global error handler for error isolation
# Import ErrorEvent for global error handler
from aiogram.types import ErrorEvent

async def global_error_handler(event: ErrorEvent, bot: Bot) -> bool:
    """
    Global error handler to catch all unhandled exceptions.

    SECURITY FIX #11: Error isolation in main loop
    This ensures that one handler's error doesn't crash the entire bot.

    Returns:
        True to indicate the error was handled and should not propagate
    """
    logger = get_logger("global_error")

    exception = event.exception
    update = event.update

    # Extract user info if available
    user_id = None
    if update:
        if update.message and update.message.from_user:
            user_id = update.message.from_user.id
        elif update.callback_query and update.callback_query.from_user:
            user_id = update.callback_query.from_user.id

    # Log the error with context
    logger.error(
        f"🚨 Unhandled exception in handler: {type(exception).__name__}: {exception}",
        extra={
            "user_id": user_id,
            "update_type": update.event_type if update else None,
            "exception_type": type(exception).__name__
        },
        exc_info=True  # Include stack trace
    )

    # Track error in metrics if available
    try:
        await error_handler.handle_error(
            exception,
            context=f"global_handler_user_{user_id}" if user_id else "global_handler",
            severity=ErrorSeverity.HIGH,
            category=ErrorCategory.SYSTEM
        )
    except Exception as e:
        logger.warning(f"Failed to track error in error_handler: {e}")

    # Return True to indicate error was handled (prevents crash)
    return True


# GLOBAL STATE FIX #12: Encapsulate global state in a manager class
class BotStateManager:
    """
    Centralized state manager for bot lifecycle.

    GLOBAL STATE FIX #12: Replaces scattered global variables with
    a single, well-defined state container.
    """
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._background_tasks = set()
            cls._instance._shutdown_requested = False
        return cls._instance

    @property
    def background_tasks(self) -> set:
        return self._background_tasks

    @property
    def shutdown_requested(self) -> bool:
        return self._shutdown_requested

    @shutdown_requested.setter
    def shutdown_requested(self, value: bool):
        self._shutdown_requested = value

    def add_task(self, task):
        self._background_tasks.add(task)

    def remove_task(self, task):
        self._background_tasks.discard(task)

    def cancel_all_tasks(self):
        """Cancel all background tasks during shutdown"""
        for task in list(self._background_tasks):
            if not task.done():
                task.cancel()
        self._background_tasks.clear()


# Singleton instance
_state_manager = BotStateManager()


def create_safe_task(coro, name: str = None):
    """
    Create an asyncio task with proper error handling and reference tracking.

    ASYNC TASK FIX #5: Prevents silent failures in background tasks.
    GLOBAL STATE FIX #12: Uses BotStateManager instead of module-level global.
    """
    task = asyncio.create_task(coro, name=name)
    _state_manager.add_task(task)

    def _task_done_callback(t):
        _state_manager.remove_task(t)
        if t.cancelled():
            get_logger("tasks").warning(f"⚠️ Task '{name or 'unnamed'}' was cancelled")
        elif t.exception():
            get_logger("tasks").error(
                f"❌ Task '{name or 'unnamed'}' failed with exception: {t.exception()}",
                exc_info=t.exception()
            )

    task.add_done_callback(_task_done_callback)
    return task


async def main():
    """Main function to start the bot"""
    # Инициализируем систему логирования
    logger = get_logger("main")
    start_time = time.time()
    
    # Проверяем блокировку
    if bot_lock.is_locked():
        logger.error("❌ Бот уже запущен! Завершение...")
        sys.exit(1)
    
    # Получаем блокировку
    if not bot_lock.acquire():
        logger.error("❌ Не удалось получить блокировку. Возможно, бот уже запущен.")
        sys.exit(1)
    
    logger.info("🚀 Запуск бота...")
    logger.info(f"Уровень логирования: {config.LOG_LEVEL}")
    logger.info(f"Использование PostgreSQL: {config.USE_POSTGRESQL}")

    # Запускаем Prometheus метрики сервер
    try:
        await start_metrics_server(host='127.0.0.1', port=9090)
        logger.info("✅ Prometheus metrics сервер запущен на порту 9090 (localhost only)")
    except Exception as e:
        logger.warning(f"⚠️ Не удалось запустить metrics сервер: {e}")
    
    # Инициализация улучшенной системы обработки ошибок
    logger.info("🛡️ Инициализация улучшенной системы обработки ошибок...")
    try:
        # Регистрируем shutdown callback для graceful shutdown
        shutdown_manager.add_shutdown_callback(lambda: logger.info("🛑 Graceful shutdown инициирован"))
        logger.info("✅ Система обработки ошибок инициализирована")
    except Exception as e:
        logger.error(f"❌ Ошибка инициализации системы обработки ошибок: {e}")
    
    # Initialize bot and dispatcher with default settings
    # aiogram 3.x управляет своей сессией внутренне
    bot = Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )

    logger.info("✅ Bot initialized with default HTTP client settings")

    # Set bot commands (remove /help from Telegram's command list)
    from aiogram.types import BotCommand
    commands = [
        BotCommand(command="start", description="Start or Restart bot")
    ]
    await bot.set_my_commands(commands)
    logger.info("✅ Команды бота установлены")

    # Use memory storage for FSM
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    # SECURITY FIX #11: Register global error handler for error isolation
    # This ensures handler errors don't crash the entire bot
    dp.errors.register(global_error_handler)
    logger.info("✅ Глобальный обработчик ошибок зарегистрирован (error isolation)")

    # Подключаем унифицированный middleware
    logger.info("🚀 Подключение унифицированного middleware...")
    try:
        # Настраиваем унифицированный middleware со всеми компонентами
        unified_middleware = setup_unified_middleware(
            dp,
            enable_security=True,
            enable_rate_limiting=True,
            enable_monitoring=True,
            enable_circuit_breaker=True,
            enable_session_management=True
        )
        
        logger.info("✅ Унифицированный middleware подключен успешно")

        # Логируем статистику компонентов
        stats = unified_middleware.get_stats()
        logger.info(f"📊 Компоненты middleware: {list(stats.keys())}")
        
    except Exception as e:
        logger.error(f"❌ Ошибка подключения унифицированного middleware: {e}")
        logger.warning("⚠️ Бот будет работать без middleware (не рекомендуется для продакшена)")
    
    # Задачи очистки теперь встроены в унифицированный middleware
    logger.info("🧹 Задачи очистки интегрированы в унифицированный middleware")

    # Подключаем дополнительные middleware безопасности (опционально)
    # Закомментировано, так как требуется дополнительная настройка
    # try:
    #     logger.info("🔒 Подключение middleware безопасности...")
    #     from database_postgresql import get_database
    #     db_instance = await get_database()
    #     setup_security_middleware(dp, db_instance)
    #     logger.info("✅ Middleware безопасности подключены")
    # except ImportError as e:
    #     logger.warning(f"⚠️ Security middleware не найдены: {e}")
    # except Exception as e:
    #     logger.error(f"❌ Ошибка подключения security middleware: {e}")

    # Подключаем роутеры - КРИТИЧНО для работы обработчиков сообщений!
    logger.info("🔗 Подключение роутеров...")
    dp.include_router(src.handlers.registration_handlers.router)
    dp.include_router(src.handlers.user.router)  # All user handlers (modular)
    dp.include_router(src.handlers.subscription_handlers.router)
    dp.include_router(src.handlers.rating_menu_handlers.router)  # Rating menu handlers

    # SECURITY: Admin panels are disabled by default
    # To enable: Set ADMIN_PANEL_ENABLED=true in .env
    if config.ADMIN_PANEL_ENABLED:
        logger.warning("⚠️ ADMIN PANEL ENABLED - This should only be enabled in development!")
        # dp.include_router(src.handlers.admin_handlers_new.router)
        # dp.include_router(src.handlers.admin_handlers.router)
        from src.handlers import pagination_handlers
        dp.include_router(pagination_handlers.router)
        logger.info("✅ Admin panel роутеры подключены")
    else:
        logger.info("🔒 Admin panel DISABLED (secure mode)")

    dp.include_router(src.handlers.payment_handlers.router)
    dp.include_router(src.handlers.stars_payment_handlers.router)
    dp.include_router(src.handlers.card_payment_handlers.router)  # Selfwork.ru card payments
    dp.include_router(src.handlers.crypto_aaio_payment_handlers.router)  # CryptoCloud + Aaio payments
    dp.include_router(src.handlers.yoomoney_payment_handlers.router)  # YooMoney payments
    # dp.include_router(src.handlers.superadmin_command.router)  # REMOVED: Security vulnerability
    dp.include_router(src.handlers.partner_handlers.router)

    # Moderation handlers for SLA alerts
    moderation_router = Router(name="moderation")
    ModerationHandler(moderation_router)
    dp.include_router(moderation_router)
    logger.info("✅ Moderation handlers подключены")

    # AR Management handlers
    from src.handlers.admin.ar_management import router as ar_management_router
    dp.include_router(ar_management_router)
    logger.info("✅ AR Management handlers подключены")

    # Broadcast handlers for mass notifications
    from src.handlers.admin.broadcast_handlers import router as broadcast_router
    dp.include_router(broadcast_router)
    logger.info("✅ Broadcast handlers подключены")

    # Bot settings handlers (channel subscription, etc.)
    from src.handlers.admin.bot_settings_handlers import get_bot_settings_router
    dp.include_router(get_bot_settings_router())
    logger.info("✅ Bot settings handlers подключены")

    # REFERRAL SYSTEM
    dp.include_router(referral_router)
    logger.info("✅ Роутеры подключены (включая CryptoCloud + Aaio + Referral)")

    # Подключаем Bot Metrics Middleware для автоматического сбора метрик
    logger.info("📊 Подключение Bot Metrics Middleware...")
    try:
        setup_metrics_middleware(dp)
        logger.info("✅ Bot Metrics Middleware активирован - автоматический сбор метрик включен")
    except Exception as e:
        logger.warning(f"⚠️ Не удалось подключить Bot Metrics Middleware: {e}")

    try:
        # Initialize database with improved error handling
        logger.info("🗄️ Инициализация базы данных...")
        try:
            db = await init_database()
            logger.info("✅ База данных инициализирована")

            # Импортируем функцию получения базы данных
            from database_postgresql import get_database as get_db_pg

            # Инициализируем аудит логгер
            try:
                db_instance = await get_db_pg()
                if hasattr(db_instance, 'pool'):
                    audit_logger = await initialize_audit_logger(db_instance.pool)
                    logger.info("✅ Audit logger инициализирован")
                    await audit_logger.log(AuditAction.SYSTEM_STARTUP, details={'version': '1.0.0'})
            except Exception as e:
                logger.warning(f"⚠️ Не удалось инициализировать audit logger: {e}")

            # Подключаем Activity Logging Middleware
            try:
                db_instance = await get_db_pg()
                await setup_activity_logging_middleware(dp, db_instance)
                logger.info("✅ Activity Logging Middleware активирован")
            except Exception as e:
                logger.warning(f"⚠️ Не удалось подключить Activity Logging Middleware: {e}")

            # Обновляем метрики
            metrics_collector.update_uptime()

            # Проверяем, что база действительно доступна
            test_db = await get_db_pg()
            logger.info(f"✅ Проверка доступности базы данных: {test_db is not None}")
            
            # Check database health with improved error handling
            logger.info("🔍 Проверка состояния базы данных...")
            health = await check_database_health()
            if not health:
                logger.warning("⚠️ Проверка состояния базы данных не пройдена")
                await error_handler.handle_error(
                    Exception("Database health check failed"),
                    context={"component": "database_init"},
                    category=ErrorCategory.DATABASE
                )
            else:
                logger.info("✅ Проверка состояния базы данных пройдена")

            # ========== REFERRAL SYSTEM DISABLED ==========
            # ========== ИНИЦИАЛИЗАЦИЯ РЕФЕРАЛЬНОЙ СИСТЕМЫ ОТКЛЮЧЕНА ==========
            # logger.info("🎁 Инициализация реферальной системы...")
            # try:
            #     # Получаем экземпляр кэша из unified_middleware
            #     from unified_cache_system import unified_cache
            #
            #     # Инициализируем referral_service
            #     init_referral_service(test_db, unified_cache, bot)
            #     logger.info("✅ Реферальная система инициализирована")
            # except Exception as e:
            #     logger.warning(f"⚠️ Ошибка инициализации реферальной системы: {e}")
            #     logger.info("🔄 Бот продолжит работу без реферальной системы")

        except Exception as e:
            logger.error(f"❌ Критическая ошибка инициализации базы данных: {e}")
            await error_handler.handle_error(
                e,
                context={"component": "database_init"},
                category=ErrorCategory.DATABASE,
                severity=ErrorSeverity.CRITICAL
            )
            raise
        
        # Register handlers directly (include_router has issues in aiogram 3.22.0)
        logger.info("🔗 Регистрация обработчиков...")
        
        # Основные обработчики уже зарегистрированы через роутеры
        # /start и /help команды находятся в registration_handlers.router
        # Секретная команда уже зарегистрирована в superadmin_command.router
        # Обработчики файлов уже зарегистрированы в user_handlers.router
        # Обработчики оплаты звездами в stars_payment_handlers.router
        
        # Обработчики скриншотов и платежей уже зарегистрированы в соответствующих роутерах
        # screenshot_received в subscription_handlers.router
        # handle_payment_action в payment_handlers.router
        from src.handlers.payment_handlers import handle_payment_action
        
        # Обработчики админ панели для состояний FSM
        from forms import AdminForm
        # Обработчики админ панели теперь обрабатываются через роутер
        
        # Обработчики админ панели теперь регистрируются автоматически через роутер
        
        # Регистрируем callback handlers для кнопок (исправленная версия)
        from src.handlers.registration_handlers import (
            handle_agreement_acceptance, handle_back_button,
            back_to_main, handle_refresh_profile, back_to_send_type, back_to_artists, back_to_producers
        )
        # NOTE: handle_main_menu_button moved to src.handlers.user.back_navigation (handle_main_menu_from_payment)
        
        # Обработчик ввода никнейма уже зарегистрирован в registration_handlers.router
        # NOTE: Большинство user handlers теперь зарегистрированы через модули src.handlers.user
        # Здесь регистрируем только handlers из других модулей (registration, subscription, payment)

        from src.handlers.subscription_handlers import (
            subscriptions_menu, back_to_subscriptions, back_to_subscription_options, back_to_payment_method,
            extend_subscription, switch_subscription, renew_subscription,
            subscription_selected, eng_payment_methods, eng_apple_pay, eng_cashapp, eng_stripe,
            eng_paypal, eng_confirm_payment, enter_promocode, cancel_promocode,
            back_to_subscription_payment, back_to_subscription_selection, back_to_subscription_list
        )

        # Регистрируем callback handlers которые НЕ зарегистрированы в модулях
        # User handlers (main_menu, settings, ar_access, selection, pagination, etc.)
        # уже зарегистрированы через src.handlers.user.router
        callback_handlers = [
            # Registration callbacks (from registration_handlers)
            (handle_agreement_acceptance, F.data == "accept_agreement"),
            (handle_back_button, F.data == "back_button"),
            (handle_back_button, F.data == "back"),
            (back_to_main, F.data == "back_to_main"),
            (handle_refresh_profile, F.data == "refresh_profile"),
            (back_to_artists, F.data == "back_to_artists"),
            (back_to_producers, F.data == "back_to_producers"),

            # Subscription callbacks (from subscription_handlers)
            (subscriptions_menu, F.data == "main_subscriptions"),
            (back_to_subscriptions, F.data == "back_to_subscriptions"),
            (back_to_subscription_options, F.data == "back_to_subscription_options"),
            (subscription_selected, F.data.startswith("subscription_")),
            (extend_subscription, F.data == "extend_subscription"),
            (switch_subscription, F.data == "switch_subscription"),
            (renew_subscription, F.data.startswith("renew_subscription_")),

            # English payment method callbacks (from subscription_handlers)
            (eng_payment_methods, F.data == "eng_payment_methods"),
            (eng_apple_pay, F.data == "eng_apple_pay"),
            (eng_cashapp, F.data == "eng_cashapp"),
            (eng_stripe, F.data == "eng_stripe"),
            (eng_paypal, F.data == "eng_paypal"),
            (eng_confirm_payment, F.data == "eng_confirm_payment"),
            (enter_promocode, F.data == "enter_promocode"),
            (cancel_promocode, F.data == "cancel_promocode"),
            (back_to_subscription_payment, F.data == "back_to_subscription_payment"),
            (back_to_payment_method, F.data == "back_to_payment_method"),
            (back_to_subscription_selection, F.data == "back_to_subscription_selection"),
            (back_to_subscription_list, F.data == "back_to_subscription_list"),

            # Stars payment callbacks (from stars_payment_handlers)
            (pay_with_stars, F.data == "pay_with_stars"),
            (enter_stars_promocode, F.data == "enter_stars_promocode"),
            (cancel_stars_promocode, F.data == "cancel_stars_promocode"),
            (proceed_with_stars_promocode, F.data == "proceed_with_stars_promocode"),
            (create_stars_invoice, F.data == "create_stars_invoice"),
            (back_from_stars_invoice, F.data == "back_from_stars_invoice"),
            (back_to_subscription_from_promocode, F.data == "back_to_subscription_from_promocode"),

            # Payment callbacks (from payment_handlers)
            (handle_payment_action, F.data.startswith("payment_")),
        ]
        
        registered_count = 0
        for handler_data in callback_handlers:
            try:
                if len(handler_data) == 2:
                    handler, filter_condition = handler_data
                    dp.callback_query.register(handler, filter_condition)
                elif len(handler_data) == 3:
                    handler, filter_condition1, filter_condition2 = handler_data
                    dp.callback_query.register(handler, filter_condition1, filter_condition2)
                else:
                    logger.warning(f"⚠️ Неверное количество аргументов для handler: {len(handler_data)}")
                    continue
                registered_count += 1
                logger.info(f"✅ Зарегистрирован callback handler: {handler.__name__}")
            except Exception as e:
                logger.warning(f"⚠️ Ошибка регистрации callback handler {handler.__name__}: {e}")
        
        logger.info(f"✅ Зарегистрировано callback handlers: {registered_count}")
        
        logger.info("✅ Основные обработчики и callback handlers зарегистрированы")
        
        # Start scheduler
        logger.info("🕐 Запуск планировщика...")
        await scheduler_service.start()
        logger.info("✅ Планировщик запущен")

        # Start metrics collector for DB-based metrics
        logger.info("📊 Запуск сборщика метрик...")
        try:
            await start_metrics_collector(update_interval=60)
            logger.info("✅ Сборщик метрик запущен (обновление каждые 60 сек)")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось запустить сборщик метрик: {e}")

        # Start cache invalidation listener for automatic cache updates
        logger.info("🔔 Запуск сервиса автоматической инвалидации кэша...")
        try:
            await cache_invalidation_service.start()
            logger.info("✅ Сервис автоматической инвалидации кэша запущен - кэш будет обновляться мгновенно при изменениях в БД")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось запустить сервис инвалидации кэша: {e}")
            logger.info("🔄 Кэш будет обновляться по TTL (10 минут)")

        # Start chat history manager
        logger.info("🗂️ Запуск менеджера истории чата...")
        await chat_manager.start_cleanup_scheduler()
        logger.info("✅ Менеджер истории чата запущен")
        
        # Start rate limiter cleanup task
        # ASYNC TASK FIX #5: Use safe task creation with error handling
        logger.info("⏱️ Запуск задачи очистки rate limiter...")
        create_safe_task(start_enhanced_cleanup_task(), name="rate_limiter_cleanup")
        logger.info("✅ Задача очистки rate limiter запущена")
        
        # Initialize security systems (заменено на middleware)
        logger.info("🛡️ Системы безопасности уже инициализированы через middleware")
        
        # Initialize circuit breakers
        logger.info("⚡ Инициализация Circuit Breakers...")
        await initialize_circuit_breakers()
        logger.info("✅ Circuit Breakers инициализированы")
        
        # Initialize integrated monitoring system
        logger.info("📊 Инициализация системы мониторинга...")
        try:
            monitoring = initialize_integrated_monitoring(bot, dp)
            await monitoring.initialize()
            logger.info("✅ Система мониторинга инициализирована")
            
            # Log system startup
            await log_performance("bot_startup", time.time() - start_time)
            await log_user_action(0, "system_startup", "Бот запущен", extra_data={"version": "1.0"})
            
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации системы мониторинга: {e}")
            await monitoring_handle_error(e, {"component": "monitoring_init"})
        
        # Start session manager cleanup task
        logger.info("📝 Запуск задачи очистки сессий...")
        
        async def session_cleanup_task():
            """Периодическая очистка сессий"""
            while True:
                try:
                    await asyncio.sleep(3600)  # Каждый час
                    cleaned = await cleanup_expired_sessions()
                    if cleaned > 0:
                        logger.info(f"🧹 Очищено {cleaned} истекших сессий")
                except Exception as e:
                    logger.error(f"❌ Ошибка очистки сессий: {e}")
        
        # ASYNC TASK FIX #5: Use safe task creation with error handling
        create_safe_task(session_cleanup_task(), name="session_cleanup")
        logger.info("✅ Задача очистки сессий запущена")
        
        # Initialize unified cache system with optimization
        logger.info("🗂️ Инициализация унифицированной системы кеширования...")
        try:
            await initialize_unified_cache()
            logger.info("✅ Унифицированная система кеширования инициализирована")
        except Exception as e:
            logger.error(f"❌ Ошибка инициализации кеширования: {e}")
        
        # Initialize Redis queue
        logger.info("🔄 Инициализация Redis очереди...")
        try:
            from redis_queue import initialize_redis_queue
            await initialize_redis_queue()
            logger.info("✅ Redis очередь инициализирована")
        except Exception as e:
            logger.warning(f"⚠️ Ошибка инициализации Redis очереди: {e}")
            logger.info("🔄 Продолжаем работу без Redis очереди")
        
        # Start health check server
        if config.HEALTH_CHECK_ENABLED:
            logger.info("🏥 Запуск системы проверки здоровья...")
            try:
                await start_health_checker(config.HEALTH_CHECK_HOST, config.HEALTH_CHECK_PORT)
                logger.info(f"✅ Система проверки здоровья запущена на http://{config.HEALTH_CHECK_HOST}:{config.HEALTH_CHECK_PORT}")
            except OSError as e:
                if "10048" in str(e):  # Port already in use
                    logger.warning(f"⚠️ Порт {config.HEALTH_CHECK_PORT} занят, health check отключен")
                else:
                    logger.error(f"❌ Ошибка запуска health check: {e}")
        else:
            logger.info("⚠️ Система проверки здоровья отключена")
        
        # Start security monitoring dashboard
        logger.info("🛡️ Запуск дашборда мониторинга безопасности...")
        try:
            from security_monitoring_dashboard import start_security_dashboard
            await start_security_dashboard("0.0.0.0", 8082)
            logger.info("✅ Дашборд мониторинга безопасности запущен на http://0.0.0.0:8082")
        except Exception as e:
            logger.info(f"ℹ️ Дашборд безопасности не установлен: {e}")
            logger.info("🔄 Продолжаем работу без дашборда безопасности")

        # Start materialized view refresh service for performance optimization
        if config.USE_POSTGRESQL:
            logger.info("🔄 Запуск службы обновления материализованных представлений...")
            try:
                from src.core.materialized_view_refresh import initialize_refresh_service
                refresh_service = await initialize_refresh_service()
                logger.info("✅ Служба обновления материализованных представлений запущена")
            except Exception as e:
                logger.warning(f"⚠️ Ошибка запуска службы обновления: {e}")
                logger.info("🔄 Продолжаем работу без автоматического обновления представлений")

        # Start performance cache service
        logger.info("🚀 Инициализация системы кэширования производительности...")
        try:
            from src.core.performance_cache import get_performance_cache
            perf_cache = await get_performance_cache()
            logger.info("✅ Система кэширования производительности запущена")
        except Exception as e:
            logger.warning(f"⚠️ Ошибка запуска кэша производительности: {e}")

        # Start batch processor for optimized operations
        logger.info("⚡ Запуск процессора пакетных операций...")
        try:
            from src.core.batch_operations import get_batch_processor
            batch_processor = await get_batch_processor()
            logger.info("✅ Процессор пакетных операций запущен")
        except Exception as e:
            logger.warning(f"⚠️ Ошибка запуска batch processor: {e}")
        
        # ========== PAYMENT WEBHOOKS SERVER ==========
        # Запускаем webhook сервер для платежных систем
        webhook_runner = None
        any_payment_enabled = config.SELFWORK_ENABLED or config.CRYPTOCLOUD_ENABLED or config.AAIO_ENABLED or config.YOOMONEY_ENABLED

        if any_payment_enabled:
            logger.info("💳 Запуск Payment webhook сервера...")
            try:
                from aiohttp import web

                # Создаем приложение
                app = web.Application()
                app['bot'] = bot

                # Регистрируем Selfwork webhook
                if config.SELFWORK_ENABLED:
                    from src.webhooks.selfwork_webhook import register_webhook
                    register_webhook(app, bot)
                    logger.info("  ✅ Selfwork webhook зарегистрирован")

                # Регистрируем CryptoCloud webhook
                if config.CRYPTOCLOUD_ENABLED:
                    from src.webhooks.cryptocloud_webhook import register_cryptocloud_webhook
                    register_cryptocloud_webhook(app, bot)
                    logger.info("  ✅ CryptoCloud webhook зарегистрирован")

                # Регистрируем Aaio webhook
                if config.AAIO_ENABLED:
                    from src.webhooks.aaio_webhook import register_aaio_webhook
                    register_aaio_webhook(app, bot)
                    logger.info("  ✅ Aaio webhook зарегистрирован")

                # Регистрируем YooMoney webhook
                if config.YOOMONEY_ENABLED:
                    from src.webhooks.yoomoney_webhook import register_yoomoney_webhook
                    register_yoomoney_webhook(app, bot)
                    logger.info("  ✅ YooMoney webhook зарегистрирован")
                # Регистрируем Wheel routes
                from src.webhooks.wheel_routes import register_wheel_routes
                register_wheel_routes(app, bot)
                logger.info("  ✅ Wheel routes зарегистрированы")

                # DLQ FIX: Initialize Dead Letter Queue for failed webhooks
                try:
                    from src.webhooks.dead_letter_queue import initialize_dlq, webhook_dlq
                    db_instance = await get_db_pg()
                    if hasattr(db_instance, 'pool'):
                        await initialize_dlq(db_instance.pool)
                        await webhook_dlq.start_background_tasks()
                        logger.info("  ✅ Dead Letter Queue инициализирован")
                except Exception as e:
                    logger.warning(f"  ⚠️ DLQ не инициализирован: {e}")

                # Запускаем сервер
                webhook_runner = web.AppRunner(app)
                await webhook_runner.setup()
                site = web.TCPSite(webhook_runner, host=config.WEBHOOK_HOST, port=config.WEBHOOK_PORT)
                await site.start()

                logger.info(f"✅ Payment webhook сервер запущен на {config.WEBHOOK_HOST}:{config.WEBHOOK_PORT}")
            except Exception as e:
                logger.error(f"❌ Ошибка запуска Payment webhook: {e}", exc_info=True)
                logger.info("🔄 Продолжаем работу без Payment webhook")
        else:
            logger.info("ℹ️ Все платежные webhooks отключены")

        # Start bot
        logger.info("🤖 Запуск бота...")
        logger.info("📡 Начинаем polling...")

        # Запускаем фоновую проверку платежей CryptoBot
        # ASYNC TASK FIX #5: Use safe task creation with error handling
        try:
            from src.services.cryptobot_service import cryptobot_service
            if cryptobot_service.is_configured:
                create_safe_task(
                    cryptobot_service.start_payment_polling(bot, check_interval=10),
                    name="cryptobot_payment_polling"
                )
                logger.info("✅ CryptoBot payment polling запущен (интервал: 10 сек)")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось запустить CryptoBot polling: {e}")

        # Запускаем SLA мониторинг для системы модерации
        try:
            from src.services.sla_monitor import init_sla_monitor
            await init_sla_monitor(bot, check_interval=300)  # Проверка каждые 5 минут
            logger.info("✅ SLA monitor запущен (интервал: 5 мин)")
        except Exception as e:
            logger.warning(f"⚠️ Не удалось запустить SLA monitor: {e}")

        # Включаем отладочное логирование для aiogram
        logging.getLogger("aiogram").setLevel(logging.DEBUG)
        logging.getLogger("aiogram.event").setLevel(logging.DEBUG)

        try:
            # Удаляем webhook перед polling (важно для aiogram 3.22.0)
            await bot.delete_webhook(drop_pending_updates=True)
            logger.info("🗑️ Webhook удален")
            
            # Запускаем polling с отладкой
            logger.info("🔄 Запуск polling...")
            await dp.start_polling(bot)
            logger.info("✅ Polling запущен успешно")
        except Exception as e:
            logger.error(f"❌ Ошибка при запуске polling: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise
        
    except Exception as e:
        logger.error(f"❌ Критическая ошибка в main: {e}")
        await error_handler.handle_error(
            e,
            context={"component": "main", "function": "main"},
            category=ErrorCategory.SYSTEM,
            severity=ErrorSeverity.CRITICAL
        )
        raise
    finally:
        # Graceful shutdown with improved error handling
        logger.info("🛑 Завершение работы...")

        try:
            # RESOURCE CLEANUP FIX: Cancel all background tasks first
            logger.info("🔄 Отмена фоновых задач...")
            _state_manager.cancel_all_tasks()
            logger.info("✅ Фоновые задачи отменены")

            # RESOURCE CLEANUP FIX: Stop CryptoBot service
            try:
                logger.info("💰 Остановка CryptoBot сервиса...")
                from src.services.cryptobot_service import cryptobot_service
                cryptobot_service.stop_payment_polling()
                await cryptobot_service.close()
                logger.info("✅ CryptoBot сервис остановлен")
            except Exception as e:
                logger.debug(f"CryptoBot cleanup: {e}")

            # RESOURCE CLEANUP FIX: Close payment service HTTP sessions
            try:
                logger.info("💳 Закрытие HTTP сессий платежных сервисов...")
                from src.services.aaio_service import aaio_service
                from src.services.cryptocloud_service import cryptocloud_service
                await aaio_service.close()
                await cryptocloud_service.close()
                logger.info("✅ HTTP сессии платежных сервисов закрыты")
            except Exception as e:
                logger.debug(f"Payment services cleanup: {e}")

            # RESOURCE CLEANUP FIX: Shutdown cache system (Redis connection)
            try:
                logger.info("🗄️ Остановка системы кеширования...")
                from unified_cache_system import shutdown_cache_system
                await shutdown_cache_system()
                logger.info("✅ Система кеширования остановлена")
            except Exception as e:
                logger.debug(f"Cache cleanup: {e}")

            # Stop integrated monitoring system
            logger.info("📊 Остановка системы мониторинга...")
            try:
                monitoring = get_integrated_monitoring()
                if monitoring:
                    await monitoring.shutdown()
                    logger.info("✅ Система мониторинга остановлена")
            except Exception as e:
                logger.error(f"❌ Ошибка остановки системы мониторинга: {e}")
            
            # Stop health check server
            if config.HEALTH_CHECK_ENABLED:
                logger.info("🏥 Остановка системы проверки здоровья...")
                await stop_health_checker()
                logger.info("✅ Система проверки здоровья остановлена")

            # Stop SLA monitor
            try:
                logger.info("⏱️ Остановка SLA мониторинга...")
                from src.services.sla_monitor import stop_sla_monitor
                await stop_sla_monitor()
                logger.info("✅ SLA монитор остановлен")
            except Exception as e:
                logger.error(f"❌ Ошибка остановки SLA монитора: {e}")

            # Stop materialized view refresh service
            if config.USE_POSTGRESQL:
                try:
                    logger.info("🔄 Остановка службы обновления материализованных представлений...")
                    from src.core.materialized_view_refresh import stop_refresh_service
                    await stop_refresh_service()
                    logger.info("✅ Служба обновления остановлена")
                except Exception as e:
                    logger.error(f"❌ Ошибка остановки службы обновления: {e}")

            # Stop cache invalidation service
            logger.info("🔔 Остановка сервиса автоматической инвалидации кэша...")
            try:
                await cache_invalidation_service.stop()
                logger.info("✅ Сервис автоматической инвалидации кэша остановлен")
            except Exception as e:
                logger.error(f"❌ Ошибка остановки сервиса инвалидации кэша: {e}")

            # Stop scheduler
            logger.info("⏰ Остановка планировщика...")
            await scheduler_service.stop()
            logger.info("✅ Планировщик остановлен")

            # DLQ FIX: Stop Dead Letter Queue
            try:
                logger.info("📋 Остановка Dead Letter Queue...")
                from src.webhooks.dead_letter_queue import shutdown_dlq
                await shutdown_dlq()
                logger.info("✅ Dead Letter Queue остановлен")
            except Exception as e:
                logger.debug(f"DLQ shutdown: {e}")

            # Stop Payment webhook server
            try:
                if webhook_runner:
                    logger.info("💳 Остановка Payment webhook сервера...")
                    await webhook_runner.cleanup()
                    logger.info("✅ Payment webhook сервер остановлен")
            except NameError:
                pass  # webhook_runner was never initialized
            except Exception as e:
                logger.error(f"❌ Ошибка остановки webhook: {e}")

            # Close database with improved error handling
            logger.info("🗄️ Закрытие базы данных...")
            await close_database()
            logger.info("✅ База данных закрыта")

            # Bot session closes automatically with aiogram 3.x
            logger.info("✅ Сессия бота будет закрыта автоматически")
            
        except Exception as e:
            logger.error(f"❌ Ошибка при завершении работы: {e}")
            await error_handler.handle_error(
                e,
                context={"component": "shutdown"},
                category=ErrorCategory.SYSTEM
            )
        
        # Логируем время работы
        uptime = time.time() - start_time
        await log_performance("bot_uptime", uptime)
        
        # Освобождаем блокировку
        bot_lock.release()
        
        logger.info("✅ Завершение работы завершено")


async def graceful_shutdown_handler(signum, frame):
    """Обработчик сигналов для graceful shutdown"""
    logger = get_logger("main")
    logger.info(f"🛑 Получен сигнал {signum}, инициируем graceful shutdown...")
    
    try:
        # Инициируем graceful shutdown
        await shutdown_manager.initiate_shutdown()
    except Exception as e:
        logger.error(f"❌ Ошибка graceful shutdown: {e}")
    finally:
        bot_lock.release()
        # Не вызываем sys.exit() здесь - это сделает основной цикл

if __name__ == "__main__":
    # Правильная настройка signal handlers для aiogram 3.22.0
    import signal

    def signal_handler(signum, frame):
        """
        Правильный обработчик сигналов для aiogram.
        GLOBAL STATE FIX #12: Uses BotStateManager instead of global variable.
        """
        if not _state_manager.shutdown_requested:
            _state_manager.shutdown_requested = True
            _state_manager.cancel_all_tasks()
            logger = get_logger("main")
            logger.info(f"🛑 Получен сигнал {signum}, инициируем остановку...")
            # Для aiogram нужно вызвать sys.exit() для корректной остановки
            import sys
            sys.exit(0)
    
    # Регистрируем обработчики сигналов
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger = get_logger("main")
        logger.info("🛑 Бот остановлен пользователем")
        bot_lock.release()
    except SystemExit:
        logger = get_logger("main")
        logger.info("🛑 Бот остановлен через signal handler")
        bot_lock.release()
    except Exception as e:
        logger = get_logger("main")
        logger.error(f"❌ Критическая ошибка в main: {e}")
        bot_lock.release()
        sys.exit(1)
