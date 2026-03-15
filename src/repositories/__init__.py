"""
Repository pattern implementation for database operations.

This module provides a clean separation of concerns by organizing
database operations into domain-specific repositories.

Architecture:
- BaseRepository: Common database operations (execute, fetch, etc.)
- Domain repositories: UserRepository, PaymentRepository, etc.
- DatabasePgBouncer: Facade that composes all repositories

Usage:
    db = await get_database()
    user = await db.users.get_by_telegram_id(123456)
    # or legacy way (backward compatible):
    user = await db.get_user(123456)
"""

from src.repositories.base import BaseRepository
from src.repositories.user_repository import UserRepository
from src.repositories.payment_repository import PaymentRepository
from src.repositories.subscription_repository import SubscriptionRepository
from src.repositories.promocode_repository import PromocodeRepository
from src.repositories.artist_producer_repository import ArtistProducerRepository
from src.repositories.favorites_repository import FavoritesRepository
from src.repositories.limits_repository import LimitsRepository
from src.repositories.admin_repository import AdminRepository
from src.repositories.partner_repository import PartnerRepository

__all__ = [
    'BaseRepository',
    'UserRepository',
    'PaymentRepository',
    'SubscriptionRepository',
    'PromocodeRepository',
    'ArtistProducerRepository',
    'FavoritesRepository',
    'LimitsRepository',
    'AdminRepository',
    'PartnerRepository',
]
