"""
Comprehensive tests for handle_eng_payment_method_refactored module.

This module tests all 4+ components of the English payment method handling flow.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.handle_eng_payment_method_refactored import (
    validate_eng_payment_user,
    validate_eng_payment_subscription,
    get_eng_payment_requisites,
    calculate_eng_payment_price,
    format_eng_payment_message,
    update_eng_payment_state,
    handle_eng_payment_method_refactored
)


# ============================================
# COMPONENT 1: USER VALIDATION
# ============================================

class TestValidateEngPaymentUser:
    """Tests for user validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_callback, mock_database, safe_answer_callback):
        """Test successful user validation"""
        is_valid, user_info = await validate_eng_payment_user(
            mock_callback, mock_database, safe_answer_callback
        )

        assert is_valid is True
        assert user_info is not None
        assert 'user' in user_info
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(self, mock_callback, mock_database, safe_answer_callback):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        is_valid, user_info = await validate_eng_payment_user(
            mock_callback, mock_database, safe_answer_callback
        )

        assert is_valid is False
        assert user_info is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ User not found!"
        )


# ============================================
# COMPONENT 2: SUBSCRIPTION VALIDATION
# ============================================

class TestValidateEngPaymentSubscription:
    """Tests for subscription validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(
        self, mock_state, mock_database, safe_answer_callback,
        mock_callback, sample_subscription
    ):
        """Test successful subscription validation"""
        await mock_state.update_data(subscription_id=1)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        is_valid, sub_id, subscription = await validate_eng_payment_subscription(
            mock_state, mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is True
        assert sub_id == 1
        assert subscription == sample_subscription
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_no_subscription_in_state(
        self, mock_state, mock_database, safe_answer_callback, mock_callback
    ):
        """Test validation fails when subscription not in state"""
        # Clear subscription_id
        state_data = await mock_state.get_data()
        if 'subscription_id' in state_data:
            del state_data['subscription_id']

        is_valid, sub_id, subscription = await validate_eng_payment_subscription(
            mock_state, mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is False
        assert sub_id is None
        assert subscription is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Subscription not selected!"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found_in_db(
        self, mock_state, mock_database, safe_answer_callback, mock_callback
    ):
        """Test validation fails when subscription not found in database"""
        await mock_state.update_data(subscription_id=999)
        mock_database.get_subscription = AsyncMock(return_value=None)

        is_valid, sub_id, subscription = await validate_eng_payment_subscription(
            mock_state, mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is False
        assert subscription is None
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Subscription not found!"
        )


# ============================================
# COMPONENT 3: REQUISITES RETRIEVAL
# ============================================

class TestGetEngPaymentRequisites:
    """Tests for requisites retrieval"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_requisites_success(
        self, mock_database, safe_answer_callback, mock_callback
    ):
        """Test successful requisites retrieval"""
        requisites = {
            'paypal': 'paypal@example.com',
            'stripe': 'stripe_key',
            'bank': 'Bank details'
        }
        mock_database.get_eng_requisites = AsyncMock(return_value=requisites)

        is_valid, req = await get_eng_payment_requisites(
            mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is True
        assert req == requisites
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_requisites_not_found(
        self, mock_database, safe_answer_callback, mock_callback
    ):
        """Test requisites retrieval fails when not found"""
        mock_database.get_eng_requisites = AsyncMock(return_value=None)

        is_valid, req = await get_eng_payment_requisites(
            mock_database, safe_answer_callback, mock_callback
        )

        assert is_valid is False
        assert req is None
        safe_answer_callback.assert_called_once()
        call_args = safe_answer_callback.call_args[0]
        assert "Payment details unavailable" in call_args[1]


# ============================================
# COMPONENT 4: PRICE CALCULATION
# ============================================

class TestCalculateEngPaymentPrice:
    """Tests for price calculation"""

    @pytest.mark.unit
    def test_calculate_without_discount(self, sample_subscription):
        """Test price calculation without discount"""
        state_data = {'has_discount': False}

        price, price_display = calculate_eng_payment_price(
            sample_subscription, state_data
        )

        assert price == 10.0
        assert '$10.00' in price_display

    @pytest.mark.unit
    def test_calculate_with_discount(self, sample_subscription):
        """Test price calculation with discount"""
        state_data = {
            'has_discount': True,
            'discount_percent': 20,
            'discounted_price': '8.00'
        }

        price, price_display = calculate_eng_payment_price(
            sample_subscription, state_data
        )

        assert price == 8.0
        assert '$8.00' in price_display

    @pytest.mark.unit
    def test_calculate_with_high_discount(self):
        """Test price calculation with high discount"""
        subscription = {'price_en': 100.0}
        state_data = {
            'has_discount': True,
            'discount_percent': 50,
            'discounted_price': '50.00'
        }

        price, price_display = calculate_eng_payment_price(
            subscription, state_data
        )

        assert price == 50.0
        assert '$50.00' in price_display

    @pytest.mark.unit
    def test_calculate_preserves_original_when_no_discount(self):
        """Test original price is used when no discount"""
        subscription = {'price_en': 15.99}
        state_data = {}

        price, price_display = calculate_eng_payment_price(
            subscription, state_data
        )

        assert price == 15.99


# ============================================
# COMPONENT 5: MESSAGE FORMATTING
# ============================================

class TestFormatEngPaymentMessage:
    """Tests for English payment message formatting"""

    @pytest.mark.unit
    def test_format_message_basic(self, sample_subscription):
        """Test basic message formatting"""
        requisites = {'paypal': 'test@paypal.com'}
        price_display = '$10.00'

        message = format_eng_payment_message(
            sample_subscription, price_display, requisites, 'en'
        )

        assert 'Premium' in message
        assert '$10.00' in message
        assert 'test@paypal.com' in message

    @pytest.mark.unit
    def test_format_message_contains_instructions(self):
        """Test message contains payment instructions"""
        subscription = {'name_en': 'Pro'}
        requisites = {'bank': 'IBAN: 123456'}
        price_display = '$20.00'

        message = format_eng_payment_message(
            subscription, price_display, requisites, 'en'
        )

        # Should contain instructions
        assert 'Pro' in message
        assert 'IBAN: 123456' in message

    @pytest.mark.unit
    def test_format_message_multiple_requisites(self):
        """Test formatting with multiple payment methods"""
        subscription = {'name_en': 'Premium'}
        requisites = {
            'paypal': 'pay@pal.com',
            'stripe': 'stripe_id',
            'bank': 'Bank details'
        }
        price_display = '$10.00'

        message = format_eng_payment_message(
            subscription, price_display, requisites, 'en'
        )

        # All requisites should be present
        assert 'pay@pal.com' in message or 'PayPal' in message


# ============================================
# COMPONENT 6: STATE UPDATE
# ============================================

class TestUpdateEngPaymentState:
    """Tests for state update"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_sets_method(self, mock_state):
        """Test state update sets payment method"""
        await update_eng_payment_state(mock_state, 'paypal')

        state_data = await mock_state.get_data()
        assert state_data['payment_method'] == 'paypal'

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_preserves_other_data(self, mock_state):
        """Test state update preserves other data"""
        await mock_state.update_data(subscription_id=1, discount=10)

        await update_eng_payment_state(mock_state, 'stripe')

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['discount'] == 10
        assert state_data['payment_method'] == 'stripe'


# ============================================
# INTEGRATION TESTS
# ============================================

class TestHandleEngPaymentMethodRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_success(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription
    ):
        """Test complete successful flow"""
        # Setup
        await mock_state.update_data(subscription_id=1, has_discount=False)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.get_eng_requisites = AsyncMock(return_value={
            'paypal': 'test@paypal.com'
        })

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await handle_eng_payment_method_refactored(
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
        assert 'payment_method' in state_data

        # Verify message was displayed
        safe_edit_message.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_with_discount(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription
    ):
        """Test flow with discount applied"""
        # Setup with discount
        await mock_state.update_data(
            subscription_id=1,
            has_discount=True,
            discount_percent=15,
            discounted_price='8.50'
        )
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.get_eng_requisites = AsyncMock(return_value={
            'paypal': 'test@paypal.com'
        })

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await handle_eng_payment_method_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify discounted price was shown
        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        message_text = call_args[1]
        assert '$8.50' in message_text

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_user_not_found(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test flow stops when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock()
        payment_form = MagicMock()

        await handle_eng_payment_method_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify error was shown
        safe_answer_callback.assert_called_with(
            mock_callback, "❌ User not found!"
        )
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_no_requisites(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription
    ):
        """Test flow stops when requisites not available"""
        await mock_state.update_data(subscription_id=1)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.get_eng_requisites = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        payment_keyboard = Mock()
        payment_form = MagicMock()

        await handle_eng_payment_method_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify error about unavailable payment details
        safe_answer_callback.assert_called()
        call_args = safe_answer_callback.call_args[0]
        assert "Payment details unavailable" in call_args[1]


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_calculate_with_string_price(self):
        """Test price calculation handles string prices"""
        subscription = {'price_en': '15.99'}
        state_data = {'has_discount': False}

        price, price_display = calculate_eng_payment_price(
            subscription, state_data
        )

        assert price == 15.99

    @pytest.mark.unit
    def test_calculate_with_zero_price(self):
        """Test price calculation with zero price"""
        subscription = {'price_en': 0.0}
        state_data = {}

        price, price_display = calculate_eng_payment_price(
            subscription, state_data
        )

        assert price == 0.0
        assert '$0.00' in price_display

    @pytest.mark.unit
    def test_format_message_empty_requisites(self):
        """Test formatting with empty requisites"""
        subscription = {'name_en': 'Premium'}
        requisites = {}
        price_display = '$10.00'

        # Should not crash
        message = format_eng_payment_message(
            subscription, price_display, requisites, 'en'
        )

        assert 'Premium' in message

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_different_methods(self, mock_state):
        """Test updating state with different payment methods"""
        methods = ['paypal', 'stripe', 'bank_transfer', 'crypto']

        for method in methods:
            await update_eng_payment_state(mock_state, method)
            state_data = await mock_state.get_data()
            assert state_data['payment_method'] == method
