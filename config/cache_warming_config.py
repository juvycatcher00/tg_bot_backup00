#!/usr/bin/env python3
"""
Конфигурация системы Cache Warming
"""

import os
from typing import Dict, Any

class CacheWarmingConfig:
    """Настройки системы прогрева кэша"""

    # Основные параметры
    ENABLED = os.getenv('CACHE_WARMING_ENABLED', 'true').lower() == 'true'
    MAX_MEMORY_MB = int(os.getenv('CACHE_MAX_MEMORY_MB', '500'))
    WARMING_INTERVAL = int(os.getenv('CACHE_WARMING_INTERVAL', '300'))  # 5 минут
    REFRESH_INTERVAL = int(os.getenv('CACHE_REFRESH_INTERVAL', '60'))    # 1 минута

    # Стратегии прогрева
    STRATEGIES = {
        'popular': {
            'enabled': True,
            'top_items': 100,
            'ttl': 3600
        },
        'predicted': {
            'enabled': True,
            'window_size': 1000,
            'predictions': 30,
            'ttl': 1800
        },
        'scheduled': {
            'enabled': True,
            'morning_hours': [7, 8, 9, 10],
            'evening_hours': [18, 19, 20, 21, 22],
            'ttl': 2400
        },
        'priority': {
            'enabled': True,
            'items': [
                'config:bot_settings',
                'config:rate_limits',
                'config:payment_settings',
                'stats:global',
                'admins:list'
            ],
            'ttl': 3600
        },
        'preemptive': {
            'enabled': True,
            'refresh_before_seconds': 60,
            'max_items': 20
        }
    }

    # TTL для разных типов данных (секунды)
    TTL_SETTINGS = {
        'user': 3600,           # 1 час
        'subscription': 7200,   # 2 часа
        'promocode': 1800,      # 30 минут
        'config': 3600,         # 1 час
        'stats': 600,           # 10 минут
        'ar_invite': 900,       # 15 минут
        'payment': 300          # 5 минут
    }

    # Приоритеты кэширования (1-10, где 10 - максимальный)
    PRIORITIES = {
        'config': 10,
        'admins': 9,
        'active_users': 8,
        'subscriptions': 7,
        'promocodes': 6,
        'stats': 5,
        'predictions': 4,
        'scheduled': 3
    }

    # Лимиты
    LIMITS = {
        'max_cache_items': 10000,
        'max_item_size_mb': 10,
        'max_access_history': 1000,
        'cleanup_expired_after_hours': 24
    }

    # Мониторинг
    MONITORING = {
        'enable_metrics': True,
        'log_statistics_interval': 60,  # секунды
        'alert_on_memory_percent': 90,
        'alert_on_hit_rate_below': 30   # процентов
    }

    @classmethod
    def get_config(cls) -> Dict[str, Any]:
        """Получить полную конфигурацию"""
        return {
            'enabled': cls.ENABLED,
            'max_memory_mb': cls.MAX_MEMORY_MB,
            'warming_interval': cls.WARMING_INTERVAL,
            'refresh_interval': cls.REFRESH_INTERVAL,
            'strategies': cls.STRATEGIES,
            'ttl_settings': cls.TTL_SETTINGS,
            'priorities': cls.PRIORITIES,
            'limits': cls.LIMITS,
            'monitoring': cls.MONITORING
        }

    @classmethod
    def get_strategy_config(cls, strategy_name: str) -> Dict[str, Any]:
        """Получить конфигурацию конкретной стратегии"""
        return cls.STRATEGIES.get(strategy_name, {})

    @classmethod
    def get_ttl_for_type(cls, data_type: str) -> int:
        """Получить TTL для типа данных"""
        return cls.TTL_SETTINGS.get(data_type, 1800)  # По умолчанию 30 минут

    @classmethod
    def get_priority_for_type(cls, data_type: str) -> int:
        """Получить приоритет для типа данных"""
        return cls.PRIORITIES.get(data_type, 5)  # По умолчанию средний приоритет


# Экспорт конфигурации
cache_warming_config = CacheWarmingConfig()