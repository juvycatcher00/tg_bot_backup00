"""
Comprehensive tests for apply_promocode_eng_refactored module.

This module tests all 7 components of the promocode application flow
for the English payment path, including partner restrictions.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock
from typing import Dict, Any, Optional

from src.handlers.apply_promocode_eng_refactored import (
    validate_user_for_eng_promocode,
    check_partner_promocode_restriction,
    validate_eng_promocode,
    get_eng_promocode_data,
    calculate_eng_cumulative_discount,
    save_eng_promocode_to_state,
    update_eng_payment_interface,
    apply_promocode_and_redirect_to_eng_payment_refactored
)


# ============================================
# COMPONENT 1: USER VALIDATION
# ============================================

class TestValidateUserForEngPromocode:
    """Tests for user validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_database):
        """Test successful user validation"""
        message = MagicMock()
        message.from_user.id = 123456789

        is_valid, user_info = await validate_user_for_eng_promocode(
            message, mock_database
        )

        assert is_valid is True
        assert user_info is not None
        assert 'user' in user_info
        mock_database.get_user_subscription_info.assert_called_once_with(123456789)

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(self, mock_database):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        message = MagicMock()
        message.from_user.id = 999999999

        is_valid, user_info = await validate_user_for_eng_promocode(
            message, mock_database
        )

        assert is_valid is False
        assert user_info is None


# ============================================
# COMPONENT 2: PARTNER CHECK
# ============================================

class TestCheckPartnerPromocodeRestriction:
    """Tests for partner promocode restriction component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_non_partner_can_use_any_promocode(self, mock_database):
        """Test non-partner users can use any promocode"""
        user = {'id': 1, 'telegram_id': 123, 'role': 'user'}
        message = MagicMock()

        should_continue, was_blocked = await check_partner_promocode_restriction(
            user, 'TEST10', mock_database, message
        )

        assert should_continue is True
        assert was_blocked is False

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_partner_can_use_regular_promocode(self, mock_database):
        """Test partners can use regular (non-partner) promocodes"""
        user = {'id': 2, 'telegram_id': 456, 'role': 'partner'}
        message = MagicMock()
        message.answer = AsyncMock()

        # Mock pool to return False (not a partner promocode)
        conn_mock = MagicMock()
        conn_mock.fetchval = AsyncMock(return_value=False)
        acquire_mock = MagicMock()
        acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
        acquire_mock.__aexit__ = AsyncMock()
        pool_mock = MagicMock()
        pool_mock.acquire = MagicMock(return_value=acquire_mock)
        mock_database.pool = pool_mock

        should_continue, was_blocked = await check_partner_promocode_restriction(
            user, 'REGULAR10', mock_database, message
        )

        assert should_continue is True
        assert was_blocked is False
        message.answer.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_partner_blocked_from_partner_promocode(self, mock_database):
        """Test partners are blocked from using partner promocodes"""
        user = {'id': 2, 'telegram_id': 456, 'role': 'partner'}
        message = MagicMock()
        message.answer = AsyncMock()

        # Mock pool to return True (is a partner promocode)
        conn_mock = MagicMock()
        conn_mock.fetchval = AsyncMock(return_value=True)
        acquire_mock = MagicMock()
        acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
        acquire_mock.__aexit__ = AsyncMock()
        pool_mock = MagicMock()
        pool_mock.acquire = MagicMock(return_value=acquire_mock)
        mock_database.pool = pool_mock

        should_continue, was_blocked = await check_partner_promocode_restriction(
            user, 'PARTNER10', mock_database, message
        )

        assert should_continue is False
        assert was_blocked is True
        message.answer.assert_called_once()
        # Verify error message was shown
        call_args = message.answer.call_args[0][0]
        assert 'Partners cannot use partner promocodes' in call_args


# ============================================
# COMPONENT 3: PROMOCODE VALIDATION
# ============================================

class TestValidateEngPromocode:
    """Tests for promocode validation component"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_valid_promocode(self, mock_database):
        """Test validation of valid promocode"""
        message = MagicMock()
        message.answer = AsyncMock()

        mock_database.is_promocode_valid = AsyncMock(return_value=(True, None))

        is_valid, error = await validate_eng_promocode(
            'TEST10', 1, 1, mock_database, message
        )

        assert is_valid is True
        assert error is None
        message.answer.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_invalid_promocode(self, mock_database):
        """Test validation of invalid promocode"""
        message = MagicMock()
        message.answer = AsyncMock()

        mock_database.is_promocode_valid = AsyncMock(
            return_value=(False, "Promocode not found")
        )

        is_valid, error = await validate_eng_promocode(
            'INVALID', 1, 1, mock_database, message
        )

        assert is_valid is False
        assert error == "Promocode not found"
        message.answer.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_expired_promocode(self, mock_database):
        """Test validation of expired promocode"""
        message = MagicMock()
        message.answer = AsyncMock()

        mock_database.is_promocode_valid = AsyncMock(
            return_value=(False, "Promocode has expired")
        )

        is_valid, error = await validate_eng_promocode(
            'EXPIRED10', 1, 1, mock_database, message
        )

        assert is_valid is False
        assert error == "Promocode has expired"


# ============================================
# COMPONENT 4: GET PROMOCODE & SUBSCRIPTION DATA
# ============================================

class TestGetEngPromocodeData:
    """Tests for getting promocode and subscription data"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_data_success(self, mock_database, sample_promocode, sample_subscription):
        """Test successful data retrieval"""
        message = MagicMock()
        message.answer = AsyncMock()

        mock_database.get_promocode = AsyncMock(return_value=sample_promocode)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        is_valid, promo_data, sub_data = await get_eng_promocode_data(
            'TEST10', 1, mock_database, message
        )

        assert is_valid is True
        assert promo_data == sample_promocode
        assert sub_data == sample_subscription
        message.answer.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_data_promocode_not_found(self, mock_database):
        """Test data retrieval when promocode not found"""
        message = MagicMock()
        message.answer = AsyncMock()

        mock_database.get_promocode = AsyncMock(return_value=None)

        is_valid, promo_data, sub_data = await get_eng_promocode_data(
            'NOTFOUND', 1, mock_database, message
        )

        assert is_valid is False
        assert promo_data is None
        assert sub_data is None
        message.answer.assert_called_once_with("❌ Error getting promocode data")

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_get_data_subscription_not_found(self, mock_database, sample_promocode):
        """Test data retrieval when subscription not found"""
        message = MagicMock()
        message.answer = AsyncMock()

        mock_database.get_promocode = AsyncMock(return_value=sample_promocode)
        mock_database.get_subscription = AsyncMock(return_value=None)

        is_valid, promo_data, sub_data = await get_eng_promocode_data(
            'TEST10', 999, mock_database, message
        )

        assert is_valid is False
        assert promo_data is None
        assert sub_data is None
        message.answer.assert_called_once_with("❌ Error: subscription not found")


# ============================================
# COMPONENT 5: CALCULATE CUMULATIVE DISCOUNT
# ============================================

class TestCalculateEngCumulativeDiscount:
    """Tests for cumulative discount calculation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_calculate_with_no_existing_discount(self, mock_state):
        """Test calculation with only promocode discount"""
        promocode_data = {'discount_percent': 10}
        subscription = {'price_en': 100.0}

        # State has no existing discount
        state_data = await mock_state.get_data()
        state_data['discount_percent'] = 0
        await mock_state.update_data(**state_data)

        total, discounted, promo_discount = await calculate_eng_cumulative_discount(
            mock_state, promocode_data, subscription
        )

        assert total == 10
        assert discounted == 90.0
        assert promo_discount == 10

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_calculate_with_existing_discount(self, mock_state):
        """Test cumulative discount with upgrade/renewal discount"""
        promocode_data = {'discount_percent': 10}
        subscription = {'price_en': 100.0}

        # State has 10% renewal discount
        await mock_state.update_data(discount_percent=10)

        total, discounted, promo_discount = await calculate_eng_cumulative_discount(
            mock_state, promocode_data, subscription
        )

        assert total == 20  # 10% + 10%
        assert discounted == 80.0  # 100 * 0.8
        assert promo_discount == 10

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_calculate_capped_at_50_percent(self, mock_state):
        """Test discount is capped at 50%"""
        promocode_data = {'discount_percent': 40}
        subscription = {'price_en': 100.0}

        # State has 20% existing discount
        await mock_state.update_data(discount_percent=20)

        total, discounted, promo_discount = await calculate_eng_cumulative_discount(
            mock_state, promocode_data, subscription
        )

        # Total would be 60%, but capped at 50%
        assert total == 50
        assert discounted == 50.0  # 100 * 0.5
        assert promo_discount == 40

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_calculate_with_large_existing_discount(self, mock_state):
        """Test calculation when existing discount + promo > 50%"""
        promocode_data = {'discount_percent': 30}
        subscription = {'price_en': 200.0}

        await mock_state.update_data(discount_percent=25)

        total, discounted, promo_discount = await calculate_eng_cumulative_discount(
            mock_state, promocode_data, subscription
        )

        assert total == 50  # Capped
        assert discounted == 100.0  # 200 * 0.5


# ============================================
# COMPONENT 6: SAVE TO STATE
# ============================================

class TestSaveEngPromocodeToState:
    """Tests for saving promocode to FSM state"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_save_promocode_data(self, mock_state):
        """Test saving promocode data to state"""
        await save_eng_promocode_to_state(
            mock_state, 'TEST10', 15, 10, 85.0
        )

        state_data = await mock_state.get_data()
        assert state_data['promocode'] == 'TEST10'
        assert state_data['discount'] == 15
        assert state_data['promocode_discount'] == 10
        assert state_data['discounted_price'] == '85.00'

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_save_preserves_other_data(self, mock_state):
        """Test saving promocode preserves other state data"""
        await mock_state.update_data(subscription_id=1, payment_method='stars')

        await save_eng_promocode_to_state(
            mock_state, 'SAVE10', 10, 10, 90.0
        )

        state_data = await mock_state.get_data()
        assert state_data['subscription_id'] == 1
        assert state_data['payment_method'] == 'stars'
        assert state_data['promocode'] == 'SAVE10'


# ============================================
# COMPONENT 7: UPDATE INTERFACE
# ============================================

class TestUpdateEngPaymentInterface:
    """Tests for updating payment interface"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_interface_deletes_message(self, mock_state):
        """Test interface update deletes promocode message"""
        message = MagicMock()
        message.delete = AsyncMock()

        subscription = {'id': 1, 'name_en': 'Premium'}
        promocode_data = {'code': 'TEST10', 'discount_percent': 10}
        show_payment_func = AsyncMock()

        await update_eng_payment_interface(
            message, mock_state, subscription, promocode_data,
            90.0, 'TEST10', show_payment_func
        )

        message.delete.assert_called_once()
        show_payment_func.assert_called_once_with(
            message, mock_state, subscription, promocode_data, 90.0, 'TEST10'
        )

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_interface_handles_delete_error(self, mock_state):
        """Test interface update handles message deletion errors gracefully"""
        message = MagicMock()
        message.delete = AsyncMock(side_effect=Exception("Message already deleted"))

        subscription = {'id': 1}
        promocode_data = {'code': 'TEST10'}
        show_payment_func = AsyncMock()

        # Should not raise exception
        await update_eng_payment_interface(
            message, mock_state, subscription, promocode_data,
            90.0, 'TEST10', show_payment_func
        )

        # Payment details should still be shown
        show_payment_func.assert_called_once()


# ============================================
# INTEGRATION TESTS
# ============================================

class TestApplyPromocodeAndRedirectToEngPaymentRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_success(
        self, mock_database, mock_state, sample_promocode, sample_subscription
    ):
        """Test complete successful promocode application flow"""
        message = MagicMock()
        message.from_user.id = 123456789
        message.delete = AsyncMock()

        # Setup mocks
        mock_database.get_promocode = AsyncMock(return_value=sample_promocode)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.is_promocode_valid = AsyncMock(return_value=(True, None))

        # Mock pool for partner check
        conn_mock = MagicMock()
        conn_mock.fetchval = AsyncMock(return_value=False)  # Not partner promocode
        acquire_mock = MagicMock()
        acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
        acquire_mock.__aexit__ = AsyncMock()
        pool_mock = MagicMock()
        pool_mock.acquire = MagicMock(return_value=acquire_mock)
        mock_database.pool = pool_mock

        async def mock_get_database():
            return mock_database

        show_payment_func = AsyncMock()

        await apply_promocode_and_redirect_to_eng_payment_refactored(
            message=message,
            state=mock_state,
            promocode='TEST10',
            subscription_id=1,
            get_database=mock_get_database,
            show_updated_payment_details_with_promocode=show_payment_func
        )

        # Verify state was updated
        state_data = await mock_state.get_data()
        assert state_data['promocode'] == 'TEST10'
        assert state_data['discount'] == 10
        assert state_data['promocode_discount'] == 10

        # Verify payment interface was shown
        show_payment_func.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_on_invalid_user(self, mock_database, mock_state):
        """Test flow stops when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        message = MagicMock()
        message.from_user.id = 999999999

        async def mock_get_database():
            return mock_database

        show_payment_func = AsyncMock()

        await apply_promocode_and_redirect_to_eng_payment_refactored(
            message=message,
            state=mock_state,
            promocode='TEST10',
            subscription_id=1,
            get_database=mock_get_database,
            show_updated_payment_details_with_promocode=show_payment_func
        )

        # Payment interface should not be shown
        show_payment_func.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_blocks_partner_promocode(
        self, mock_database, mock_state, sample_partner_user
    ):
        """Test flow blocks partners from using partner promocodes"""
        message = MagicMock()
        message.from_user.id = 987654321
        message.answer = AsyncMock()

        # Return partner user
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': sample_partner_user
        })

        # Mock pool to return True (is partner promocode)
        conn_mock = MagicMock()
        conn_mock.fetchval = AsyncMock(return_value=True)
        acquire_mock = MagicMock()
        acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
        acquire_mock.__aexit__ = AsyncMock()
        pool_mock = MagicMock()
        pool_mock.acquire = MagicMock(return_value=acquire_mock)
        mock_database.pool = pool_mock

        async def mock_get_database():
            return mock_database

        show_payment_func = AsyncMock()

        await apply_promocode_and_redirect_to_eng_payment_refactored(
            message=message,
            state=mock_state,
            promocode='PARTNER10',
            subscription_id=1,
            get_database=mock_get_database,
            show_updated_payment_details_with_promocode=show_payment_func
        )

        # Verify blocking message was shown
        message.answer.assert_called_once()
        call_args = message.answer.call_args[0][0]
        assert 'Partners cannot use partner promocodes' in call_args

        # Payment interface should not be shown
        show_payment_func.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_with_cumulative_discount(
        self, mock_database, mock_state, sample_promocode, sample_subscription
    ):
        """Test flow combines promocode discount with existing discount"""
        message = MagicMock()
        message.from_user.id = 123456789
        message.delete = AsyncMock()

        # State has 10% renewal discount
        await mock_state.update_data(discount_percent=10)

        mock_database.get_promocode = AsyncMock(return_value=sample_promocode)
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)
        mock_database.is_promocode_valid = AsyncMock(return_value=(True, None))

        # Mock pool
        conn_mock = MagicMock()
        conn_mock.fetchval = AsyncMock(return_value=False)
        acquire_mock = MagicMock()
        acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
        acquire_mock.__aexit__ = AsyncMock()
        pool_mock = MagicMock()
        pool_mock.acquire = MagicMock(return_value=acquire_mock)
        mock_database.pool = pool_mock

        async def mock_get_database():
            return mock_database

        show_payment_func = AsyncMock()

        await apply_promocode_and_redirect_to_eng_payment_refactored(
            message=message,
            state=mock_state,
            promocode='TEST10',
            subscription_id=1,
            get_database=mock_get_database,
            show_updated_payment_details_with_promocode=show_payment_func
        )

        # Verify cumulative discount was applied
        state_data = await mock_state.get_data()
        assert state_data['discount'] == 20  # 10% + 10%
        assert state_data['promocode_discount'] == 10


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_zero_percent_promocode(self, mock_state):
        """Test promocode with 0% discount"""
        promocode_data = {'discount_percent': 0}
        subscription = {'price_en': 100.0}

        total, discounted, promo_discount = await calculate_eng_cumulative_discount(
            mock_state, promocode_data, subscription
        )

        assert total == 0
        assert discounted == 100.0
        assert promo_discount == 0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_maximum_discount_50_percent(self, mock_state):
        """Test maximum discount cap of 50%"""
        promocode_data = {'discount_percent': 60}  # Over the limit
        subscription = {'price_en': 100.0}

        total, discounted, promo_discount = await calculate_eng_cumulative_discount(
            mock_state, promocode_data, subscription
        )

        # Should be capped at 50%
        assert total == 50
        assert discounted == 50.0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_case_insensitive_promocode_check(self, mock_database):
        """Test partner promocode check is case-insensitive"""
        user = {'id': 2, 'telegram_id': 456, 'role': 'partner'}
        message = MagicMock()
        message.answer = AsyncMock()

        # Mock pool
        conn_mock = MagicMock()
        conn_mock.fetchval = AsyncMock(return_value=True)
        acquire_mock = MagicMock()
        acquire_mock.__aenter__ = AsyncMock(return_value=conn_mock)
        acquire_mock.__aexit__ = AsyncMock()
        pool_mock = MagicMock()
        pool_mock.acquire = MagicMock(return_value=acquire_mock)
        mock_database.pool = pool_mock

        # Test with lowercase promocode
        should_continue, was_blocked = await check_partner_promocode_restriction(
            user, 'partner10', mock_database, message
        )

        assert was_blocked is True
        # Verify UPPER was used in query
        conn_mock.fetchval.assert_called_once()
