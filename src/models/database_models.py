"""
SQLAlchemy Database Models for Telegram Bot
"""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, ForeignKey,
    Integer, Numeric, String, Text, UniqueConstraint, Index
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class User(Base):
    """User model"""
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(255), index=True)
    nickname = Column(String(255), nullable=False)
    lang = Column(String(10), default='ru')
    subscription_id = Column(Integer, ForeignKey('subscriptions.id'), default=1)
    beats_left = Column(Integer, default=0)
    loops_left = Column(Integer, default=0)
    subscription_expiry = Column(DateTime)
    notify_limits = Column(Boolean, default=True)
    role = Column(String(50), default='user')
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    subscription = relationship("Subscription", back_populates="users")
    payments = relationship("Payment", back_populates="user")
    files = relationship("UserFile", back_populates="user")
    promocode_uses = relationship("PromoCodeUse", back_populates="user")
    sessions = relationship("UserSession", back_populates="user")

    # Indexes
    __table_args__ = (
        Index('idx_users_subscription_id', 'subscription_id'),
        Index('idx_users_created_at', 'created_at'),
    )


class Subscription(Base):
    """Subscription model"""
    __tablename__ = 'subscriptions'

    id = Column(Integer, primary_key=True)
    name_ru = Column(String(255), nullable=False)
    name_en = Column(String(255), nullable=False)
    description_ru = Column(Text)
    description_en = Column(Text)
    price = Column(Numeric(10, 2), nullable=False)
    price_ru = Column(Numeric(10, 2))
    price_en = Column(Numeric(10, 2))
    beats_limit = Column(Integer, default=0)
    loops_limit = Column(Integer, default=0)
    duration_days = Column(Integer, default=30)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    users = relationship("User", back_populates="subscription")
    payments = relationship("Payment", back_populates="subscription")
    promocodes = relationship("PromoCode", back_populates="subscription")


class Payment(Base):
    """Payment model"""
    __tablename__ = 'payments'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    subscription_id = Column(Integer, ForeignKey('subscriptions.id'))
    amount = Column(Numeric(10, 2), nullable=False)
    currency = Column(String(10), default='RUB')
    status = Column(String(50), default='pending', index=True)
    payment_type = Column(String(50), index=True)
    payment_method = Column(String(50))
    transaction_id = Column(String(255), unique=True)
    screenshot_file_id = Column(String(255))
    created_at = Column(DateTime, server_default=func.now(), index=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
    processed_at = Column(DateTime)

    # Relationships
    user = relationship("User", back_populates="payments")
    subscription = relationship("Subscription", back_populates="payments")

    # Indexes
    __table_args__ = (
        Index('idx_payments_user_status', 'user_id', 'status'),
    )


class PromoCode(Base):
    """PromoCode model"""
    __tablename__ = 'promocodes'

    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    discount_percent = Column(Integer, default=0)
    discount_amount = Column(Numeric(10, 2), default=0)
    subscription_id = Column(Integer, ForeignKey('subscriptions.id'))
    max_uses = Column(Integer)
    current_uses = Column(Integer, default=0)
    is_active = Column(Boolean, default=True, index=True)
    expires_at = Column(DateTime, index=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    subscription = relationship("Subscription", back_populates="promocodes")
    uses = relationship("PromoCodeUse", back_populates="promocode")


class PromoCodeUse(Base):
    """PromoCode usage tracking"""
    __tablename__ = 'promocode_uses'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    promocode_id = Column(Integer, ForeignKey('promocodes.id'), nullable=False, index=True)
    used_at = Column(DateTime, server_default=func.now(), index=True)

    # Relationships
    user = relationship("User", back_populates="promocode_uses")
    promocode = relationship("PromoCode", back_populates="uses")

    # Unique constraint
    __table_args__ = (
        UniqueConstraint('user_id', 'promocode_id', name='uq_user_promocode'),
    )


class Admin(Base):
    """Admin model"""
    __tablename__ = 'admins'

    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(255))
    nickname = Column(String(255))
    role = Column(String(50), nullable=False, index=True)  # super_admin, admin, moderator
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class UserFile(Base):
    """User files model"""
    __tablename__ = 'user_files'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    file_id = Column(String(255), nullable=False)
    file_name = Column(String(255))
    file_size = Column(Integer)
    file_type = Column(String(50), index=True)
    artist_producer_name = Column(String(255))
    upload_date = Column(DateTime, server_default=func.now(), index=True)

    # Relationships
    user = relationship("User", back_populates="files")


class UserSession(Base):
    """User session tracking"""
    __tablename__ = 'user_sessions'

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    session_data = Column(Text)
    last_activity = Column(DateTime, server_default=func.now(), onupdate=func.now(), index=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    user = relationship("User", back_populates="sessions")

    # Indexes
    __table_args__ = (
        Index('idx_sessions_active', 'user_id', 'is_active'),
    )


class AuditLog(Base):
    """Audit logging for critical actions"""
    __tablename__ = 'audit_logs'

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, index=True)
    action = Column(String(255), nullable=False, index=True)
    entity_type = Column(String(100))
    entity_id = Column(Integer)
    old_value = Column(Text)
    new_value = Column(Text)
    ip_address = Column(String(45))
    user_agent = Column(String(255))
    result = Column(String(50))  # success, failure, error
    error_message = Column(Text)
    timestamp = Column(DateTime, server_default=func.now(), index=True)

    # Indexes
    __table_args__ = (
        Index('idx_audit_user_action', 'user_id', 'action'),
        Index('idx_audit_timestamp', 'timestamp'),
    )