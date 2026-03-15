# РЕКОМЕНДАЦИИ ПО ПРОИЗВОДИТЕЛЬНОСТИ:
# 1. Используйте asyncio.gather() для параллельных операций
# 2. Кэшируйте часто используемые данные
# 3. Избегайте блокирующих операций в асинхронном коде
# 4. Используйте connection pooling для БД
# 5. Оптимизируйте запросы к БД с помощью индексов
from enhanced_error_handler import handle_errors
import time
from src.services.bot_metrics import metrics

from texts import Texts
from aiogram import Router, F, Bot
from callback_utils import safe_answer_callback, safe_edit_message_text, safe_edit_message_reply_markup
from aiogram.types import CallbackQuery
import asyncio
import logging

from database_init import get_database
from input_validation import InputValidator
# SECURITY FIX: Import rate limiter for payment handlers
from src.middleware.rate_limiter import rate_limit

logger = logging.getLogger(__name__)
# SECURITY FIX #11: Removed deprecated hardcoded is_admin - use db.is_admin() instead
from chat_history_manager import track_chat_history
# from security_fixes import SecurityFixer  # Временно отключено
from secure_handlers import SecureHandlers

router = Router()


async def safe_background_task(coro, task_name="Background task"):
    """Wrapper для безопасного выполнения фоновых задач с обработкой ошибок"""
    try:
        await coro
    except Exception as e:
        logger.error(f"❌ {task_name} failed: {e}", exc_info=True)


async def mark_promocode_used_async(db, payment, user):
    """Асинхронная обработка промокода без блокировки основного потока"""
    try:
        # Mark promocode as used
        promocode_data = await db.get_promocode(payment['promocode'])
        if promocode_data:
            await db.mark_promocode_used(user['id'], promocode_data['id'])
            logger.info(f"Promocode {payment['promocode']} marked as used for user {user['id']}")
    except Exception as e:
        logger.error(f"Error marking promocode as used: {e}")


async def record_partner_referral(db, payment, user, subscription):
    """
    Записывает реферальный платеж для партнерских промокодов.

    RELIABILITY FIX: Uses atomic transaction to ensure consistency between
    user-partner linking and referral payment recording.

    Логика работы:
    1. Если использован партнерский промокод - привязываем пользователя к партнеру (если еще не привязан)
    2. Если промокода нет - проверяем, есть ли привязанный партнер у пользователя
    3. В обоих случаях записываем реферальный платеж АТОМАРНО
    """
    try:
        partner_id = None
        payment_split = 20  # Дефолтное значение
        promocode_id = None
        promocode_code = None
        should_link_user = False  # Flag to link user in atomic transaction

        # СЦЕНАРИЙ 1: Использован партнерский промокод
        if payment.get('promocode'):
            promocode_code = payment['promocode']
            logger.debug(f"Checking partner promocode: {promocode_code}")

            # Проверяем, является ли промокод партнерским
            partner_promo = await db.get_partner_promocode_data(promocode_code)

            if partner_promo:
                partner_id = partner_promo['partner_id']
                payment_split = partner_promo.get('payment_split', 20)
                promocode_id = partner_promo['id']
                should_link_user = True  # Will link in atomic transaction

                logger.info(f"Found partner promocode: {promocode_code}, partner_id={partner_id}, split={payment_split}%")
            else:
                logger.debug(f"Promocode {promocode_code} is not a partner promocode")

        # СЦЕНАРИЙ 2: Промокода нет, проверяем привязанного партнера
        if not partner_id:
            user_partner = await db.get_user_partner(user['id'])

            if user_partner:
                partner_id = user_partner['partner_id']
                payment_split = user_partner.get('partner_payment_split', 20)
                # promocode_id и promocode_code остаются None (автоматический платеж без промокода)
                should_link_user = False  # Already linked

                logger.info(f"User {user['id']} has linked partner {partner_id} with {payment_split}% split (auto payment)")
            else:
                logger.debug(f"No partner promocode and no linked partner for user {user['id']}, skipping partner referral")
                return

        # Если нашли партнера (через промокод или привязку) - записываем реферальный платеж
        if partner_id:
            # Определяем сумму платежа на основе языка пользователя
            user_lang = user.get('lang', 'ru')

            # Получаем полную цену подписки (ДО скидки) в обеих валютах
            full_price_rub = float(subscription.get('price_ru', 0) or 0)
            full_price_usd = float(subscription.get('price_en', 0) or 0)
            full_price_stars = subscription.get('price_xtr', 0)

            # Рассчитываем сумму для партнера: payment_split% от полной цены
            partner_payment_rub = full_price_rub * (payment_split / 100)
            partner_payment_usd = full_price_usd * (payment_split / 100)

            # Звезды начисляются только если оплата была через Telegram Stars
            partner_payment_stars = 0
            payment_method = payment.get('method', '')
            if payment_method == 'stars':
                partner_payment_stars = int(full_price_stars * (payment_split / 100))
                logger.info(f"Payment via Telegram Stars detected, stars will be credited to partner")

            logger.info(f"Partner payment calculation: full_price_rub={full_price_rub}₽, full_price_usd=${full_price_usd}, "
                       f"full_price_stars={full_price_stars}, payment_method={payment_method}, payment_split={payment_split}%, "
                       f"partner_rub={partner_payment_rub:.2f}₽, partner_usd=${partner_payment_usd:.2f}, partner_stars={partner_payment_stars}")

            # Получаем название подписки
            subscription_name = subscription.get('name_ru' if user_lang == 'ru' else 'name_en', 'Unknown')

            # RELIABILITY FIX: Use atomic transaction for link + payment
            success = await db.record_referral_payment_atomic(
                payment_id=payment['id'],
                user_id=user['id'],
                partner_id=partner_id,
                promocode_id=promocode_id,
                promocode_code=promocode_code,
                payment_amount=partner_payment_usd,
                subscription_id=subscription['id'],
                subscription_name=subscription_name,
                payment_amount_stars=partner_payment_stars,
                payment_amount_rub=partner_payment_rub,
                link_user=should_link_user,
                payment_split=payment_split
            )

            if success:
                payment_type = "with promocode" if promocode_code else "automatic (linked partner)"
                logger.info(f"Partner referral recorded atomically ({payment_type}): payment_id={payment['id']}, "
                           f"partner_id={partner_id}, amount=${partner_payment_amount:.2f}, stars={partner_payment_stars}")
            else:
                logger.error(f"Failed to record partner referral for payment {payment['id']}")

    except Exception as e:
        logger.error(f"Error recording partner referral: {e}", exc_info=True)


async def update_admin_message_async(callback, admin_name, payment, status_text):
    """Асинхронное обновление сообщения админу без блокировки"""
    try:
        # Build status message
        status_message = f"""

✅ ПОДПИСКА {status_text}
👨‍💼 Админ: {admin_name}
📅 Дата: {payment.get('timestamp', 'N/A')}"""
        
        # Try to edit caption first (for media messages)
        try:
            current_caption = callback.message.caption or ""
            new_caption = current_caption + status_message
            await callback.message.edit_caption(caption=new_caption)
        except Exception:
            # If edit_caption fails, try edit_text
            try:
                current_text = callback.message.text or ""
                # Безопасная обработка текста сообщения
                if current_text:
                    # from security_fixes import SecurityFixer  # Временно отключено
                    validation = {"is_valid": True, "sanitized_text": message.text, "issues": []}
                    if validation['valid']:
                        current_text = validation['sanitized']
                    else:
                        current_text = ""  # Используем пустую строку если текст невалидный
                new_text = current_text + status_message
                await safe_edit_message_text(callback, text=new_text)
            except Exception as e:
                logger.info(f"Failed to edit admin message: {e}")
                # Fallback: send new message
                await callback.bot.send_message(
                    chat_id=callback.message.chat.id,
                    text=status_message,
                    reply_to_message_id=callback.message.message_id
                )
    except Exception as e:
        logger.error(f"Error updating admin message: {e}")


# =============================================================================
# COMPLEXITY FIX #12: Refactored handle_payment_action into smaller functions
# Original was 240+ lines, now broken into focused helper functions
# =============================================================================

async def _validate_payment_callback(callback_data: str) -> tuple[str, int] | None:
    """Validate and parse payment callback data. Returns (action, payment_id) or None."""
    validated = InputValidator.validate_callback_data(callback_data)
    if not validated:
        return None

    try:
        parts = validated.split("_")
        if len(parts) < 3:
            return None

        action = parts[1]
        if action not in ("confirm", "reject"):
            return None

        payment_id = InputValidator.validate_payment_id(parts[2])
        if not payment_id:
            return None

        return (action, payment_id)
    except (IndexError, ValueError):
        return None


async def _process_referral_reward(db, user: dict, payment: dict) -> None:
    """Process referral reward for first-time paying referred users."""
    try:
        if not user.get('referred_by_user_id') or user.get('used_referral_discount'):
            logger.debug(f"🎁 [REFERRAL] Skip: referred_by={user.get('referred_by_user_id')}, used={user.get('used_referral_discount')}")
            return

        logger.info(f"🎁 [REFERRAL] User {user['id']} made first payment, rewarding referrer")
        await db.update_user(user['telegram_id'], used_referral_discount=True)

        from src.services.referral_service import referral_service
        if referral_service and payment.get('id'):
            await referral_service.reward_referrer(referred_user_id=user['id'], payment_id=payment['id'])
            logger.info(f"🎁 [REFERRAL] Referrer rewarded for user {user['id']}")
        else:
            logger.warning("🎁 [REFERRAL] Service not initialized or payment_id missing")
    except Exception as e:
        logger.error(f"🎁 [REFERRAL] Error: {e}", exc_info=True)


async def _clear_user_cache_safe(telegram_id: int) -> None:
    """Safely clear user cache after subscription update."""
    try:
        # CIRCULAR DEPENDENCY FIX: Import from dedicated module
        from src.utils.cache_utils import clear_user_cache
        await clear_user_cache(telegram_id)
    except Exception as e:
        logger.warning(f"Failed to clear user cache: {e}")


async def _notify_user_payment_confirmed(bot: Bot, user: dict, is_extension: bool) -> None:
    """Send payment confirmation notification to user."""
    from src.keyboards.inline_keyboards import payment_confirmed_keyboard

    user_lang = user.get('lang', 'ru')
    if is_extension:
        text = "✅ Ваш платеж подтвержден! Подписка продлена на 1 месяц." if user_lang == 'ru' else \
               "✅ Your payment is confirmed! Subscription extended for 1 month."
    else:
        text = "✅ Ваш платеж подтвержден! Подписка активирована." if user_lang == 'ru' else \
               "✅ Your payment is confirmed! Subscription activated."

    keyboard = payment_confirmed_keyboard(user_lang)
    await bot.send_message(user['telegram_id'], text, reply_markup=keyboard)


async def _handle_payment_confirm(db, callback: CallbackQuery, bot: Bot, payment: dict,
                                   user: dict, admin_name: str) -> str:
    """
    Handle payment confirmation logic. Returns callback answer text.

    PERFORMANCE FIX: Optimized from 4 sequential DB queries to parallel execution.
    Critical path (subscription assignment) runs first, side effects run in parallel.
    """
    # N+1 FIX #8: Parallel fetch subscription and payment_details while updating status
    update_task = db.update_payment_status(payment['id'], "confirmed")
    subscription_task = db.get_subscription(payment['subscription_id'])
    details_task = db.get_payment_details(payment['id'])

    _, subscription, payment_details = await asyncio.gather(
        update_task, subscription_task, details_task
    )

    if not subscription:
        return "❌ Подписка не найдена!"

    is_extension = payment_details.get('is_extension', False) if payment_details else False

    # CRITICAL PATH: Apply subscription first (this is what the user is waiting for)
    if is_extension:
        success = await db.extend_subscription_by_months(user['telegram_id'], 1)
        status_text = "ПОДТВЕРЖДЕНА (ПРОДЛЕНИЕ)"
        answer_text = "✅ Платеж подтвержден (продление)!"
    else:
        success = await db.assign_subscription(user['telegram_id'], payment['subscription_id'])
        status_text = "ПОДТВЕРЖДЕНА"
        answer_text = "✅ Платеж подтвержден!"

    if not success:
        return "❌ Ошибка при назначении подписки!"

    # PERFORMANCE FIX: Run all side effects in parallel (non-blocking)
    # These operations don't affect the subscription assignment result
    side_effect_tasks = []

    # 1. Promocode marking (if applicable)
    if payment.get('promocode'):
        side_effect_tasks.append(
            safe_background_task(
                mark_promocode_used_async(db, payment, user),
                f"Mark promocode {payment['promocode']} as used"
            )
        )

    # 2. Partner referral recording
    side_effect_tasks.append(
        safe_background_task(
            record_partner_referral(db, payment, user, subscription),
            f"Record partner referral for payment {payment['id']}"
        )
    )

    # 3. Referral reward processing
    side_effect_tasks.append(
        safe_background_task(
            _process_referral_reward(db, user, payment),
            f"Process referral reward for user {user['id']}"
        )
    )

    # 4. Cache invalidation
    side_effect_tasks.append(
        safe_background_task(
            _clear_user_cache_safe(user['telegram_id']),
            f"Clear cache for user {user['telegram_id']}"
        )
    )

    # 5. User notification
    side_effect_tasks.append(
        safe_background_task(
            _notify_user_payment_confirmed(bot, user, is_extension),
            f"Notify user {user['telegram_id']} of payment confirmation"
        )
    )

    # 6. Admin message update
    side_effect_tasks.append(
        safe_background_task(
            update_admin_message_async(callback, admin_name, payment, status_text),
            f"Update admin message: {status_text}"
        )
    )

    # Execute all side effects in parallel (fire-and-forget style but awaited)
    # This ensures all operations complete before the handler returns,
    # but they run concurrently instead of sequentially
    await asyncio.gather(*side_effect_tasks, return_exceptions=True)

    return answer_text


async def _handle_payment_reject(db, callback: CallbackQuery, payment: dict, admin_name: str) -> str:
    """Handle payment rejection logic. Returns callback answer text."""
    await db.update_payment_status(payment['id'], "rejected")

    asyncio.create_task(safe_background_task(
        update_admin_message_async(callback, admin_name, payment, "ОТКЛОНЕНА"),
        "Update admin message for rejection"
    ))

    return "❌ Платеж отклонен!"


@rate_limit(limit=95, window=60)  # SECURITY FIX: Limit payment actions to 95 per minute
@router.callback_query(F.data.startswith("payment_"))
async def handle_payment_action(callback: CallbackQuery, bot: Bot):
    """
    Handle payment confirmation/rejection in screenshots group.
    COMPLEXITY FIX #12: Refactored from 240 lines to ~40 lines using helper functions.
    SECURITY FIX: Added rate limiting to prevent abuse.
    """
    metrics.track_message("payment_callback", status="received")

    # Check admin access
    db = await get_database()
    user_is_admin = await db.is_admin(callback.from_user.id) or await db.is_super_admin(callback.from_user.id)
    if not user_is_admin:
        await safe_answer_callback(callback, "❌ Access denied!")
        return

    # Validate callback
    parsed = await _validate_payment_callback(callback.data)
    if not parsed:
        logger.warning(f"Invalid callback from admin {callback.from_user.id}: {callback.data}")
        await safe_answer_callback(callback, "❌ Invalid payment callback!")
        return

    action, payment_id = parsed

    try:
        # N+1 FIX #8: Fetch payment first, then parallel fetch user and admin
        payment = await db.get_payment(payment_id)
        if not payment:
            await safe_answer_callback(callback, "❌ Платеж не найден!")
            return

        # Parallel fetch: user by payment.user_id and admin by callback.from_user.id
        user, admin = await asyncio.gather(
            db.get_user_by_id(payment['user_id']),
            db.get_user(callback.from_user.id)
        )

        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return

        admin_name = admin.get('nickname', 'Admin') if admin else 'Admin'

        if action == "confirm":
            answer = await _handle_payment_confirm(db, callback, bot, payment, user, admin_name)
        else:
            answer = await _handle_payment_reject(db, callback, payment, admin_name)

        try:
            await safe_answer_callback(callback, answer)
        except Exception:
            pass  # Ignore timeout errors

    except Exception as e:
        logger.error(f"Error handling payment action: {e}", exc_info=True)
        try:
            await safe_answer_callback(callback, "❌ Ошибка при обработке платежа!")
        except Exception:
            pass



