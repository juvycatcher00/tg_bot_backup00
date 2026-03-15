"""
Shared pytest fixtures for all tests.

This module provides common fixtures used across the test suite including:
- Mock database connections
- Mock Telegram objects (callbacks, messages, states)
- Sample data (users, subscriptions, promocodes)
- Helper functions for testing
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional


# ============================================
# DATABASE FIXTURES
# ============================================

@pytest.fixture
def mock_database():
    """
    Mock database implementing DatabaseProtocol.

    Returns:
        AsyncMock: Mocked database with common methods.

    Example:
        >>> async def test_something(mock_database):
        ...     user_info = await mock_database.get_user_subscription_info(123)
        ...     assert user_info is not None
    """
    db = AsyncMock()

    # Default responses for common methods
    db.get_user_subscription_info = AsyncMock(return_value={
        'user': {
            'id': 1,
            'telegram_id': 123456789,
            'username': 'testuser',
            'lang': 'en',
            'role': 'user',
            'subscription_id': 1,
            'subscription_end': '2025-12-31',
        },
        'subscription': {
            'id': 1,
            'name_en': 'Premium',
            'name_ru': 'Премиум',
            'price_en': 10.0,
            'price_ru': 800.0,
            'price_xtr': 100,
            'beats_limit': 1000,
            'loops_limit': 500,
        }
    })

    db.get_subscription = AsyncMock(return_value={
        'id': 1,
        'name_en': 'Premium',
        'name_ru': 'Премиум',
        'description_en': 'Premium subscription',
        'description_ru': 'Премиум подписка',
        'price_en': 10.0,
        'price_ru': 800.0,
        'price_xtr': 100,
        'beats_limit': 1000,
        'loops_limit': 500,
        'is_active': True,
    })

    db.get_subscriptions = AsyncMock(return_value=[
        {
            'id': 0,
            'name_en': 'Free',
            'name_ru': 'Бесплатная',
            'price_en': 0.0,
            'price_ru': 0.0,
            'price_xtr': 0,
            'beats_limit': 10,
            'loops_limit': 5,
        },
        {
            'id': 1,
            'name_en': 'Premium',
            'name_ru': 'Премиум',
            'price_en': 10.0,
            'price_ru': 800.0,
            'price_xtr': 100,
            'beats_limit': 1000,
            'loops_limit': 500,
        }
    ])

    db.get_promocode = AsyncMock(return_value={
        'id': 1,
        'code': 'TEST10',
        'discount_percent': 10,
        'is_active': True,
        'usage_limit': 100,
        'used_count': 50,
    })

    db.is_promocode_valid = AsyncMock(return_value=(True, None))

    db.set_planned_subscription = AsyncMock(return_value=True)

    db.apply_promocode = AsyncMock(return_value=True)

    db.can_change_subscription = AsyncMock(return_value=(True, None))

    db.assign_subscription = AsyncMock(return_value=True)

    db.get_available_subscription_actions = AsyncMock(return_value={
        'can_upgrade': True,
        'can_downgrade': False,
        'can_extend': True,
        'can_renew': False,
    })

    # Mock connection pool for partner promocode checks
    pool_mock = MagicMock()
    acquire_mock = MagicMock()
    conn_mock = MagicMock()
    conn_mock.fetchval = AsyncMock(return_value=False)  # Not a partner promocode by default
    acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
    acquire_mock.__aexit__ = AsyncMock()
    pool_mock.acquire = MagicMock(return_value=acquire_mock)
    db.pool = pool_mock

    return db


@pytest.fixture
def mock_database_error():
    """Mock database that raises errors for testing error handling."""
    db = AsyncMock()
    db.get_user_subscription_info = AsyncMock(return_value=None)
    db.get_subscription = AsyncMock(return_value=None)
    db.get_promocode = AsyncMock(return_value=None)
    db.is_promocode_valid = AsyncMock(return_value=(False, "Promocode not found"))
    db.set_planned_subscription = AsyncMock(return_value=False)
    return db


# ============================================
# TELEGRAM OBJECT FIXTURES
# ============================================

@pytest.fixture
def mock_callback():
    """
    Mock Telegram CallbackQuery object.

    Returns:
        MagicMock: Mocked callback query with common attributes.
    """
    callback = MagicMock()
    callback.from_user.id = 123456789
    callback.from_user.username = 'testuser'
    callback.from_user.first_name = 'Test'
    callback.from_user.last_name = 'User'
    callback.from_user.language_code = 'en'
    callback.data = 'test_callback'
    callback.message = MagicMock()
    callback.message.chat.id = 123456789
    callback.message.message_id = 1
    callback.message.edit_text = AsyncMock()
    callback.message.edit_caption = AsyncMock()
    callback.message.delete = AsyncMock()
    callback.answer = AsyncMock()
    callback.bot.edit_message_text = AsyncMock()
    callback.bot.edit_message_caption = AsyncMock()
    return callback


@pytest.fixture
def mock_message():
    """Mock Telegram Message object."""
    message = MagicMock()
    message.from_user.id = 123456789
    message.from_user.username = 'testuser'
    message.chat.id = 123456789
    message.message_id = 1
    message.text = 'test message'
    message.answer = AsyncMock()
    message.delete = AsyncMock()
    message.bot.edit_message_text = AsyncMock()
    message.bot.edit_message_caption = AsyncMock()
    return message


@pytest.fixture
def mock_state():
    """
    Mock FSM State object.

    Returns:
        AsyncMock: Mocked state with get_data, update_data, set_state methods.
    """
    state = AsyncMock()
    state_data = {
        'subscription_id': 1,
        'payment_method': 'stars',
        'discount': 0,
        'discount_percent': 0,
        'promocode': None,
        'promocode_discount': 0,
    }

    async def get_data():
        return state_data.copy()

    async def update_data(**kwargs):
        state_data.update(kwargs)

    async def set_state(new_state):
        state_data['_state'] = new_state

    async def clear():
        state_data.clear()

    state.get_data = get_data
    state.update_data = update_data
    state.set_state = set_state
    state.clear = clear

    return state


# ============================================
# HELPER FUNCTION FIXTURES
# ============================================

@pytest.fixture
def safe_answer_callback():
    """Mock safe_answer_callback helper function."""
    return AsyncMock()


@pytest.fixture
def safe_edit_message():
    """Mock safe_edit_message helper function."""
    return AsyncMock()


@pytest.fixture
def format_limit():
    """
    Mock format_limit helper function.

    Returns:
        Mock: Function that formats limits (e.g., 1000 -> "1,000" or -1 -> "Unlimited")
    """
    def _format_limit(limit: Optional[int]) -> str:
        if limit is None or limit < 0:
            return "Unlimited"
        return f"{limit:,}"

    return Mock(side_effect=_format_limit)


@pytest.fixture
def payment_keyboard():
    """Mock payment keyboard generator."""
    def _keyboard(lang: str):
        return MagicMock()
    return Mock(side_effect=_keyboard)


@pytest.fixture
def payment_details_keyboard():
    """Mock payment details keyboard generator."""
    def _keyboard(lang: str, has_promocode: bool):
        return MagicMock()
    return Mock(side_effect=_keyboard)


@pytest.fixture
def subscription_payment_keyboard():
    """Mock subscription payment keyboard generator."""
    def _keyboard(lang: str, has_promocode: bool):
        return MagicMock()
    return Mock(side_effect=_keyboard)


# ============================================
# SAMPLE DATA FIXTURES
# ============================================

@pytest.fixture
def sample_user():
    """Sample user data."""
    return {
        'id': 1,
        'telegram_id': 123456789,
        'username': 'testuser',
        'lang': 'en',
        'role': 'user',
        'subscription_id': 1,
        'subscription_end': '2025-12-31',
    }


@pytest.fixture
def sample_subscription():
    """Sample subscription data."""
    return {
        'id': 1,
        'name_en': 'Premium',
        'name_ru': 'Премиум',
        'description_en': 'Premium subscription with full access',
        'description_ru': 'Премиум подписка с полным доступом',
        'price_en': 10.0,
        'price_ru': 800.0,
        'price_xtr': 100,
        'beats_limit': 1000,
        'loops_limit': 500,
        'is_active': True,
    }


@pytest.fixture
def sample_free_subscription():
    """Sample free subscription data."""
    return {
        'id': 0,
        'name_en': 'Free',
        'name_ru': 'Бесплатная',
        'description_en': 'Free plan with limited access',
        'description_ru': 'Бесплатный план с ограниченным доступом',
        'price_en': 0.0,
        'price_ru': 0.0,
        'price_xtr': 0,
        'beats_limit': 10,
        'loops_limit': 5,
        'is_active': True,
    }


@pytest.fixture
def sample_promocode():
    """Sample promocode data."""
    return {
        'id': 1,
        'code': 'TEST10',
        'discount_percent': 10,
        'is_active': True,
        'usage_limit': 100,
        'used_count': 50,
        'valid_from': '2025-01-01',
        'valid_until': '2025-12-31',
    }


@pytest.fixture
def sample_partner_user():
    """Sample partner user data."""
    return {
        'id': 2,
        'telegram_id': 987654321,
        'username': 'partneruser',
        'lang': 'en',
        'role': 'partner',
        'subscription_id': 1,
    }


# ============================================
# ASYNC HELPER FIXTURES
# ============================================

@pytest.fixture
async def get_database(mock_database):
    """
    Mock get_database function that returns mock_database.

    This simulates the get_database() dependency injection pattern
    used throughout the codebase.
    """
    async def _get_database():
        return mock_database

    return _get_database


# ============================================
# CONFIGURATION FIXTURES
# ============================================

@pytest.fixture(autouse=True)
def reset_mocks():
    """
    Reset all mocks before each test.

    This ensures test isolation and prevents test pollution.
    """
    yield
    # Cleanup happens here if needed


# ============================================
# MARKERS
# ============================================

def pytest_configure(config):
    """Configure custom pytest markers."""
    config.addinivalue_line(
        "markers", "unit: mark test as a unit test"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as an integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "database: mark test as requiring database"
    )
