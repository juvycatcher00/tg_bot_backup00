"""
Payment Flow Handlers.

SRP: Only handles payment confirmation and screenshot processing.
"""

import logging
from typing import Dict, Any, List

from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang
from src.core.dependencies import get_db
from texts import Texts, get_text
from forms import PaymentForm
from src.keyboards.inline_keyboards import payment_details_keyboard, payment_verification_keyboard
from config import config

logger = logging.getLogger(__name__)
router = Router(name="subscription_payment")


async def notify_admins_about_payment(
    bot: Bot,
    user: Dict[str, Any],
    subscription: Dict[str, Any],
    photo_file_id: str,
    payment_id: int
) -> int:
    """
    Notify all admins about a new payment screenshot.

    Args:
        bot: Bot instance
        user: User data dict
        subscription: Subscription data dict
        photo_file_id: Telegram file ID of the screenshot
        payment_id: Payment record ID

    Returns:
        Number of admins notified successfully
    """
    admin_ids = await _get_admin_ids()

    if not admin_ids:
        logger.warning("No admin IDs configured for payment notifications")
        return 0

    username = user.get('username', 'unknown')
    telegram_id = user.get('telegram_id', user.get('id', 'unknown'))

    admin_message = f"""
📸 <b>Новый скриншот оплаты!</b>

👤 Пользователь: @{username} (ID: {telegram_id})
📦 Подписка: {subscription.get('name_ru', 'Unknown')}
💰 Сумма: {subscription.get('price_ru', '?')} ₽

🔍 ID платежа: #{payment_id}

Проверьте оплату и подтвердите/отклоните её.
    """.strip()

    notified = 0
    keyboard = payment_verification_keyboard(payment_id)

    for admin_id in admin_ids:
        try:
            await bot.send_photo(
                chat_id=admin_id,
                photo=photo_file_id,
                caption=admin_message,
                parse_mode='HTML',
                reply_markup=keyboard
            )
            notified += 1
            logger.info(f"Admin {admin_id} notified about payment #{payment_id}")
        except Exception as e:
            logger.error(f"Failed to notify admin {admin_id}: {e}")

    return notified


async def _get_admin_ids() -> List[int]:
    """
    Get list of admin IDs who should receive payment notifications.

    Currently uses config.ADMIN_ID, but can be extended to query
    the database for all users with admin/super_admin role.
    """
    admin_ids = []

    # Primary admin from config
    if config.ADMIN_ID and config.ADMIN_ID > 0:
        admin_ids.append(config.ADMIN_ID)

    # TODO: In future, query database for all admins:
    # db = await get_db()
    # db_admins = await db.get_users_by_role(['admin', 'super_admin'])
    # admin_ids.extend([a['telegram_id'] for a in db_admins])

    return list(set(admin_ids))  # Remove duplicates


@router.callback_query(F.data == "confirm_payment")
async def confirm_payment(callback: CallbackQuery, state: FSMContext, **data):
    """
    Handle payment confirmation.

    Shows payment details and waits for screenshot.
    """
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(callback.from_user.id)
    lang = get_user_lang(user)

    state_data = await state.get_data()
    subscription_id = state_data.get('subscription_id')

    if not subscription_id:
        await callback.answer(get_text(Texts.SESSION_EXPIRED, lang))
        return

    try:
        subscription = await db.get_subscription(subscription_id)
        if not subscription:
            await callback.answer(get_text(Texts.SUBSCRIPTION_NOT_FOUND, lang))
            return

        # Get requisites
        requisites = await db.get_requisites_ru()

        # Format payment instructions
        text = format_payment_instructions(subscription, requisites, lang)

        keyboard = payment_details_keyboard(lang)

        await state.set_state(PaymentForm.waiting_screenshot)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error in confirm_payment: {e}")
        await callback.answer("Error processing payment")

    await callback.answer()


@router.message(PaymentForm.waiting_screenshot, F.photo)
async def screenshot_received(message: Message, state: FSMContext, **data):
    """
    Handle payment screenshot upload.

    Creates payment record and notifies admins.
    """
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(message.from_user.id)
    lang = get_user_lang(user)

    state_data = await state.get_data()
    subscription_id = state_data.get('subscription_id')
    promocode = state_data.get('promocode')

    if not subscription_id:
        await message.answer(get_text(Texts.SESSION_EXPIRED, lang))
        await state.clear()
        return

    try:
        # Get the largest photo
        photo = message.photo[-1]

        # Create payment record
        payment_id = await db.create_payment(
            user_id=user['id'],
            subscription_id=subscription_id,
            method='card_ru',
            screenshot_file_id=photo.file_id,
            promocode=promocode,
            is_extension=state_data.get('is_extension', False)
        )

        logger.info(f"Payment created: id={payment_id}, user={message.from_user.id}")

        # Get subscription details for admin notification
        subscription = await db.get_subscription(subscription_id)

        # Notify admins about new payment
        notified_count = await notify_admins_about_payment(
            bot=message.bot,
            user=user,
            subscription=subscription or {},
            photo_file_id=photo.file_id,
            payment_id=payment_id
        )
        logger.info(f"Notified {notified_count} admins about payment #{payment_id}")

        # Clear state
        await state.clear()

        # Send confirmation
        await message.answer(
            get_text(Texts.PAYMENT_SUBMITTED, lang),
            parse_mode='HTML'
        )

    except Exception as e:
        logger.error(f"Error processing screenshot: {e}")
        await message.answer(get_text(Texts.ERROR_OCCURRED, lang))


@router.message(PaymentForm.waiting_screenshot)
async def invalid_screenshot(message: Message, **data):
    """Handle non-photo messages when expecting screenshot."""
    db = data.get('db') or await get_db()
    user = data.get('user') or await db.get_user(message.from_user.id)
    lang = get_user_lang(user)

    await message.answer(get_text(Texts.SEND_SCREENSHOT, lang))


def format_payment_instructions(
    subscription: Dict[str, Any],
    requisites: Dict[str, Any],
    lang: str
) -> str:
    """Format payment instructions text."""
    name = subscription.get(f'name_{lang}', subscription.get('name_ru'))
    price = subscription.get(f'price_{lang}', subscription.get('price_ru'))

    lines = [
        f"<b>{get_text(Texts.PAYMENT_INSTRUCTIONS, lang)}</b>",
        "",
        f"📦 {get_text(Texts.SUBSCRIPTION, lang)}: {name}",
        f"💰 {get_text(Texts.AMOUNT, lang)}: {price}",
        "",
    ]

    if requisites:
        lines.append(f"<b>{get_text(Texts.REQUISITES, lang)}:</b>")
        if requisites.get('card_number'):
            lines.append(f"💳 {requisites['card_number']}")
        if requisites.get('bank_name'):
            lines.append(f"🏦 {requisites['bank_name']}")

    lines.extend([
        "",
        f"📸 {get_text(Texts.SEND_SCREENSHOT_INSTRUCTION, lang)}"
    ])

    return "\n".join(lines)
