"""
Referral Service - Сервис для работы с реферальной системой
Управление наградами, временными апгрейдами, скидками
"""

from datetime import datetime, timedelta
from typing import Optional
import logging

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from bot_settings import REFERRAL_REWARD_DAYS, REFERRAL_MONTHLY_MAX

logger = logging.getLogger(__name__)


class ReferralService:
    """Сервис для работы с реферальной системой"""

    def __init__(self, db, cache, bot):
        """
        Инициализация сервиса

        Args:
            db: Database instance
            cache: Cache instance (unified_cache_system)
            bot: Bot instance
        """
        self.db = db
        self.cache = cache
        self.bot = bot

    async def reward_referrer(self, referred_user_id: int, payment_id: int):
        """
        Начислить UNLIMITED на 1 день рефереру

        Логика:
        - Проверка наличия реферера
        - Проверка ежемесячного лимита (1 награда в месяц от 1 пользователя)
        - Сохранение оригинальной подписки
        - Установка UNLIMITED на 1 день
        - Уведомления

        Args:
            referred_user_id: ID пользователя который оплатил
            payment_id: ID платежа
        """
        try:
            # 1. Найти пользователя который оплатил
            referred_user = await self.db.get_user_by_id(referred_user_id)
            if not referred_user or not referred_user.get('referred_by_user_id'):
                logger.info(f"User {referred_user_id} has no referrer")
                return

            referrer_id = referred_user.get('referred_by_user_id')
            referrer = await self.db.get_user(referrer_id)  # referrer_id is now telegram_id
            if not referrer:
                logger.error(f"Referrer {referrer_id} not found")
                return

            # 2. Проверить не была ли уже выдана награда (1 раз ВСЕГО от пользователя)
            # Используем referrer['id'] (internal id), а не referrer_id (telegram_id)
            can_reward = await self.db.can_reward_referrer(
                referrer_id=referrer['id'],
                referred_user_id=referred_user_id
            )

            if not can_reward:
                logger.info(
                    f"Reward already given to referrer {referrer['id']} "
                    f"from user {referred_user_id} (one-time only)"
                )
                return

            # 3. Получить UNLIMITED подписку
            unlimited_sub = await self.db.get_subscription_by_name('UNLIMITED')
            if not unlimited_sub:
                logger.error("UNLIMITED subscription not found in database!")
                return

            # 4. Сохранить текущую подписку реферера
            original_subscription_id = referrer.get('subscription_id')
            original_end_date = referrer.get('subscription_expiry')

            # 5. Создать временный апгрейд
            now = datetime.now()
            unlimited_end = now + timedelta(days=REFERRAL_REWARD_DAYS)

            await self.db.create_temporary_unlimited_upgrade(
                user_id=referrer['id'],
                original_subscription_id=original_subscription_id,
                original_end_date=original_end_date,  # Может быть NULL для FREE
                unlimited_start_date=now,
                unlimited_end_date=unlimited_end
            )

            # 6. Установить UNLIMITED на 1 день
            await self.db.update_user_subscription(
                user_id=referrer['id'],
                subscription_id=unlimited_sub['id'],
                subscription_end_date=unlimited_end
            )

            # 7. Очистить кэш пользователя
            await self.cache.delete('user', referrer['id'])

            # 8. Записать награду в историю
            await self.db.create_referral_reward(
                referrer_id=referrer['id'],
                referred_user_id=referred_user_id,
                payment_id=payment_id,
                trigger_type='payment'
            )

            # 9. Получить информацию об оригинальной подписке для уведомления
            original_sub = await self.db.get_subscription(original_subscription_id)

            # Получить язык реферера
            referrer_lang = referrer.get('lang', 'ru')

            # Название оригинальной подписки на нужном языке
            if referrer_lang == 'ru':
                original_sub_name = original_sub.get('name_ru', original_sub.get('name', 'Неизвестно'))
            else:
                original_sub_name = original_sub.get('name_en', original_sub.get('name', 'Unknown'))

            # Форматирование даты окончания UNLIMITED
            unlimited_end_str = unlimited_end.strftime('%d.%m.%Y %H:%M')

            # 10. Уведомление рефереру (двуязычное)
            if referrer_lang == 'ru':
                notification_text = (
                    f"🎉 <b>Поздравляем!</b>\n\n"
                    f"👤 Ваш приглашённый пользователь оплатил подписку!\n\n"
                    f"🎁 <b>ВЫ ПОЛУЧИЛИ НАГРАДУ:</b>\n"
                    f"✨ Подписка <b>UNLIMITED</b> на {REFERRAL_REWARD_DAYS} день\n\n"
                    f"📅 <b>Действует до:</b> {unlimited_end_str}\n\n"
                    f"ℹ️ После окончания награды:\n"
                    f"→ Ваша подписка вернётся к <b>{original_sub_name}</b>\n"
                    f"→ Время действия будет сохранено\n\n"
                    f"💡 Приглашайте ещё друзей и получайте больше наград!"
                )
            else:
                notification_text = (
                    f"🎉 <b>Congratulations!</b>\n\n"
                    f"👤 Your invited user paid for a subscription!\n\n"
                    f"🎁 <b>YOU RECEIVED A REWARD:</b>\n"
                    f"✨ <b>UNLIMITED</b> subscription for {REFERRAL_REWARD_DAYS} day\n\n"
                    f"📅 <b>Valid until:</b> {unlimited_end_str}\n\n"
                    f"ℹ️ After the reward expires:\n"
                    f"→ Your subscription will return to <b>{original_sub_name}</b>\n"
                    f"→ The expiry date will be preserved\n\n"
                    f"💡 Invite more friends and get more rewards!"
                )

            # Кнопка для закрытия уведомления
            ok_button = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="✅ OK",
                    callback_data="dismiss_notification"
                )]
            ])

            await self.bot.send_message(
                referrer['telegram_id'],
                notification_text,
                parse_mode="HTML",
                reply_markup=ok_button
            )

            logger.info(
                f"Rewarded referrer {referrer['id']} (user_id={referrer['telegram_id']}) "
                f"with UNLIMITED for {REFERRAL_REWARD_DAYS} day"
            )

        except Exception as e:
            logger.error(f"Error rewarding referrer for payment {payment_id}: {e}", exc_info=True)

    async def reward_referrer_on_first_file(self, referred_user_id: int):
        """
        Начислить UNLIMITED на 1 день рефереру при первом файле реферала

        Триггер: реферал отправил свой ПЕРВЫЙ файл

        Args:
            referred_user_id: ID пользователя который отправил первый файл
        """
        try:
            # 1. Найти пользователя который отправил файл
            referred_user = await self.db.get_user_by_id(referred_user_id)
            if not referred_user or not referred_user.get('referred_by_user_id'):
                logger.debug(f"User {referred_user_id} has no referrer, skipping reward")
                return

            referrer_id = referred_user.get('referred_by_user_id')
            referrer = await self.db.get_user(referrer_id)  # referrer_id is now telegram_id
            if not referrer:
                logger.error(f"Referrer {referrer_id} not found")
                return

            # 2. Проверить не была ли уже выдана награда (1 раз ВСЕГО от пользователя)
            # Используем referrer['id'] (internal id), а не referrer_id (telegram_id)
            can_reward = await self.db.can_reward_referrer(
                referrer_id=referrer['id'],
                referred_user_id=referred_user_id
            )

            if not can_reward:
                logger.info(
                    f"Reward already given to referrer {referrer['id']} "
                    f"from user {referred_user_id} (one-time only)"
                )
                return

            # 3. Проверить месячный лимит рефералов (макс 10 в месяц)
            # Используем referrer['id'] (internal id)
            monthly_count = await self.db.get_referrer_monthly_reward_count(referrer['id'])
            if monthly_count >= REFERRAL_MONTHLY_MAX:
                logger.info(
                    f"Referrer {referrer['id']} reached monthly limit ({monthly_count}/{REFERRAL_MONTHLY_MAX})"
                )
                # Уведомить реферера о достижении лимита
                referrer_lang = referrer.get('lang', 'ru')
                if referrer_lang == 'ru':
                    limit_text = (
                        f"⚠️ <b>Достигнут месячный лимит рефералов</b>\n\n"
                        f"Вы пригласили {REFERRAL_MONTHLY_MAX} друзей в этом месяце.\n"
                        f"Лимит обновится 1-го числа следующего месяца."
                    )
                else:
                    limit_text = (
                        f"⚠️ <b>Monthly referral limit reached</b>\n\n"
                        f"You've invited {REFERRAL_MONTHLY_MAX} friends this month.\n"
                        f"Limit resets on the 1st of next month."
                    )
                try:
                    await self.bot.send_message(referrer['telegram_id'], limit_text, parse_mode="HTML")
                except Exception as e:
                    logger.debug(f"Failed to send limit notification: {e}")
                return

            # 4. Получить UNLIMITED подписку
            unlimited_sub = await self.db.get_subscription_by_name('UNLIMITED')
            if not unlimited_sub:
                logger.error("UNLIMITED subscription not found in database!")
                return

            # 5. Сохранить текущую подписку реферера
            original_subscription_id = referrer.get('subscription_id')
            original_end_date = referrer.get('subscription_expiry')

            # 6. Создать временный апгрейд
            now = datetime.now()
            unlimited_end = now + timedelta(days=REFERRAL_REWARD_DAYS)

            await self.db.create_temporary_unlimited_upgrade(
                user_id=referrer['id'],
                original_subscription_id=original_subscription_id,
                original_end_date=original_end_date,
                unlimited_start_date=now,
                unlimited_end_date=unlimited_end
            )

            # 7. Установить UNLIMITED на 1 день
            await self.db.update_user_subscription(
                user_id=referrer['id'],
                subscription_id=unlimited_sub['id'],
                subscription_end_date=unlimited_end
            )

            # 8. Очистить кэш пользователя
            await self.cache.delete('user', referrer['id'])

            # 9. Записать награду в историю
            await self.db.create_referral_reward(
                referrer_id=referrer['id'],
                referred_user_id=referred_user_id,
                payment_id=None,  # None для триггера по файлу
                trigger_type='first_file'
            )

            # 10. Получить информацию об оригинальной подписке для уведомления
            original_sub = await self.db.get_subscription(original_subscription_id)
            referrer_lang = referrer.get('lang', 'ru')

            if referrer_lang == 'ru':
                original_sub_name = original_sub.get('name_ru', original_sub.get('name', 'Неизвестно'))
            else:
                original_sub_name = original_sub.get('name_en', original_sub.get('name', 'Unknown'))

            unlimited_end_str = unlimited_end.strftime('%d.%m.%Y %H:%M')

            # 11. Уведомление рефереру
            if referrer_lang == 'ru':
                notification_text = (
                    f"🎉 <b>Поздравляем!</b>\n\n"
                    f"👤 Ваш приглашённый друг отправил свой первый файл!\n\n"
                    f"🎁 <b>ВЫ ПОЛУЧИЛИ НАГРАДУ:</b>\n"
                    f"✨ Подписка <b>UNLIMITED</b> на {REFERRAL_REWARD_DAYS} день\n\n"
                    f"📅 <b>Действует до:</b> {unlimited_end_str}\n\n"
                    f"📊 Рефералов в этом месяце: {monthly_count + 1}/{REFERRAL_MONTHLY_MAX}\n\n"
                    f"💡 Приглашайте ещё друзей и получайте больше наград!"
                )
            else:
                notification_text = (
                    f"🎉 <b>Congratulations!</b>\n\n"
                    f"👤 Your invited friend sent their first file!\n\n"
                    f"🎁 <b>YOU RECEIVED A REWARD:</b>\n"
                    f"✨ <b>UNLIMITED</b> subscription for {REFERRAL_REWARD_DAYS} day\n\n"
                    f"📅 <b>Valid until:</b> {unlimited_end_str}\n\n"
                    f"📊 Referrals this month: {monthly_count + 1}/{REFERRAL_MONTHLY_MAX}\n\n"
                    f"💡 Invite more friends and get more rewards!"
                )

            # Кнопка для закрытия уведомления
            ok_button = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="✅ OK",
                    callback_data="dismiss_notification"
                )]
            ])

            await self.bot.send_message(
                referrer['telegram_id'],
                notification_text,
                parse_mode="HTML",
                reply_markup=ok_button
            )

            logger.info(
                f"Rewarded referrer {referrer['id']} (telegram_id={referrer['telegram_id']}) "
                f"with UNLIMITED for {REFERRAL_REWARD_DAYS} day (first file trigger)"
            )

        except Exception as e:
            logger.error(f"Error rewarding referrer on first file for user {referred_user_id}: {e}", exc_info=True)

    async def revert_expired_unlimited_upgrades(self):
        """
        Вернуть подписки после истечения UNLIMITED периода

        Вызывается из scheduler каждый час.

        Логика:
        - Найти все истекшие апгрейды
        - Проверить что пользователь не купил новую подписку вручную
        - Вернуть к оригинальной подписке с оригинальной датой окончания
        - Уведомить пользователя
        """
        try:
            now = datetime.now()

            # Найти истекшие апгрейды
            upgrades = await self.db.get_expired_unlimited_upgrades(now)

            logger.info(f"Found {len(upgrades)} expired UNLIMITED upgrades to revert")

            for upgrade in upgrades:
                try:
                    user = await self.db.get_user_by_id(upgrade['user_id'])
                    if not user:
                        logger.warning(f"User {upgrade['user_id']} not found during revert")
                        continue

                    unlimited_sub = await self.db.get_subscription_by_name('UNLIMITED')
                    if not unlimited_sub:
                        logger.error("UNLIMITED subscription not found")
                        continue

                    # Проверить что подписка не изменилась вручную
                    if user.get('subscription_id') == unlimited_sub['id']:
                        # Вернуть к оригинальной подписке с оригинальным временем
                        await self.db.update_user_subscription(
                            user_id=upgrade['user_id'],
                            subscription_id=upgrade['original_subscription_id'],
                            subscription_end_date=upgrade['original_end_date']  # ВАЖНО: восстанавливаем время!
                        )

                        # Отметить апгрейд как отмененный
                        await self.db.mark_unlimited_upgrade_reverted(upgrade['id'])

                        # Очистить кэш
                        await self.cache.delete('user', user['id'])

                        # Получить информацию о подписке для уведомления
                        original_sub = await self.db.get_subscription(upgrade['original_subscription_id'])
                        original_sub_name = original_sub.get('name_ru', original_sub.get('name', 'Unknown'))

                        # Форматирование даты окончания
                        if upgrade['original_end_date']:
                            end_date_str = upgrade['original_end_date'].strftime('%d.%m.%Y')
                            date_info = f"\n📅 Действует до: **{end_date_str}**"
                        else:
                            date_info = "\n⏰ **Бессрочная подписка**"

                        # Уведомление пользователя
                        await self.bot.send_message(
                            user['telegram_id'],
                            f"⏰ **Период UNLIMITED завершен**\n\n"
                            f"Ваша подписка вернулась к уровню: **{original_sub_name}**{date_info}",
                            parse_mode="Markdown"
                        )

                        logger.info(
                            f"Reverted UNLIMITED upgrade for user {user['id']} "
                            f"(telegram_id={user['telegram_id']}) "
                            f"to subscription {original_sub_name}"
                        )
                    else:
                        # Пользователь купил новую подписку вручную - не откатывать
                        await self.db.mark_unlimited_upgrade_reverted(upgrade['id'], skip_revert=True)
                        logger.info(
                            f"Skipped revert for user {user['id']} - "
                            f"subscription changed manually (current: {user.get('subscription_id')})"
                        )

                except Exception as e:
                    logger.error(f"Error reverting upgrade {upgrade['id']}: {e}", exc_info=True)

            logger.info("Completed reverting expired UNLIMITED upgrades")

        except Exception as e:
            logger.error(f"Error in revert_expired_unlimited_upgrades: {e}", exc_info=True)

    async def check_first_subscription_expiry(self):
        """
        Проверка истечения первой подписки для разблокировки промокодов

        Логика:
        - Найти пользователей у которых истекла первая подписка
        - Отметить first_subscription_expired = TRUE
        - Уведомить что промокоды партнеров теперь доступны

        Вызывается из scheduler раз в день.
        """
        try:
            now = datetime.now()

            # Найти пользователей с истекшей первой подпиской
            users = await self.db.get_users_with_expired_first_subscription(now)

            logger.info(f"Found {len(users)} users with expired first subscription")

            for user in users:
                try:
                    # Отметить что первая подписка истекла
                    await self.db.update_user(
                        user_id=user['id'],
                        first_subscription_expired=True
                    )

                    # Уведомить пользователя
                    await self.bot.send_message(
                        user['telegram_id'],
                        "🎫 **Отличная новость!**\n\n"
                        "Теперь вы можете использовать промокоды партнеров при оплате подписки!",
                        parse_mode="Markdown"
                    )

                    logger.info(
                        f"Marked first subscription as expired for user {user['id']} "
                        f"(telegram_id={user['telegram_id']})"
                    )

                except Exception as e:
                    logger.error(
                        f"Error marking first subscription for user {user['id']}: {e}",
                        exc_info=True
                    )

            logger.info("Completed checking first subscription expiry")

        except Exception as e:
            logger.error(f"Error in check_first_subscription_expiry: {e}", exc_info=True)

    async def calculate_referral_discount(self, user_id: int) -> dict:
        """
        Рассчитать реферальную скидку для пользователя

        Args:
            user_id: ID пользователя

        Returns:
            dict с информацией о скидке:
            {
                'has_discount': bool,
                'discount_percent': int,
                'can_use_promocode': bool,
                'reason': str,  # 'referral' or None
                'days_remaining': int  # Осталось дней для использования скидки
            }
        """
        try:
            user = await self.db.get_user_by_id(user_id)

            # По умолчанию нет скидки
            result = {
                'has_discount': False,
                'discount_percent': 0,
                'can_use_promocode': True,
                'reason': None,
                'days_remaining': 0
            }

            # Проверка реферальной скидки
            if user.get('referred_by_user_id') and not user.get('used_referral_discount'):
                from bot_settings import REFERRAL_DISCOUNT_PERCENT, REFERRAL_DISCOUNT_DAYS

                # Проверка срока действия скидки (30 дней с регистрации)
                created_at = user.get('created_at')
                if created_at:
                    # Если created_at - строка, преобразовать в datetime
                    if isinstance(created_at, str):
                        created_at = datetime.fromisoformat(created_at.replace('Z', '+00:00'))

                    expiry_date = created_at + timedelta(days=REFERRAL_DISCOUNT_DAYS)
                    now = datetime.now(created_at.tzinfo) if created_at.tzinfo else datetime.now()

                    if now <= expiry_date:
                        # Скидка ещё действует
                        days_remaining = (expiry_date - now).days
                        result['has_discount'] = True
                        result['discount_percent'] = REFERRAL_DISCOUNT_PERCENT
                        result['can_use_promocode'] = False  # Блокировка промокодов
                        result['reason'] = 'referral'
                        result['days_remaining'] = max(0, days_remaining)
                    else:
                        # Скидка истекла
                        logger.info(f"Referral discount expired for user {user_id} (registered {created_at}, expired {expiry_date})")
                        result['reason'] = 'referral_expired'
                else:
                    # Если нет created_at, разрешить скидку (для обратной совместимости)
                    result['has_discount'] = True
                    result['discount_percent'] = REFERRAL_DISCOUNT_PERCENT
                    result['can_use_promocode'] = False
                    result['reason'] = 'referral'

            # Блокировка промокодов до истечения первой подписки
            if user.get('referred_by_user_id') and not user.get('first_subscription_expired'):
                result['can_use_promocode'] = False

            return result

        except Exception as e:
            logger.error(f"Error calculating referral discount for user {user_id}: {e}")
            return {
                'has_discount': False,
                'discount_percent': 0,
                'can_use_promocode': True,
                'reason': None,
                'days_remaining': 0
            }


# ========== ГЛОБАЛЬНЫЙ ЭКЗЕМПЛЯР ==========

# Будет инициализирован в main.py
referral_service: Optional[ReferralService] = None


def init_referral_service(db, cache, bot):
    """
    Инициализация глобального экземпляра referral_service

    Args:
        db: Database instance
        cache: Cache instance
        bot: Bot instance
    """
    global referral_service
    referral_service = ReferralService(db, cache, bot)
    logger.info("✅ Referral service initialized")
    return referral_service
