#!/usr/bin/env python3
"""
Модуль для асинхронных HTTP-запросов с таймаутами и защитой от зависания
"""

import asyncio
import aiohttp
import time
from typing import Any, Dict, List, Optional, Union, Callable
from contextlib import asynccontextmanager
from logger import get_logger, log_error, log_performance
from error_handler import error_handler, safe_execute

# Логгер для модуля HTTP-запросов
logger = get_logger("async_http")

class HTTPTimeoutConfig:
    """Конфигурация таймаутов для HTTP-запросов"""
    
    def __init__(
        self,
        connect_timeout: float = 10.0,
        read_timeout: float = 30.0,
        total_timeout: float = 60.0,
        keepalive_timeout: float = 30.0
    ):
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout
        self.total_timeout = total_timeout
        self.keepalive_timeout = keepalive_timeout

class HTTPRetryConfig:
    """Конфигурация повторных попыток для HTTP-запросов"""
    
    def __init__(
        self,
        max_attempts: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 10.0,
        exponential_base: float = 2.0,
        retry_on_status_codes: List[int] = None,
        retry_on_exceptions: tuple = None
    ):
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.retry_on_status_codes = retry_on_status_codes or [408, 429, 500, 502, 503, 504]
        self.retry_on_exceptions = retry_on_exceptions or (aiohttp.ClientError, asyncio.TimeoutError)

class AsyncHTTPClient:
    """Асинхронный HTTP-клиент с таймаутами и защитой от зависания"""
    
    def __init__(
        self,
        timeout_config: Optional[HTTPTimeoutConfig] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        session_config: Optional[Dict[str, Any]] = None
    ):
        self.timeout_config = timeout_config or HTTPTimeoutConfig()
        self.retry_config = retry_config or HTTPRetryConfig()
        self.session_config = session_config or {}
        self.session: Optional[aiohttp.ClientSession] = None
        self.request_count = 0
        self.error_count = 0
        
    async def __aenter__(self):
        """Асинхронный контекстный менеджер - вход"""
        await self.create_session()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Асинхронный контекстный менеджер - выход"""
        await self.close_session()
        
    async def create_session(self):
        """Создание HTTP-сессии"""
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(
                connect=self.timeout_config.connect_timeout,
                sock_read=self.timeout_config.read_timeout,
                total=self.timeout_config.total_timeout
            )
            
            connector = aiohttp.TCPConnector(
                limit=100,
                limit_per_host=30,
                keepalive_timeout=self.timeout_config.keepalive_timeout
            )
            
            self.session = aiohttp.ClientSession(
                timeout=timeout,
                connector=connector,
                **self.session_config
            )
            logger.info("HTTP-сессия создана")
            
    async def close_session(self):
        """Закрытие HTTP-сессии"""
        if self.session and not self.session.closed:
            await self.session.close()
            logger.info("HTTP-сессия закрыта")
            
    async def _make_request_with_timeout(
        self,
        method: str,
        url: str,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """Выполнение HTTP-запроса с таймаутом"""
        start_time = time.time()
        
        try:
            # Создаем сессию, если она не существует
            if self.session is None or self.session.closed:
                await self.create_session()
                
            # Выполняем запрос
            response = await self.session.request(method, url, **kwargs)
            self.request_count += 1
            
            # Логируем успешный запрос
            duration = time.time() - start_time
            log_performance(f"HTTP {method} {url}", duration, "HTTP_REQUEST")
            logger.debug(f"HTTP {method} {url} - {response.status} ({duration:.3f}с)")
            
            return response
            
        except asyncio.TimeoutError as e:
            duration = time.time() - start_time
            self.error_count += 1
            log_error(e, f"HTTP {method} {url} - таймаут после {duration:.3f}с")
            raise
            
        except Exception as e:
            duration = time.time() - start_time
            self.error_count += 1
            log_error(e, f"HTTP {method} {url} - ошибка после {duration:.3f}с")
            raise
            
    async def _should_retry_request(
        self,
        response: Optional[aiohttp.ClientResponse],
        exception: Optional[Exception],
        attempt: int
    ) -> bool:
        """Определение, следует ли повторить HTTP-запрос"""
        if attempt >= self.retry_config.max_attempts:
            return False
            
        # Если есть исключение, проверяем, подходит ли оно для повторной попытки
        if exception:
            return isinstance(exception, self.retry_config.retry_on_exceptions)
            
        # Если есть ответ, проверяем статус-код
        if response:
            return response.status in self.retry_config.retry_on_status_codes
            
        return False
        
    async def _calculate_retry_delay(self, attempt: int) -> float:
        """Расчет задержки перед повторной попыткой"""
        delay = min(
            self.retry_config.base_delay * (self.retry_config.exponential_base ** (attempt - 1)),
            self.retry_config.max_delay
        )
        return delay
        
    async def request(
        self,
        method: str,
        url: str,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """Выполнение HTTP-запроса с повторными попытками"""
        config = retry_config or self.retry_config
        last_exception = None
        last_response = None
        
        for attempt in range(1, config.max_attempts + 1):
            try:
                response = await self._make_request_with_timeout(method, url, **kwargs)
                last_response = response
                
                # Проверяем, нужно ли повторить попытку
                if not await self._should_retry_request(response, None, attempt):
                    if attempt > 1:
                        logger.info(f"HTTP {method} {url} успешно выполнен с {attempt} попытки")
                    return response
                    
                # Если нужно повторить, логируем и продолжаем
                logger.warning(f"HTTP {method} {url} - статус {response.status}, повторная попытка {attempt}/{config.max_attempts}")
                
            except Exception as e:
                last_exception = e
                logger.warning(f"HTTP {method} {url} - попытка {attempt} не удалась: {e}")
                
                # Проверяем, нужно ли повторить попытку
                if not await self._should_retry_request(None, e, attempt):
                    logger.error(f"HTTP {method} {url} не будет повторен: {e}")
                    break
                    
            # Если это не последняя попытка, ждем перед следующей
            if attempt < config.max_attempts:
                delay = await self._calculate_retry_delay(attempt)
                logger.info(f"HTTP {method} {url} - ожидание {delay:.2f}с перед попыткой {attempt + 1}")
                await asyncio.sleep(delay)
                
        # Если все попытки исчерпаны
        if last_exception:
            log_error(last_exception, f"HTTP {method} {url} после {config.max_attempts} попыток")
            raise last_exception
        elif last_response:
            log_error(Exception(f"HTTP {method} {url} - неуспешный статус {last_response.status}"), 
                     f"HTTP {method} {url} после {config.max_attempts} попыток")
            return last_response
        else:
            raise Exception(f"HTTP {method} {url} - неизвестная ошибка после {config.max_attempts} попыток")
            
    async def get(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP GET запрос"""
        return await self.request("GET", url, retry_config, params=params, headers=headers, **kwargs)
        
    async def post(
        self,
        url: str,
        data: Optional[Any] = None,
        json: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP POST запрос"""
        return await self.request("POST", url, retry_config, data=data, json=json, headers=headers, **kwargs)
        
    async def put(
        self,
        url: str,
        data: Optional[Any] = None,
        json: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP PUT запрос"""
        return await self.request("PUT", url, retry_config, data=data, json=json, headers=headers, **kwargs)
        
    async def delete(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP DELETE запрос"""
        return await self.request("DELETE", url, retry_config, headers=headers, **kwargs)
        
    async def patch(
        self,
        url: str,
        data: Optional[Any] = None,
        json: Optional[Any] = None,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP PATCH запрос"""
        return await self.request("PATCH", url, retry_config, data=data, json=json, headers=headers, **kwargs)
        
    async def head(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP HEAD запрос"""
        return await self.request("HEAD", url, retry_config, headers=headers, **kwargs)
        
    async def options(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        retry_config: Optional[HTTPRetryConfig] = None,
        **kwargs
    ) -> aiohttp.ClientResponse:
        """HTTP OPTIONS запрос"""
        return await self.request("OPTIONS", url, retry_config, headers=headers, **kwargs)
        
    def get_statistics(self) -> Dict[str, Any]:
        """Получение статистики HTTP-клиента"""
        return {
            "request_count": self.request_count,
            "error_count": self.error_count,
            "success_rate": (self.request_count - self.error_count) / max(self.request_count, 1) * 100,
            "session_active": self.session is not None and not self.session.closed
        }
        
    def reset_statistics(self):
        """Сброс статистики HTTP-клиента"""
        self.request_count = 0
        self.error_count = 0
        logger.info("Статистика HTTP-клиента сброшена")

# Предустановленные конфигурации для различных типов API
def get_api_timeout_config(api_type: str) -> HTTPTimeoutConfig:
    """Получение конфигурации таймаутов для различных типов API"""
    configs = {
        "telegram": HTTPTimeoutConfig(
            connect_timeout=5.0,
            read_timeout=15.0,
            total_timeout=30.0,
            keepalive_timeout=30.0
        ),
        "payment": HTTPTimeoutConfig(
            connect_timeout=10.0,
            read_timeout=30.0,
            total_timeout=60.0,
            keepalive_timeout=60.0
        ),
        "weather": HTTPTimeoutConfig(
            connect_timeout=8.0,
            read_timeout=20.0,
            total_timeout=40.0,
            keepalive_timeout=45.0
        ),
        "geolocation": HTTPTimeoutConfig(
            connect_timeout=6.0,
            read_timeout=18.0,
            total_timeout=35.0,
            keepalive_timeout=40.0
        ),
        "default": HTTPTimeoutConfig()
    }
    return configs.get(api_type, configs["default"])

def get_api_retry_config(api_type: str) -> HTTPRetryConfig:
    """Получение конфигурации повторных попыток для различных типов API"""
    configs = {
        "telegram": HTTPRetryConfig(
            max_attempts=5,
            base_delay=2.0,
            max_delay=30.0,
            exponential_base=2.0,
            retry_on_status_codes=[408, 429, 500, 502, 503, 504],
            retry_on_exceptions=(aiohttp.ClientError, asyncio.TimeoutError, ConnectionError)
        ),
        "payment": HTTPRetryConfig(
            max_attempts=3,
            base_delay=5.0,
            max_delay=20.0,
            exponential_base=2.0,
            retry_on_status_codes=[408, 429, 500, 502, 503, 504],
            retry_on_exceptions=(aiohttp.ClientError, asyncio.TimeoutError)
        ),
        "weather": HTTPRetryConfig(
            max_attempts=4,
            base_delay=3.0,
            max_delay=15.0,
            exponential_base=1.5,
            retry_on_status_codes=[408, 429, 500, 502, 503, 504],
            retry_on_exceptions=(aiohttp.ClientError, asyncio.TimeoutError)
        ),
        "geolocation": HTTPRetryConfig(
            max_attempts=3,
            base_delay=2.0,
            max_delay=10.0,
            exponential_base=1.5,
            retry_on_status_codes=[408, 429, 500, 502, 503, 504],
            retry_on_exceptions=(aiohttp.ClientError, asyncio.TimeoutError)
        ),
        "default": HTTPRetryConfig()
    }
    return configs.get(api_type, configs["default"])

# Функции-помощники для безопасного выполнения HTTP-запросов
async def safe_http_request(
    method: str,
    url: str,
    api_type: str = "default",
    fallback: Optional[Callable] = None,
    **kwargs
) -> aiohttp.ClientResponse:
    """Безопасное выполнение HTTP-запроса с fallback"""
    timeout_config = get_api_timeout_config(api_type)
    retry_config = get_api_retry_config(api_type)
    
    async def http_operation():
        async with AsyncHTTPClient(timeout_config, retry_config) as client:
            return await client.request(method, url, **kwargs)
            
    return await safe_execute(
        operation=http_operation,
        operation_name=f"HTTP_{method}_{api_type}",
        fallback=fallback,
        context=f"HTTP запрос к {url}"
    )

async def safe_http_get(
    url: str,
    api_type: str = "default",
    fallback: Optional[Callable] = None,
    **kwargs
) -> aiohttp.ClientResponse:
    """Безопасный HTTP GET запрос"""
    return await safe_http_request("GET", url, api_type, fallback, **kwargs)

async def safe_http_post(
    url: str,
    api_type: str = "default",
    fallback: Optional[Callable] = None,
    **kwargs
) -> aiohttp.ClientResponse:
    """Безопасный HTTP POST запрос"""
    return await safe_http_request("POST", url, api_type, fallback, **kwargs)

# Контекстный менеджер для HTTP-клиента
@asynccontextmanager
async def http_client(api_type: str = "default"):
    """Контекстный менеджер для HTTP-клиента"""
    timeout_config = get_api_timeout_config(api_type)
    retry_config = get_api_retry_config(api_type)
    
    client = AsyncHTTPClient(timeout_config, retry_config)
    try:
        await client.create_session()
        yield client
    finally:
        await client.close_session()

# Инициализация модуля
logger.info("Модуль асинхронных HTTP-запросов инициализирован")
