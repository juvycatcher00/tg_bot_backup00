import asyncio
import json
import time
import signal
import sys
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import aiohttp
from aiohttp import web, ClientSession, ClientTimeout
from aiohttp.web import Request, Response

import psutil

from logger import get_logger, log_error, log_performance
from config import config
from database_postgresql import check_database_health
from scheduler import scheduler
# redis_config удален - используем unified_cache_system


@dataclass
class HealthStatus:
    """Статус здоровья бота"""
    status: str  # "healthy", "degraded", "unhealthy"
    timestamp: str
    uptime_seconds: float
    database: Dict[str, Any]
    scheduler: Dict[str, Any]
    telegram_api: Dict[str, Any]
    redis: Dict[str, Any]
    version: str = "1.0.0"
    environment: str = "production"
    
    # Метрики
    memory_usage: Optional[Dict[str, Any]] = None
    cpu_usage: Optional[Dict[str, Any]] = None
    
    # Дополнительная информация
    checks: Dict[str, Dict[str, Any]] = None


class HealthChecker:
    """Система проверки здоровья бота"""
    
    def __init__(self, host: str = "0.0.0.0", port: int = 8080):
        self.host = host
        self.port = port
        self.start_time = time.time()
        self.logger = get_logger("health_check")
        self.app = web.Application()
        self.runner: Optional[web.AppRunner] = None
        self.site: Optional[web.TCPSite] = None
        
        # Настройка маршрутов
        self.setup_routes()
        
        # Конфигурация для HTTP клиента
        self.http_timeout = ClientTimeout(total=10, connect=5)
        
    def setup_routes(self):
        """Настройка маршрутов веб-сервера"""
        self.app.router.add_get("/health", self.health_endpoint)
        self.app.router.add_get("/health/detailed", self.detailed_health_endpoint)
        self.app.router.add_get("/health/ready", self.ready_endpoint)
        self.app.router.add_get("/health/live", self.live_endpoint)
        self.app.router.add_get("/", self.root_endpoint)
        
        # Middleware для логирования отключен из-за проблем с совместимостью
        # self.app.middlewares.append(self.logging_middleware)
        
    async def logging_middleware(self, request: Request, handler):
        """Middleware для логирования HTTP запросов"""
        start_time = time.time()
        
        try:
            response = await handler(request)
            duration = time.time() - start_time
            
            # Безопасное логирование успешных запросов
            try:
                if hasattr(response, 'status'):
                    self.logger.info(
                        f"HTTP {request.method} {request.path} - {response.status} "
                        f"({duration:.3f}s)"
                    )
                else:
                    self.logger.info(
                        f"HTTP {request.method} {request.path} - response processed "
                        f"({duration:.3f}s)"
                    )
            except Exception as log_error:
                # Если не удается залогировать, просто игнорируем
                pass
                
            return response
            
        except Exception as e:
            duration = time.time() - start_time
            
            # Безопасное логирование ошибок
            try:
                log_error(e, f"HTTP {request.method} {request.path}")
            except Exception:
                # Если не удается залогировать с деталями, логируем без них
                try:
                    log_error(e, "HTTP request error")
                except Exception:
                    # Последняя попытка - просто выводим в stderr
                    print(f"Critical logging error: {e}")
            
            return web.json_response(
                {"error": "Internal Server Error", "status": 500},
                status=500,
                headers={"Cache-Control": "no-cache"}
            )
    
    async def check_database_health(self) -> Dict[str, Any]:
        """Проверка здоровья базы данных"""
        try:
            start_time = time.time()
            is_healthy = await check_database_health()
            duration = time.time() - start_time
            
            return {
                "status": "healthy" if is_healthy else "unhealthy",
                "response_time_ms": round(duration * 1000, 2),
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "details": {
                    "type": "postgresql" if config.USE_POSTGRESQL else "sqlite",
                    "host": config.DB_HOST if config.USE_POSTGRESQL else "local",
                    "database": config.DB_NAME if config.USE_POSTGRESQL else config.DATABASE_PATH
                }
            }
        except Exception as e:
            log_error(e, "проверка здоровья базы данных")
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
    
    async def check_scheduler_health(self) -> Dict[str, Any]:
        """Проверка здоровья планировщика"""
        try:
            # Автоматически запускаем планировщик, если он не запущен
            if not scheduler.running:
                try:
                    await scheduler.start()
                    # Ждем немного для инициализации
                    await asyncio.sleep(1)
                except Exception as e:
                    self.logger.warning(f"Не удалось автоматически запустить планировщик: {e}")
            
            return {
                "status": "healthy" if scheduler.running else "unhealthy",
                "running": scheduler.running,
                "auto_started": not scheduler.running,  # Флаг автоматического запуска
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        except Exception as e:
            log_error(e, "проверка здоровья планировщика")
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
    
    async def check_telegram_api_health(self) -> Dict[str, Any]:
        """Проверка здоровья Telegram API"""
        try:
            # Простая проверка доступности Telegram API
            start_time = time.time()
            
            async with ClientSession(timeout=self.http_timeout) as session:
                # Проверяем доступность Telegram API через getMe
                # Используем простой HTTP запрос для проверки
                async with session.get(
                    "https://api.telegram.org",
                    timeout=self.http_timeout
                ) as response:
                    duration = time.time() - start_time
                    
                    return {
                        "status": "healthy" if response.status == 200 else "degraded",
                        "response_time_ms": round(duration * 1000, 2),
                        "http_status": response.status,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    
        except Exception as e:
            log_error(e, "проверка здоровья Telegram API")
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
    
    async def check_redis_health(self) -> Dict[str, Any]:
        """Проверка здоровья Redis"""
        try:
            start_time = time.time()
            
            # Проверяем доступность Redis
            try:
                from redis_queue import redis_queue
                
                if not redis_queue.redis:
                    # Пытаемся подключиться
                    connected = await redis_queue.connect()
                    if not connected:
                        return {
                            "status": "unhealthy",
                            "error": "Redis connection failed",
                            "timestamp": datetime.now(timezone.utc).isoformat()
                        }
                
                # Проверяем подключение
                await redis_queue.redis.ping()
                
                # Получаем статистику очередей
                queue_stats = await redis_queue.get_queue_stats()
                
                duration = time.time() - start_time
                
                return {
                    "status": "healthy",
                    "response_time_ms": round(duration * 1000, 2),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "details": {
                        "type": "redis",
                        "host": "localhost",
                        "port": 6379,
                        "queue_stats": queue_stats
                    }
                }
                
            except ImportError:
                return {
                    "status": "degraded",
                    "error": "Redis module not available",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                
        except Exception as e:
            log_error(e, "проверка здоровья Redis")
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
    
    async def get_system_metrics(self) -> Dict[str, Any]:
        """Получение системных метрик"""
        try:
            import psutil
            
            process = psutil.Process()
            memory_info = process.memory_info()
            
            return {
                "memory_usage": {
                    "rss_mb": round(memory_info.rss / 1024 / 1024, 2),
                    "vms_mb": round(memory_info.vms / 1024 / 1024, 2),
                    "percent": round(process.memory_percent(), 2)
                },
                "cpu_usage": {
                    "percent": round(process.cpu_percent(), 2),
                    "num_threads": process.num_threads()
                }
            }
        except ImportError:
            # psutil не установлен
            return {}
        except Exception as e:
            log_error(e, "получение системных метрик")
            return {}
    
    async def health_endpoint(self, request: Request) -> Response:
        """Основная точка проверки здоровья"""
        try:
            # Выполняем все проверки параллельно
            db_health, scheduler_health, telegram_health, redis_health = await asyncio.gather(
                self.check_database_health(),
                self.check_scheduler_health(),
                self.check_telegram_api_health(),
                self.check_redis_health(),
                return_exceptions=True
            )
            
            # Обрабатываем исключения
            if isinstance(db_health, Exception):
                db_health = {"status": "unhealthy", "error": str(db_health)}
            if isinstance(scheduler_health, Exception):
                scheduler_health = {"status": "unhealthy", "error": str(scheduler_health)}
            if isinstance(telegram_health, Exception):
                telegram_health = {"status": "unhealthy", "error": str(telegram_health)}
            if isinstance(redis_health, Exception):
                redis_health = {"status": "unhealthy", "error": str(redis_health)}
            
            # Определяем общий статус
            statuses = [db_health["status"], scheduler_health["status"], telegram_health["status"], redis_health["status"]]
            
            if "unhealthy" in statuses:
                overall_status = "unhealthy"
                http_status = 503  # Service Unavailable
            elif "degraded" in statuses:
                overall_status = "degraded"
                http_status = 200  # OK, но с предупреждением
            else:
                overall_status = "healthy"
                http_status = 200
            
            # Создаем ответ
            health_data = HealthStatus(
                status=overall_status,
                timestamp=datetime.now(timezone.utc).isoformat(),
                uptime_seconds=time.time() - self.start_time,
                database=db_health,
                scheduler=scheduler_health,
                telegram_api=telegram_health,
                redis=redis_health,
                checks={
                    "database": db_health,
                    "scheduler": scheduler_health,
                    "telegram_api": telegram_health,
                    "redis": redis_health
                }
            )
            
            return web.json_response(
                asdict(health_data),
                status=http_status,
                headers={"Cache-Control": "no-cache"}
            )
            
        except Exception as e:
            log_error(e, "обработка запроса здоровья")
            return web.json_response(
                {
                    "status": "unhealthy",
                    "error": "Internal health check error",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                },
                status=500,
                headers={"Cache-Control": "no-cache"}
            )
    
    async def detailed_health_endpoint(self, request: Request) -> Response:
        """Детальная проверка здоровья с системными метриками"""
        try:
            # Получаем базовое здоровье
            health_response = await self.health_endpoint(request)
            
            # Проверяем, что response имеет метод json
            if hasattr(health_response, 'json'):
                health_data = await health_response.json()
            else:
                # Если response не имеет метода json, создаем базовые данные
                health_data = {
                    "status": "unhealthy",
                    "error": "Health endpoint returned invalid response",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            
            # Добавляем системные метрики
            system_metrics = await self.get_system_metrics()
            if system_metrics:
                health_data["memory_usage"] = system_metrics.get("memory_usage")
                health_data["cpu_usage"] = system_metrics.get("cpu_usage")
            
            return web.json_response(
                health_data,
                status=health_response.status if hasattr(health_response, 'status') else 500,
                headers={"Cache-Control": "no-cache"}
            )
            
        except Exception as e:
            log_error(e, "обработка детального запроса здоровья")
            return web.json_response(
                {
                    "status": "unhealthy",
                    "error": "Internal detailed health check error",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                },
                status=500,
                headers={"Cache-Control": "no-cache"}
            )
    
    async def ready_endpoint(self, request: Request) -> Response:
        """Проверка готовности бота к работе"""
        try:
            # Проверяем только критические компоненты
            db_health = await self.check_database_health()
            scheduler_health = await self.check_scheduler_health()
            
            is_ready = (
                db_health["status"] == "healthy" and 
                scheduler_health["status"] == "healthy"
            )
            
            return web.json_response(
                {
                    "ready": is_ready,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "checks": {
                        "database": db_health,
                        "scheduler": scheduler_health
                    }
                },
                status=200 if is_ready else 503,
                headers={"Cache-Control": "no-cache"}
            )
            
        except Exception as e:
            log_error(e, "проверка готовности")
            return web.json_response(
                {
                    "ready": False,
                    "error": str(e),
                    "timestamp": datetime.now(timezone.utc).isoformat()
                },
                status=503,
                headers={"Cache-Control": "no-cache"}
            )
    
    async def live_endpoint(self, request: Request) -> Response:
        """Проверка жизнеспособности бота (простая проверка)"""
        return web.json_response(
            {
                "alive": True,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "uptime_seconds": time.time() - self.start_time
            },
            headers={"Cache-Control": "no-cache"}
        )
    
    async def root_endpoint(self, request: Request) -> Response:
        """Корневая точка с информацией о сервисе"""
        return web.json_response(
            {
                "service": "Telegram Bot Health Check",
                "version": "1.0.0",
                "endpoints": {
                    "/health": "Основная проверка здоровья",
                    "/health/detailed": "Детальная проверка здоровья",
                    "/health/ready": "Проверка готовности",
                    "/health/live": "Проверка жизнеспособности"
                },
                "timestamp": datetime.now(timezone.utc).isoformat()
            },
            headers={"Cache-Control": "no-cache"}
        )
    
    async def start(self):
        """Запуск веб-сервера"""
        try:
            self.logger.info(f"🚀 Запуск веб-сервера здоровья на {self.host}:{self.port}")
            
            self.runner = web.AppRunner(self.app)
            await self.runner.setup()
            
            self.site = web.TCPSite(self.runner, self.host, self.port)
            await self.site.start()
            
            self.logger.info(f"✅ Веб-сервер здоровья запущен на http://{self.host}:{self.port}")
            
        except Exception as e:
            log_error(e, "запуск веб-сервера здоровья")
            raise
    
    async def stop(self):
        """Остановка веб-сервера"""
        try:
            if self.site:
                await self.site.stop()
                self.logger.info("🛑 Веб-сайт здоровья остановлен")
            
            if self.runner:
                await self.runner.cleanup()
                self.logger.info("🧹 Веб-раннер здоровья очищен")
                
        except Exception as e:
            log_error(e, "остановка веб-сервера здоровья")


# Глобальный экземпляр для интеграции с основным ботом
health_checker: Optional[HealthChecker] = None


async def start_health_checker(host: str = "0.0.0.0", port: int = 8080) -> HealthChecker:
    """Запуск системы проверки здоровья"""
    global health_checker
    
    if health_checker is None:
        # Пытаемся найти свободный порт
        original_port = port
        max_attempts = 10
        
        for attempt in range(max_attempts):
            try:
                health_checker = HealthChecker(host, port)
                await health_checker.start()
                if port != original_port:
                    logger.info(f"🔄 Health check запущен на порту {port} (вместо {original_port})")
                return health_checker
            except OSError as e:
                if "10048" in str(e) and attempt < max_attempts - 1:
                    port += 1
                    logger.warning(f"⚠️ Порт {port-1} занят, пробуем {port}")
                    continue
                else:
                    raise e
    
    return health_checker


async def stop_health_checker():
    """Остановка системы проверки здоровья"""
    global health_checker
    
    if health_checker:
        await health_checker.stop()
        health_checker = None


def get_health_checker() -> Optional[HealthChecker]:
    """Получение экземпляра системы проверки здоровья"""
    return health_checker
