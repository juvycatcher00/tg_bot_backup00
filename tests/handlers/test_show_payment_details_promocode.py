"""
Comprehensive tests for show_payment_details_promocode_refactored module.

This module tests all 3 components of the payment details display with promocode.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.show_payment_details_promocode_refactored import (
    validate_and_get_payment_data,
    prepare_discount_text,
    format_payment_details_message,
    update_payment_details_display,
    show_updated_payment_details_with_promocode_refactored
)


# ============================================
# COMPONENT 1: USER AND STATE VALIDATION
# ============================================

class TestValidateAndGetPaymentData:
    """Tests for user and state validation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_message, mock_state, mock_database):
        """Test successful validation"""
        await mock_state.update_data(
            payment_method='stars',
            discount=15,
            promocode_discount=10,
            discount_percent=5
        )

        is_valid, payment_data = await validate_and_get_payment_data(
            mock_message, mock_state, mock_database
        )

        assert is_valid is True
        assert payment_data is not None
        assert payment_data['user'] is not None
        assert payment_data['payment_method'] == 'stars'
        assert payment_data['total_discount'] == 15
        assert payment_data['promocode_discount'] == 10
        assert payment_data['existing_discount'] == 5

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(self, mock_message, mock_state, mock_database):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        is_valid, payment_data = await validate_and_get_payment_data(
            mock_message, mock_state, mock_database
        )

        assert is_valid is False
        assert payment_data is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_default_values(self, mock_message, mock_state, mock_database):
        """Test validation uses defaults when state is empty"""
        # Clear state
        state_data = await mock_state.get_data()
        state_data.clear()

        is_valid, payment_data = await validate_and_get_payment_data(
            mock_message, mock_state, mock_database
        )

        assert is_valid is True
        assert payment_data['payment_method'] == 'Unknown'
        assert payment_data['total_discount'] == 0
        assert payment_data['promocode_discount'] == 0


# ============================================
# COMPONENT 2: DISCOUNT TEXT PREPARATION
# ============================================

class TestPrepareDiscountText:
    """Tests for discount text preparation"""

    @pytest.mark.unit
    def test_prepare_text_promocode_only(self):
        """Test discount text with only promocode"""
        text = prepare_discount_text('TEST10', 0, 10, 10)

        assert 'Promo code: TEST10' in text
        assert '10% off' in text
        assert 'Total discount' not in text

    @pytest.mark.unit
    def test_prepare_text_combined_discount(self):
        """Test discount text with combined discount"""
        text = prepare_discount_text('SAVE15', 10, 25, 15)

        assert 'Total discount: 25%' in text
        assert 'base 10%' in text
        assert 'promocode 15%' in text

    @pytest.mark.unit
    def test_prepare_text_with_renewal_discount(self):
        """Test discount text with renewal discount"""
        text = prepare_discount_text('EXTRA5', 10, 15, 5)

        assert 'Total discount: 15%' in text
        assert 'base 10%' in text  # From renewal
        assert 'promocode 5%' in text

    @pytest.mark.unit
    def test_prepare_text_no_existing_discount(self):
        """Test text when no existing discount"""
        text = prepare_discount_text('CODE20', 0, 20, 20)

        # Should not mention base discount
        assert 'base' not in text
        assert 'CODE20' in text


# ============================================
# COMPONENT 3: MESSAGE FORMATTING
# ============================================

class TestFormatPaymentDetailsMessage:
    """Tests for message formatting"""

    @pytest.mark.unit
    def test_format_message_with_discount(self, sample_subscription, format_limit):
        """Test formatting message with discount"""
        discount_text = "🎟 Promo code: TEST10 (10% off)"

        message = format_payment_details_message(
            sample_subscription, 9.0, discount_text, format_limit
        )

        assert 'Premium' in message
        assert '$10.00' in message  # Original price
        assert '$9.00' in message   # Discounted price
        assert discount_text in message
        assert 'Beats' in message
        assert 'Loops' in message

    @pytest.mark.unit
    def test_format_message_shows_both_prices(self, sample_subscription, format_limit):
        """Test message shows both original and discounted prices"""
        discount_text = "🎟 Combined discount: 20%"

        message = format_payment_details_message(
            sample_subscription, 8.0, discount_text, format_limit
        )

        assert 'Original Price: $10.00' in message
        assert 'Final Price: $8.00' in message

    @pytest.mark.unit
    def test_format_message_includes_limits(self, sample_subscription, format_limit):
        """Test message includes subscription limits"""
        discount_text = "🎟 Test"

        message = format_payment_details_message(
            sample_subscription, 9.0, discount_text, format_limit
        )

        # Verify format_limit was called for beats and loops
        assert 'Limits' in message
        assert 'Beats:' in message
        assert 'Loops:' in message

    @pytest.mark.unit
    def test_format_message_includes_description(self, sample_subscription, format_limit):
        """Test message includes subscription description"""
        discount_text = "🎟 Test"

        message = format_payment_details_message(
            sample_subscription, 9.0, discount_text, format_limit
        )

        # Should include description_en
        assert sample_subscription['description_en'] in message


# ============================================
# COMPONENT 4: UPDATE DISPLAY
# ============================================

class TestUpdatePaymentDetailsDisplay:
    """Tests for updating payment details display"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_display(self, mock_message):
        """Test updating payment details display"""
        message_text = "Test payment details"
        keyboard = MagicMock()

        await update_payment_details_display(
            mock_message, message_text, keyboard
        )

        # Verify message was edited
        mock_message.edit_text.assert_called_once_with(
            message_text,
            reply_markup=keyboard
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_display_with_different_keyboard(self, mock_message):
        """Test update with custom keyboard"""
        message_text = "Custom message"
        custom_keyboard = MagicMock()

        await update_payment_details_display(
            mock_message, message_text, custom_keyboard
        )

        # Verify correct keyboard was used
        call_args = mock_message.edit_text.call_args
        assert call_args[1]['reply_markup'] == custom_keyboard


# ============================================
# INTEGRATION TESTS
# ============================================

class TestShowUpdatedPaymentDetailsWithPromocodeRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_with_promocode_only(
        self, mock_message, mock_state, mock_database,
        sample_subscription, format_limit
    ):
        """Test complete flow with only promocode discount"""
        # Setup state
        await mock_state.update_data(
            payment_method='stars',
            discount=10,
            promocode_discount=10,
            discount_percent=0
        )

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        eng_payment_details_keyboard = Mock(return_value=MagicMock())

        await show_updated_payment_details_with_promocode_refactored(
            message=mock_message,
            state=mock_state,
            subscription=sample_subscription,
            promocode_data={'code': 'TEST10', 'discount_percent': 10},
            discounted_price=9.0,
            promocode='TEST10',
            get_database=mock_get_database,
            format_limit=format_limit,
            eng_payment_details_keyboard=eng_payment_details_keyboard
        )

        # Verify message was updated
        mock_message.edit_text.assert_called_once()
        call_args = mock_message.edit_text.call_args[0][0]

        # Message should contain promocode info
        assert 'TEST10' in call_args
        assert '$9.00' in call_args  # Discounted price

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_with_combined_discount(
        self, mock_message, mock_state, mock_database,
        sample_subscription, format_limit
    ):
        """Test complete flow with combined discount"""
        # Setup state with renewal discount
        await mock_state.update_data(
            payment_method='stars',
            discount=20,  # 10% renewal + 10% promocode
            promocode_discount=10,
            discount_percent=10  # Existing renewal discount
        )

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        eng_payment_details_keyboard = Mock(return_value=MagicMock())

        await show_updated_payment_details_with_promocode_refactored(
            message=mock_message,
            state=mock_state,
            subscription=sample_subscription,
            promocode_data={'code': 'EXTRA10', 'discount_percent': 10},
            discounted_price=8.0,
            promocode='EXTRA10',
            get_database=mock_get_database,
            format_limit=format_limit,
            eng_payment_details_keyboard=eng_payment_details_keyboard
        )

        # Verify message shows combined discount
        call_args = mock_message.edit_text.call_args[0][0]
        assert 'Total discount: 20%' in call_args
        assert 'base 10%' in call_args
        assert 'promocode 10%' in call_args

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_user_not_found(
        self, mock_message, mock_state, mock_database,
        sample_subscription, format_limit
    ):
        """Test flow stops when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        eng_payment_details_keyboard = Mock()

        await show_updated_payment_details_with_promocode_refactored(
            message=mock_message,
            state=mock_state,
            subscription=sample_subscription,
            promocode_data={'code': 'TEST10'},
            discounted_price=9.0,
            promocode='TEST10',
            get_database=mock_get_database,
            format_limit=format_limit,
            eng_payment_details_keyboard=eng_payment_details_keyboard
        )

        # Message should not be updated
        mock_message.edit_text.assert_not_called()


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_prepare_text_zero_percent_discount(self):
        """Test discount text with 0% discount"""
        text = prepare_discount_text('FREE', 0, 0, 0)

        assert 'FREE' in text
        assert '0% off' in text

    @pytest.mark.unit
    def test_format_message_very_high_discount(self, format_limit):
        """Test formatting with very high discount (50%)"""
        subscription = {
            'name_en': 'Premium',
            'price_en': 100.0,
            'description_en': 'Test',
            'beats_limit': 1000,
            'loops_limit': 500
        }
        discount_text = "🎟 Total discount: 50%"

        message = format_payment_details_message(
            subscription, 50.0, discount_text, format_limit
        )

        assert '$100.00' in message  # Original
        assert '$50.00' in message   # 50% off

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_with_missing_state_fields(
        self, mock_message, mock_state, mock_database
    ):
        """Test validation when state has missing fields"""
        # Clear state completely
        state_data = await mock_state.get_data()
        state_data.clear()
        await mock_state.update_data(**state_data)

        is_valid, payment_data = await validate_and_get_payment_data(
            mock_message, mock_state, mock_database
        )

        # Should still be valid with defaults
        assert is_valid is True
        assert payment_data['payment_method'] == 'Unknown'
        assert payment_data['total_discount'] == 0

    @pytest.mark.unit
    def test_prepare_text_long_promocode_name(self):
        """Test discount text with very long promocode"""
        long_code = 'SUPER_MEGA_ULTRA_LONG_PROMOCODE_NAME'

        text = prepare_discount_text(long_code, 0, 15, 15)

        # Should still include the promocode
        assert long_code in text

    @pytest.mark.unit
    def test_format_message_handles_missing_description(self, format_limit):
        """Test formatting handles missing description gracefully"""
        subscription = {
            'name_en': 'Test',
            'price_en': 10.0,
            'beats_limit': 100,
            'loops_limit': 50
            # Missing description_en
        }
        discount_text = "Test"

        # Should not raise KeyError
        try:
            message = format_payment_details_message(
                subscription, 9.0, discount_text, format_limit
            )
            # If it doesn't crash, test passes
            assert 'Test' in message
        except KeyError:
            pytest.fail("Should handle missing description_en gracefully")

    @pytest.mark.unit
    def test_prepare_text_combined_equals_total(self):
        """Test that base + promocode = total discount"""
        base = 15
        promocode = 10
        total = base + promocode

        text = prepare_discount_text('TEST', base, total, promocode)

        assert f'Total discount: {total}%' in text
        assert f'base {base}%' in text
        assert f'promocode {promocode}%' in text
