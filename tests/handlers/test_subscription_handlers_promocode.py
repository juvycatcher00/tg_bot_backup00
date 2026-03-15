"""
Comprehensive tests for subscription_handlers_promocode_refactored module.

This module tests all 9 components of the promocode handler refactoring.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from typing import Dict, Any, Optional

from src.handlers.subscription_handlers_promocode_refactored import (
    handle_promocode_input_refactored,
    check_promocode_rate_limit,
    validate_promocode_input,
    process_special_promocodes,
    apply_promocode,
    check_partner_promocode_usage,
    calculate_total_discount,
    format_discount_prices,
    prepare_promocode_display_data,
    show_promocode_success
)


# ============================================
# COMPONENT 1: RATE LIMIT CHECK
# ============================================

class TestCheckPromocodeRateLimit:
    """Tests for promocode rate limiting"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_rate_limit_allowed(self):
        """Test rate limit allows valid request"""
        mock_rate_limit = Mock(return_value=(True, None, 5, {}))

        result = await check_promocode_rate_limit(
            user_id=123,
            check_enhanced_rate_limit=mock_rate_limit
        )

        assert result['allowed'] is True
        assert result['remaining'] == 5
        mock_rate_limit.assert_called_once_with(123, "promocode_input")

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_rate_limit_blocked(self):
        """Test rate limit blocks excessive requests"""
        mock_rate_limit = Mock(return_value=(
            False,
            "Too many attempts",
            0,
            {'attempts': 10}
        ))

        result = await check_promocode_rate_limit(
            user_id=123,
            check_enhanced_rate_limit=mock_rate_limit
        )

        assert result['allowed'] is False
        assert result['error_message'] == "Too many attempts"
        assert result['remaining'] == 0


# ============================================
# COMPONENT 2: INPUT VALIDATION
# ============================================

class TestValidatePromocodeInput:
    """Tests for promocode input validation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self):
        """Test successful promocode validation"""
        mock_input_validator = MagicMock()
        mock_input_validator.validate_promocode = Mock(return_value="TEST10")
        mock_sanitize = Mock(return_value="TEST10")
        mock_secure_validate = Mock(return_value=(True, None))
        mock_security_validator = MagicMock()

        result = await validate_promocode_input(
            text="TEST10",
            user_id=123,
            InputValidator=mock_input_validator,
            secure_sanitize_input=mock_sanitize,
            secure_validate_promocode=mock_secure_validate,
            SecurityValidator=mock_security_validator
        )

        assert result['is_valid'] is True
        assert result['promocode'] == "TEST10"
        mock_security_validator.log_security_event.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_empty_input(self):
        """Test validation fails for empty input"""
        result = await validate_promocode_input(
            text="",
            user_id=123,
            InputValidator=MagicMock(),
            secure_sanitize_input=Mock(),
            secure_validate_promocode=Mock(),
            SecurityValidator=MagicMock()
        )

        assert result['is_valid'] is False
        assert "пустым" in result['error_message']

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_invalid_format(self):
        """Test validation fails for invalid format"""
        mock_input_validator = MagicMock()
        mock_input_validator.validate_promocode = Mock(return_value="INVALID")
        mock_sanitize = Mock(return_value="INVALID<>")
        mock_secure_validate = Mock(return_value=(False, "Invalid characters"))
        mock_security_validator = MagicMock()

        result = await validate_promocode_input(
            text="INVALID<>",
            user_id=123,
            InputValidator=mock_input_validator,
            secure_sanitize_input=mock_sanitize,
            secure_validate_promocode=mock_secure_validate,
            SecurityValidator=mock_security_validator
        )

        assert result['is_valid'] is False
        assert "Invalid characters" in result['error_message']
        # Should log security event
        mock_security_validator.log_security_event.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_uppercase_and_strip(self):
        """Test promocode is uppercased and stripped"""
        mock_input_validator = MagicMock()
        mock_input_validator.validate_promocode = Mock(return_value="test10")
        mock_sanitize = Mock(return_value=" test10 ")
        mock_secure_validate = Mock(return_value=(True, None))
        mock_security_validator = MagicMock()

        result = await validate_promocode_input(
            text=" test10 ",
            user_id=123,
            InputValidator=mock_input_validator,
            secure_sanitize_input=mock_sanitize,
            secure_validate_promocode=mock_secure_validate,
            SecurityValidator=mock_security_validator
        )

        assert result['is_valid'] is True
        assert result['promocode'] == "TEST10"


# ============================================
# COMPONENT 3: SPECIAL PROMOCODES
# ============================================

class TestProcessSpecialPromocodes:
    """Tests for special promocode processing"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_process_admin_code_success(self):
        """Test successful admin code processing"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123
        mock_message.answer = AsyncMock()

        mock_state = AsyncMock()
        mock_state.clear = AsyncMock()

        mock_database = AsyncMock()
        mock_database.update_user_role = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        mock_show_main_menu = AsyncMock()

        result = await process_special_promocodes(
            promocode="0000000001",
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            show_main_menu=mock_show_main_menu
        )

        assert result is True  # Code was processed
        mock_database.update_user_role.assert_called_once_with(123, 'admin')
        mock_state.clear.assert_called_once()
        mock_show_main_menu.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_process_admin_code_error(self):
        """Test admin code processing error handling"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123
        mock_message.answer = AsyncMock()

        mock_database = AsyncMock()
        mock_database.update_user_role = AsyncMock(side_effect=Exception("DB Error"))

        async def mock_get_database():
            return mock_database

        result = await process_special_promocodes(
            promocode="0000000001",
            message=mock_message,
            state=AsyncMock(),
            get_database=mock_get_database,
            show_main_menu=AsyncMock()
        )

        assert result is True  # Error was handled
        mock_message.answer.assert_called()
        call_args = mock_message.answer.call_args[0][0]
        assert "Ошибка" in call_args

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_process_regular_code(self):
        """Test regular code is not processed as special"""
        result = await process_special_promocodes(
            promocode="REGULAR10",
            message=MagicMock(),
            state=AsyncMock(),
            get_database=AsyncMock(),
            show_main_menu=AsyncMock()
        )

        assert result is False  # Not a special code


# ============================================
# COMPONENT 4: PARTNER PROMOCODE CHECK
# ============================================

class TestCheckPartnerPromocodeUsage:
    """Tests for partner promocode usage checking"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_partner_blocked_from_partner_code(self):
        """Test partner is blocked from using partner promocode"""
        user = {'id': 1, 'role': 'partner'}

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=True)  # Is partner promocode

        mock_pool = MagicMock()
        mock_pool.acquire = MagicMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock()

        mock_db = MagicMock()
        mock_db.pool = mock_pool

        result = await check_partner_promocode_usage(
            user=user,
            promocode="PARTNER10",
            db=mock_db,
            lang='ru'
        )

        assert result['blocked'] is True
        assert "Партнеры не могут" in result['error_message']

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_partner_allowed_regular_code(self):
        """Test partner can use regular promocode"""
        user = {'id': 1, 'role': 'partner'}

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=False)  # Not partner promocode

        mock_pool = MagicMock()
        mock_pool.acquire = MagicMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock()

        mock_db = MagicMock()
        mock_db.pool = mock_pool

        result = await check_partner_promocode_usage(
            user=user,
            promocode="REGULAR10",
            db=mock_db,
            lang='ru'
        )

        assert result['blocked'] is False

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_regular_user_not_blocked(self):
        """Test regular user is never blocked"""
        user = {'id': 1, 'role': 'user'}

        result = await check_partner_promocode_usage(
            user=user,
            promocode="ANY_CODE",
            db=MagicMock(),
            lang='ru'
        )

        assert result['blocked'] is False

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_english_error_message(self):
        """Test English error message for partners"""
        user = {'id': 1, 'role': 'partner'}

        mock_conn = AsyncMock()
        mock_conn.fetchval = AsyncMock(return_value=True)

        mock_pool = MagicMock()
        mock_pool.acquire = MagicMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock()

        mock_db = MagicMock()
        mock_db.pool = mock_pool

        result = await check_partner_promocode_usage(
            user=user,
            promocode="PARTNER10",
            db=mock_db,
            lang='en'
        )

        assert result['blocked'] is True
        assert "Partners cannot" in result['error_message']


# ============================================
# COMPONENT 5: DISCOUNT CALCULATION
# ============================================

class TestCalculateTotalDiscount:
    """Tests for total discount calculation"""

    @pytest.mark.unit
    def test_calculate_no_existing_discount(self):
        """Test calculation with only promocode discount"""
        promocode_data = {'discount': 10}
        state_data = {}
        subscription = {'price_ru': 100.0, 'price_en': 10.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        assert result['total_discount'] == 10
        assert result['promocode_discount'] == 10
        assert result['existing_discount'] == 0
        assert result['original_price_num'] == 100.0
        assert result['discounted_price_num'] == 90.0  # 100 * 0.9

    @pytest.mark.unit
    def test_calculate_with_existing_discount(self):
        """Test calculation with existing discount"""
        promocode_data = {'discount': 15}
        state_data = {'discount_percent': 10}
        subscription = {'price_ru': 100.0, 'price_en': 10.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        assert result['total_discount'] == 25  # 15 + 10
        assert result['promocode_discount'] == 15
        assert result['existing_discount'] == 10
        assert result['discounted_price_num'] == 75.0  # 100 * 0.75

    @pytest.mark.unit
    def test_calculate_capped_at_50_percent(self):
        """Test discount is capped at 50%"""
        promocode_data = {'discount': 40}
        state_data = {'discount_percent': 20}
        subscription = {'price_ru': 100.0, 'price_en': 10.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        # Would be 60%, but capped at 50%
        assert result['total_discount'] == 50
        assert result['discounted_price_num'] == 50.0  # 100 * 0.5

    @pytest.mark.unit
    def test_calculate_english_price(self):
        """Test calculation uses English price"""
        promocode_data = {'discount': 20}
        state_data = {}
        subscription = {'price_ru': 100.0, 'price_en': 15.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'en'
        )

        assert result['original_price_num'] == 15.0
        assert result['discounted_price_num'] == 12.0  # 15 * 0.8

    @pytest.mark.unit
    def test_calculate_handles_decimal_price(self):
        """Test calculation handles Decimal prices"""
        from decimal import Decimal

        promocode_data = {'discount': 10}
        state_data = {}
        subscription = {'price_ru': Decimal('99.99'), 'price_en': 10.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        assert result['original_price_num'] == 99.99
        assert abs(result['discounted_price_num'] - 89.991) < 0.01

    @pytest.mark.unit
    def test_calculate_handles_string_price(self):
        """Test calculation handles string prices"""
        promocode_data = {'discount': 15}
        state_data = {}
        subscription = {'price_ru': '50.00 руб', 'price_en': 10.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        assert result['original_price_num'] == 50.0
        assert result['discounted_price_num'] == 42.5  # 50 * 0.85


# ============================================
# COMPONENT 6: PRICE FORMATTING
# ============================================

class TestFormatDiscountPrices:
    """Tests for discount price formatting"""

    @pytest.mark.unit
    def test_format_prices_ru(self):
        """Test Russian price formatting"""
        discount_data = {
            'original_price_num': 100.0,
            'discounted_price_num': 80.0
        }
        mock_format = Mock(side_effect=lambda price, lang: f"{price} ₽" if lang == 'ru' else f"${price}")

        result = format_discount_prices(discount_data, mock_format, 'ru')

        assert result['original_price'] == "100.0 ₽"
        assert result['discounted_price'] == "80.0 ₽"

    @pytest.mark.unit
    def test_format_prices_en(self):
        """Test English price formatting"""
        discount_data = {
            'original_price_num': 10.0,
            'discounted_price_num': 8.0
        }
        mock_format = Mock(side_effect=lambda price, lang: f"${price}")

        result = format_discount_prices(discount_data, mock_format, 'en')

        assert "$10.0" in result['original_price']
        assert "$8.0" in result['discounted_price']


# ============================================
# COMPONENT 7: DISPLAY DATA PREPARATION
# ============================================

class TestPreparePromocodeDisplayData:
    """Tests for display data preparation"""

    @pytest.mark.unit
    def test_prepare_display_data_no_existing_discount(self, sample_subscription, format_limit):
        """Test display data preparation without existing discount"""
        promocode_data = {'id': 1, 'code': 'TEST10', 'discount': 10}
        discount_data = {
            'total_discount': 10,
            'promocode_discount': 10,
            'existing_discount': 0
        }
        formatted_prices = {
            'original_price': '100 ₽',
            'discounted_price': '90 ₽'
        }

        result = prepare_promocode_display_data(
            subscription=sample_subscription,
            promocode_data=promocode_data,
            discount_data=discount_data,
            formatted_prices=formatted_prices,
            format_limit=format_limit,
            lang='ru'
        )

        assert result['subscription'] == sample_subscription
        assert result['promocode'] == promocode_data
        assert result['discount_text'] == "🎟 Скидка: 10%"
        assert result['lang'] == 'ru'

    @pytest.mark.unit
    def test_prepare_display_data_with_existing_discount(self, sample_subscription, format_limit):
        """Test display data preparation with existing discount"""
        promocode_data = {'id': 1, 'code': 'EXTRA10', 'discount': 10}
        discount_data = {
            'total_discount': 20,
            'promocode_discount': 10,
            'existing_discount': 10
        }
        formatted_prices = {
            'original_price': '100 ₽',
            'discounted_price': '80 ₽'
        }

        result = prepare_promocode_display_data(
            subscription=sample_subscription,
            promocode_data=promocode_data,
            discount_data=discount_data,
            formatted_prices=formatted_prices,
            format_limit=format_limit,
            lang='ru'
        )

        assert "20%" in result['discount_text']
        assert "базовая 10%" in result['discount_text']
        assert "промокод 10%" in result['discount_text']

    @pytest.mark.unit
    def test_prepare_display_data_english(self, sample_subscription, format_limit):
        """Test English display data preparation"""
        promocode_data = {'id': 1, 'code': 'SAVE15', 'discount': 15}
        discount_data = {
            'total_discount': 25,
            'promocode_discount': 15,
            'existing_discount': 10
        }
        formatted_prices = {
            'original_price': '$10',
            'discounted_price': '$7.5'
        }

        result = prepare_promocode_display_data(
            subscription=sample_subscription,
            promocode_data=promocode_data,
            discount_data=discount_data,
            formatted_prices=formatted_prices,
            format_limit=format_limit,
            lang='en'
        )

        assert "25%" in result['discount_text']
        assert "base 10%" in result['discount_text']
        assert "promocode 15%" in result['discount_text']


# ============================================
# COMPONENT 8: SUCCESS MESSAGE
# ============================================

class TestShowPromocodeSuccess:
    """Tests for success message display"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_success_ru(self, sample_subscription, format_limit):
        """Test Russian success message"""
        mock_message = MagicMock()
        mock_message.answer = AsyncMock()

        mock_state = AsyncMock()
        mock_state.set_state = AsyncMock()

        display_data = {
            'subscription': sample_subscription,
            'promocode': {'code': 'TEST10'},
            'discount_text': '🎟 Скидка: 10%',
            'formatted_prices': {
                'original_price': '100 ₽',
                'discounted_price': '90 ₽'
            },
            'beats_display': '100 битов',
            'loops_display': '50 лупов',
            'lang': 'ru'
        }

        await show_promocode_success(mock_message, display_data, mock_state)

        mock_message.answer.assert_called_once()
        call_args = mock_message.answer.call_args[0][0]
        assert 'Промокод применен' in call_args
        assert '100 ₽' in call_args
        assert '90 ₽' in call_args
        mock_state.set_state.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_show_success_en(self, sample_subscription, format_limit):
        """Test English success message"""
        mock_message = MagicMock()
        mock_message.answer = AsyncMock()

        mock_state = AsyncMock()

        display_data = {
            'subscription': sample_subscription,
            'promocode': {'code': 'TEST10'},
            'discount_text': '🎟 Discount: 10%',
            'formatted_prices': {
                'original_price': '$10',
                'discounted_price': '$9'
            },
            'beats_display': '100 beats',
            'loops_display': '50 loops',
            'lang': 'en'
        }

        await show_promocode_success(mock_message, display_data, mock_state)

        call_args = mock_message.answer.call_args[0][0]
        assert 'Promocode applied' in call_args
        assert '$10' in call_args
        assert '$9' in call_args


# ============================================
# COMPONENT 9: APPLY PROMOCODE (COMPLEX)
# ============================================

class TestApplyPromocode:
    """Tests for applying promocode"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_apply_success(self, sample_subscription, format_limit):
        """Test successful promocode application"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123

        mock_state = AsyncMock()
        mock_state.get_data = AsyncMock(return_value={
            'subscription_id': 1,
            'discount_percent': 0
        })
        mock_state.update_data = AsyncMock()

        mock_database = AsyncMock()
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'ru', 'role': 'user'}
        })
        mock_database.is_promocode_valid = AsyncMock(return_value=(True, None))
        mock_database.get_promocode = AsyncMock(return_value={
            'id': 1,
            'code': 'TEST10',
            'discount': 10
        })
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        mock_format_price = Mock(side_effect=lambda price, lang: f"{price} ₽")

        result = await apply_promocode(
            promocode="TEST10",
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            format_price=mock_format_price,
            format_limit=format_limit
        )

        assert result['success'] is True
        assert 'data' in result
        mock_state.update_data.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_apply_user_not_found(self):
        """Test application fails when user not found"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123

        mock_database = AsyncMock()
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        result = await apply_promocode(
            promocode="TEST10",
            message=mock_message,
            state=AsyncMock(),
            get_database=mock_get_database,
            format_price=Mock(),
            format_limit=Mock()
        )

        assert result['success'] is False
        assert "не найден" in result['error_message']

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_apply_no_subscription_selected(self):
        """Test application fails when no subscription selected"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123

        mock_state = AsyncMock()
        mock_state.get_data = AsyncMock(return_value={})  # No subscription_id

        mock_database = AsyncMock()
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'lang': 'ru'}
        })

        async def mock_get_database():
            return mock_database

        result = await apply_promocode(
            promocode="TEST10",
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            format_price=Mock(),
            format_limit=Mock()
        )

        assert result['success'] is False
        assert "не выбрана" in result['error_message']

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_apply_invalid_promocode(self):
        """Test application fails for invalid promocode"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123

        mock_state = AsyncMock()
        mock_state.get_data = AsyncMock(return_value={'subscription_id': 1})

        mock_database = AsyncMock()
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'lang': 'ru', 'role': 'user'}
        })
        mock_database.is_promocode_valid = AsyncMock(return_value=(
            False,
            "Promocode expired"
        ))

        async def mock_get_database():
            return mock_database

        result = await apply_promocode(
            promocode="EXPIRED",
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            format_price=Mock(),
            format_limit=Mock()
        )

        assert result['success'] is False
        assert "Promocode expired" in result['error_message']


# ============================================
# INTEGRATION TESTS
# ============================================

class TestIntegrationPromocodeHandler:
    """Integration tests for full promocode handler"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_success(self, sample_subscription, format_limit):
        """Test complete successful promocode flow"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123
        mock_message.text = "TEST10"
        mock_message.answer = AsyncMock()

        mock_state = AsyncMock()
        mock_state.get_data = AsyncMock(return_value={
            'subscription_id': 1,
            'discount_percent': 0
        })
        mock_state.update_data = AsyncMock()
        mock_state.set_state = AsyncMock()

        mock_database = AsyncMock()
        mock_database.get_user_subscription_info = AsyncMock(return_value={
            'user': {'id': 1, 'telegram_id': 123, 'lang': 'ru', 'role': 'user'}
        })
        mock_database.is_promocode_valid = AsyncMock(return_value=(True, None))
        mock_database.get_promocode = AsyncMock(return_value={
            'id': 1,
            'code': 'TEST10',
            'discount': 10
        })
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        mock_rate_limit = Mock(return_value=(True, None, 5, {}))
        mock_input_validator = MagicMock()
        mock_input_validator.validate_promocode = Mock(return_value="TEST10")
        mock_sanitize = Mock(return_value="TEST10")
        mock_secure_validate = Mock(return_value=(True, None))
        mock_security_validator = MagicMock()
        mock_show_main_menu = AsyncMock()
        mock_format_price = Mock(side_effect=lambda price, lang: f"{price} ₽")

        await handle_promocode_input_refactored(
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            check_enhanced_rate_limit=mock_rate_limit,
            secure_validate_promocode=mock_secure_validate,
            secure_sanitize_input=mock_sanitize,
            InputValidator=mock_input_validator,
            SecurityValidator=mock_security_validator,
            show_main_menu=mock_show_main_menu,
            format_price=mock_format_price,
            format_limit=format_limit
        )

        # Verify success message was shown
        mock_message.answer.assert_called()
        call_args = mock_message.answer.call_args[0][0]
        assert 'Промокод применен' in call_args

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_rate_limited(self, format_limit):
        """Test flow stops when rate limited"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123
        mock_message.answer = AsyncMock()

        mock_rate_limit = Mock(return_value=(False, "Too many attempts", 0, {}))

        await handle_promocode_input_refactored(
            message=mock_message,
            state=AsyncMock(),
            get_database=AsyncMock(),
            check_enhanced_rate_limit=mock_rate_limit,
            secure_validate_promocode=Mock(),
            secure_sanitize_input=Mock(),
            InputValidator=MagicMock(),
            SecurityValidator=MagicMock(),
            show_main_menu=AsyncMock(),
            format_price=Mock(),
            format_limit=format_limit
        )

        # Should show error and stop
        mock_message.answer.assert_called_once()
        assert "Too many attempts" in mock_message.answer.call_args[0][0]

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_admin_code(self):
        """Test flow handles admin code"""
        mock_message = MagicMock()
        mock_message.from_user.id = 123
        mock_message.text = "0000000001"
        mock_message.answer = AsyncMock()

        mock_state = AsyncMock()
        mock_state.clear = AsyncMock()

        mock_database = AsyncMock()
        mock_database.update_user_role = AsyncMock(return_value=True)

        async def mock_get_database():
            return mock_database

        mock_rate_limit = Mock(return_value=(True, None, 5, {}))
        mock_input_validator = MagicMock()
        mock_input_validator.validate_promocode = Mock(return_value="0000000001")
        mock_sanitize = Mock(return_value="0000000001")
        mock_secure_validate = Mock(return_value=(True, None))
        mock_show_main_menu = AsyncMock()

        await handle_promocode_input_refactored(
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            check_enhanced_rate_limit=mock_rate_limit,
            secure_validate_promocode=mock_secure_validate,
            secure_sanitize_input=mock_sanitize,
            InputValidator=mock_input_validator,
            SecurityValidator=MagicMock(),
            show_main_menu=mock_show_main_menu,
            format_price=Mock(),
            format_limit=Mock()
        )

        # Should grant admin role
        mock_database.update_user_role.assert_called_once_with(123, 'admin')
        mock_state.clear.assert_called_once()


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.unit
    def test_calculate_discount_exactly_50_percent(self):
        """Test discount calculation at exactly 50%"""
        promocode_data = {'discount': 30}
        state_data = {'discount_percent': 20}
        subscription = {'price_ru': 100.0, 'price_en': 10.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        assert result['total_discount'] == 50
        assert result['discounted_price_num'] == 50.0

    @pytest.mark.unit
    def test_calculate_discount_zero_price(self):
        """Test discount calculation with zero price"""
        promocode_data = {'discount': 10}
        state_data = {}
        subscription = {'price_ru': 0.0, 'price_en': 0.0}

        result = calculate_total_discount(
            promocode_data, state_data, subscription, 'ru'
        )

        assert result['original_price_num'] == 0.0
        assert result['discounted_price_num'] == 0.0

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_input_max_length(self):
        """Test validation with max length input"""
        mock_input_validator = MagicMock()
        mock_input_validator.validate_promocode = Mock(return_value="A" * 20)
        mock_sanitize = Mock(return_value="A" * 20)
        mock_secure_validate = Mock(return_value=(True, None))

        result = await validate_promocode_input(
            text="A" * 25,  # Longer than max
            user_id=123,
            InputValidator=mock_input_validator,
            secure_sanitize_input=mock_sanitize,
            secure_validate_promocode=mock_secure_validate,
            SecurityValidator=MagicMock()
        )

        # Should be truncated to 20
        mock_sanitize.assert_called_once_with("A" * 25, max_length=20)

    @pytest.mark.unit
    def test_prepare_display_handles_missing_fields(self, format_limit):
        """Test display preparation handles missing fields gracefully"""
        subscription = {
            'name_ru': 'Test',
            'beats_limit': 100,
            'loops_limit': 50
            # Missing description
        }
        promocode_data = {'id': 1, 'code': 'TEST'}
        discount_data = {
            'total_discount': 10,
            'promocode_discount': 10,
            'existing_discount': 0
        }
        formatted_prices = {'original_price': '100', 'discounted_price': '90'}

        # Should not crash
        result = prepare_promocode_display_data(
            subscription, promocode_data, discount_data,
            formatted_prices, format_limit, 'ru'
        )

        assert result is not None
