"""
Subscription Handlers Module - Split by Feature (SRP)

SOLID FIX: Original subscription_handlers.py (1656 lines) split into focused modules.

Structure:
- menu.py          - Subscription menu and navigation
- selection.py     - Subscription selection logic
- payment.py       - Payment confirmation flow
- promocode.py     - Promocode entry and validation
- english.py       - English payment methods (PayPal, Stripe, etc.)
- management.py    - Extend, renew, switch subscription
- utils.py         - Shared utilities (safe_edit_message, etc.)

Usage:
    from src.handlers.subscription import subscription_router

    # In main.py:
    dp.include_router(subscription_router)
"""

from aiogram import Router

# Create main subscription router
subscription_router = Router(name="subscription")

# Import sub-routers (will be created incrementally)
# Each module exports its own router which is included here

def setup_subscription_handlers():
    """
    Setup all subscription handlers.
    Call this after all sub-modules are imported.
    """
    # Import handlers to register them with routers
    from src.handlers.subscription import menu
    from src.handlers.subscription import selection
    from src.handlers.subscription import payment
    from src.handlers.subscription import promocode
    from src.handlers.subscription import english
    from src.handlers.subscription import management
    from src.handlers.subscription import yearly

    # Include sub-routers
    subscription_router.include_router(menu.router)
    subscription_router.include_router(selection.router)
    subscription_router.include_router(payment.router)
    subscription_router.include_router(promocode.router)
    subscription_router.include_router(english.router)
    subscription_router.include_router(management.router)
    subscription_router.include_router(yearly.router)

    return subscription_router


# Export for backward compatibility
__all__ = ['subscription_router', 'setup_subscription_handlers']
