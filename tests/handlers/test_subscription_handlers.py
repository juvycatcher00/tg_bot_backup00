"""
Comprehensive tests for subscription_handlers_refactored module.

This module tests all 3 components of the subscription handlers.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.subscription_handlers_refactored import (
    show_subscription_payment_selection,
    format_subscription_text,
    handle_back_to_subscription_list
)


# ============================================
# COMPONENT 1: PAYMENT SELECTION DISPLAY
# ============================================

class TestShowSubscriptionPaymentSelection:
    """Tests for payment selection display"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_payment_success(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription, format_limit
    ):
        """Test successful payment selection display"""
        await mock_state.update_data(
            subscription_id=1,
            has_discount=False
        )
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        PaymentForm = MagicMock()

        await show_subscription_payment_selection(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            PaymentForm=PaymentForm,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit
        )

        # Verify message was edited
        safe_edit_message.assert_called_once()
        # Verify state was set
        mock_state.set_state.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_payment_user_not_found(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test payment display when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        PaymentForm = MagicMock()

        await show_subscription_payment_selection(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            PaymentForm=PaymentForm,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit
        )

        # Verify error message
        safe_answer_callback.assert_called_with(
            mock_callback, "❌ User not found!"
        )
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_payment_no_subscription_in_state(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test payment display when subscription not in state"""
        # Clear subscription_id from state
        state_data = await mock_state.get_data()
        if 'subscription_id' in state_data:
            del state_data['subscription_id']

        PaymentForm = MagicMock()

        await show_subscription_payment_selection(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            PaymentForm=PaymentForm,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit
        )

        # Verify error message
        safe_answer_callback.assert_called_with(
            mock_callback, "❌ Subscription not selected!"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_payment_subscription_not_found(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test payment display when subscription not found in database"""
        await mock_state.update_data(subscription_id=999)
        mock_database.get_subscription = AsyncMock(return_value=None)

        PaymentForm = MagicMock()

        await show_subscription_payment_selection(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            PaymentForm=PaymentForm,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit
        )

        # Verify error message
        safe_answer_callback.assert_called_with(
            mock_callback, "❌ Subscription not found!"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_payment_with_discount(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription, format_limit
    ):
        """Test payment display with discount in state"""
        await mock_state.update_data(
            subscription_id=1,
            has_discount=True,
            discount_percent=15
        )
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        PaymentForm = MagicMock()

        await show_subscription_payment_selection(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            PaymentForm=PaymentForm,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit
        )

        # Verify message contains discount info
        call_args = safe_edit_message.call_args[0]
        message_text = call_args[1]
        assert 'скидка 15%' in message_text or '15% off' in message_text


# ============================================
# COMPONENT 2: SUBSCRIPTION TEXT FORMATTING
# ============================================

class TestFormatSubscriptionText:
    """Tests for subscription text formatting"""

    @pytest.mark.unit
    def test_format_text_ru_no_discount(self, sample_subscription, format_limit):
        """Test Russian formatting without discount"""
        text = format_subscription_text(
            subscription=sample_subscription,
            lang='ru',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert 'Подписка: Premium' in text
        assert '100 ₽' in text
        assert '100 XTR' in text
        assert 'скидка' not in text

    @pytest.mark.unit
    def test_format_text_ru_with_discount(self, sample_subscription, format_limit):
        """Test Russian formatting with discount"""
        text = format_subscription_text(
            subscription=sample_subscription,
            lang='ru',
            has_discount=True,
            discount_percent=20,
            format_limit=format_limit
        )

        assert 'Подписка: Premium' in text
        assert 'скидка 20%' in text
        assert '80.0 ₽' in text  # 100 * 0.8
        assert '80 XTR' in text  # 100 * 0.8

    @pytest.mark.unit
    def test_format_text_en_no_discount(self, sample_subscription, format_limit):
        """Test English formatting without discount"""
        text = format_subscription_text(
            subscription=sample_subscription,
            lang='en',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert 'Subscription: Premium' in text
        assert '$10.0' in text
        assert '100 XTR' in text
        assert 'off' not in text

    @pytest.mark.unit
    def test_format_text_en_with_discount(self, sample_subscription, format_limit):
        """Test English formatting with discount"""
        text = format_subscription_text(
            subscription=sample_subscription,
            lang='en',
            has_discount=True,
            discount_percent=10,
            format_limit=format_limit
        )

        assert 'Subscription: Premium' in text
        assert '10% off' in text
        assert '$9.0' in text  # 10 * 0.9
        assert '90 XTR' in text  # 100 * 0.9

    @pytest.mark.unit
    def test_format_text_includes_limits(self, sample_subscription, format_limit):
        """Test text includes beats and loops limits"""
        text = format_subscription_text(
            subscription=sample_subscription,
            lang='en',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        # Verify format_limit was called
        assert 'beats' in text
        assert 'loops' in text

    @pytest.mark.unit
    def test_format_text_includes_description(self, format_limit):
        """Test text includes subscription description"""
        subscription = {
            'name_en': 'Pro',
            'price_xtr': 50,
            'price_ru': 50.0,
            'price_en': 5.0,
            'beats_limit': 50,
            'loops_limit': 25,
            'description_en': 'Professional plan'
        }

        text = format_subscription_text(
            subscription=subscription,
            lang='en',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert 'Professional plan' in text

    @pytest.mark.unit
    def test_format_text_handles_string_price(self, format_limit):
        """Test formatting handles string prices"""
        subscription = {
            'name_en': 'Test',
            'price_xtr': 100,
            'price_ru': 100.0,
            'price_en': '$15.99',  # String price
            'beats_limit': 100,
            'loops_limit': 50,
            'description_en': 'Test'
        }

        text = format_subscription_text(
            subscription=subscription,
            lang='en',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert '$15.99' in text

    @pytest.mark.unit
    def test_format_text_price_calculation_accuracy(self, format_limit):
        """Test price calculations are accurate"""
        subscription = {
            'name_en': 'Test',
            'price_xtr': 100,
            'price_ru': 100.0,
            'price_en': 10.0,
            'beats_limit': 100,
            'loops_limit': 50,
            'description_en': 'Test'
        }

        text = format_subscription_text(
            subscription=subscription,
            lang='en',
            has_discount=True,
            discount_percent=15,
            format_limit=format_limit
        )

        # 10 * 0.85 = 8.5
        assert '$8.5' in text
        # 100 * 0.85 = 85
        assert '85 XTR' in text


# ============================================
# COMPONENT 3: BACK TO SUBSCRIPTION LIST
# ============================================

class TestHandleBackToSubscriptionList:
    """Tests for back to subscription list handler"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_with_active_subscription(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list when user has active subscription"""
        # Setup active subscription
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': True,
            'subscription': {
                'id': 2,
                'name_en': 'Premium',
                'name_ru': 'Премиум'
            }
        })
        mock_database.get_subscription_level = Mock(return_value=2)
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[])

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            keyboard_variant="smart"
        )

        # Verify state was cleared
        mock_state.clear.assert_called_once()

        # Verify message was edited
        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        message_text = call_args[1]
        assert 'Premium' in message_text

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_no_active_subscription(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list when user has no active subscription"""
        # Setup no active subscription
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': False,
            'subscription': None
        })
        mock_database.get_subscriptions = AsyncMock(return_value=[
            {'id': 1, 'name_en': 'Free'},
            {'id': 2, 'name_en': 'Premium'}
        ])
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[])

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message
        )

        # Verify subscriptions list was shown
        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        message_text = call_args[1]
        assert 'Choose a subscription' in message_text or 'Выберите подписку' in message_text

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_user_not_found(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message
        )

        # Verify error message
        safe_edit_message.assert_called_once_with(
            mock_callback.message, "❌ Пользователь не найден!", None
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_free_subscription_with_referral(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list for free subscription with referral discount"""
        # Setup free subscription with referral
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {
                'id': 1,
                'telegram_id': 123,
                'lang': 'en',
                'referred_by_user_id': 999,
                'used_referral_discount': False
            },
            'is_active': True,
            'subscription': {'id': 1, 'name_en': 'Free', 'name_ru': 'Бесплатная'}
        })
        mock_database.get_subscription_level = Mock(return_value=1)
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[
            {'id': 2, 'discount': 0.0}
        ])

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            logger=MagicMock()
        )

        # Verify message was shown
        safe_edit_message.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_keyboard_variant_with_extend(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list with 'with_extend' keyboard variant"""
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': True,
            'subscription': {'id': 2, 'name_en': 'Premium'}
        })
        mock_database.get_subscription_level = Mock(return_value=2)
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[])

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            keyboard_variant="with_extend"
        )

        # Verify message was edited
        safe_edit_message.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_keyboard_variant_list(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list with 'list' keyboard variant"""
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': True,
            'subscription': {'id': 2, 'name_en': 'Premium'}
        })
        mock_database.get_subscription_level = Mock(return_value=2)
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[])
        mock_database.get_subscriptions = AsyncMock(return_value=[])

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            keyboard_variant="list"
        )

        # Verify message was edited
        safe_edit_message.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_invalid_subscription_type(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list when subscription is not a dict"""
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': True,
            'subscription': 'invalid_string'  # Invalid type
        })

        logger = MagicMock()

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            logger=logger
        )

        # Verify error was logged
        logger.error.assert_called_once()

        # Verify error message shown
        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        assert 'Ошибка подписки' in call_args[1]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_uses_get_text_when_provided(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test back to list uses get_text when provided"""
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': False
        })
        mock_database.get_subscriptions = AsyncMock(return_value=[])
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[])

        mock_get_text = Mock(return_value="Custom text from Texts")
        mock_texts = MagicMock()

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            get_text=mock_get_text,
            Texts=mock_texts
        )

        # Verify get_text was called
        mock_get_text.assert_called_once()


# ============================================
# INTEGRATION TESTS
# ============================================

class TestIntegration:
    """Integration tests for subscription handlers"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_payment_selection_flow(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, sample_subscription, format_limit
    ):
        """Test complete payment selection flow"""
        await mock_state.update_data(
            subscription_id=1,
            has_discount=True,
            discount_percent=10
        )
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        PaymentForm = MagicMock()

        await show_subscription_payment_selection(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            PaymentForm=PaymentForm,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit
        )

        # Verify flow completed
        safe_edit_message.assert_called_once()
        mock_state.set_state.assert_called_once_with(PaymentForm.payment_method)
        safe_answer_callback.assert_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_back_to_list_flow_with_free_subscription(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test complete back to list flow for free subscription user"""
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {
                'id': 1,
                'telegram_id': 123,
                'lang': 'ru',
                'referred_by_user_id': 999,
                'used_referral_discount': False
            },
            'is_active': True,
            'subscription': {'id': 1, 'name_ru': 'Бесплатная'}
        })
        mock_database.get_subscription_level = Mock(return_value=1)
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[
            {'id': 2, 'discount': 0.0}
        ])

        logger = MagicMock()

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            logger=logger,
            keyboard_variant="smart"
        )

        # Verify state was cleared
        mock_state.clear.assert_called_once()

        # Verify message was shown
        safe_edit_message.assert_called_once()

        # Verify referral discount was logged
        logger.info.assert_called()


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_format_text_with_zero_price(self, format_limit):
        """Test formatting with zero price"""
        subscription = {
            'name_en': 'Free',
            'price_xtr': 0,
            'price_ru': 0.0,
            'price_en': 0.0,
            'beats_limit': 10,
            'loops_limit': 5,
            'description_en': 'Free plan'
        }

        text = format_subscription_text(
            subscription=subscription,
            lang='en',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert '$0.0' in text
        assert '0 XTR' in text

    @pytest.mark.unit
    def test_format_text_with_100_percent_discount(self, format_limit):
        """Test formatting with 100% discount"""
        subscription = {
            'name_en': 'Test',
            'price_xtr': 100,
            'price_ru': 100.0,
            'price_en': 10.0,
            'beats_limit': 100,
            'loops_limit': 50,
            'description_en': 'Test'
        }

        text = format_subscription_text(
            subscription=subscription,
            lang='en',
            has_discount=True,
            discount_percent=100,
            format_limit=format_limit
        )

        assert '$0.0' in text
        assert '0 XTR' in text

    @pytest.mark.unit
    def test_format_text_missing_optional_fields(self, format_limit):
        """Test formatting with missing optional fields"""
        subscription = {
            'name_en': 'Basic',
            'price_xtr': 50,
            'price_ru': 50.0,
            'price_en': 5.0,
            'beats_limit': 50,
            'loops_limit': 25
            # Missing description
        }

        # Should not crash
        text = format_subscription_text(
            subscription=subscription,
            lang='en',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert 'Basic' in text

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_back_to_list_force_refresh(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message
    ):
        """Test that back to list uses force_refresh"""
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'en'},
            'is_active': False
        })
        mock_database.get_subscriptions = AsyncMock(return_value=[])
        mock_database.get_available_subscription_actions = AsyncMock(return_value=[])

        await handle_back_to_subscription_list(
            callback=mock_callback,
            state=mock_state,
            db=mock_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message
        )

        # Verify force_refresh was used
        mock_database.get_user_subscription_info.assert_called_with(
            123456789, force_refresh=True
        )

    @pytest.mark.unit
    def test_format_text_ru_language_specific_fields(self, format_limit):
        """Test Russian formatting uses correct language fields"""
        subscription = {
            'name_ru': 'Премиум',
            'name_en': 'Premium',
            'description_ru': 'Русское описание',
            'description_en': 'English description',
            'price_xtr': 100,
            'price_ru': 100.0,
            'price_en': 10.0,
            'beats_limit': 100,
            'loops_limit': 50
        }

        text = format_subscription_text(
            subscription=subscription,
            lang='ru',
            has_discount=False,
            discount_percent=0,
            format_limit=format_limit
        )

        assert 'Премиум' in text
        assert 'Русское описание' in text
        assert 'Premium' not in text
        assert 'English description' not in text
