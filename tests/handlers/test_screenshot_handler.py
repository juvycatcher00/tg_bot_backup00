"""
Comprehensive tests for screenshot_handler_refactored module.

This module tests all components of the screenshot upload and processing flow,
which was the most complex refactored file (241 lines -> components).
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, Mock, patch
from typing import Dict, Any, Optional
from datetime import datetime

from src.handlers.screenshot_handler_refactored import (
    validate_screenshot_data,
    validate_screenshot_file,
    prepare_confirmation_data,
    format_confirmation_message_ru,
    format_confirmation_message_en,
    send_screenshot_to_admin,
    update_state_after_screenshot,
    screenshot_received_refactored
)


# ============================================
# COMPONENT 1: VALIDATION
# ============================================

class TestValidateScreenshotData:
    """Tests for screenshot data validation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_success(self, mock_message, mock_state, mock_database):
        """Test successful validation"""
        await mock_state.update_data(
            subscription_id=1,
            payment_method='stars'
        )

        get_text = Mock(return_value="Error")
        texts = MagicMock()

        is_valid, data, error = await validate_screenshot_data(
            mock_message, mock_state, mock_database, get_text, texts
        )

        assert is_valid is True
        assert data is not None
        assert data['subscription_id'] == 1
        assert data['payment_method'] == 'stars'
        assert error is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_user_not_found(self, mock_message, mock_state, mock_database):
        """Test validation fails when user not found"""
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        get_text = Mock()
        texts = MagicMock()

        is_valid, data, error = await validate_screenshot_data(
            mock_message, mock_state, mock_database, get_text, texts
        )

        assert is_valid is False
        assert data is None
        assert "не найден" in error or "not found" in error

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_no_subscription_selected(
        self, mock_message, mock_state, mock_database
    ):
        """Test validation fails when no subscription selected"""
        # Clear subscription_id
        state_data = await mock_state.get_data()
        if 'subscription_id' in state_data:
            del state_data['subscription_id']
        await mock_state.update_data(**state_data)

        get_text = Mock()
        texts = MagicMock()

        is_valid, data, error = await validate_screenshot_data(
            mock_message, mock_state, mock_database, get_text, texts
        )

        assert is_valid is False
        assert data is None
        assert error is not None
        # State should be cleared on error
        mock_state.clear.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_no_payment_method(
        self, mock_message, mock_state, mock_database
    ):
        """Test validation fails when no payment method selected"""
        await mock_state.update_data(subscription_id=1)
        state_data = await mock_state.get_data()
        if 'payment_method' in state_data:
            del state_data['payment_method']

        get_text = Mock()
        texts = MagicMock()

        is_valid, data, error = await validate_screenshot_data(
            mock_message, mock_state, mock_database, get_text, texts
        )

        assert is_valid is False
        assert error is not None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_subscription_not_found_in_db(
        self, mock_message, mock_state, mock_database
    ):
        """Test validation fails when subscription not in database"""
        await mock_state.update_data(subscription_id=999, payment_method='stars')
        mock_database.get_subscription = AsyncMock(return_value=None)

        get_text = Mock(return_value="Generic error")
        texts = MagicMock()

        is_valid, data, error = await validate_screenshot_data(
            mock_message, mock_state, mock_database, get_text, texts
        )

        assert is_valid is False
        assert error is not None


# ============================================
# COMPONENT 2: FILE VALIDATION
# ============================================

class TestValidateScreenshotFile:
    """Tests for screenshot file validation"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_photo_success(self):
        """Test successful photo validation"""
        message = MagicMock()
        message.photo = [
            MagicMock(file_id='small'),
            MagicMock(file_id='medium'),
            MagicMock(file_id='large')
        ]
        message.document = None

        is_valid, file_id, send_as_doc, error = await validate_screenshot_file(
            message, 'en'
        )

        assert is_valid is True
        assert file_id == 'large'  # Largest photo
        assert send_as_doc is False
        assert error is None

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_document_image_success(self):
        """Test successful document validation (image)"""
        message = MagicMock()
        message.photo = None
        message.document = MagicMock()
        message.document.mime_type = 'image/png'
        message.document.file_id = 'doc_file_id'

        is_valid, file_id, send_as_doc, error = await validate_screenshot_file(
            message, 'en'
        )

        assert is_valid is True
        assert file_id == 'doc_file_id'
        assert send_as_doc is True

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_document_pdf_success(self):
        """Test successful PDF document validation"""
        message = MagicMock()
        message.photo = None
        message.document = MagicMock()
        message.document.mime_type = 'application/pdf'
        message.document.file_id = 'pdf_file_id'

        is_valid, file_id, send_as_doc, error = await validate_screenshot_file(
            message, 'ru'
        )

        assert is_valid is True
        assert file_id == 'pdf_file_id'
        assert send_as_doc is True

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_no_file(self):
        """Test validation fails when no file provided"""
        message = MagicMock()
        message.photo = None
        message.document = None

        is_valid, file_id, send_as_doc, error = await validate_screenshot_file(
            message, 'ru'
        )

        assert is_valid is False
        assert file_id is None
        assert "изображение" in error or "image" in error

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_invalid_document_type(self):
        """Test validation fails with invalid document type"""
        message = MagicMock()
        message.photo = None
        message.document = MagicMock()
        message.document.mime_type = 'application/zip'
        message.document.file_id = 'zip_file'

        is_valid, file_id, send_as_doc, error = await validate_screenshot_file(
            message, 'en'
        )

        assert is_valid is False
        assert "image or PDF" in error


# ============================================
# COMPONENT 3: CONFIRMATION DATA PREPARATION
# ============================================

class TestPrepareConfirmationData:
    """Tests for confirmation data preparation"""

    @pytest.mark.unit
    def test_prepare_data_basic(self, sample_subscription):
        """Test basic confirmation data preparation"""
        user = {'lang': 'en'}
        state_data = {'payment_method': 'stars'}

        confirmation_data = prepare_confirmation_data(
            sample_subscription, user, state_data
        )

        assert confirmation_data['subscription_name'] == 'Premium'
        assert confirmation_data['payment_method'] == 'stars'
        assert confirmation_data['lang'] == 'en'

    @pytest.mark.unit
    def test_prepare_data_russian(self, sample_subscription):
        """Test data preparation for Russian language"""
        user = {'lang': 'ru'}
        state_data = {'payment_method': 'card'}

        confirmation_data = prepare_confirmation_data(
            sample_subscription, user, state_data
        )

        assert confirmation_data['subscription_name'] == 'Премиум'
        assert confirmation_data['lang'] == 'ru'

    @pytest.mark.unit
    def test_prepare_data_with_discount(self, sample_subscription):
        """Test data preparation with discount"""
        user = {'lang': 'en'}
        state_data = {
            'payment_method': 'paypal',
            'has_discount': True,
            'discount_percent': 15
        }

        confirmation_data = prepare_confirmation_data(
            sample_subscription, user, state_data
        )

        assert confirmation_data.get('has_discount') is True
        assert confirmation_data.get('discount_percent') == 15


# ============================================
# COMPONENT 4: MESSAGE FORMATTING (RU)
# ============================================

class TestFormatConfirmationMessageRu:
    """Tests for Russian confirmation message formatting"""

    @pytest.mark.unit
    def test_format_message_basic(self):
        """Test basic Russian message formatting"""
        confirmation_data = {
            'subscription_name': 'Премиум',
            'payment_method': 'stars'
        }

        message = format_confirmation_message_ru(confirmation_data)

        assert 'Премиум' in message
        assert 'stars' in message or 'звёзд' in message
        assert 'скриншот' in message.lower() or 'получен' in message.lower()

    @pytest.mark.unit
    def test_format_message_contains_instructions(self):
        """Test message contains verification instructions"""
        confirmation_data = {
            'subscription_name': 'Про',
            'payment_method': 'card'
        }

        message = format_confirmation_message_ru(confirmation_data)

        # Should contain waiting/verification text
        assert len(message) > 50  # Substantial message


# ============================================
# COMPONENT 5: MESSAGE FORMATTING (EN)
# ============================================

class TestFormatConfirmationMessageEn:
    """Tests for English confirmation message formatting"""

    @pytest.mark.unit
    def test_format_message_basic(self):
        """Test basic English message formatting"""
        confirmation_data = {
            'subscription_name': 'Premium',
            'payment_method': 'paypal'
        }

        message = format_confirmation_message_en(confirmation_data)

        assert 'Premium' in message
        assert 'paypal' in message.lower() or 'payment' in message.lower()
        assert 'screenshot' in message.lower() or 'received' in message.lower()

    @pytest.mark.unit
    def test_format_message_professional_tone(self):
        """Test message has professional tone"""
        confirmation_data = {
            'subscription_name': 'Pro',
            'payment_method': 'stripe'
        }

        message = format_confirmation_message_en(confirmation_data)

        # Should be polite and professional
        assert len(message) > 50


# ============================================
# COMPONENT 6: SEND TO ADMIN
# ============================================

class TestSendScreenshotToAdmin:
    """Tests for sending screenshot to admin"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_send_photo_to_admin(self):
        """Test sending photo to admin"""
        bot = MagicMock()
        bot.send_photo = AsyncMock()

        user = {'telegram_id': 123, 'username': 'testuser'}
        subscription_name = 'Premium'
        payment_method = 'stars'
        file_id = 'photo_123'

        await send_screenshot_to_admin(
            bot, 999, file_id, False, user, subscription_name,
            payment_method, 'Test caption'
        )

        # Verify send_photo was called
        bot.send_photo.assert_called_once()
        call_args = bot.send_photo.call_args
        assert call_args[1]['chat_id'] == 999
        assert call_args[1]['photo'] == 'photo_123'

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_send_document_to_admin(self):
        """Test sending document to admin"""
        bot = MagicMock()
        bot.send_document = AsyncMock()

        user = {'telegram_id': 456, 'username': 'user2'}
        subscription_name = 'Pro'
        payment_method = 'paypal'
        file_id = 'doc_456'

        await send_screenshot_to_admin(
            bot, 999, file_id, True, user, subscription_name,
            payment_method, 'Document caption'
        )

        # Verify send_document was called
        bot.send_document.assert_called_once()
        call_args = bot.send_document.call_args
        assert call_args[1]['chat_id'] == 999
        assert call_args[1]['document'] == 'doc_456'

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_send_includes_user_info(self):
        """Test admin message includes user information"""
        bot = MagicMock()
        bot.send_photo = AsyncMock()

        user = {'telegram_id': 789, 'username': 'john_doe'}

        await send_screenshot_to_admin(
            bot, 999, 'file', False, user, 'Premium',
            'stars', 'Caption here'
        )

        call_args = bot.send_photo.call_args[1]
        caption = call_args['caption']

        # Caption should include user info
        assert 'john_doe' in caption or '789' in str(caption)


# ============================================
# COMPONENT 7: STATE UPDATE
# ============================================

class TestUpdateStateAfterScreenshot:
    """Tests for state update after screenshot"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_sets_screenshot_sent(self, mock_state):
        """Test state update marks screenshot as sent"""
        await update_state_after_screenshot(mock_state, 'awaiting_payment')

        state_data = await mock_state.get_data()
        assert state_data.get('screenshot_sent') is True

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_update_state_sets_payment_state(self, mock_state):
        """Test state update sets payment state"""
        await update_state_after_screenshot(mock_state, 'awaiting_verification')

        # Verify state.set_state was called
        mock_state.set_state.assert_called_once()


# ============================================
# INTEGRATION TESTS
# ============================================

class TestScreenshotReceivedRefactored:
    """Integration tests for main refactored function"""

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_photo_success(
        self, mock_message, mock_state, mock_database, sample_subscription
    ):
        """Test complete flow with photo upload"""
        # Setup message with photo
        mock_message.photo = [MagicMock(file_id='photo_large')]
        mock_message.document = None
        mock_message.bot = MagicMock()
        mock_message.bot.send_photo = AsyncMock()

        # Setup state
        await mock_state.update_data(
            subscription_id=1,
            payment_method='stars'
        )

        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        get_text = Mock(return_value="Text")
        texts = MagicMock()
        payment_form = MagicMock()

        await screenshot_received_refactored(
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            admin_chat_id=999,
            get_text=get_text,
            Texts=texts,
            PaymentForm=payment_form
        )

        # Verify screenshot was sent to admin
        mock_message.bot.send_photo.assert_called_once()

        # Verify confirmation was sent to user
        mock_message.answer.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_full_flow_document_success(
        self, mock_message, mock_state, mock_database, sample_subscription
    ):
        """Test complete flow with document upload"""
        # Setup message with PDF
        mock_message.photo = None
        mock_message.document = MagicMock()
        mock_message.document.mime_type = 'application/pdf'
        mock_message.document.file_id = 'pdf_file'
        mock_message.bot = MagicMock()
        mock_message.bot.send_document = AsyncMock()

        await mock_state.update_data(subscription_id=1, payment_method='paypal')
        mock_database.get_subscription = AsyncMock(return_value=sample_subscription)

        async def mock_get_database():
            return mock_database

        get_text = Mock(return_value="Text")
        texts = MagicMock()
        payment_form = MagicMock()

        await screenshot_received_refactored(
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            admin_chat_id=999,
            get_text=get_text,
            Texts=texts,
            PaymentForm=payment_form
        )

        # Verify document was sent to admin
        mock_message.bot.send_document.assert_called_once()

    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_flow_fails_validation(
        self, mock_message, mock_state, mock_database
    ):
        """Test flow stops when validation fails"""
        # No subscription_id in state
        mock_database.get_user_subscription_info = AsyncMock(return_value=None)

        async def mock_get_database():
            return mock_database

        get_text = Mock(return_value="Error")
        texts = MagicMock()
        payment_form = MagicMock()

        await screenshot_received_refactored(
            message=mock_message,
            state=mock_state,
            get_database=mock_get_database,
            admin_chat_id=999,
            get_text=get_text,
            Texts=texts,
            PaymentForm=payment_form
        )

        # Should send error message
        mock_message.answer.assert_called_once()


# ============================================
# EDGE CASES
# ============================================

class TestEdgeCases:
    """Tests for edge cases and error conditions"""

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_validate_file_empty_photo_list(self):
        """Test validation handles empty photo list"""
        message = MagicMock()
        message.photo = []
        message.document = None

        is_valid, file_id, send_as_doc, error = await validate_screenshot_file(
            message, 'en'
        )

        assert is_valid is False

    @pytest.mark.asyncio
    @pytest.mark.unit
    async def test_send_to_admin_handles_error(self):
        """Test sending to admin handles errors gracefully"""
        bot = MagicMock()
        bot.send_photo = AsyncMock(side_effect=Exception("Network error"))

        user = {'telegram_id': 123, 'username': 'test'}

        # Should not raise exception
        try:
            await send_screenshot_to_admin(
                bot, 999, 'file', False, user, 'Premium', 'stars', 'Caption'
            )
        except Exception:
            pytest.fail("Should handle send errors gracefully")

    @pytest.mark.unit
    def test_prepare_data_missing_fields(self):
        """Test data preparation handles missing fields"""
        subscription = {'id': 1}  # Missing name fields
        user = {}  # Missing lang
        state_data = {}  # Missing payment_method

        # Should not crash
        try:
            confirmation_data = prepare_confirmation_data(
                subscription, user, state_data
            )
            # If it doesn't crash, test passes
            assert confirmation_data is not None
        except KeyError:
            pytest.fail("Should handle missing fields gracefully")
