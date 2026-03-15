"""
Comprehensive tests for renew_subscription_refactored module.

This module tests all 7 components of the subscription renewal flow
with automatic 10% discount.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.renew_subscription_refactored import (
    RENEWAL_DISCOUNT_PERCENT,
    validate_renewal_user,
    validate_renewal_subscription,
    calculate_renewal_prices,
    format_ru_discounted_price,
    format_renewal_message_ru,
    format_renewal_message_en,
    update_state_and_show_renewal,
    renew_subscription_refactored
)


# ============================================
# COMPONENT 1: USER VALIDATION
# ============================================

class TestValidateRenewalUser:
    """Tests for user validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_callback, mock_database):
        """Test successful user validation"""
        safe_answer = AsyncMock()

        is_valid, user_info = await validate_renewal_user(
            mock_callback, mock_database, safe_answer
        )

        assert is_valid is True
        assert user_info is not None
        assert 'user' in user_info
        safe_answer.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(self, mock_callback, mock_database):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)
        safe_answer = AsyncMock()

        is_valid, user_info = await validate_renewal_user(
            mock_callback, mock_database, safe_answer
        )

        assert is_valid is False
        assert user_info is None
        safe_answer.assert_called_once_with(mock_callback, "❌ Пользователь не найден!")


# ============================================
# COMPONENT 2: SUBSCRIPTION VALIDATION
# ============================================

class TestValidateRenewalSubscription:
    """Tests for subscription validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success_russian(
        self, mock_callback, mock_database, sample_subscription
    ):
        """Test successful subscription validation (Russian)"""
        user = {'lang': 'ru'}
        safe_answer = AsyncMock()
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        is_valid, subscription = await validate_renewal_subscription(
            1, mock_database, user, safe_answer, mock_callback
        )

        assert is_valid is True
        assert subscription == sample_subscription
        safe_answer.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found_russian(
        self, mock_callback, mock_database
    ):
        """Test validation fails when subscription not found (Russian)"""
        user = {'lang': 'ru'}
        safe_answer = AsyncMock()
        mock_database.get_subscription = AsyncMock(return_value=None)

        is_valid, subscription = await validate_renewal_subscription(
            999, mock_database, user, safe_answer, mock_callback
        )

        assert is_valid is False
        assert subscription is None
        safe_answer.assert_called_once()
        call_args = safe_answer.call_args[0]
        assert "Подписка не найдена" in call_args[1]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found_english(
        self, mock_callback, mock_database
    ):
        """Test validation fails when subscription not found (English)"""
        user = {'lang': 'en'}
        safe_answer = AsyncMock()
        mock_database.get_subscription = AsyncMock(return_value=None)

        is_valid, subscription = await validate_renewal_subscription(
            999, mock_database, user, safe_answer, mock_callback
        )

        assert is_valid is False
        safe_answer.assert_called_once()
        call_args = safe_answer.call_args[0]
        assert "Subscription not found" in call_args[1]


# ============================================
# COMPONENT 3: PRICE CALCULATION
# ============================================

class TestCalculateRenewalPrices:
    """Tests for renewal price calculation"""

    @pytest.mark.unit
    def test_calculate_with_standard_prices(self, sample_subscription):
        """Test calculation with standard subscription prices"""
        prices = calculate_renewal_prices(sample_subscription)

        assert prices['stars_price'] == 100
        assert prices['price_usd'] == 10.0
        assert prices['discounted_stars'] == 90  # 10% off
        assert prices['discounted_usd'] == 9.0  # 10% off

    @pytest.mark.unit
    def test_calculate_with_zero_price(self, sample_free_subscription):
        """Test calculation with free subscription"""
        prices = calculate_renewal_prices(sample_free_subscription)

        assert prices['stars_price'] == 0
        assert prices['discounted_stars'] == 0

    @pytest.mark.unit
    def test_calculate_discount_percentage(self):
        """Test 10% discount is correctly applied"""
        subscription = {
            'price_xtr': 200,
            'price_en': 20.0
        }

        prices = calculate_renewal_prices(subscription)

        # 10% discount
        assert prices['discounted_stars'] == 180
        assert prices['discounted_usd'] == 18.0

    @pytest.mark.unit
    def test_calculate_with_string_price(self):
        """Test calculation handles string prices"""
        subscription = {
            'price_xtr': '150',
            'price': '$15.00',  # String with dollar sign
            'price_en': None
        }

        prices = calculate_renewal_prices(subscription)

        assert prices['stars_price'] == 150
        assert prices['price_usd'] == 15.0
        assert prices['discounted_stars'] == 135
        assert prices['discounted_usd'] == 13.5

    @pytest.mark.unit
    def test_calculate_rounds_usd_correctly(self):
        """Test USD price is rounded to 2 decimal places"""
        subscription = {
            'price_xtr': 100,
            'price_en': 10.99
        }

        prices = calculate_renewal_prices(subscription)

        # 10.99 * 0.9 = 9.891
        assert prices['discounted_usd'] == 9.89


# ============================================
# COMPONENT 4: RU PRICE FORMATTING
# ============================================

class TestFormatRuDiscountedPrice:
    """Tests for Russian price formatting"""

    @pytest.mark.unit
    def test_format_ru_price_with_discount(self, sample_subscription):
        """Test formatting Russian price with 10% discount"""
        user = {'lang': 'ru'}

        def mock_format_price(price, lang):
            return f"{int(price)} ₽"

        display_price = format_ru_discounted_price(
            sample_subscription, mock_format_price, user
        )

        # 800 * 0.9 = 720
        assert "720 ₽" in display_price

    @pytest.mark.unit
    def test_format_ru_price_handles_decimal(self):
        """Test formatting handles decimal prices"""
        subscription = {'price_ru': 999.99}
        user = {'lang': 'ru'}

        def mock_format_price(price, lang):
            return f"{price} ₽"

        display_price = format_ru_discounted_price(
            subscription, mock_format_price, user
        )

        # 999.99 * 0.9 = 899.991 -> 899
        assert "899 ₽" in display_price

    @pytest.mark.unit
    def test_format_ru_price_handles_error(self):
        """Test formatting handles errors gracefully"""
        subscription = {'price_ru': 'invalid'}
        user = {'lang': 'ru'}

        def mock_format_price(price, lang):
            return "invalid ₽"

        # Should not raise exception
        display_price = format_ru_discounted_price(
            subscription, mock_format_price, user
        )

        # Should return original on error
        assert display_price == "invalid ₽"


# ============================================
# COMPONENT 5: MESSAGE FORMATTING (RU)
# ============================================

class TestFormatRenewalMessageRu:
    """Tests for Russian message formatting"""

    @pytest.mark.unit
    def test_format_message_ru(self, sample_subscription):
        """Test formatting renewal message in Russian"""
        display_price = "720 ₽"
        prices = {
            'stars_price': 100,
            'discounted_stars': 90
        }

        message = format_renewal_message_ru(
            sample_subscription, display_price, prices
        )

        assert "Продление подписки" in message
        assert "Премиум" in message
        assert "720 ₽" in message
        assert "скидка 10%" in message
        assert "90 XTR" in message
        assert "100 XTR" in message

    @pytest.mark.unit
    def test_format_message_ru_shows_discount(self, sample_subscription):
        """Test Russian message clearly shows discount"""
        display_price = "720 ₽"
        prices = calculate_renewal_prices(sample_subscription)

        message = format_renewal_message_ru(
            sample_subscription, display_price, prices
        )

        # Should show both original and discounted price
        assert "скидка" in message
        assert str(RENEWAL_DISCOUNT_PERCENT) in message


# ============================================
# COMPONENT 6: MESSAGE FORMATTING (EN)
# ============================================

class TestFormatRenewalMessageEn:
    """Tests for English message formatting"""

    @pytest.mark.unit
    def test_format_message_en(self, sample_subscription):
        """Test formatting renewal message in English"""
        prices = calculate_renewal_prices(sample_subscription)

        message = format_renewal_message_en(sample_subscription, prices)

        assert "Subscription Renewal" in message
        assert "Premium" in message
        assert "$9.0" in message  # Discounted
        assert "$10.0" in message  # Original
        assert "90 XTR" in message  # Discounted
        assert "100 XTR" in message  # Original
        assert "10% off" in message

    @pytest.mark.unit
    def test_format_message_en_shows_both_currencies(self, sample_subscription):
        """Test English message shows both USD and XTR"""
        prices = calculate_renewal_prices(sample_subscription)

        message = format_renewal_message_en(sample_subscription, prices)

        # Should show USD price
        assert "$" in message
        # Should show XTR price
        assert "XTR" in message


# ============================================
# COMPONENT 7: UPDATE STATE AND DISPLAY
# ============================================

class TestUpdateStateAndShowRenewal:
    """Tests for state update and display"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_sets_renewal_flag(self, mock_state, mock_callback):
        """Test state update sets is_renewal flag and discount"""
        user = {'lang': 'ru'}
        safe_edit = AsyncMock()
        safe_answer = AsyncMock()
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_renewal(
            mock_state, 1, "Test message", user, mock_callback,
            safe_edit, safe_answer, payment_keyboard, payment_form
        )

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['is_renewal'] is True
        assert state_data['discount_percent'] == 10

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_displays_message(self, mock_state, mock_callback):
        """Test message is displayed correctly"""
        user = {'lang': 'ru'}
        message_text = "Renewal message"
        safe_edit = AsyncMock()
        safe_answer = AsyncMock()
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_renewal(
            mock_state, 1, message_text, user, mock_callback,
            safe_edit, safe_answer, payment_keyboard, payment_form
        )

        safe_edit.assert_called_once()
        call_args = safe_edit.call_args[0]
        assert call_args[1] == message_text


# ============================================
# INTEGRATION TESTS
# ============================================

class TestRenewSubscriptionRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_renewal_flow_russian(
        self, mock_callback, mock_state, mock_database,
        sample_subscription
    ):
        """Test complete renewal flow for Russian user"""
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        def mock_format_price(price, lang):
            return f"{int(price)} ₽" if lang == 'ru' else f"${price}"

        safe_answer = AsyncMock()
        safe_edit = AsyncMock()
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await renew_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            subscription_id=1,
            get_database=mock_get_database,
            format_price=mock_format_price,
            safe_answer_callback=safe_answer,
            safe_edit_message=safe_edit,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify state was updated
        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['is_renewal'] is True
        assert state_data['discount_percent'] == 10

        # Verify message was displayed
        safe_edit.assert_called_once()
        call_args = safe_edit.call_args[0]
        message = call_args[1]
        assert "Продление" in message
        assert "720 ₽" in message  # Discounted price

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_renewal_flow_english(
        self, mock_callback, mock_state, mock_database,
        sample_subscription
    ):
        """Test complete renewal flow for English user"""
        # Modify user to be English
        user_info = await mock_database.get_user_subscription_info(123456789)
        user_info['user']['lang'] = 'en'
        mock_database.get_user_subscription_info = AsyncMock(return_value=user_info)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        def mock_format_price(price, lang):
            return f"${price}"

        safe_answer = AsyncMock()
        safe_edit = AsyncMock()
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await renew_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            subscription_id=1,
            get_database=mock_get_database,
            format_price=mock_format_price,
            safe_answer_callback=safe_answer,
            safe_edit_message=safe_edit,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify English message was shown
        safe_edit.assert_called_once()
        call_args = safe_edit.call_args[0]
        message = call_args[1]
        assert "Renewal" in message
        assert "$9.0" in message  # Discounted USD price

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_renewal_flow_fails_user_not_found(
        self, mock_callback, mock_state, mock_database
    ):
        """Test renewal flow stops when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        safe_answer = AsyncMock()
        safe_edit = AsyncMock()
        payment_keyboard = Mock()
        payment_form = MagicMock()

        await renew_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            subscription_id=1,
            get_database=mock_get_database,
            format_price=lambda p, l: str(p),
            safe_answer_callback=safe_answer,
            safe_edit_message=safe_edit,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify error was shown
        safe_answer.assert_called_with(mock_callback, "❌ Пользователь не найден!")
        # Message should not be edited
        safe_edit.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_renewal_flow_fails_subscription_not_found(
        self, mock_callback, mock_state, mock_database
    ):
        """Test renewal flow stops when subscription not found"""
        mock_database.get_subscription = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        safe_answer = AsyncMock()
        safe_edit = AsyncMock()
        payment_keyboard = Mock()
        payment_form = MagicMock()

        await renew_subscription_refactored(
            callback=mock_callback,
            state=mock_state,
            subscription_id=999,
            get_database=mock_get_database,
            format_price=lambda p, l: str(p),
            safe_answer_callback=safe_answer,
            safe_edit_message=safe_edit,
            payment_keyboard=payment_keyboard,
            PaymentForm=payment_form
        )

        # Verify error was shown
        safe_answer.assert_called()
        call_args = safe_answer.call_args[0]
        assert "не найдена" in call_args[1] or "not found" in call_args[1]


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_calculate_with_none_price(self):
        """Test calculation handles None prices gracefully"""
        subscription = {
            'price_xtr': None,
            'price_en': None,
            'price': None
        }

        prices = calculate_renewal_prices(subscription)

        assert prices['stars_price'] == 0
        assert prices['price_usd'] == 0.0
        assert prices['discounted_stars'] == 0
        assert prices['discounted_usd'] == 0.0

    @pytest.mark.unit
    def test_calculate_with_very_large_price(self):
        """Test calculation handles large prices"""
        subscription = {
            'price_xtr': 100000,
            'price_en': 10000.0
        }

        prices = calculate_renewal_prices(subscription)

        assert prices['discounted_stars'] == 90000
        assert prices['discounted_usd'] == 9000.0

    @pytest.mark.unit
    def test_calculate_preserves_discount_constant(self):
        """Test discount percentage is always 10%"""
        subscription = {
            'price_xtr': 500,
            'price_en': 50.0
        }

        prices = calculate_renewal_prices(subscription)

        # Verify 10% discount
        assert prices['discounted_stars'] == int(500 * 0.9)
        assert prices['discounted_usd'] == round(50.0 * 0.9, 2)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_preserves_existing_data(self, mock_state, mock_callback):
        """Test state update preserves other state data"""
        # Set initial state
        await mock_state.update_data(payment_method='stars', promocode=None)

        user = {'lang': 'ru'}
        safe_edit = AsyncMock()
        safe_answer = AsyncMock()
        payment_keyboard = Mock(return_value=MagicMock())
        payment_form = MagicMock()

        await update_state_and_show_renewal(
            mock_state, 1, "Test", user, mock_callback,
            safe_edit, safe_answer, payment_keyboard, payment_form
        )

        state_data = await mock_state.get_data()
        # Existing data should be preserved
        assert state_data['payment_method'] == 'stars'
        # New data should be added
        assert state_data['is_renewal'] is True
        assert state_data['discount_percent'] == 10

    @pytest.mark.unit
    def test_renewal_discount_constant_value(self):
        """Test renewal discount constant is 10%"""
        assert RENEWAL_DISCOUNT_PERCENT == 10
