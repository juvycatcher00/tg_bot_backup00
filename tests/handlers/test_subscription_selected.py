"""
Comprehensive tests for subscription_selected_refactored module.

This module tests all 6 components of the subscription selection flow,
including validation, permission checks, free subscription handling, and payment display.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from typing import Dict, Any, Optional

from src.handlers.subscription_selected_refactored import (
    validate_subscription_selection,
    check_subscription_change_permission,
    store_subscription_state,
    handle_free_subscription,
    activate_free_subscription,
    show_activation_success,
    prepare_subscription_display_info,
    show_payment_options,
    format_subscription_payment_message,
    subscription_selected_refactored
)


# ============================================
# COMPONENT 1: VALIDATION
# ============================================

class TestValidateSubscriptionSelection:
    """Tests for subscription selection validation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_callback, mock_database, safe_answer_callback):
        """Test successful validation"""
        mock_callback.data = "select_1"

        result = await validate_subscription_selection(
            mock_callback, mock_database, safe_answer_callback
        )

        assert result['valid'] is True
        assert result['subscription_id'] == 1
        assert result['user_info'] is not None
        assert result['subscription'] is not None
        safe_answer_callback.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_invalid_callback_data(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails with invalid callback data"""
        mock_callback.data = "invalid_data"

        result = await validate_subscription_selection(
            mock_callback, mock_database, safe_answer_callback
        )

        assert result['valid'] is False
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Неверный формат данных"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails when user not found"""
        mock_callback.data = "select_1"
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        result = await validate_subscription_selection(
            mock_callback, mock_database, safe_answer_callback
        )

        assert result['valid'] is False
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Пользователь не найден!"
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found(
        self, mock_callback, mock_database, safe_answer_callback
    ):
        """Test validation fails when subscription not found"""
        mock_callback.data = "select_999"
        mock_database.get_subscription = AsyncMock(return_value=None)

        result = await validate_subscription_selection(
            mock_callback, mock_database, safe_answer_callback
        )

        assert result['valid'] is False
        safe_answer_callback.assert_called_once_with(
            mock_callback, "❌ Подписка не найдена!"
        )


# ============================================
# COMPONENT 2: PERMISSION CHECK
# ============================================

class TestCheckSubscriptionChangePermission:
    """Tests for subscription change permission checks"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_permission_allowed(self, mock_database):
        """Test permission check when change is allowed"""
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        mock_database.can_change_subscription = AsyncMock(
            return_value=(True, "", {'has_discount': False})
        )

        async def mock_get_database():
            return mock_database

        safe_answer = AsyncMock()

        result = await check_subscription_change_permission(
            1, 1, user_info, mock_get_database, safe_answer
        )

        assert result['allowed'] is True
        assert 'discount_info' in result
        safe_answer.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_permission_denied(self, mock_database):
        """Test permission check when change is denied"""
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        mock_database.can_change_subscription = AsyncMock(
            return_value=(False, "Cannot downgrade", None)
        )

        async def mock_get_database():
            return mock_database

        safe_answer = AsyncMock()

        result = await check_subscription_change_permission(
            1, 1, user_info, mock_get_database, safe_answer
        )

        assert result['allowed'] is False
        safe_answer.assert_called_once_with(None, "Cannot downgrade")

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_check_permission_with_discount(self, mock_database):
        """Test permission check returns discount info"""
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        discount_info = {'has_discount': True, 'discount_percent': 15}
        mock_database.can_change_subscription = AsyncMock(
            return_value=(True, "", discount_info)
        )

        async def mock_get_database():
            return mock_database

        safe_answer = AsyncMock()

        result = await check_subscription_change_permission(
            1, 1, user_info, mock_get_database, safe_answer
        )

        assert result['allowed'] is True
        assert result['discount_info'] == discount_info


# ============================================
# COMPONENT 3: STATE MANAGEMENT
# ============================================

class TestStoreSubscriptionState:
    """Tests for storing subscription state"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_store_without_discount(self, mock_state):
        """Test storing state without discount"""
        discount_info = {'has_discount': False}

        await store_subscription_state(mock_state, 1, discount_info)

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['has_discount'] is False
        assert state_data['discount_percent'] == 0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_store_with_discount(self, mock_state):
        """Test storing state with discount"""
        discount_info = {'has_discount': True, 'discount_percent': 20}

        await store_subscription_state(mock_state, 2, discount_info)

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 2
        assert state_data['has_discount'] is True
        assert state_data['discount_percent'] == 20

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_store_preserves_other_data(self, mock_state):
        """Test storing state preserves other data"""
        await mock_state.update_data(payment_method='stars')

        discount_info = {'has_discount': False}
        await store_subscription_state(mock_state, 1, discount_info)

        state_data = await mock_state.get_data()
        assert state_data['payment_method'] == 'stars'
        assert state_data['subscription_id'] == 1


# ============================================
# COMPONENT 4: FREE SUBSCRIPTION HANDLER
# ============================================

class TestHandleFreeSubscription:
    """Tests for free subscription handling"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_handle_paid_subscription_returns_false(
        self, sample_subscription, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test non-free subscription returns False"""
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        discount_info = {}
        log_action = AsyncMock()

        async def mock_get_database():
            return mock_database

        # Subscription has price, so not free
        result = await handle_free_subscription(
            sample_subscription, 1, user_info, mock_callback, mock_state,
            mock_get_database, safe_answer_callback, safe_edit_message,
            format_limit, log_action, discount_info
        )

        assert result is False

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_handle_free_subscription_activates(
        self, sample_free_subscription, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test free subscription is activated"""
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        discount_info = {}
        log_action = AsyncMock()

        mock_database.assign_subscription = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        with patch('src.handlers.subscription_selected_refactored.cache_service'):
            result = await handle_free_subscription(
                sample_free_subscription, 0, user_info, mock_callback, mock_state,
                mock_get_database, safe_answer_callback, safe_edit_message,
                format_limit, log_action, discount_info
            )

        assert result is True
        mock_database.assign_subscription.assert_called_once_with(1, 0)
        safe_edit_message.assert_called_once()
        log_action.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_handle_free_subscription_with_discount(
        self, sample_free_subscription, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test free subscription with discount applied"""
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        discount_info = {'has_discount': True, 'discount_percent': 100}
        log_action = AsyncMock()

        mock_database.assign_subscription = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        with patch('src.handlers.subscription_selected_refactored.cache_service'):
            result = await handle_free_subscription(
                sample_free_subscription, 0, user_info, mock_callback, mock_state,
                mock_get_database, safe_answer_callback, safe_edit_message,
                format_limit, log_action, discount_info
            )

        assert result is True
        # Verify log includes discount info
        log_action.assert_called_once()
        log_call = log_action.call_args
        assert log_call[0][1] == "free_subscription_with_discount_activated"

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_activate_free_subscription_success(self, mock_database, format_limit):
        """Test successful free subscription activation"""
        mock_database.assign_subscription = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        with patch('src.handlers.subscription_selected_refactored.cache_service') as cache_mock:
            cache_mock.invalidate_user_data = AsyncMock()

            success = await activate_free_subscription(
                1, 0, {}, 'ru', mock_get_database, format_limit, 0
            )

        assert success is True
        mock_database.assign_subscription.assert_called_once_with(1, 0)
        cache_mock.invalidate_user_data.assert_called_once_with(1)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_activation_success_russian(
        self, mock_callback, sample_subscription, safe_edit_message, format_limit
    ):
        """Test activation success message in Russian"""
        with patch('src.handlers.subscription_selected_refactored.main_menu_button_only') as menu_mock:
            menu_mock.return_value = MagicMock()

            await show_activation_success(
                mock_callback, sample_subscription, 'ru',
                safe_edit_message, format_limit, 0
            )

        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        assert 'успешно активирована' in call_args[1]

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_activation_success_english(
        self, mock_callback, sample_subscription, safe_edit_message, format_limit
    ):
        """Test activation success message in English"""
        with patch('src.handlers.subscription_selected_refactored.main_menu_button_only') as menu_mock:
            menu_mock.return_value = MagicMock()

            await show_activation_success(
                mock_callback, sample_subscription, 'en',
                safe_edit_message, format_limit, 0
            )

        safe_edit_message.assert_called_once()
        call_args = safe_edit_message.call_args[0]
        assert 'successfully activated' in call_args[1]


# ============================================
# COMPONENT 5: DISPLAY PREPARATION
# ============================================

class TestPrepareSubscriptionDisplayInfo:
    """Tests for subscription display preparation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_prepare_without_discount(
        self, sample_subscription, format_limit
    ):
        """Test preparing display info without discount"""
        user_info = {'user': {'lang': 'ru'}}
        discount_info = {}

        display_data = await prepare_subscription_display_info(
            sample_subscription, user_info, discount_info, format_limit
        )

        assert display_data['subscription_id'] == 1
        assert display_data['name'] == 'Премиум'
        assert display_data['lang'] == 'ru'
        assert 'has_discount' not in display_data

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_prepare_with_discount(
        self, sample_subscription, format_limit
    ):
        """Test preparing display info with discount"""
        user_info = {'user': {'lang': 'en'}}
        discount_info = {'has_discount': True, 'discount_percent': 10}

        display_data = await prepare_subscription_display_info(
            sample_subscription, user_info, discount_info, format_limit
        )

        assert display_data['has_discount'] is True
        assert display_data['discount_percent'] == 10
        assert display_data['discounted_xtr'] == 90  # 100 * 0.9
        assert display_data['discounted_ru'] == 720.0  # 800 * 0.9

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_prepare_english_language(
        self, sample_subscription, format_limit
    ):
        """Test display preparation for English language"""
        user_info = {'user': {'lang': 'en'}}
        discount_info = {}

        display_data = await prepare_subscription_display_info(
            sample_subscription, user_info, discount_info, format_limit
        )

        assert display_data['name'] == 'Premium'
        assert display_data['lang'] == 'en'


# ============================================
# COMPONENT 6: PAYMENT OPTIONS DISPLAY
# ============================================

class TestShowPaymentOptions:
    """Tests for payment options display"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_payment_options(
        self, mock_callback, mock_state, safe_edit_message
    ):
        """Test showing payment options"""
        display_data = {
            'subscription_id': 1,
            'name': 'Premium',
            'lang': 'ru',
            'price_xtr': 100,
            'price_ru': 800.0,
            'beats_display': '1,000',
            'loops_display': '500',
            'description': 'Premium subscription'
        }
        user_info = {'user': {'lang': 'ru'}}

        with patch('src.handlers.subscription_selected_refactored.subscription_payment_keyboard') as keyboard_mock:
            with patch('src.handlers.subscription_selected_refactored.PaymentForm') as form_mock:
                keyboard_mock.return_value = MagicMock()

                await show_payment_options(
                    mock_callback, mock_state, display_data, user_info, safe_edit_message
                )

        safe_edit_message.assert_called_once()
        mock_callback.answer.assert_called_once()
        mock_state.set_state.assert_called_once()

    @pytest.mark.unit
    def test_format_payment_message_ru_no_discount(self):
        """Test formatting Russian payment message without discount"""
        display_data = {
            'name': 'Премиум',
            'price_ru': 800.0,
            'price_xtr': 100,
            'beats_display': '1,000',
            'loops_display': '500',
            'description': 'Premium subscription',
            'lang': 'ru'
        }

        message = format_subscription_payment_message(display_data)

        assert 'Премиум' in message
        assert '800.0 ₽' in message
        assert '100 XTR' in message
        assert '1,000' in message
        assert 'скидка' not in message

    @pytest.mark.unit
    def test_format_payment_message_ru_with_discount(self):
        """Test formatting Russian payment message with discount"""
        display_data = {
            'name': 'Премиум',
            'price_ru': 800.0,
            'price_xtr': 100,
            'discounted_ru': 720.0,
            'discounted_xtr': 90,
            'discount_percent': 10,
            'has_discount': True,
            'beats_display': '1,000',
            'loops_display': '500',
            'description': 'Premium',
            'lang': 'ru'
        }

        message = format_subscription_payment_message(display_data)

        assert 'скидка 10%' in message
        assert '720.0 ₽' in message
        assert '90 XTR' in message

    @pytest.mark.unit
    def test_format_payment_message_en_with_discount(self):
        """Test formatting English payment message with discount"""
        display_data = {
            'name': 'Premium',
            'discounted_usd': 9.0,
            'discounted_xtr': 90,
            'discount_percent': 10,
            'has_discount': True,
            'beats_display': '1,000',
            'loops_display': '500',
            'description': 'Premium subscription',
            'lang': 'en'
        }

        message = format_subscription_payment_message(display_data)

        assert '10% off' in message
        assert '$9.0' in message
        assert '90 XTR' in message


# ============================================
# INTEGRATION TESTS
# ============================================

class TestSubscriptionSelectedRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_selection_flow_paid_subscription(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test complete subscription selection flow for paid subscription"""
        mock_callback.data = "select_1"

        mock_database.can_change_subscription = AsyncMock(
            return_value=(True, "", {'has_discount': False})
        )

        async def mock_get_database():
            return mock_database

        log_action = AsyncMock()

        with patch('src.handlers.subscription_selected_refactored.subscription_payment_keyboard'):
            with patch('src.handlers.subscription_selected_refactored.PaymentForm'):
                await subscription_selected_refactored(
                    callback=mock_callback,
                    state=mock_state,
                    get_database=mock_get_database,
                    safe_answer_callback=safe_answer_callback,
                    safe_edit_message=safe_edit_message,
                    format_limit=format_limit,
                    log_user_action=log_action
                )

        # Verify state was updated
        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1

        # Verify payment options were shown
        safe_edit_message.assert_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_selection_flow_free_subscription(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit,
        sample_free_subscription
    ):
        """Test complete flow for free subscription auto-activation"""
        mock_callback.data = "select_0"

        mock_database.get_subscription = AsyncMock(return_value=sample_free_subscription)
        mock_database.can_change_subscription = AsyncMock(
            return_value=(True, "", {})
        )
        mock_database.assign_subscription = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        log_action = AsyncMock()

        with patch('src.handlers.subscription_selected_refactored.cache_service'):
            with patch('src.handlers.subscription_selected_refactored.main_menu_button_only'):
                await subscription_selected_refactored(
                    callback=mock_callback,
                    state=mock_state,
                    get_database=mock_get_database,
                    safe_answer_callback=safe_answer_callback,
                    safe_edit_message=safe_edit_message,
                    format_limit=format_limit,
                    log_user_action=log_action
                )

        # Verify subscription was activated
        mock_database.assign_subscription.assert_called_once()

        # Verify log was written
        log_action.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_selection_fails_on_invalid_data(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test selection flow stops on invalid callback data"""
        mock_callback.data = "invalid_format"

        async def mock_get_database():
            return mock_database

        log_action = AsyncMock()

        await subscription_selected_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit,
            log_user_action=log_action
        )

        # Verify error was shown
        safe_answer_callback.assert_called_with(
            mock_callback, "❌ Неверный формат данных"
        )

        # Payment should not be shown
        safe_edit_message.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_selection_blocked_by_permission(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test selection flow stops when permission denied"""
        mock_callback.data = "select_1"

        mock_database.can_change_subscription = AsyncMock(
            return_value=(False, "Cannot downgrade to this plan", None)
        )

        async def mock_get_database():
            return mock_database

        log_action = AsyncMock()

        await subscription_selected_refactored(
            callback=mock_callback,
            state=mock_state,
            get_database=mock_get_database,
            safe_answer_callback=safe_answer_callback,
            safe_edit_message=safe_edit_message,
            format_limit=format_limit,
            log_user_action=log_action
        )

        # Verify blocking message was shown
        safe_answer_callback.assert_called_with(None, "Cannot downgrade to this plan")


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_discounted_subscription_becomes_free(
        self, mock_callback, mock_state, mock_database,
        safe_answer_callback, safe_edit_message, format_limit
    ):
        """Test paid subscription becomes free with 100% discount"""
        subscription = {
            'id': 1,
            'name_ru': 'Premium',
            'name_en': 'Premium',
            'price_xtr': 100,
            'beats_limit': 1000,
            'loops_limit': 500
        }
        user_info = {'user': {'id': 1, 'lang': 'ru'}}
        discount_info = {'has_discount': True, 'discount_percent': 100}
        log_action = AsyncMock()

        mock_database.assign_subscription = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        with patch('src.handlers.subscription_selected_refactored.cache_service'):
            with patch('src.handlers.subscription_selected_refactored.main_menu_button_only'):
                result = await handle_free_subscription(
                    subscription, 1, user_info, mock_callback, mock_state,
                    mock_get_database, safe_answer_callback, safe_edit_message,
                    format_limit, log_action, discount_info
                )

        assert result is True  # Should be treated as free
        mock_database.assign_subscription.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_handle_database_error_during_activation(
        self, mock_callback, mock_state, mock_database, format_limit
    ):
        """Test handling database error during activation"""
        mock_database.assign_subscription = AsyncMock(return_value=False)

        async def mock_get_database():
            return mock_database

        with patch('src.handlers.subscription_selected_refactored.cache_service'):
            success = await activate_free_subscription(
                1, 0, {}, 'ru', mock_get_database, format_limit, 0
            )

        assert success is False

    @pytest.mark.unit
    def test_format_message_missing_optional_fields(self):
        """Test formatting handles missing optional fields"""
        display_data = {
            'name': 'Basic',
            'lang': 'ru',
            'beats_display': '10',
            'loops_display': '5',
            'description': 'Basic plan'
            # Missing price fields
        }

        # Should not raise exception
        message = format_subscription_payment_message(display_data)
        assert 'Basic' in message
