"""
Yearly Subscription Handlers.

Handles yearly (365 days) subscription purchases.
"""

import logging
from datetime import datetime
from typing import Dict, Any

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext

from src.handlers.subscription.utils import safe_edit_message, get_user_lang
from src.core.dependencies import get_db
from texts import Texts, get_text

logger = logging.getLogger(__name__)
router = Router(name="yearly_subscriptions")

# Import CryptoBot service
try:
    from src.services.cryptobot_service import cryptobot_service
    CRYPTOBOT_AVAILABLE = True
except ImportError:
    CRYPTOBOT_AVAILABLE = False
    logger.warning("CryptoBot service not available for yearly subscriptions")


def yearly_subscriptions_keyboard(subscriptions: list, lang: str) -> InlineKeyboardMarkup:
    """
    Create keyboard with yearly subscription options.

    Args:
        subscriptions: List of subscriptions with yearly prices
        lang: User language
    """
    buttons = []

    for sub in subscriptions:
        name = sub.get('name_ru') if lang == 'ru' else sub.get('name_en', sub.get('name_ru'))
        price_yearly = sub.get('price_yearly')
        price_yearly_xtr = sub.get('price_yearly_xtr')

        if price_yearly:
            if lang == 'ru':
                price_text = f"{int(price_yearly)} ₽"
            else:
                price_text = f"${int(price_yearly / 90)}"  # Approximate USD

            button_text = f"{name} — {price_text}/год"
            buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"yearly_sub_{sub['id']}"
                )
            ])

    # Back button
    back_text = "⬅️ Назад" if lang == 'ru' else "⬅️ Back"
    buttons.append([
        InlineKeyboardButton(
            text=back_text,
            callback_data="back_to_subscriptions"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def yearly_subscription_detail_keyboard(
    subscription: dict,
    cost_info: dict,
    lang: str
) -> InlineKeyboardMarkup:
    """
    Create keyboard for yearly subscription purchase confirmation.
    """
    buttons = []
    sub_id = subscription['id']

    # CryptoBot payment button (primary)
    if CRYPTOBOT_AVAILABLE and cost_info.get('cost_rub', 0) > 0:
        crypto_text = f"₿ CryptoBot (USDT)" if lang == 'ru' else f"₿ CryptoBot (USDT)"
        buttons.append([
            InlineKeyboardButton(
                text=crypto_text,
                callback_data=f"yearly_pay_crypto_{sub_id}"
            )
        ])

    # Stars payment button
    if cost_info.get('cost_xtr', 0) > 0:
        stars_text = f"⭐ Оплатить {cost_info['cost_xtr']} Stars" if lang == 'ru' else f"⭐ Pay {cost_info['cost_xtr']} Stars"
        buttons.append([
            InlineKeyboardButton(
                text=stars_text,
                callback_data=f"yearly_pay_xtr_{sub_id}"
            )
        ])

    # Back button
    back_text = "⬅️ Назад" if lang == 'ru' else "⬅️ Back"
    buttons.append([
        InlineKeyboardButton(
            text=back_text,
            callback_data="yearly_subscriptions"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "yearly_subscriptions")
async def show_yearly_subscriptions(callback: CallbackQuery, user: Dict[str, Any] = None, **data):
    """
    Show available yearly subscriptions.
    """
    db = data.get('db') or await get_db()

    if user is None:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.answer("User not found")
        return

    lang = get_user_lang(user)

    try:
        # Get yearly subscriptions
        subscriptions = await db.get_yearly_subscriptions()

        if not subscriptions:
            if lang == 'ru':
                text = "📅 <b>Годовые подписки</b>\n\n❌ Годовые подписки пока не доступны."
            else:
                text = "📅 <b>Yearly Subscriptions</b>\n\n❌ Yearly subscriptions are not available yet."

            keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(
                    text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                    callback_data="back_to_subscriptions"
                )
            ]])
        else:
            if lang == 'ru':
                text = (
                    '<tg-emoji emoji-id="5449867144147776540">📅</tg-emoji> <b>Годовая подписка (365 дней)</b>\n\n'
                    "💡 Выгоднее месячной подписки!\n"
                    "✅ Оплата один раз в год\n"
                    "✅ Все функции подписки\n\n"
                    "Выберите подписку:"
                )
            else:
                text = (
                    "📅 <b>Yearly Subscription (365 days)</b>\n\n"
                    "💡 Better value than monthly!\n"
                    "✅ Pay once a year\n"
                    "✅ All subscription features\n\n"
                    "Choose a subscription:"
                )

            keyboard = yearly_subscriptions_keyboard(subscriptions, lang)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error showing yearly subscriptions: {e}")
        await callback.answer("Error loading yearly subscriptions")

    await callback.answer()


@router.callback_query(F.data.startswith("yearly_sub_"))
async def show_yearly_subscription_detail(callback: CallbackQuery, user: Dict[str, Any] = None, **data):
    """
    Show yearly subscription details with price calculation.
    """
    db = data.get('db') or await get_db()

    if user is None:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.answer("User not found")
        return

    lang = get_user_lang(user)

    try:
        # Extract subscription ID
        sub_id = int(callback.data.split("_")[-1])

        # Get subscription info
        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await callback.answer("Subscription not found")
            return

        subscription = dict(subscription)

        # Calculate upgrade cost
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await callback.answer(cost_info.get('message', 'Error'))
            return

        name = subscription.get('name_ru') if lang == 'ru' else subscription.get('name_en', subscription.get('name_ru'))
        description = subscription.get('description_ru') if lang == 'ru' else subscription.get('description_en', subscription.get('description_ru'))

        # Format limits
        beats_limit = subscription.get('beats_limit', 0)
        loops_limit = subscription.get('loops_limit', 0)
        beats_display = '♾️' if beats_limit >= 999999 else str(beats_limit)
        loops_display = '♾️' if loops_limit >= 999999 else str(loops_limit)

        if lang == 'ru':
            text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Годовая подписка: {name}\n\n'
            text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
            text += f'💰 {cost_info["cost_rub"]:.0f} ₽\n\n'
            text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:\n'
            text += f'• Биты: {beats_display}\n'
            text += f'• Лупы: {loops_display}\n\n'
            text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:\n\n'
            text += f'{description}'

            if cost_info.get('discount_rub', 0) > 0:
                text += f'\n\n<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Скидка за остаток подписки: -{cost_info["discount_rub"]:.0f} ₽'
        else:
            text = f'<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Yearly Subscription: {name}\n\n'
            text += f'<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {cost_info.get("cost_xtr", 0)} XTR\n'
            text += f'💰 ${max(1, int(cost_info["cost_rub"] / 90))} USD\n\n'
            text += f'<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:\n'
            text += f'• Beats: {beats_display}\n'
            text += f'• Loops: {loops_display}\n\n'
            text += f'<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:\n\n'
            text += f'{description}'

            if cost_info.get('discount_rub', 0) > 0:
                text += f'\n\n<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Discount for remaining days: -{cost_info["discount_rub"]:.0f} RUB'

        keyboard = yearly_subscription_detail_keyboard(subscription, cost_info, lang)

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error showing yearly subscription detail: {e}")
        await callback.answer("Error loading subscription")

    await callback.answer()


@router.callback_query(F.data.startswith("yearly_pay_crypto_"))
async def yearly_pay_crypto(callback: CallbackQuery, user: Dict[str, Any] = None, **data):
    """
    Handle yearly subscription CryptoBot payment.
    Creates invoice and shows payment link.
    """
    db = data.get('db') or await get_db()

    if user is None:
        user = await db.get_user(callback.from_user.id)

    if not user:
        await callback.answer("User not found")
        return

    lang = get_user_lang(user) if user else 'ru'

    try:
        sub_id = int(callback.data.split("_")[-1])

        # Get subscription info
        subscription = await db.fetchrow(
            "SELECT * FROM subscriptions WHERE id = $1",
            sub_id
        )

        if not subscription:
            await callback.answer("Subscription not found")
            return

        subscription = dict(subscription)

        # Calculate cost with discount
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await callback.answer(cost_info.get('message', 'Error'))
            return

        final_price = cost_info['cost_rub']

        if final_price <= 0:
            await callback.answer("Invalid price" if lang != 'ru' else "Неверная цена")
            return

        # Convert RUB to USDT (approximate rate)
        usdt_amount = round(final_price / 100, 2)
        if usdt_amount < 0.01:
            usdt_amount = 0.01

        # Create CryptoBot invoice
        subscription_name = subscription.get('name_ru', '') or subscription.get('name', '')
        result = await cryptobot_service.create_invoice(
            amount=usdt_amount,
            asset='USDT',
            description=f"Годовая подписка: {subscription_name} (365 дней)",
            user_id=callback.from_user.id,
            subscription_id=sub_id
        )

        if not result:
            logger.error(f"CryptoBot invoice creation failed for yearly subscription")
            await callback.answer("Error creating invoice" if lang != 'ru' else "Ошибка создания счёта")
            return

        pay_url = result.get('pay_url')
        invoice_id = result.get('invoice_id')

        # Generate order_id with yearly marker
        order_id = f"cb_yearly_{callback.from_user.id}_{sub_id}_{invoice_id}"

        # Save payment to database with yearly metadata
        await db.execute("""
            INSERT INTO payments (
                user_id, subscription_id, external_payment_id,
                amount_rub, status, payment_method, method, created_at,
                metadata
            ) VALUES ($1, $2, $3, $4, 'pending', 'cryptobot', 'cryptobot', $5, $6::jsonb)
        """, user['id'], sub_id, order_id, final_price, datetime.now(),
            f'{{"invoice_id": "{invoice_id}", "usdt_amount": {usdt_amount}, "is_yearly": true, "duration_days": 365, "discount_rub": {cost_info.get("discount_rub", 0)}}}')

        # Show payment link
        if lang == 'ru':
            message_text = (
                f"💰 <b>Счёт на годовую подписку создан!</b>\n\n"
                f"📦 Подписка: <b>{subscription_name}</b>\n"
                f"⏱ Срок: <b>365 дней</b>\n"
                f"💵 Сумма: <b>${usdt_amount} USDT</b>\n"
                f"(≈ {final_price:.0f} ₽)\n"
            )
            if cost_info.get('discount_rub', 0) > 0:
                message_text += f"🎁 Учтена скидка: -{cost_info['discount_rub']:.0f} ₽\n"
            message_text += (
                f"\nНажмите кнопку ниже для оплаты через @CryptoBot\n\n"
                f"⚡ <i>Оплата подтвердится автоматически</i>"
            )
        else:
            message_text = (
                f"💰 <b>Yearly Subscription Invoice Created!</b>\n\n"
                f"📦 Subscription: <b>{subscription_name}</b>\n"
                f"⏱ Duration: <b>365 days</b>\n"
                f"💵 Amount: <b>${usdt_amount} USDT</b>\n"
                f"(≈ {final_price:.0f} RUB)\n"
            )
            if cost_info.get('discount_rub', 0) > 0:
                message_text += f"🎁 Discount applied: -{cost_info['discount_rub']:.0f} RUB\n"
            message_text += (
                f"\nClick the button below to pay via @CryptoBot\n\n"
                f"⚡ <i>Payment will be confirmed automatically</i>"
            )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить" if lang == 'ru' else "💳 Pay", url=pay_url)],
            [InlineKeyboardButton(text="⬅️ Назад" if lang == 'ru' else "⬅️ Back", callback_data=f"yearly_sub_{sub_id}")]
        ])

        await safe_edit_message(callback.message, message_text, reply_markup=keyboard)

        logger.info(f"CryptoBot yearly invoice created: {invoice_id} for user {callback.from_user.id}, sub {sub_id}")

    except Exception as e:
        logger.error(f"Error processing yearly crypto payment: {e}", exc_info=True)
        await callback.answer("Payment error")

    await callback.answer()


@router.callback_query(F.data.startswith("yearly_pay_xtr_"))
async def yearly_pay_xtr(callback: CallbackQuery, user: Dict[str, Any] = None, **data):
    """
    Handle yearly subscription Stars payment.
    """
    db = data.get('db') or await get_db()

    if user is None:
        user = await db.get_user(callback.from_user.id)

    lang = get_user_lang(user) if user else 'ru'

    try:
        sub_id = int(callback.data.split("_")[-1])

        # Calculate cost
        cost_info = await db.calculate_yearly_upgrade_cost(
            callback.from_user.id,
            sub_id
        )

        if not cost_info.get('success'):
            await callback.answer(cost_info.get('message', 'Error'))
            return

        # TODO: Integrate with Telegram Stars payment
        if lang == 'ru':
            text = (
                f"⭐ <b>Оплата Stars</b>\n\n"
                f"Сумма: {cost_info['cost_xtr']} Stars\n\n"
                f"Оплата Stars будет добавлена позже."
            )
        else:
            text = (
                f"⭐ <b>Stars Payment</b>\n\n"
                f"Amount: {cost_info['cost_xtr']} Stars\n\n"
                f"Stars payment coming soon."
            )

        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data=f"yearly_sub_{sub_id}"
            )
        ]])

        await safe_edit_message(callback.message, text, reply_markup=keyboard)

    except Exception as e:
        logger.error(f"Error processing Stars payment: {e}")
        await callback.answer("Payment error")

    await callback.answer()
