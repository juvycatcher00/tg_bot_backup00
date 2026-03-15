# Handlers package
from . import (
    registration_handlers,
    user,  # Refactored modular user handlers
    subscription_handlers,
    rating_menu_handlers,
    payment_handlers,
    stars_payment_handlers,
    # superadmin_command  # REMOVED: Security vulnerability
)

__all__ = [
    'registration_handlers',
    'user',
    'subscription_handlers',
    'rating_menu_handlers',
    'payment_handlers',
    'stars_payment_handlers',
    # 'superadmin_command'  # REMOVED: Security vulnerability
]