#!/usr/bin/env python3
"""
Улучшенный Circuit Breaker для критических операций Telegram бота
"""

import asyncio
import time
from enum import Enum
from typing import Dict, Any, Optional, Callable, Union
from dataclasses import dataclass, field
from functools import wraps
from logger import get_logger
from config import config

logger = get_logger("enhanced_circuit_breaker")

class CircuitState(Enum):
    """Состояния Circuit Breaker"""
    CLOSED = "closed"      # Нормальная работа
    OPEN = "open"          # Блокировка запросов
    HALF_OPEN = "half_open" # Тестирование восстановления

@dataclass
class CircuitBreakerConfig:
    """Конфигурация Circuit Breaker"""
    failure_threshold: int = 10          # Количество ошибок для открытия
    recovery_timeout: int = 30           # Время до попытки восстановления (сек)
    success_threshold: int = 3           # Успешных запросов для закрытия
    timeout: float = 5.0                 # Таймаут операции
    expected_exception: tuple = (Exception,)  # Ожидаемые исключения
    fallback_function: Optional[Callable] = None  # Fallback функция
    
@dataclass
class CircuitBreakerStats:
    """Статистика Circuit Breaker"""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_requests: int = 0
    circuit_open_count: int = 0
    last_failure_time: float = 0
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    current_state: CircuitState = CircuitState.CLOSED
    state_change_timestamps: Dict[CircuitState, float] = field(default_factory=dict)

class EnhancedCircuitBreaker:
    """Улучшенный Circuit Breaker с расширенной функциональностью"""
    
    def __init__(self, name: str, config: CircuitBreakerConfig):
        self.name = name
        self.config = config
        self.stats = CircuitBreakerStats()
        self._lock = asyncio.Lock()
        self._state_change_callbacks: Dict[CircuitState, list] = {
            CircuitState.CLOSED: [],
            CircuitState.OPEN: [],
            CircuitState.HALF_OPEN: []
        }
        
    def add_state_change_callback(self, state: CircuitState, callback: Callable):
        """Добавление callback для изменения состояния"""
        self._state_change_callbacks[state].append(callback)
    
    async def _change_state(self, new_state: CircuitState):
        """Изменение состояния Circuit Breaker"""
        if self.stats.current_state != new_state:
            old_state = self.stats.current_state
            self.stats.current_state = new_state
            self.stats.state_change_timestamps[new_state] = time.time()
            
            logger.info(f"🔄 Circuit Breaker '{self.name}': {old_state.value} → {new_state.value}")
            
            # Вызываем callbacks
            for callback in self._state_change_callbacks[new_state]:
                try:
                    if asyncio.iscoroutinefunction(callback):
                        await callback(self.name, old_state, new_state)
                    else:
                        callback(self.name, old_state, new_state)
                except Exception as e:
                    logger.error(f"Error in state change callback: {e}")
    
    async def _should_attempt_reset(self) -> bool:
        """Проверка возможности сброса Circuit Breaker"""
        if self.stats.current_state == CircuitState.OPEN:
            time_since_failure = time.time() - self.stats.last_failure_time
            return time_since_failure >= self.config.recovery_timeout
        return False
    
    async def _record_success(self):
        """Запись успешной операции"""
        async with self._lock:
            self.stats.total_requests += 1
            self.stats.successful_requests += 1
            self.stats.consecutive_successes += 1
            self.stats.consecutive_failures = 0
            
            if self.stats.current_state == CircuitState.HALF_OPEN:
                if self.stats.consecutive_successes >= self.config.success_threshold:
                    await self._change_state(CircuitState.CLOSED)
    
    async def _record_failure(self, exception: Exception):
        """Запись неудачной операции"""
        async with self._lock:
            self.stats.total_requests += 1
            self.stats.failed_requests += 1
            self.stats.consecutive_failures += 1
            self.stats.consecutive_successes = 0
            self.stats.last_failure_time = time.time()
            
            # Проверяем необходимость открытия Circuit Breaker
            if (self.stats.current_state == CircuitState.CLOSED and 
                self.stats.consecutive_failures >= self.config.failure_threshold):
                self.stats.circuit_open_count += 1
                await self._change_state(CircuitState.OPEN)
            elif self.stats.current_state == CircuitState.HALF_OPEN:
                await self._change_state(CircuitState.OPEN)
    
    async def _record_timeout(self):
        """Запись таймаута операции"""
        async with self._lock:
            self.stats.total_requests += 1
            self.stats.timeout_requests += 1
            await self._record_failure(TimeoutError("Operation timeout"))
    
    async def call(self, func: Callable, *args, **kwargs):
        """Выполнение функции через Circuit Breaker"""
        # Проверяем состояние Circuit Breaker
        if self.stats.current_state == CircuitState.OPEN:
            if await self._should_attempt_reset():
                await self._change_state(CircuitState.HALF_OPEN)
            else:
                # Circuit открыт, возвращаем fallback или ошибку
                if self.config.fallback_function:
                    logger.warning(f"⚡ Circuit Breaker '{self.name}' OPEN - using fallback")
                    return await self.config.fallback_function(*args, **kwargs)
                else:
                    raise CircuitBreakerOpenError(f"Circuit breaker '{self.name}' is OPEN")
        
        # Выполняем операцию с таймаутом
        try:
            if asyncio.iscoroutinefunction(func):
                result = await asyncio.wait_for(func(*args, **kwargs), timeout=self.config.timeout)
            else:
                result = await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(None, func, *args, **kwargs),
                    timeout=self.config.timeout
                )
            
            await self._record_success()
            return result
            
        except asyncio.TimeoutError:
            logger.warning(f"⏱️ Circuit Breaker '{self.name}': Operation timeout ({self.config.timeout}s)")
            await self._record_timeout()
            raise
        except self.config.expected_exception as e:
            logger.warning(f"⚠️ Circuit Breaker '{self.name}': Expected exception - {e}")
            await self._record_failure(e)
            raise
        except Exception as e:
            logger.error(f"❌ Circuit Breaker '{self.name}': Unexpected exception - {e}")
            await self._record_failure(e)
            raise
    
    def get_stats(self) -> Dict[str, Any]:
        """Получение статистики Circuit Breaker"""
        success_rate = (self.stats.successful_requests / self.stats.total_requests * 100 
                       if self.stats.total_requests > 0 else 0)
        
        return {
            'name': self.name,
            'state': self.stats.current_state.value,
            'total_requests': self.stats.total_requests,
            'successful_requests': self.stats.successful_requests,
            'failed_requests': self.stats.failed_requests,
            'timeout_requests': self.stats.timeout_requests,
            'success_rate': round(success_rate, 2),
            'consecutive_failures': self.stats.consecutive_failures,
            'consecutive_successes': self.stats.consecutive_successes,
            'circuit_open_count': self.stats.circuit_open_count,
            'last_failure_time': self.stats.last_failure_time,
            'state_timestamps': self.stats.state_change_timestamps
        }

class CircuitBreakerOpenError(Exception):
    """Исключение при открытом Circuit Breaker"""
    pass

class CircuitBreakerManager:
    """Менеджер для управления множественными Circuit Breaker"""
    
    def __init__(self):
        self.circuit_breakers: Dict[str, EnhancedCircuitBreaker] = {}
        self._global_stats_lock = asyncio.Lock()
    
    def create_circuit_breaker(self, name: str, config: CircuitBreakerConfig) -> EnhancedCircuitBreaker:
        """Создание нового Circuit Breaker"""
        if name in self.circuit_breakers:
            logger.debug(f"Circuit Breaker '{name}' reused")
            return self.circuit_breakers[name]
        
        circuit_breaker = EnhancedCircuitBreaker(name, config)
        self.circuit_breakers[name] = circuit_breaker
        
        # Добавляем callback для логирования изменений состояния
        circuit_breaker.add_state_change_callback(
            CircuitState.OPEN, 
            self._on_circuit_open
        )
        circuit_breaker.add_state_change_callback(
            CircuitState.CLOSED, 
            self._on_circuit_closed
        )
        
        logger.info(f"[OK] Created Circuit Breaker '{name}'")
        return circuit_breaker
    
    def get_circuit_breaker(self, name: str) -> Optional[EnhancedCircuitBreaker]:
        """Получение Circuit Breaker по имени"""
        return self.circuit_breakers.get(name)
    
    async def _on_circuit_open(self, name: str, old_state: CircuitState, new_state: CircuitState):
        """Callback при открытии Circuit Breaker"""
        logger.error(f"🚨 Circuit Breaker '{name}' OPENED due to failures")
        # Здесь можно добавить отправку алертов
    
    async def _on_circuit_closed(self, name: str, old_state: CircuitState, new_state: CircuitState):
        """Callback при закрытии Circuit Breaker"""
        logger.info(f"✅ Circuit Breaker '{name}' CLOSED - service recovered")
    
    def get_all_stats(self) -> Dict[str, Any]:
        """Получение статистики всех Circuit Breaker"""
        stats = {}
        for name, cb in self.circuit_breakers.items():
            stats[name] = cb.get_stats()
        return stats
    
    def get_summary(self) -> Dict[str, Any]:
        """Получение сводной статистики"""
        total_breakers = len(self.circuit_breakers)
        open_breakers = sum(1 for cb in self.circuit_breakers.values() 
                           if cb.stats.current_state == CircuitState.OPEN)
        half_open_breakers = sum(1 for cb in self.circuit_breakers.values() 
                                if cb.stats.current_state == CircuitState.HALF_OPEN)
        
        total_requests = sum(cb.stats.total_requests for cb in self.circuit_breakers.values())
        total_failures = sum(cb.stats.failed_requests for cb in self.circuit_breakers.values())
        
        return {
            'total_circuit_breakers': total_breakers,
            'open_circuit_breakers': open_breakers,
            'half_open_circuit_breakers': half_open_breakers,
            'closed_circuit_breakers': total_breakers - open_breakers - half_open_breakers,
            'total_requests': total_requests,
            'total_failures': total_failures,
            'overall_success_rate': ((total_requests - total_failures) / total_requests * 100 
                                   if total_requests > 0 else 100)
        }

# Глобальный менеджер Circuit Breaker
circuit_breaker_manager = CircuitBreakerManager()

def circuit_breaker(name: str, **kwargs):
    """Декоратор для применения Circuit Breaker к функции"""
    def decorator(func):
        # Создаем конфигурацию из kwargs
        config = CircuitBreakerConfig(**kwargs)
        
        # Получаем или создаем Circuit Breaker
        cb = circuit_breaker_manager.get_circuit_breaker(name)
        if cb is None:
            cb = circuit_breaker_manager.create_circuit_breaker(name, config)
        
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            return await cb.call(func, *args, **kwargs)
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            return asyncio.run(cb.call(func, *args, **kwargs))
        
        return async_wrapper if asyncio.iscoroutinefunction(func) else sync_wrapper
    return decorator

# Предустановленные Circuit Breaker для критических операций
async def initialize_circuit_breakers():
    """Инициализация Circuit Breaker для критических операций"""
    
    # Circuit Breaker для операций с базой данных
    database_config = CircuitBreakerConfig(
        failure_threshold=int(config.CIRCUIT_BREAKER_FAILURE_THRESHOLD) if hasattr(config, 'CIRCUIT_BREAKER_FAILURE_THRESHOLD') else 5,
        recovery_timeout=int(config.CIRCUIT_BREAKER_RECOVERY_TIMEOUT) if hasattr(config, 'CIRCUIT_BREAKER_RECOVERY_TIMEOUT') else 30,
        success_threshold=3,
        timeout=10.0,
        expected_exception=(Exception,)
    )
    circuit_breaker_manager.create_circuit_breaker("database", database_config)
    
    # Circuit Breaker для Redis операций
    redis_config = CircuitBreakerConfig(
        failure_threshold=10,
        recovery_timeout=15,
        success_threshold=3,
        timeout=5.0,
        expected_exception=(Exception,)
    )
    circuit_breaker_manager.create_circuit_breaker("redis", redis_config)
    
    # Circuit Breaker для внешних API
    api_config = CircuitBreakerConfig(
        failure_threshold=5,
        recovery_timeout=60,
        success_threshold=2,
        timeout=15.0,
        expected_exception=(Exception,)
    )
    circuit_breaker_manager.create_circuit_breaker("external_api", api_config)
    
    logger.info("✅ Circuit Breakers initialized for critical operations")

# Примеры использования
@circuit_breaker("database", failure_threshold=5, recovery_timeout=30)
async def safe_database_operation():
    """Пример защищенной операции с БД"""
    pass

@circuit_breaker("redis", failure_threshold=10, recovery_timeout=15)
async def safe_redis_operation():
    """Пример защищенной операции с Redis"""
    pass
