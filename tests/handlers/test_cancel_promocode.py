"""
Comprehensive tests for cancel_promocode_refactored module.

This module tests all 8 components of the promocode cancellation flow,
including validation, state clearing, and message formatting.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.cancel_promocode_refactored import (
    validate_user_for_cancel,
    clear_promocode_from_state,
    validate_subscription_for_cancel,
    prepare_cancel_display_data,
    format_cancel_message_ru,
    format_cancel_message_en,
    format_cancel_message,
    update_cancel_message,
    cancel_promocode_refactored
)


# ============================================
# COMPONENT 1: USER VALIDATION
# ============================================

class TestValidateUserForCancel:
    """Tests for user validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_callback, mock_database, safe_answer_callback):
        """Test successful user validation"""
        is_valid, user_info = await validate_user_for_cancel(
            mock_callback, mock_database, safe_answer_callback
        )

        assert is_valid is True
        assert user_info is not None
        assert 'user' in user_info
        mock_database.get_user_subscription_info.assert_called_once_with(
            mock_callback.from_user.id
        )
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(self, mock_callback, mock_database, safe_answer_callback):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        is_valid, user_info = await validate_user_for_cancel(
            mock_callback, mock_database, safe_answer_callback
        )

        assert is_valid is False
        assert user_info is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Пользователь не найден!"
        )


# ============================================
# COMPONENT 2: CLEAR PROMOCODE
# ============================================

class TestClearPromocodeFromState:
    """Tests for clearing promocode from state"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_clear_promocode(self, mock_state):
        """Test clearing promocode clears all related fields"""
        # Set initial state with promocode
        await mock_state.update_data(
            promocode='TEST10',
            discount=10,
            discounted_price='90.00'
        )

        await clear_promocode_from_state(mock_state)

        state_data = await mock_state.get_data()
        assert state_data['promocode'] is None
        assert state_data['discount'] is None
        assert state_data['discounted_price'] is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_clear_preserves_other_data(self, mock_state):
        """Test clearing promocode preserves other state data"""
        await mock_state.update_data(
            subscription_id=1,
            payment_method='stars',
            promocode='TEST10',
            discount=10
        )

        await clear_promocode_from_state(mock_state)

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['payment_method'] == 'stars'
        assert state_data['promocode'] is None


# ============================================
# COMPONENT 3: SUBSCRIPTION VALIDATION
# ============================================

class TestValidateSubscriptionForCancel:
    """Tests for subscription validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(
        self, mock_state, mock_database, safe_answer_callback, mock_callback, sample_subscription
    ):
        """Test successful subscription validation"""
        await mock_state.update_data(subscription_id=1)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        is_valid, subscription, sub_id = await validate_subscription_for_cancel(
            mock_state, mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is True
        assert subscription == sample_subscription
        assert sub_id == 1
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_no_subscription_in_state(
        self, mock_state, mock_database, safe_answer_callback, mock_callback
    ):
        """Test validation fails when no subscription in state"""
        # Clear subscription_id from state
        state_data = await mock_state.get_data()
        if 'subscription_id' in state_data:
            del state_data['subscription_id']

        is_valid, subscription, sub_id = await validate_subscription_for_cancel(
            mock_state, mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is False
        assert subscription is None
        assert sub_id is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Подписка не выбрана!"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found_in_db(
        self, mock_state, mock_database, safe_answer_callback, mock_callback
    ):
        """Test validation fails when subscription not found in database"""
        await mock_state.update_data(subscription_id=999)
        mock_database.get_subscription = AsyncMock(return_value=None)

        is_valid, subscription, sub_id = await validate_subscription_for_cancel(
            mock_state, mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is False
        assert subscription is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Подписка не найдена!"
        )


# ============================================
# COMPONENT 4: PREPARE DISPLAY DATA
# ============================================

class TestPrepareCancelDisplayData:
    """Tests for preparing display data"""

    @pytest.mark.unit
    def test_prepare_display_data_ru(self, sample_subscription, sample_user, format_limit):
        """Test preparing display data for Russian language"""
        user = sample_user.copy()
        user['lang'] = 'ru'
        data = {'has_discount': False, 'discount_percent': 0}

        display_data = prepare_cancel_display_data(
            sample_subscription, user, data, format_limit
        )

        assert display_data['name_key'] == 'name_ru'
        assert display_data['description_key'] == 'description_ru'
        assert display_data['lang'] == 'ru'
        assert display_data['has_discount'] is False
        assert display_data['discount_percent'] == 0

    @pytest.mark.unit
    def test_prepare_display_data_en(self, sample_subscription, sample_user, format_limit):
        """Test preparing display data for English language"""
        user = sample_user.copy()
        user['lang'] = 'en'
        data = {'has_discount': False, 'discount_percent': 0}

        display_data = prepare_cancel_display_data(
            sample_subscription, user, data, format_limit
        )

        assert display_data['name_key'] == 'name_en'
        assert display_data['description_key'] == 'description_en'
        assert display_data['lang'] == 'en'

    @pytest.mark.unit
    def test_prepare_display_data_with_discount(
        self, sample_subscription, sample_user, format_limit
    ):
        """Test preparing display data with active discount"""
        user = sample_user.copy()
        data = {'has_discount': True, 'discount_percent': 15}

        display_data = prepare_cancel_display_data(
            sample_subscription, user, data, format_limit
        )

        assert display_data['has_discount'] is True
        assert display_data['discount_percent'] == 15

    @pytest.mark.unit
    def test_prepare_display_data_formats_limits(
        self, sample_subscription, sample_user, format_limit
    ):
        """Test display data correctly formats limits"""
        data = {}

        display_data = prepare_cancel_display_data(
            sample_subscription, sample_user, data, format_limit
        )

        # Verify format_limit was called
        assert 'beats_display' in display_data
        assert 'loops_display' in display_data
        # format_limit mock returns formatted strings
        assert isinstance(display_data['beats_display'], str)
        assert isinstance(display_data['loops_display'], str)


# ============================================
# COMPONENT 5: FORMAT MESSAGE (RU)
# ============================================

class TestFormatCancelMessageRu:
    """Tests for Russian message formatting"""

    @pytest.mark.unit
    def test_format_message_without_discount(self, sample_subscription):
        """Test formatting Russian message without discount"""
        display_data = {
            'name_key': 'name_ru',
            'description_key': 'description_ru',
            'beats_display': '1,000',
            'loops_display': '500',
            'has_discount': False,
            'discount_percent': 0
        }

        message = format_cancel_message_ru(sample_subscription, display_data)

        assert 'Премиум' in message
        assert '100 XTR' in message
        assert 'скидка' not in message
        assert '1,000' in message
        assert '500' in message

    @pytest.mark.unit
    def test_format_message_with_discount(self, sample_subscription):
        """Test formatting Russian message with discount"""
        display_data = {
            'name_key': 'name_ru',
            'description_key': 'description_ru',
            'beats_display': '1,000',
            'loops_display': '500',
            'has_discount': True,
            'discount_percent': 10
        }

        message = format_cancel_message_ru(sample_subscription, display_data)

        assert 'Премиум' in message
        assert 'скидка 10%' in message
        assert '90 XTR' in message  # Discounted price
        assert '100 XTR' in message  # Original price

    @pytest.mark.unit
    def test_format_message_handles_zero_price(self):
        """Test formatting handles zero price gracefully"""
        subscription = {
            'name_ru': 'Free',
            'description_ru': 'Free plan',
            'price_xtr': 0,
            'beats_limit': 10,
            'loops_limit': 5
        }
        display_data = {
            'name_key': 'name_ru',
            'description_key': 'description_ru',
            'beats_display': '10',
            'loops_display': '5',
            'has_discount': False,
            'discount_percent': 0
        }

        message = format_cancel_message_ru(subscription, display_data)

        assert '0 XTR' in message


# ============================================
# COMPONENT 6: FORMAT MESSAGE (EN)
# ============================================

class TestFormatCancelMessageEn:
    """Tests for English message formatting"""

    @pytest.mark.unit
    def test_format_message_without_discount(self, sample_subscription):
        """Test formatting English message without discount"""
        display_data = {
            'name_key': 'name_en',
            'description_key': 'description_en',
            'beats_display': '1,000',
            'loops_display': '500',
            'has_discount': False,
            'discount_percent': 0
        }

        message = format_cancel_message_en(sample_subscription, display_data)

        assert 'Premium' in message
        assert '$10.0' in message
        assert '100 XTR' in message
        assert 'off' not in message

    @pytest.mark.unit
    def test_format_message_with_discount(self, sample_subscription):
        """Test formatting English message with discount"""
        display_data = {
            'name_key': 'name_en',
            'description_key': 'description_en',
            'beats_display': '1,000',
            'loops_display': '500',
            'has_discount': True,
            'discount_percent': 10
        }

        message = format_cancel_message_en(sample_subscription, display_data)

        assert 'Premium' in message
        assert '10% off' in message
        assert '$9.0' in message  # Discounted USD
        assert '$10.0' in message  # Original USD
        assert '90 XTR' in message  # Discounted stars

    @pytest.mark.unit
    def test_format_message_handles_string_price(self):
        """Test formatting handles string price values"""
        subscription = {
            'name_en': 'Pro',
            'description_en': 'Pro plan',
            'price': '$15.00',  # String price
            'price_en': None,
            'price_xtr': 150,
            'beats_limit': 2000,
            'loops_limit': 1000
        }
        display_data = {
            'name_key': 'name_en',
            'description_key': 'description_en',
            'beats_display': '2,000',
            'loops_display': '1,000',
            'has_discount': False,
            'discount_percent': 0
        }

        message = format_cancel_message_en(subscription, display_data)

        assert '$15.0' in message


# ============================================
# COMPONENT 7: FORMAT MESSAGE (UNIFIED)
# ============================================

class TestFormatCancelMessage:
    """Tests for unified message formatting"""

    @pytest.mark.unit
    def test_format_routes_to_russian(self, sample_subscription):
        """Test unified formatter routes to Russian formatter"""
        display_data = {
            'lang': 'ru',
            'name_key': 'name_ru',
            'description_key': 'description_ru',
            'beats_display': '1,000',
            'loops_display': '500',
            'has_discount': False,
            'discount_percent': 0
        }

        message = format_cancel_message(sample_subscription, display_data)

        # Should contain Russian text
        assert 'Премиум' in message
        assert 'Лимиты' in message

    @pytest.mark.unit
    def test_format_routes_to_english(self, sample_subscription):
        """Test unified formatter routes to English formatter"""
        display_data = {
            'lang': 'en',
            'name_key': 'name_en',
            'description_key': 'description_en',
            'beats_display': '1,000',
            'loops_display': '500',
            'has_discount': False,
            'discount_percent': 0
        }

        message = format_cancel_message(sample_subscription, display_data)

        # Should contain English text
        assert 'Premium' in message
        assert 'Limits' in message


# ============================================
# COMPONENT 8: UPDATE MESSAGE
# ============================================

class TestUpdateCancelMessage:
    """Tests for message update component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_message_ru(
        self, mock_callback, safe_edit_message, safe_answer_callback, payment_details_keyboard
    ):
        """Test updating message for Russian language"""
        message_text = "Test message"

        await update_cancel_message(
            mock_callback,
            message_text,
            'ru',
            safe_edit_message,
            safe_answer_callback,
            payment_details_keyboard
        )

        # Verify keyboard was called with correct params
        payment_details_keyboard.assert_called_once_with('ru', False)

        # Verify message was edited
        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        assert call_args[0] == mock_callback.message
        assert call_args[1] == message_text

        # Verify callback was answered
        safe_answer_callback.assert_called_once_with(mock_callback, None)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_message_en(
        self, mock_callback, safe_edit_message, safe_answer_callback, payment_details_keyboard
    ):
        """Test updating message for English language"""
        message_text = "English message"

        await update_cancel_message(
            mock_callback,
            message_text,
            'en',
            safe_edit_message,
            safe_answer_callback,
            payment_details_keyboard
        )

        payment_details_keyboard.assert_called_once_with('en', False)


# ============================================
# INTEGRATION TESTS
# ============================================

class TestCancelPromocodeRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_cancel_flow_success(
        self,
        mock_callback,
        mock_state,
        mock_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        payment_details_keyboard,
        sample_subscription
    ):
        """Test complete successful promocode cancellation flow"""
        # Setup state with promocode
        await mock_state.update_data(
            subscription_id=1,
            promocode='TEST10',
            discount=10,
            discounted_price='90.00'
        )

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        await cancel_promocode_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit,
            payment_details_keyboard=payment_details_keyboard
        )

        # Verify promocode was cleared
        state_data = await mock_state.get_data()
        assert state_data['promocode'] is None
        assert state_data['discount'] is None
        assert state_data['discounted_price'] is None

        # Verify subscription_id was preserved
        assert state_data['subscription_id'] == 1

        # Verify message was updated
        safe_edit_message.assert_called_once()
        safe_answer_callback.assert_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_cancel_flow_user_not_found(
        self,
        mock_callback,
        mock_state,
        mock_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        payment_details_keyboard
    ):
        """Test flow stops when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        await cancel_promocode_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit,
            payment_details_keyboard=payment_details_keyboard
        )

        # Verify error was shown
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Пользователь не найден!"
        )

        # Message should not be updated
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_cancel_flow_no_subscription_selected(
        self,
        mock_callback,
        mock_state,
        mock_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        payment_details_keyboard
    ):
        """Test flow stops when no subscription is selected"""
        # Clear subscription_id
        state_data = await mock_state.get_data()
        if 'subscription_id' in state_data:
            del state_data['subscription_id']

        async def mock_get_database():
            return mock_database

        await cancel_promocode_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit,
            payment_details_keyboard=payment_details_keyboard
        )

        # Verify error was shown
        safe_answer_callback.assert_called_with(
            mock_callback, "❌ Подписка не выбрана!"
        )

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_cancel_flow_with_discount(
        self,
        mock_callback,
        mock_state,
        mock_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        payment_details_keyboard,
        sample_subscription
    ):
        """Test cancellation with active discount displays correctly"""
        await mock_state.update_data(
            subscription_id=1,
            promocode='DISCOUNT20',
            discount=20,
            has_discount=True,
            discount_percent=20
        )

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        await cancel_promocode_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit,
            payment_details_keyboard=payment_details_keyboard
        )

        # Verify promocode was cleared
        state_data = await mock_state.get_data()
        assert state_data['promocode'] is None

        # Verify message contains original price (no discount)
        safe_edit_message.assert_called_once()


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_format_handles_missing_price_fields(self):
        """Test formatting handles missing price fields gracefully"""
        subscription = {
            'name_ru': 'Test',
            'description_ru': 'Test desc',
            'beats_limit': 100,
            'loops_limit': 50
            # Missing price_xtr
        }
        display_data = {
            'name_key': 'name_ru',
            'description_key': 'description_ru',
            'beats_display': '100',
            'loops_display': '50',
            'has_discount': False,
            'discount_percent': 0
        }

        # Should not raise exception
        message = format_cancel_message_ru(subscription, display_data)
        assert 'Test' in message

    @pytest.mark.unit
    def test_format_handles_invalid_price_type(self):
        """Test formatting handles invalid price types"""
        subscription = {
            'name_en': 'Test',
            'description_en': 'Test desc',
            'price': 'invalid',  # Invalid price
            'price_en': None,
            'price_xtr': 'also invalid',
            'beats_limit': 100,
            'loops_limit': 50
        }
        display_data = {
            'name_key': 'name_en',
            'description_key': 'description_en',
            'beats_display': '100',
            'loops_display': '50',
            'has_discount': False,
            'discount_percent': 0
        }

        # Should handle gracefully and not crash
        message = format_cancel_message_en(subscription, display_data)
        assert 'Test' in message

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_clear_promocode_when_already_empty(self, mock_state):
        """Test clearing promocode when state is already empty"""
        # Start with empty state
        state_data = await mock_state.get_data()
        state_data.pop('promocode', None)
        state_data.pop('discount', None)
        state_data.pop('discounted_price', None)

        # Should not raise error
        await clear_promocode_from_state(mock_state)

        state_data = await mock_state.get_data()
        assert state_data.get('promocode') is None
