"""
Referral Handlers - Обработчики реферальной системы
UI для просмотра статистики и управления реферальными ссылками
"""

from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
import logging

from database_init import get_database
from src.utils.referral_utils import generate_referral_code, get_referral_link
from bot_settings import BOT_USERNAME, REFERRAL_DISCOUNT_PERCENT, REFERRAL_REWARD_DAYS
from callback_decorator import safe_callback_with_auto_answer
from callback_utils import safe_edit_message_text

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data.in_(["referral_menu", "settings_referral"]))
@safe_callback_with_auto_answer()
async def show_referral_menu(callback: CallbackQuery):
    """Показать меню реферальной системы"""
    try:
        user_id = callback.from_user.id
        db = await get_database()
        user = await db.get_user(user_id)

        if not user:
            await callback.answer("❌ Error: user not found", show_alert=True)
            return

        # Язык пользователя
        lang = user.get('lang', 'ru')

        # Определить куда вернуться
        from_settings = callback.data == "settings_referral"

        # Генерировать или получить реферальный код
        referral_code = user.get('referral_code')
        if not referral_code:
            referral_code = generate_referral_code(user_id)
            await db.update_user(user['id'], referral_code=referral_code)

        # Получить реферальную ссылку
        referral_link = get_referral_link(BOT_USERNAME, referral_code)

        # Статистика
        stats = await db.get_referral_stats(user['id'])

        # Сообщение в зависимости от языка
        if lang == 'ru':
            message_text = (
                f'<tg-emoji emoji-id="5267093681290091220">🎁</tg-emoji> <b>РЕФЕРАЛЬНАЯ ПРОГРАММА</b>\n\n'
                f'❔ <b>Как это работает:</b>\n\n'
                f'<tg-emoji emoji-id="5328246409198053951">1️⃣</tg-emoji> Поделитесь ссылкой с друзьями\n'
                f'<tg-emoji emoji-id="5328310945376642642">2️⃣</tg-emoji> Друг получает скидку {REFERRAL_DISCOUNT_PERCENT}% на первую подписку (действует 30 дней)\n'
                f'<tg-emoji emoji-id="5328131274009748258">3️⃣</tg-emoji> Когда друг отправит первый файл, вы получаете UNLIMITED на {REFERRAL_REWARD_DAYS} день!\n\n'
                f'<tg-emoji emoji-id="5330366108702615375">⚠️</tg-emoji> <b>Важно:</b>\n'
                f'• При активной реферальной скидке промокоды партнеров недоступны\n'
                f'• Бонус начисляется только 1 раз от каждого приглашенного пользователя\n'
                f'• Максимум 10 бонусов в месяц\n\n'
                f'<tg-emoji emoji-id="5328150786046175119">🔗</tg-emoji> <b>Ваша реферальная ссылка:</b>\n\n'
                f'<code>{referral_link}</code>\n\n'
                f'<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> <i>Нажмите на ссылку чтобы скопировать</i>\n\n'
                f'<b>Ваша статистика:</b>\n'
                f'<tg-emoji emoji-id="5460995473131185530">👥</tg-emoji> Приглашено пользователей: <b>{stats.get("total_referred", 0)}</b>\n'
                f'<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Получено бонусов: <b>{stats.get("rewards_count", 0)}</b>'
            )
            share_btn = "📤 Поделиться"
            stats_btn = "📊 Подробная статистика"
            back_btn = "⬅️ Назад"
        else:
            message_text = (
                f'<tg-emoji emoji-id="5267093681290091220">🎁</tg-emoji> <b>REFERRAL PROGRAM</b>\n\n'
                f'❔ <b>How it works:</b>\n\n'
                f'<tg-emoji emoji-id="5328246409198053951">1️⃣</tg-emoji> Share the link with your friends\n'
                f'<tg-emoji emoji-id="5328310945376642642">2️⃣</tg-emoji> Your friend gets {REFERRAL_DISCOUNT_PERCENT}% discount on first subscription (valid 30 days)\n'
                f'<tg-emoji emoji-id="5328131274009748258">3️⃣</tg-emoji> When your friend sends their first file, you get UNLIMITED for {REFERRAL_REWARD_DAYS} day!\n\n'
                f'<tg-emoji emoji-id="5330366108702615375">⚠️</tg-emoji> <b>Important:</b>\n'
                f'• Partner promo codes are not available with active referral discount\n'
                f'• Bonus is granted only once per each invited user\n'
                f'• Maximum 10 bonuses per month\n\n'
                f'<tg-emoji emoji-id="5328150786046175119">🔗</tg-emoji> <b>Your referral link:</b>\n\n'
                f'<code>{referral_link}</code>\n\n'
                f'<tg-emoji emoji-id="5406926975950397243">👆</tg-emoji> <i>Tap the link to copy</i>\n\n'
                f'<b>Your statistics:</b>\n'
                f'<tg-emoji emoji-id="5460995473131185530">👥</tg-emoji> Users invited: <b>{stats.get("total_referred", 0)}</b>\n'
                f'<tg-emoji emoji-id="5463037017115862651">🎁</tg-emoji> Bonuses received: <b>{stats.get("rewards_count", 0)}</b>'
            )
            share_btn = "📤 Share"
            stats_btn = "📊 Detailed statistics"
            back_btn = "⬅️ Back"

        # Клавиатура
        builder = InlineKeyboardBuilder()
        builder.button(text=share_btn, switch_inline_query=referral_link)
        builder.button(text=stats_btn, callback_data="referral_detailed_stats")
        # Кнопка назад: всегда ведёт в настройки
        builder.button(text=back_btn, callback_data="main_settings")
        builder.adjust(1)  # По 1 кнопке в ряд

        await safe_edit_message_text(
            callback,
            message_text,
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )

    except Exception as e:
        logger.error(f"Error showing referral menu: {e}", exc_info=True)
        error_msg = "❌ Ошибка при загрузке реферальной системы" if user.get('lang', 'ru') == 'ru' else "❌ Error loading referral system"
        await callback.answer(error_msg, show_alert=True)


@router.callback_query(F.data == "referral_detailed_stats")
@safe_callback_with_auto_answer()
async def show_detailed_referral_stats(callback: CallbackQuery):
    """Показать подробную статистику рефералов"""
    try:
        user_id = callback.from_user.id
        db = await get_database()
        user = await db.get_user(user_id)

        if not user:
            await callback.answer("❌ Error: user not found", show_alert=True)
            return

        # Язык пользователя
        lang = user.get('lang', 'ru')

        # Получить список рефералов
        referrals = await db.get_user_referrals(user['id'])

        if not referrals:
            if lang == 'ru':
                message_text = (
                    "📊 <b>ПОДРОБНАЯ СТАТИСТИКА</b>\n\n"
                    "У вас пока нет приглашенных пользователей.\n\n"
                    "Поделитесь реферальной ссылкой, чтобы начать зарабатывать!"
                )
            else:
                message_text = (
                    "📊 <b>DETAILED STATISTICS</b>\n\n"
                    "You don't have any invited users yet.\n\n"
                    "Share your referral link to start earning!"
                )
        else:
            if lang == 'ru':
                message_text = "📊 <b>ПОДРОБНАЯ СТАТИСТИКА</b>\n\n"
                message_text += f"<b>Всего приглашено:</b> {len(referrals)}\n\n"
            else:
                message_text = "📊 <b>DETAILED STATISTICS</b>\n\n"
                message_text += f"<b>Total invited:</b> {len(referrals)}\n\n"

            for i, ref in enumerate(referrals, 1):
                # Имя пользователя
                if ref.get('username'):
                    name = f"@{ref['username']}"
                elif ref.get('nickname'):
                    name = ref['nickname']
                else:
                    name = "Пользователь" if lang == 'ru' else "User"

                # Статус
                if ref.get('used_referral_discount'):
                    status = "✅ Оплатил подписку" if lang == 'ru' else "✅ Paid subscription"
                else:
                    status = "⏳ Ожидает оплаты" if lang == 'ru' else "⏳ Waiting for payment"

                message_text += f"{i}. {name}\n   {status}\n\n"

        # Клавиатура
        builder = InlineKeyboardBuilder()
        back_btn = "⬅️ Назад" if lang == 'ru' else "⬅️ Back"
        builder.button(text=back_btn, callback_data="referral_menu")

        await safe_edit_message_text(
            callback,
            message_text,
            reply_markup=builder.as_markup(),
            parse_mode="HTML"
        )

    except Exception as e:
        logger.error(f"Error showing detailed stats: {e}", exc_info=True)
        error_msg = "❌ Ошибка при загрузке статистики" if user.get('lang', 'ru') == 'ru' else "❌ Error loading statistics"
        await callback.answer(error_msg, show_alert=True)


# ========== ЭКСПОРТ ROUTER ==========

def get_referral_router() -> Router:
    """Получить роутер для реферальных хендлеров"""
    return router
