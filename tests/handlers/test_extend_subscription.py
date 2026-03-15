"""
Tests for extend_subscription_refactored.py

This module tests all components of the subscription extension flow:
1. User and subscription validation
2. Free subscription blocking
3. Price calculation with renewal discount
4. Message formatting (RU/EN)
5. State updates and payment flow
6. End-to-end subscription extension
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from src.handlers.extend_subscription_refactored import (
    validate_extension_data,
    check_free_subscription_extension,
    calculate_extension_prices,
    format_extension_message_ru,
    format_extension_message_en,
    update_state_and_show_payment,
    extend_subscription_refactored,
    RENEWAL_DISCOUNT_PERCENT,
)


# ============================================
# TEST COMPONENT 1: User and Subscription Validation
# ============================================

class TestValidateExtensionData:
    """Tests for validate_extension_data component."""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_callback, mock_database, safe_answer_callback):
        """Test successful validation with valid user and subscription."""
        # Arrange
        mock_database.get_user_subscription_info.return_value = {
            'user': {
                'id': 1,
                'telegram_id': 123,
                'subscription_id': 2,
                'lang': 'en'
            }
        }
        mock_database.get_subscription.return_value = {
            'id': 2,
            'name_en': 'Premium',
            'price_en': 10.0
        }

        # Act
        is_valid, user, subscription = await validate_extension_data(
            mock_callback, mock_database, safe_answer_callback
        )

        # Assert
        assert is_valid is True
        assert user is not None
        assert subscription is not None
        assert user['id'] == 1
        assert subscription['id'] == 2
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    async def test_validate_no_user(self, mock_callback, mock_database, safe_answer_callback):
        """Test validation fails when user not found."""
        # Arrange
        mock_database.get_user_subscription_info.return_value = None

        # Act
        is_valid, user, subscription = await validate_extension_data(
            mock_callback, mock_database, safe_answer_callback
        )

        # Assert
        assert is_valid is False
        assert user is None
        assert subscription is None
        safe_answer_callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_validate_no_subscription_id(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails when user has no subscription_id."""
        # Arrange
        mock_database.get_user_subscription_info.return_value = {
            'user': {'id': 1, 'telegram_id': 123, 'subscription_id': None}
        }

        # Act
        is_valid, user, subscription = await validate_extension_data(
            mock_callback, mock_database, safe_answer_callback
        )

        # Assert
        assert is_valid is False
        assert user is None
        assert subscription is None

    @pytest.mark.asyncio
    async def test_validate_subscription_not_found(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails when subscription doesn't exist in DB."""
        # Arrange
        mock_database.get_user_subscription_info.return_value = {
            'user': {'id': 1, 'telegram_id': 123, 'subscription_id': 999}
        }
        mock_database.get_subscription.return_value = None

        # Act
        is_valid, user, subscription = await validate_extension_data(
            mock_callback, mock_database, safe_answer_callback
        )

        # Assert
        assert is_valid is False
        mock_database.get_subscription.assert_called_once_with(999, include_inactive=True)


# ============================================
# TEST COMPONENT 2: Free Subscription Check
# ============================================

class TestCheckFreeSubscriptionExtension:
    """Tests for check_free_subscription_extension component."""

    @pytest.mark.asyncio
    async def test_blocks_free_subscription(
        self,
        mock_callback,
        mock_database,
        safe_answer_callback,
        sample_user,
        sample_free_subscription,
    ):
        """Test that Free subscription (id=0) is blocked."""
        # Arrange
        mock_database.get_subscriptions.return_value = []
        mock_database.get_available_subscription_actions.return_value = {}

        get_text = Mock(return_value="Choose a subscription")
        Texts = Mock()
        smart_subscriptions_list_keyboard = Mock(return_value=MagicMock())

        # Act
        should_block = await check_free_subscription_extension(
            sample_free_subscription,
            sample_user,
            mock_callback,
            mock_database,
            safe_answer_callback,
            get_text,
            Texts,
            smart_subscriptions_list_keyboard,
        )

        # Assert
        assert should_block is True
        safe_answer_callback.assert_called_once()
        # Verify error message was sent
        args = safe_answer_callback.call_args[0]
        assert "cannot be extended" in args[1] or "нельзя продлить" in args[1]

    @pytest.mark.asyncio
    async def test_allows_paid_subscription(
        self,
        mock_callback,
        mock_database,
        safe_answer_callback,
        sample_user,
        sample_subscription,
    ):
        """Test that paid subscriptions (id > 0) are allowed."""
        # Arrange
        get_text = Mock()
        Texts = Mock()
        smart_subscriptions_list_keyboard = Mock()

        # Act
        should_block = await check_free_subscription_extension(
            sample_subscription,
            sample_user,
            mock_callback,
            mock_database,
            safe_answer_callback,
            get_text,
            Texts,
            smart_subscriptions_list_keyboard,
        )

        # Assert
        assert should_block is False
        safe_answer_callback.assert_not_called()


# ============================================
# TEST COMPONENT 3: Price Calculation
# ============================================

class TestCalculateExtensionPrices:
    """Tests for calculate_extension_prices component."""

    def test_calculate_prices_with_10_percent_discount(self, sample_subscription):
        """Test that 10% renewal discount is applied to all prices."""
        # Act
        prices = calculate_extension_prices(sample_subscription)

        # Assert
        assert prices['stars_price'] == 100
        assert prices['price_usd'] == 10.0
        assert prices['price_ru'] == 800.0

        # 10% discount
        assert prices['discounted_stars'] == 90  # 100 * 0.9
        assert prices['discounted_usd'] == 9.0  # 10.0 * 0.9
        assert prices['discounted_rub'] == 720.0  # 800.0 * 0.9

    def test_calculate_prices_with_zero_rub(self):
        """Test handling of None/0 RUB price."""
        # Arrange
        subscription = {
            'price_xtr': 100,
            'price_en': 10.0,
            'price_ru': None,
        }

        # Act
        prices = calculate_extension_prices(subscription)

        # Assert
        assert prices['price_ru'] == 0.0
        assert prices['discounted_rub'] == 0.0

    def test_calculate_prices_with_string_prices(self):
        """Test that string prices are converted to float."""
        # Arrange
        subscription = {
            'price_xtr': '100',
            'price_en': '10.50',
            'price_ru': '850',
        }

        # Act
        prices = calculate_extension_prices(subscription)

        # Assert
        assert prices['stars_price'] == 100
        assert prices['price_usd'] == 10.50
        assert prices['discounted_usd'] == 9.45  # 10.50 * 0.9

    def test_calculate_prices_rounding(self):
        """Test that prices are rounded to 2 decimal places."""
        # Arrange
        subscription = {
            'price_xtr': 100,
            'price_en': 9.99,  # 9.99 * 0.9 = 8.991
            'price_ru': 799.0,  # 799 * 0.9 = 719.1
        }

        # Act
        prices = calculate_extension_prices(subscription)

        # Assert
        assert prices['discounted_usd'] == 8.99  # Rounded
        assert prices['discounted_rub'] == 719.10  # Rounded

    def test_discount_constant_is_10_percent(self):
        """Verify that RENEWAL_DISCOUNT_PERCENT is 10."""
        assert RENEWAL_DISCOUNT_PERCENT == 10


# ============================================
# TEST COMPONENT 4: Message Formatting (RU)
# ============================================

class TestFormatExtensionMessageRu:
    """Tests for format_extension_message_ru component."""

    def test_format_message_ru_with_full_data(self, sample_subscription, format_limit):
        """Test Russian message formatting with complete subscription data."""
        # Arrange
        prices = {
            'stars_price': 100,
            'price_ru': 800.0,
            'discounted_stars': 90,
            'discounted_rub': 720.0,
        }

        # Act
        message = format_extension_message_ru(sample_subscription, prices, format_limit)

        # Assert
        assert "Премиум" in message  # Subscription name
        assert "90 XTR" in message  # Discounted stars
        assert "100 XTR" in message  # Original stars
        assert "720.0 ₽" in message  # Discounted RUB
        assert "800.0 ₽" in message  # Original RUB
        assert "10%" in message  # Discount percentage
        assert "1,000" in message  # Formatted beats limit
        assert "500" in message  # Formatted loops limit

    def test_format_message_ru_with_unlimited_limits(self, format_limit):
        """Test formatting with unlimited (-1) limits."""
        # Arrange
        subscription = {
            'name_ru': 'Ultimate',
            'description_ru': 'Ultimate plan',
            'beats_limit': -1,
            'loops_limit': -1,
        }
        prices = {
            'stars_price': 200,
            'price_ru': 1600.0,
            'discounted_stars': 180,
            'discounted_rub': 1440.0,
        }

        # Act
        message = format_extension_message_ru(subscription, prices, format_limit)

        # Assert
        assert "Unlimited" in message


# ============================================
# TEST COMPONENT 5: Message Formatting (EN)
# ============================================

class TestFormatExtensionMessageEn:
    """Tests for format_extension_message_en component."""

    def test_format_message_en_with_full_data(self, sample_subscription, format_limit):
        """Test English message formatting with complete subscription data."""
        # Arrange
        prices = {
            'stars_price': 100,
            'price_usd': 10.0,
            'discounted_stars': 90,
            'discounted_usd': 9.0,
        }

        # Act
        message = format_extension_message_en(sample_subscription, prices, format_limit)

        # Assert
        assert "Premium" in message  # Subscription name
        assert "$9.0" in message  # Discounted USD
        assert "$10.0" in message  # Original USD
        assert "90 XTR" in message  # Discounted stars
        assert "100 XTR" in message  # Original stars
        assert "10%" in message  # Discount percentage
        assert "1,000" in message  # Formatted beats limit
        assert "500" in message  # Formatted loops limit


# ============================================
# TEST COMPONENT 6: State Update and Display
# ============================================

class TestUpdateStateAndShowPayment:
    """Tests for update_state_and_show_payment component."""

    @pytest.mark.asyncio
    async def test_state_update_with_extension_data(
        self,
        mock_callback,
        mock_state,
        sample_subscription,
        safe_edit_message,
        safe_answer_callback,
        subscription_payment_keyboard,
    ):
        """Test that state is updated with correct extension data."""
        # Arrange
        prices = {
            'discounted_stars': 90,
            'discounted_usd': 9.0,
        }
        subscription_text = "Test message"
        user = {'lang': 'en'}
        PaymentForm = Mock()

        # Act
        await update_state_and_show_payment(
            mock_callback,
            mock_state,
            sample_subscription,
            prices,
            subscription_text,
            user,
            safe_edit_message,
            safe_answer_callback,
            subscription_payment_keyboard,
            PaymentForm,
        )

        # Assert
        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['is_extension'] is True
        assert state_data['has_discount'] is True
        assert state_data['discount_percent'] == 10
        assert state_data['stars_price'] == 90

    @pytest.mark.asyncio
    async def test_keyboard_with_promocode(
        self,
        mock_callback,
        mock_state,
        sample_subscription,
        safe_edit_message,
        safe_answer_callback,
        subscription_payment_keyboard,
    ):
        """Test that keyboard shows promocode if one is applied."""
        # Arrange
        await mock_state.update_data(promocode='TEST10')
        prices = {'discounted_stars': 90}
        subscription_text = "Test"
        user = {'lang': 'en'}
        PaymentForm = Mock()

        # Act
        await update_state_and_show_payment(
            mock_callback,
            mock_state,
            sample_subscription,
            prices,
            subscription_text,
            user,
            safe_edit_message,
            safe_answer_callback,
            subscription_payment_keyboard,
            PaymentForm,
        )

        # Assert
        subscription_payment_keyboard.assert_called_once_with('en', True)


# ============================================
# TEST MAIN FUNCTION: End-to-End
# ============================================

class TestExtendSubscriptionRefactored:
    """End-to-end tests for extend_subscription_refactored."""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_extension_flow_success(
        self,
        mock_callback,
        mock_state,
        get_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        subscription_payment_keyboard,
    ):
        """Test complete successful subscription extension flow."""
        # Arrange
        get_text = Mock(return_value="Text")
        Texts = Mock()
        smart_subscriptions_list_keyboard = Mock()
        PaymentForm = Mock()

        # Act
        await extend_subscription_refactored(
            mock_callback,
            mock_state,
            get_database,
            safe_answer_callback,
            safe_edit_message,
            format_limit,
            get_text,
            Texts,
            smart_subscriptions_list_keyboard,
            subscription_payment_keyboard,
            PaymentForm,
        )

        # Assert
        state_data = await mock_state.get_data()
        assert state_data['is_extension'] is True
        assert state_data['discount_percent'] == 10
        safe_edit_message.assert_called_once()
        safe_answer_callback.assert_called_once()

    @pytest.mark.asyncio
    async def test_extension_fails_for_invalid_user(
        self,
        mock_callback,
        mock_state,
        mock_database_error,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        subscription_payment_keyboard,
    ):
        """Test that extension fails gracefully for invalid user."""
        # Arrange
        async def _get_database():
            return mock_database_error

        get_text = Mock()
        Texts = Mock()
        smart_subscriptions_list_keyboard = Mock()
        PaymentForm = Mock()

        # Act
        await extend_subscription_refactored(
            mock_callback,
            mock_state,
            _get_database,
            safe_answer_callback,
            safe_edit_message,
            format_limit,
            get_text,
            Texts,
            smart_subscriptions_list_keyboard,
            subscription_payment_keyboard,
            PaymentForm,
        )

        # Assert
        safe_answer_callback.assert_called()
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    async def test_extension_blocks_free_subscription(
        self,
        mock_callback,
        mock_state,
        mock_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        subscription_payment_keyboard,
    ):
        """Test that Free subscription cannot be extended."""
        # Arrange
        mock_database.get_user_subscription_info.return_value = {
            'user': {'id': 1, 'telegram_id': 123, 'subscription_id': 0, 'lang': 'en'}
        }
        mock_database.get_subscription.return_value = {
            'id': 0,
            'name_en': 'Free',
            'price_en': 0.0,
        }

        async def _get_database():
            return mock_database

        get_text = Mock(return_value="Choose")
        Texts = Mock()
        smart_subscriptions_list_keyboard = Mock(return_value=MagicMock())
        PaymentForm = Mock()

        # Act
        await extend_subscription_refactored(
            mock_callback,
            mock_state,
            _get_database,
            safe_answer_callback,
            safe_edit_message,
            format_limit,
            get_text,
            Texts,
            smart_subscriptions_list_keyboard,
            subscription_payment_keyboard,
            PaymentForm,
        )

        # Assert
        # Should be blocked and shown subscription list instead
        safe_answer_callback.assert_called()
        mock_callback.message.edit_text.assert_called()


# ============================================
# EDGE CASES AND ERROR HANDLING
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_calculate_prices_with_invalid_xtr_price(self):
        """Test handling of invalid XTR price."""
        subscription = {
            'price_xtr': 'invalid',
            'price_en': 10.0,
            'price_ru': 800.0,
        }

        prices = calculate_extension_prices(subscription)

        # Should default to 0 for invalid values
        assert prices['stars_price'] == 0
        assert prices['discounted_stars'] == 0

    def test_calculate_prices_with_none_xtr_price(self):
        """Test handling of None XTR price."""
        subscription = {
            'price_xtr': None,
            'price_en': 10.0,
            'price_ru': 800.0,
        }

        prices = calculate_extension_prices(subscription)

        assert prices['stars_price'] == 0
        assert prices['discounted_stars'] == 0

    @pytest.mark.asyncio
    async def test_russian_user_gets_russian_message(
        self,
        mock_callback,
        mock_state,
        get_database,
        mock_database,
        safe_answer_callback,
        safe_edit_message,
        format_limit,
        subscription_payment_keyboard,
    ):
        """Test that Russian users get messages in Russian."""
        # Arrange
        mock_database.get_user_subscription_info.return_value = {
            'user': {'id': 1, 'telegram_id': 123, 'subscription_id': 1, 'lang': 'ru'}
        }

        get_text = Mock()
        Texts = Mock()
        smart_subscriptions_list_keyboard = Mock()
        PaymentForm = Mock()

        # Act
        await extend_subscription_refactored(
            mock_callback,
            mock_state,
            get_database,
            safe_answer_callback,
            safe_edit_message,
            format_limit,
            get_text,
            Texts,
            smart_subscriptions_list_keyboard,
            subscription_payment_keyboard,
            PaymentForm,
        )

        # Assert
        # Check that Russian text was used
        call_args = safe_edit_message.call_args
        message_text = call_args[0][1]
        # Russian messages contain Cyrillic characters
        assert any(ord(c) >= 0x0400 and ord(c) <= 0x04FF for c in message_text)
