"""
Audit Logger for Critical Actions

Provides comprehensive logging of all security-critical and administrative actions
"""

import asyncio
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, Union
from enum import Enum
import asyncpg
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler

# Configure audit logger
audit_logger = logging.getLogger('audit')
audit_logger.setLevel(logging.INFO)


class AuditAction(Enum):
    """Types of audit actions"""
    # Authentication & Authorization
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    ROLE_CHANGED = "ROLE_CHANGED"

    # Admin Actions
    ADMIN_LOGIN = "ADMIN_LOGIN"
    ADMIN_ACTION = "ADMIN_ACTION"
    USER_MODIFIED = "USER_MODIFIED"
    USER_DELETED = "USER_DELETED"
    USER_BANNED = "USER_BANNED"
    USER_UNBANNED = "USER_UNBANNED"

    # Data Modifications
    DATABASE_MODIFIED = "DATABASE_MODIFIED"
    CONFIG_CHANGED = "CONFIG_CHANGED"
    SETTINGS_UPDATED = "SETTINGS_UPDATED"

    # Payments
    PAYMENT_INITIATED = "PAYMENT_INITIATED"
    PAYMENT_COMPLETED = "PAYMENT_COMPLETED"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    REFUND_ISSUED = "REFUND_ISSUED"

    # Security Events
    SECURITY_ALERT = "SECURITY_ALERT"
    SUSPICIOUS_ACTIVITY = "SUSPICIOUS_ACTIVITY"
    INJECTION_ATTEMPT = "INJECTION_ATTEMPT"
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"

    # Bulk Operations
    BULK_MESSAGE_SENT = "BULK_MESSAGE_SENT"
    BULK_USER_UPDATE = "BULK_USER_UPDATE"
    DATA_EXPORT = "DATA_EXPORT"
    DATA_IMPORT = "DATA_IMPORT"

    # System Events
    SYSTEM_STARTUP = "SYSTEM_STARTUP"
    SYSTEM_SHUTDOWN = "SYSTEM_SHUTDOWN"
    BACKUP_CREATED = "BACKUP_CREATED"
    BACKUP_RESTORED = "BACKUP_RESTORED"


class AuditLogger:
    """Main audit logging class"""

    def __init__(self, db_pool: Optional[asyncpg.Pool] = None):
        self.db_pool = db_pool
        self._setup_file_logging()
        self._log_queue = asyncio.Queue()
        self._worker_task: Optional[asyncio.Task] = None

    def _setup_file_logging(self):
        """Setup file handlers for audit logging"""
        # Create logs directory if not exists
        log_dir = Path('logs')
        log_dir.mkdir(exist_ok=True)

        # Remove existing handlers
        audit_logger.handlers = []

        # Console Handler - для важных событий
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.WARNING)
        console_formatter = logging.Formatter(
            '%(asctime)s - AUDIT - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        audit_logger.addHandler(console_handler)

        # File Handler - все аудит события (ротация по размеру)
        file_handler = RotatingFileHandler(
            'logs/audit.log',
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=10,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.INFO)
        file_formatter = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        audit_logger.addHandler(file_handler)

        # Critical Actions File Handler - только критические действия
        critical_handler = RotatingFileHandler(
            'logs/audit_critical.log',
            maxBytes=5 * 1024 * 1024,  # 5MB
            backupCount=20,
            encoding='utf-8'
        )
        critical_handler.setLevel(logging.WARNING)
        critical_handler.setFormatter(file_formatter)
        audit_logger.addHandler(critical_handler)

        # Daily Rotating Handler - для архивации по дням
        daily_handler = TimedRotatingFileHandler(
            'logs/audit_daily.log',
            when='midnight',
            interval=1,
            backupCount=30,  # Keep 30 days
            encoding='utf-8'
        )
        daily_handler.setLevel(logging.INFO)
        daily_handler.setFormatter(file_formatter)
        audit_logger.addHandler(daily_handler)

    async def start(self):
        """Start audit logger worker"""
        self._worker_task = asyncio.create_task(self._process_log_queue())
        audit_logger.info("Audit logger started")

    async def stop(self):
        """Stop audit logger worker"""
        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        audit_logger.info("Audit logger stopped")

    async def _process_log_queue(self):
        """Process log entries from queue"""
        while True:
            try:
                log_entry = await self._log_queue.get()
                await self._write_to_database(log_entry)
            except asyncio.CancelledError:
                break
            except Exception as e:
                audit_logger.error(f"Error processing log queue: {e}")

    async def _write_to_database(self, log_entry: Dict[str, Any]):
        """Write log entry to database"""
        if not self.db_pool:
            return

        try:
            async with self.db_pool.acquire() as conn:
                await conn.execute("""
                    INSERT INTO audit_logs (
                        user_id, action, entity_type, entity_id,
                        old_value, new_value, ip_address, user_agent,
                        result, error_message, timestamp
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                """,
                    log_entry.get('user_id'),
                    log_entry.get('action'),
                    log_entry.get('entity_type'),
                    log_entry.get('entity_id'),
                    log_entry.get('old_value'),
                    log_entry.get('new_value'),
                    log_entry.get('ip_address'),
                    log_entry.get('user_agent'),
                    log_entry.get('result'),
                    log_entry.get('error_message'),
                    log_entry.get('timestamp', datetime.now())
                )
        except Exception as e:
            audit_logger.error(f"Failed to write to database: {e}")

    async def log(self,
                  action: Union[AuditAction, str],
                  user_id: Optional[int] = None,
                  entity_type: Optional[str] = None,
                  entity_id: Optional[int] = None,
                  old_value: Optional[Any] = None,
                  new_value: Optional[Any] = None,
                  ip_address: Optional[str] = None,
                  user_agent: Optional[str] = None,
                  result: str = "success",
                  error_message: Optional[str] = None,
                  details: Optional[Dict[str, Any]] = None):
        """
        Log an audit event

        Args:
            action: Type of action performed
            user_id: Telegram user ID who performed the action
            entity_type: Type of entity affected (user, payment, etc.)
            entity_id: ID of the affected entity
            old_value: Previous value (for updates)
            new_value: New value (for updates)
            ip_address: IP address of the user
            user_agent: User agent string
            result: Result of the action (success, failure, error)
            error_message: Error message if action failed
            details: Additional details as dictionary
        """
        # Convert action to string if enum
        if isinstance(action, AuditAction):
            action_str = action.value
        else:
            action_str = str(action)

        # Serialize complex values to JSON
        if old_value and not isinstance(old_value, str):
            old_value = json.dumps(old_value, default=str, ensure_ascii=False)
        if new_value and not isinstance(new_value, str):
            new_value = json.dumps(new_value, default=str, ensure_ascii=False)

        # Create log entry
        log_entry = {
            'timestamp': datetime.now(),
            'user_id': user_id,
            'action': action_str,
            'entity_type': entity_type,
            'entity_id': entity_id,
            'old_value': old_value,
            'new_value': new_value,
            'ip_address': ip_address,
            'user_agent': user_agent,
            'result': result,
            'error_message': error_message
        }

        # Add details if provided
        if details:
            log_entry['details'] = details

        # Format log message
        log_message = self._format_log_message(log_entry)

        # Log based on severity
        if result == "failure" or error_message:
            audit_logger.warning(log_message)
        elif action_str in ['SECURITY_ALERT', 'SUSPICIOUS_ACTIVITY', 'INJECTION_ATTEMPT']:
            audit_logger.critical(log_message)
        else:
            audit_logger.info(log_message)

        # Add to queue for database writing
        await self._log_queue.put(log_entry)

    def _format_log_message(self, log_entry: Dict[str, Any]) -> str:
        """Format log entry for file output"""
        parts = []

        # User ID
        if log_entry.get('user_id'):
            parts.append(f"USER:{log_entry['user_id']}")

        # Action
        parts.append(f"ACTION:{log_entry['action']}")

        # Entity
        if log_entry.get('entity_type'):
            entity_str = f"ENTITY:{log_entry['entity_type']}"
            if log_entry.get('entity_id'):
                entity_str += f"#{log_entry['entity_id']}"
            parts.append(entity_str)

        # Result
        parts.append(f"RESULT:{log_entry['result']}")

        # Error
        if log_entry.get('error_message'):
            parts.append(f"ERROR:{log_entry['error_message']}")

        # IP Address
        if log_entry.get('ip_address'):
            parts.append(f"IP:{log_entry['ip_address']}")

        # Values for updates
        if log_entry.get('old_value') or log_entry.get('new_value'):
            value_str = "VALUES:"
            if log_entry.get('old_value'):
                value_str += f"[{log_entry['old_value'][:100]}]"
            value_str += " -> "
            if log_entry.get('new_value'):
                value_str += f"[{log_entry['new_value'][:100]}]"
            parts.append(value_str)

        # Details
        if log_entry.get('details'):
            details_str = json.dumps(log_entry['details'], ensure_ascii=False)[:200]
            parts.append(f"DETAILS:{details_str}")

        return " | ".join(parts)

    # Convenience methods for common operations

    async def log_admin_action(self, admin_id: int, action: str, target_id: Optional[int] = None,
                              details: Optional[Dict[str, Any]] = None):
        """Log an admin action"""
        await self.log(
            action=AuditAction.ADMIN_ACTION,
            user_id=admin_id,
            entity_type="admin_action",
            entity_id=target_id,
            details={'specific_action': action, **(details or {})}
        )

    async def log_payment(self, user_id: int, payment_id: int, status: str,
                         amount: float, method: str):
        """Log a payment event"""
        action_map = {
            'initiated': AuditAction.PAYMENT_INITIATED,
            'completed': AuditAction.PAYMENT_COMPLETED,
            'failed': AuditAction.PAYMENT_FAILED,
            'refunded': AuditAction.REFUND_ISSUED
        }
        await self.log(
            action=action_map.get(status, AuditAction.PAYMENT_INITIATED),
            user_id=user_id,
            entity_type="payment",
            entity_id=payment_id,
            new_value={'amount': amount, 'method': method, 'status': status}
        )

    async def log_security_event(self, event_type: str, user_id: Optional[int] = None,
                                ip_address: Optional[str] = None, details: Optional[Dict] = None):
        """Log a security event"""
        await self.log(
            action=AuditAction.SECURITY_ALERT,
            user_id=user_id,
            ip_address=ip_address,
            result="alert",
            details={'event_type': event_type, **(details or {})}
        )

    async def log_bulk_operation(self, admin_id: int, operation: str, affected_count: int,
                                details: Optional[Dict] = None):
        """Log a bulk operation"""
        await self.log(
            action=AuditAction.BULK_USER_UPDATE if 'user' in operation.lower() else AuditAction.BULK_MESSAGE_SENT,
            user_id=admin_id,
            details={'operation': operation, 'affected_count': affected_count, **(details or {})}
        )


# Global instance
_audit_logger: Optional[AuditLogger] = None


async def initialize_audit_logger(db_pool: Optional[asyncpg.Pool] = None) -> AuditLogger:
    """Initialize global audit logger"""
    global _audit_logger
    _audit_logger = AuditLogger(db_pool)
    await _audit_logger.start()
    return _audit_logger


async def get_audit_logger() -> AuditLogger:
    """Get global audit logger instance"""
    if not _audit_logger:
        raise RuntimeError("Audit logger not initialized")
    return _audit_logger


# Quick access functions
async def audit_log(action: Union[AuditAction, str], **kwargs):
    """Quick access to audit logging"""
    logger = await get_audit_logger()
    await logger.log(action, **kwargs)


async def audit_admin_action(admin_id: int, action: str, **kwargs):
    """Quick access to log admin action"""
    logger = await get_audit_logger()
    await logger.log_admin_action(admin_id, action, **kwargs)


async def audit_payment(user_id: int, payment_id: int, status: str,
                       amount: float, method: str):
    """Quick access to log payment"""
    logger = await get_audit_logger()
    await logger.log_payment(user_id, payment_id, status, amount, method)


async def audit_security_event(event_type: str, **kwargs):
    """Quick access to log security event"""
    logger = await get_audit_logger()
    await logger.log_security_event(event_type, **kwargs)