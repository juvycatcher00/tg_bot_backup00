"""
Comprehensive tests for confirm_downgrade_refactored module.

This module tests all 5 components of the subscription downgrade confirmation flow.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.confirm_downgrade_refactored import (
    parse_downgrade_subscription_id,
    validate_downgrade_data,
    set_planned_downgrade,
    format_downgrade_message,
    update_state_and_show_downgrade,
    confirm_downgrade_subscription_refactored
)


# ============================================
# COMPONENT 1: SUBSCRIPTION ID PARSING
# ============================================

class TestParseDowngradeSubscriptionId:
    """Tests for subscription ID parsing"""

    @pytest.mark.unit
    def test_parse_valid_callback_data(self):
        """Test parsing valid callback data"""
        is_valid, sub_id, error = parse_downgrade_subscription_id("confirm_downgrade_1")

        assert is_valid is True
        assert sub_id == 1
        assert error is None

    @pytest.mark.unit
    def test_parse_valid_callback_data_high_id(self):
        """Test parsing with high subscription ID"""
        is_valid, sub_id, error = parse_downgrade_subscription_id("confirm_downgrade_999")

        assert is_valid is True
        assert sub_id == 999
        assert error is None

    @pytest.mark.unit
    def test_parse_invalid_format_too_few_parts(self):
        """Test parsing fails with too few parts"""
        is_valid, sub_id, error = parse_downgrade_subscription_id("confirm_1")

        assert is_valid is False
        assert sub_id is None
        assert "Неверный формат данных" in error

    @pytest.mark.unit
    def test_parse_invalid_non_numeric_id(self):
        """Test parsing fails with non-numeric ID"""
        is_valid, sub_id, error = parse_downgrade_subscription_id("confirm_downgrade_abc")

        assert is_valid is False
        assert sub_id is None
        assert "Ошибка обработки данных" in error

    @pytest.mark.unit
    def test_parse_empty_callback_data(self):
        """Test parsing fails with empty data"""
        is_valid, sub_id, error = parse_downgrade_subscription_id("")

        assert is_valid is False
        assert sub_id is None
        assert error is not None


# ============================================
# COMPONENT 2: USER AND SUBSCRIPTION VALIDATION
# ============================================

class TestValidateDowngradeData:
    """Tests for user and subscription validation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(
        self, mock_callback, mock_database, safe_answer_callback, sample_subscription
    ):
        """Test successful validation"""
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        is_valid, user, subscription = await validate_downgrade_data(
            mock_callback, 1, mock_database, safe_answer_callback
        )

        assert is_valid is True
        assert user is not None
        assert subscription == sample_subscription
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        is_valid, user, subscription = await validate_downgrade_data(
            mock_callback, 1, mock_database, safe_answer_callback
        )

        assert is_valid is False
        assert user is None
        assert subscription is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Пользователь не найден!"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails when subscription not found"""
        mock_database.get_subscription = AsyncMock(return_value=None)

        is_valid, user, subscription = await validate_downgrade_data(
            mock_callback, 999, mock_database, safe_answer_callback
        )

        assert is_valid is False
        assert user is None
        assert subscription is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Подписка не найдена!"
        )


# ============================================
# COMPONENT 3: SET PLANNED SUBSCRIPTION
# ============================================

class TestSetPlannedDowngrade:
    """Tests for setting planned subscription"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_planned_success(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test successful planned subscription setting"""
        user = {'id': 1, 'lang': 'ru'}
        mock_database.set_planned_subscription = AsyncMock(return_value=True)

        success = await set_planned_downgrade(
            mock_callback, 1, user, mock_database, safe_answer_callback
        )

        assert success is True
        mock_database.set_planned_subscription.assert_called_once_with(
            mock_callback.from_user.id, 1
        )
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_planned_failure_ru(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test planned subscription setting failure (Russian)"""
        user = {'id': 1, 'lang': 'ru'}
        mock_database.set_planned_subscription = AsyncMock(return_value=False)

        success = await set_planned_downgrade(
            mock_callback, 1, user, mock_database, safe_answer_callback
        )

        assert success is False
        safe_answer_callback.assert_called_once()
        call_args = safe_answer_callback.call_args[0]
        assert "Ошибка при установке" in call_args[1]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_set_planned_failure_en(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test planned subscription setting failure (English)"""
        user = {'id': 1, 'lang': 'en'}
        mock_database.set_planned_subscription = AsyncMock(return_value=False)

        success = await set_planned_downgrade(
            mock_callback, 1, user, mock_database, safe_answer_callback
        )

        assert success is False
        safe_answer_callback.assert_called_once()
        call_args = safe_answer_callback.call_args[0]
        assert "Error setting planned subscription" in call_args[1]


# ============================================
# COMPONENT 4: MESSAGE FORMATTING
# ============================================

class TestFormatDowngradeMessage:
    """Tests for message formatting"""

    @pytest.mark.unit
    def test_format_message_russian(self, sample_subscription):
        """Test formatting message in Russian"""
        user = {'lang': 'ru'}

        message = format_downgrade_message(sample_subscription, user)

        assert "Понижение подписки подтверждено" in message
        assert "Премиум" in message or "Premium" in message
        assert "автоматически активирована" in message

    @pytest.mark.unit
    def test_format_message_english(self, sample_subscription):
        """Test formatting message in English"""
        user = {'lang': 'en'}

        message = format_downgrade_message(sample_subscription, user)

        assert "Subscription downgrade confirmed" in message
        assert "Premium" in message
        assert "automatically activated" in message

    @pytest.mark.unit
    def test_format_message_contains_subscription_name(self, sample_subscription):
        """Test message contains subscription name"""
        user_ru = {'lang': 'ru'}
        user_en = {'lang': 'en'}

        message_ru = format_downgrade_message(sample_subscription, user_ru)
        message_en = format_downgrade_message(sample_subscription, user_en)

        # Should contain subscription name
        assert sample_subscription['name_ru'] in message_ru or sample_subscription['name_en'] in message_ru
        assert sample_subscription['name_en'] in message_en


# ============================================
# COMPONENT 5: UPDATE STATE AND DISPLAY
# ============================================

class TestUpdateStateAndShowDowngrade:
    """Tests for state update and display"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_sets_downgrade_flag(
        self, mock_state, mock_callback, safe_edit_message, safe_answer_callback
    ):
        """Test state update sets is_downgrade flag"""
        user = {'lang': 'ru'}
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_downgrade(
            mock_state, 1, "Test message", user, mock_callback,
            safe_edit_message, safe_answer_callback, payment_keyboard, payment_form
        )

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['is_downgrade'] is True

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_displays_message(
        self, mock_state, mock_callback, safe_edit_message, safe_answer_callback
    ):
        """Test message is displayed correctly"""
        user = {'lang': 'ru'}
        message_text = "Downgrade confirmed"
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_downgrade(
            mock_state, 1, message_text, user, mock_callback,
            safe_edit_message, safe_answer_callback, payment_keyboard, payment_form
        )

        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        assert call_args[1] == message_text

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_uses_correct_keyboard(
        self, mock_state, mock_callback, safe_edit_message, safe_answer_callback
    ):
        """Test correct keyboard is used"""
        user = {'lang': 'en'}
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_downgrade(
            mock_state, 1, "Test", user, mock_callback,
            safe_edit_message, safe_answer_callback, payment_keyboard, payment_form
        )

        payment_keyboard.assert_called_once_with('en')


# ============================================
# INTEGRATION TESTS
# ============================================

class TestConfirmDowngradeSubscriptionRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_downgrade_flow_success(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription
    ):
        """Test complete successful downgrade confirmation flow"""
        mock_callback.data = "confirm_downgrade_1"

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.set_planned_subscription = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await confirm_downgrade_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify state was updated
        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['is_downgrade'] is True

        # Verify planned subscription was set
        mock_database.set_planned_subscription.assert_called_once()

        # Verify message was displayed
        safe_edit_message.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_invalid_callback_data(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test flow stops with invalid callback data"""
        mock_callback.data = "invalid_format"

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock()
        payment_form = MagicMock()

        await confirm_downgrade_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify error was shown
        safe_answer_callback.assert_called_once()
        # Message should not be edited
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_user_not_found(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test flow stops when user not found"""
        mock_callback.data = "confirm_downgrade_1"
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock()
        payment_form = MagicMock()

        await confirm_downgrade_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        safe_answer_callback.assert_called_with(
            mock_callback, "❌ Пользователь не найден!"
        )
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_database_error(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription
    ):
        """Test flow handles database error gracefully"""
        mock_callback.data = "confirm_downgrade_1"

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.set_planned_subscription = AsyncMock(return_value=False)

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock()
        payment_form = MagicMock()

        await confirm_downgrade_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify error was shown
        safe_answer_callback.assert_called()
        call_args = safe_answer_callback.call_args[0]
        assert "Ошибка" in call_args[1] or "Error" in call_args[1]


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_parse_with_extra_underscores(self):
        """Test parsing handles extra underscores"""
        is_valid, sub_id, error = parse_downgrade_subscription_id(
            "confirm_downgrade_1_extra_data"
        )

        # Should still parse successfully (takes first 3 parts)
        assert is_valid is True
        assert sub_id == 1

    @pytest.mark.unit
    def test_format_message_with_missing_name_fields(self):
        """Test formatting handles missing name fields"""
        subscription = {
            'id': 1,
            # Missing name_ru and name_en
        }
        user = {'lang': 'ru'}

        message = format_downgrade_message(subscription, user)

        # Should use 'Unknown' as fallback
        assert 'Unknown' in message

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_preserves_existing_data(
        self, mock_state, mock_callback, safe_edit_message, safe_answer_callback
    ):
        """Test state update preserves existing data"""
        # Set initial state
        await mock_state.update_data(payment_method='stars', promocode='TEST10')

        user = {'lang': 'ru'}
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_downgrade(
            mock_state, 1, "Test", user, mock_callback,
            safe_edit_message, safe_answer_callback, payment_keyboard, payment_form
        )

        state_data = await mock_state.get_data()
        # Existing data should be preserved
        assert state_data['payment_method'] == 'stars'
        assert state_data['promocode'] == 'TEST10'
        # New data should be added
        assert state_data['subscription_id'] == 1
        assert state_data['is_downgrade'] is True

    @pytest.mark.unit
    def test_parse_zero_subscription_id(self):
        """Test parsing with subscription ID 0"""
        is_valid, sub_id, error = parse_downgrade_subscription_id("confirm_downgrade_0")

        assert is_valid is True
        assert sub_id == 0  # Free subscription
        assert error is None
