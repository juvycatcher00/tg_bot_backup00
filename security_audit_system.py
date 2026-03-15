#!/usr/bin/env python3
"""
Система аудита безопасности для Telegram бота
Отслеживает все события безопасности и создает детальные отчеты
"""

import asyncio
import json
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
from enum import Enum
from dataclasses import dataclass, asdict
import logging
from pathlib import Path
import hashlib
import ipaddress
from logger import get_logger

logger = get_logger("security_audit")

class SecurityEventType(Enum):
    """Типы событий безопасности"""
    LOGIN_ATTEMPT = "login_attempt"
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    SQL_INJECTION_ATTEMPT = "sql_injection_attempt"
    XSS_ATTEMPT = "xss_attempt"
    COMMAND_INJECTION = "command_injection"
    UNAUTHORIZED_ACCESS = "unauthorized_access"
    ADMIN_ACTION = "admin_action"
    PAYMENT_FRAUD = "payment_fraud"
    DATA_BREACH_ATTEMPT = "data_breach_attempt"
    BRUTE_FORCE_ATTACK = "brute_force_attack"
    DDoS_ATTEMPT = "ddos_attempt"
    MALICIOUS_FILE_UPLOAD = "malicious_file_upload"
    SESSION_HIJACKING = "session_hijacking"
    PRIVILEGE_ESCALATION = "privilege_escalation"

class ThreatLevel(Enum):
    """Уровни угроз"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

@dataclass
class SecurityEvent:
    """Событие безопасности"""
    event_id: str
    event_type: SecurityEventType
    user_id: Optional[int]
    telegram_id: Optional[int]
    ip_address: Optional[str]
    user_agent: Optional[str]
    timestamp: datetime
    threat_level: ThreatLevel
    description: str
    details: Dict[str, Any]
    source: str
    resolved: bool = False
    resolution_notes: Optional[str] = None

class SecurityAuditSystem:
    """Система аудита безопасности"""
    
    def __init__(self, audit_log_path: str = "logs/security_audit.json"):
        self.audit_log_path = Path(audit_log_path)
        self.audit_log_path.parent.mkdir(exist_ok=True)
        
        # Статистика событий
        self.event_stats = {
            event_type.value: 0 for event_type in SecurityEventType
        }
        
        # Активные угрозы
        self.active_threats: Dict[str, List[SecurityEvent]] = {}
        
        # Паттерны аномалий
        self.anomaly_patterns = {
            "rapid_requests": {"threshold": 10, "window": 60},  # 10 запросов за 60 сек
            "multiple_failures": {"threshold": 5, "window": 300},  # 5 неудач за 5 мин
            "suspicious_ip": {"threshold": 3, "window": 3600},  # 3 события с одного IP за час
        }
        
        # Блокированные IP
        self.blocked_ips: Dict[str, datetime] = {}
        
        # Подозрительные пользователи
        self.suspicious_users: Dict[int, List[SecurityEvent]] = {}
        
        self.logger = get_logger("security_audit")
    
    def _generate_event_id(self, event_type: SecurityEventType, user_id: Optional[int]) -> str:
        """Генерация уникального ID события"""
        timestamp = int(time.time() * 1000)
        data = f"{event_type.value}_{user_id}_{timestamp}"
        return hashlib.md5(data.encode()).hexdigest()[:16]
    
    async def log_security_event(
        self,
        event_type: SecurityEventType,
        user_id: Optional[int] = None,
        telegram_id: Optional[int] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        description: str = "",
        details: Optional[Dict[str, Any]] = None,
        source: str = "system",
        threat_level: ThreatLevel = ThreatLevel.MEDIUM
    ) -> SecurityEvent:
        """Логирование события безопасности"""
        
        event_id = self._generate_event_id(event_type, user_id)
        
        event = SecurityEvent(
            event_id=event_id,
            event_type=event_type,
            user_id=user_id,
            telegram_id=telegram_id,
            ip_address=ip_address,
            user_agent=user_agent,
            timestamp=datetime.now(),
            threat_level=threat_level,
            description=description,
            details=details or {},
            source=source
        )
        
        # Обновляем статистику
        self.event_stats[event_type.value] += 1
        
        # Проверяем на аномалии
        await self._check_anomalies(event)
        
        # Сохраняем событие
        await self._save_event(event)
        
        # Логируем событие
        self.logger.warning(f"SECURITY EVENT: {event_type.value} - {description} - Threat: {threat_level.value}")
        
        return event
    
    async def _check_anomalies(self, event: SecurityEvent):
        """Проверка на аномалии и подозрительную активность"""
        
        # Проверка быстрых запросов
        if event.ip_address:
            await self._check_rapid_requests(event)
        
        # Проверка множественных неудач
        if event.event_type in [SecurityEventType.LOGIN_FAILURE, SecurityEventType.RATE_LIMIT_EXCEEDED]:
            await self._check_multiple_failures(event)
        
        # Проверка подозрительного IP
        if event.ip_address:
            await self._check_suspicious_ip(event)
        
        # Проверка на брутфорс атаки
        if event.event_type == SecurityEventType.LOGIN_FAILURE:
            await self._check_brute_force(event)
    
    async def _check_rapid_requests(self, event: SecurityEvent):
        """Проверка на быстрые запросы (DDoS)"""
        if not event.ip_address:
            return
        
        # Здесь можно добавить логику проверки частоты запросов
        # Пока просто логируем
        if event.ip_address not in self.active_threats:
            self.active_threats[event.ip_address] = []
        
        self.active_threats[event.ip_address].append(event)
        
        # Если слишком много событий с одного IP
        recent_events = [
            e for e in self.active_threats[event.ip_address]
            if (event.timestamp - e.timestamp).total_seconds() < 60
        ]
        
        if len(recent_events) > 10:
            await self.log_security_event(
                SecurityEventType.DDoS_ATTEMPT,
                ip_address=event.ip_address,
                description=f"DDoS attempt detected from {event.ip_address}",
                threat_level=ThreatLevel.HIGH,
                source="anomaly_detection"
            )
    
    async def _check_multiple_failures(self, event: SecurityEvent):
        """Проверка множественных неудач"""
        if not event.user_id:
            return
        
        if event.user_id not in self.suspicious_users:
            self.suspicious_users[event.user_id] = []
        
        self.suspicious_users[event.user_id].append(event)
        
        # Проверяем неудачи за последние 5 минут
        recent_failures = [
            e for e in self.suspicious_users[event.user_id]
            if (event.timestamp - e.timestamp).total_seconds() < 300
            and e.event_type in [SecurityEventType.LOGIN_FAILURE, SecurityEventType.RATE_LIMIT_EXCEEDED]
        ]
        
        if len(recent_failures) > 5:
            await self.log_security_event(
                SecurityEventType.BRUTE_FORCE_ATTACK,
                user_id=event.user_id,
                telegram_id=event.telegram_id,
                description=f"Brute force attack detected for user {event.user_id}",
                threat_level=ThreatLevel.HIGH,
                source="anomaly_detection"
            )
    
    async def _check_suspicious_ip(self, event: SecurityEvent):
        """Проверка подозрительного IP"""
        if not event.ip_address:
            return
        
        # Проверяем, не заблокирован ли IP
        if event.ip_address in self.blocked_ips:
            await self.log_security_event(
                SecurityEventType.UNAUTHORIZED_ACCESS,
                ip_address=event.ip_address,
                description=f"Access attempt from blocked IP {event.ip_address}",
                threat_level=ThreatLevel.HIGH,
                source="ip_blocking"
            )
    
    async def _check_brute_force(self, event: SecurityEvent):
        """Проверка на брутфорс атаки"""
        if not event.user_id:
            return
        
        # Логика проверки брутфорс атак
        # Здесь можно добавить более сложную логику
        pass
    
    async def _save_event(self, event: SecurityEvent):
        """Сохранение события в файл аудита"""
        try:
            event_data = asdict(event)
            event_data['timestamp'] = event.timestamp.isoformat()
            event_data['event_type'] = event.event_type.value
            event_data['threat_level'] = event.threat_level.value
            
            # Добавляем в файл аудита
            audit_entry = {
                "timestamp": datetime.now().isoformat(),
                "event": event_data
            }
            
            # Здесь можно добавить логику записи в файл или БД
            # Пока просто логируем
            self.logger.info(f"Audit entry: {json.dumps(audit_entry, indent=2)}")
            
        except Exception as e:
            self.logger.error(f"Error saving security event: {e}")
    
    async def block_ip(self, ip_address: str, duration_hours: int = 24, reason: str = ""):
        """Блокировка IP адреса"""
        self.blocked_ips[ip_address] = datetime.now() + timedelta(hours=duration_hours)
        
        # Логируем событие без рекурсии
        self.logger.warning(f"IP {ip_address} blocked for {duration_hours} hours. Reason: {reason}")
    
    async def unblock_ip(self, ip_address: str):
        """Разблокировка IP адреса"""
        if ip_address in self.blocked_ips:
            del self.blocked_ips[ip_address]
            self.logger.info(f"IP {ip_address} unblocked")
    
    async def get_security_report(self, hours: int = 24) -> Dict[str, Any]:
        """Получение отчета по безопасности"""
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        # Здесь можно добавить логику получения событий из БД
        # Пока возвращаем базовую статистику
        
        report = {
            "period_hours": hours,
            "generated_at": datetime.now().isoformat(),
            "event_statistics": self.event_stats.copy(),
            "threat_summary": {
                "total_events": sum(self.event_stats.values()),
                "high_threat_events": 0,  # Здесь можно добавить подсчет
                "critical_threat_events": 0,
                "blocked_ips": len(self.blocked_ips),
                "suspicious_users": len(self.suspicious_users)
            },
            "active_threats": len(self.active_threats),
            "recommendations": await self._generate_recommendations()
        }
        
        return report
    
    async def _generate_recommendations(self) -> List[str]:
        """Генерация рекомендаций по безопасности"""
        recommendations = []
        
        # Анализируем статистику и генерируем рекомендации
        if self.event_stats[SecurityEventType.LOGIN_FAILURE.value] > 10:
            recommendations.append("Высокое количество неудачных попыток входа. Рекомендуется усилить аутентификацию.")
        
        if self.event_stats[SecurityEventType.RATE_LIMIT_EXCEEDED.value] > 50:
            recommendations.append("Частые превышения лимитов. Рекомендуется пересмотреть настройки rate limiting.")
        
        if len(self.blocked_ips) > 5:
            recommendations.append("Много заблокированных IP. Рекомендуется анализ источников атак.")
        
        if not recommendations:
            recommendations.append("Система безопасности работает нормально.")
        
        return recommendations
    
    async def cleanup_old_data(self, days: int = 30):
        """Очистка старых данных аудита"""
        cutoff_time = datetime.now() - timedelta(days=days)
        
        # Очищаем старые заблокированные IP
        expired_ips = [
            ip for ip, block_time in self.blocked_ips.items()
            if block_time < datetime.now()
        ]
        
        for ip in expired_ips:
            await self.unblock_ip(ip)
        
        # Очищаем старые события из памяти
        for ip in list(self.active_threats.keys()):
            self.active_threats[ip] = [
                event for event in self.active_threats[ip]
                if event.timestamp > cutoff_time
            ]
            if not self.active_threats[ip]:
                del self.active_threats[ip]
        
        for user_id in list(self.suspicious_users.keys()):
            self.suspicious_users[user_id] = [
                event for event in self.suspicious_users[user_id]
                if event.timestamp > cutoff_time
            ]
            if not self.suspicious_users[user_id]:
                del self.suspicious_users[user_id]
        
        self.logger.info(f"Cleaned up security audit data older than {days} days")

# Глобальный экземпляр системы аудита
security_audit = SecurityAuditSystem()

async def get_security_audit() -> SecurityAuditSystem:
    """Получить экземпляр системы аудита безопасности"""
    return security_audit
