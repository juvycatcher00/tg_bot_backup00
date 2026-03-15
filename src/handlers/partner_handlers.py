"""
Обработчики для партнерской панели
"""

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from callback_utils import safe_answer_callback, safe_edit_message_text
from database_postgresql_pgbouncer import get_database
from logger import get_logger
from enhanced_rate_limiter import enhanced_rate_limit
from input_validation import InputValidator  # VALIDATION FIX #13
from src.services.menu_service import menu_service  # CIRCULAR DEPENDENCY FIX: Moved to top-level
from utils import is_user_partner

router = Router()
logger = get_logger("partner_handlers")


def create_partner_main_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Главное меню партнерской панели"""
    if lang == 'ru':
        buttons = [
            [InlineKeyboardButton(text="💰 Последние платежи", callback_data="partner_recent_payments:0")],
            [InlineKeyboardButton(text="🎟️ Мои промокоды", callback_data="partner_promocodes:0")],
            [InlineKeyboardButton(text="👥 Мои рефералы", callback_data="partner_referrals:0")],
            [InlineKeyboardButton(text="« Главное меню", callback_data="back_to_main_menu")]
        ]
    else:
        buttons = [
            [InlineKeyboardButton(text="💰 Recent Payments", callback_data="partner_recent_payments:0")],
            [InlineKeyboardButton(text="🎟️ My Promocodes", callback_data="partner_promocodes:0")],
            [InlineKeyboardButton(text="👥 My Referrals", callback_data="partner_referrals:0")],
            [InlineKeyboardButton(text="« Main Menu", callback_data="back_to_main_menu")]
        ]

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def create_pagination_keyboard(
    prefix: str,
    current_page: int,
    total_pages: int,
    lang: str = 'ru'
) -> InlineKeyboardMarkup:
    """Клавиатура с пагинацией"""
    buttons = []

    # Кнопки навигации
    nav_buttons = []
    if current_page > 0:
        nav_buttons.append(InlineKeyboardButton(
            text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
            callback_data=f"{prefix}:{current_page - 1}"
        ))

    # Показываем текущую страницу
    nav_buttons.append(InlineKeyboardButton(
        text=f"📄 {current_page + 1}/{total_pages}",
        callback_data="noop"
    ))

    if current_page < total_pages - 1:
        nav_buttons.append(InlineKeyboardButton(
            text="Вперед ➡️" if lang == 'ru' else "Next ➡️",
            callback_data=f"{prefix}:{current_page + 1}"
        ))

    if nav_buttons:
        buttons.append(nav_buttons)

    # Кнопка возврата
    buttons.append([InlineKeyboardButton(
        text="« К панели партнера" if lang == 'ru' else "« Back to Partner Panel",
        callback_data="partner_panel"
    )])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.callback_query(F.data == "partner_panel")
@enhanced_rate_limit("callback")
async def show_partner_panel(callback: CallbackQuery):
    """Показать главную панель партнера"""
    await safe_answer_callback(callback)

    try:
        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        if not user:
            await safe_edit_message_text(callback, "❌ Пользователь не найден!")
            return

        # Проверяем, является ли пользователь партнером (по роли ИЛИ по partner_payment_split)
        is_partner = is_user_partner(user)
        if not is_partner:
            await safe_edit_message_text(
                callback,
                "❌ У вас нет доступа к партнерской панели!" if user.get('lang') == 'ru'
                else "❌ You don't have access to the partner panel!"
            )
            return

        lang = user.get('lang', 'ru')

        # Получаем статистику
        stats = await db.get_partner_statistics(callback.from_user.id)

        if lang == 'ru':
            text = f"""
🤝 <b>ПАРТНЕРСКАЯ ПАНЕЛЬ</b>

👤 Партнер: {user.get('nickname') or user.get('username')}

📊 <b>Общая статистика:</b>
🎟️ Промокодов: {stats['total_promocodes'] if stats else 0} (активных: {stats['active_promocodes'] if stats else 0})
👥 Рефералов: {stats['total_referrals'] if stats else 0}
💵 Заработано $: {float(stats['total_earned'] or 0):.2f}$
💸 Заработано ₽: {float(stats.get('total_earned_rub', 0) or 0):.2f}₽
⭐ Заработано звезд: {int(stats['total_earned_stars'] or 0)}

Выберите действие:
            """.strip()
        else:
            text = f"""
🤝 <b>PARTNER PANEL</b>

👤 Partner: {user.get('nickname') or user.get('username')}

📊 <b>Overall Statistics:</b>
🎟️ Promocodes: {stats['total_promocodes'] if stats else 0} (active: {stats['active_promocodes'] if stats else 0})
👥 Referrals: {stats['total_referrals'] if stats else 0}
💵 Earned: ${float(stats['total_earned'] or 0):.2f}
💸 Earned: {float(stats.get('total_earned_rub', 0) or 0):.2f}₽
⭐ Earned stars: {int(stats['total_earned_stars'] or 0)}

Choose an action:
            """.strip()

        keyboard = create_partner_main_keyboard(lang)
        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing partner panel: {e}")
        lang = 'ru'
        try:
            db = await get_database()
            user = await db.get_user(callback.from_user.id)
            if user:
                lang = user.get('lang', 'ru')
        except Exception as lang_error:
            # BARE EXCEPT FIX #8: Catch only Exception to avoid hiding SystemExit, KeyboardInterrupt
            logger.debug(f"Could not get user language in error handler: {lang_error}")
        await safe_edit_message_text(callback, "❌ Произошла ошибка!" if lang == 'ru' else "❌ An error occurred!")


@router.callback_query(F.data.startswith("partner_recent_payments:"))
@enhanced_rate_limit("callback")
async def show_partner_recent_payments(callback: CallbackQuery):
    """Показать последние платежи партнера в виде кнопок"""
    await safe_answer_callback(callback)

    try:
        # VALIDATION FIX #13: Safe page extraction
        page = InputValidator.extract_page_from_callback(callback.data)
        if page is None:
            page = 0  # Default to first page
        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        # Проверяем партнёра по role ИЛИ по partner_payment_split
        is_partner = user and (is_user_partner(user))
        if not is_partner:
            return

        lang = user.get('lang', 'ru')
        items_per_page = 10

        # Получаем последние платежи партнера
        payments = await db.get_partner_referrals_paginated(callback.from_user.id, page, items_per_page)
        total_count = await db.get_partner_referrals_count(callback.from_user.id)
        total_pages = max(1, (total_count + items_per_page - 1) // items_per_page)

        if not payments:
            text = "💰 У вас пока нет платежей" if lang == 'ru' else "💰 You don't have any payments yet"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="« К панели партнера" if lang == 'ru' else "« Back to Partner Panel",
                    callback_data="partner_panel"
                )]
            ])
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            return

        # Формируем текст заголовка
        if lang == 'ru':
            text = f"💰 <b>ПОСЛЕДНИЕ ПЛАТЕЖИ</b> (страница {page + 1}/{total_pages})\n\nВыберите платеж для просмотра деталей:"
        else:
            text = f"💰 <b>RECENT PAYMENTS</b> (page {page + 1}/{total_pages})\n\nSelect a payment to view details:"

        # Создаем кнопки для каждого платежа
        buttons = []
        for payment in payments:
            payment_date = payment['payment_date'].strftime('%d.%m.%Y') if payment['payment_date'] else '—'

            # Determine payment currency
            amount_usd = float(payment.get('payment_amount', 0))
            amount_rub = float(payment.get('payment_amount_rub', 0))
            stars = int(payment.get('payment_amount_stars', 0))

            # Format button based on currency used
            if amount_rub > 0:
                button_text = f"#{payment['id']} | {amount_rub:.2f}₽ | {payment_date}"
            elif stars > 0:
                button_text = f"#{payment['id']} | {stars} ⭐ | {payment_date}"
            else:
                button_text = f"#{payment['id']} | ${amount_usd:.2f} | {payment_date}"

            buttons.append([InlineKeyboardButton(
                text=button_text,
                callback_data=f"partner_payment_detail:{payment['id']}"
            )])

        # Добавляем кнопки навигации
        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data=f"partner_recent_payments:{page - 1}"
            ))

        nav_buttons.append(InlineKeyboardButton(
            text=f"📄 {page + 1}/{total_pages}",
            callback_data="noop"
        ))

        if page < total_pages - 1:
            nav_buttons.append(InlineKeyboardButton(
                text="Вперед ➡️" if lang == 'ru' else "Next ➡️",
                callback_data=f"partner_recent_payments:{page + 1}"
            ))

        if nav_buttons:
            buttons.append(nav_buttons)

        # Кнопка возврата к панели партнера
        buttons.append([InlineKeyboardButton(
            text="« К панели партнера" if lang == 'ru' else "« Back to Partner Panel",
            callback_data="partner_panel"
        )])

        keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing recent payments: {e}")


@router.callback_query(F.data.startswith("partner_payment_detail:"))
@enhanced_rate_limit("callback")
async def show_payment_detail(callback: CallbackQuery):
    """Показать детальную информацию о платеже"""
    await safe_answer_callback(callback)

    try:
        # VALIDATION FIX #13: Safe ID extraction
        payment_id = InputValidator.extract_id_from_callback(callback.data, "partner_payment_detail:")
        if payment_id is None:
            await safe_edit_message_text(callback, "❌ Invalid payment ID")
            return
        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        # Проверяем партнёра по role ИЛИ по partner_payment_split
        is_partner = user and (is_user_partner(user))
        if not is_partner:
            return

        lang = user.get('lang', 'ru')

        # Получаем информацию о платеже из referral_payments
        payment = await db.fetchrow("""
            SELECT rp.*, u.username as user_username, u.nickname as user_nickname,
                   u.telegram_id as user_telegram_id
            FROM referral_payments rp
            JOIN users u ON rp.user_id = u.id
            WHERE rp.id = $1 AND rp.partner_id = (
                SELECT id FROM users WHERE telegram_id = $2
            )
        """, payment_id, callback.from_user.id)

        if not payment:
            text = "❌ Платеж не найден" if lang == 'ru' else "❌ Payment not found"
            await safe_edit_message_text(callback, text)
            return

        payment = dict(payment)
        user_name = payment['user_nickname'] or f"@{payment['user_username']}" or f"ID{payment['user_telegram_id']}"
        payment_date = payment['payment_date'].strftime('%d.%m.%Y %H:%M') if payment['payment_date'] else '—'
        amount_usd = float(payment.get('payment_amount', 0))
        amount_rub = float(payment.get('payment_amount_rub', 0))
        stars = int(payment.get('payment_amount_stars', 0))
        subscription_name = payment.get('subscription_name', '—')
        promocode = payment.get('promocode_code', '—')

        # Build earnings display
        earnings_lines = []
        if amount_usd > 0:
            earnings_lines.append(f"💵 <b>USD:</b> ${amount_usd:.2f}")
        if amount_rub > 0:
            earnings_lines.append(f"💸 <b>RUB:</b> {amount_rub:.2f}₽")
        if stars > 0:
            earnings_lines.append(f"⭐ <b>Stars:</b> {stars}")

        earnings_text = "\n".join(earnings_lines) if earnings_lines else "—"

        if lang == 'ru':
            text = f"""
💰 <b>ДЕТАЛИ ПЛАТЕЖА #{payment['id']}</b>

👤 <b>Пользователь:</b> {user_name}
🎟️ <b>Промокод:</b> {promocode}
📦 <b>Подписка:</b> {subscription_name}

<b>Ваш заработок:</b>
{earnings_text}

📅 <b>Дата платежа:</b> {payment_date}
✅ <b>Статус:</b> {payment['status']}
            """.strip()
        else:
            text = f"""
💰 <b>PAYMENT DETAILS #{payment['id']}</b>

👤 <b>User:</b> {user_name}
🎟️ <b>Promocode:</b> {promocode}
<tg-emoji emoji-id="5449867144147776540">📦</tg-emoji> <b>Subscription:</b> {subscription_name}

<b>Your earnings:</b>
{earnings_text}

📅 <b>Payment date:</b> {payment_date}
✅ <b>Status:</b> {payment['status']}
            """.strip()

        # Кнопка возврата к списку платежей
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="« К списку платежей" if lang == 'ru' else "« Back to Payments",
                callback_data="partner_recent_payments:0"
            )]
        ])

        await safe_edit_message_text(callback, text, reply_markup=keyboard, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing payment detail: {e}")


@router.callback_query(F.data.startswith("partner_promocodes:"))
@enhanced_rate_limit("callback")
async def show_partner_promocodes(callback: CallbackQuery):
    """Показать промокоды партнера"""
    await safe_answer_callback(callback)

    try:
        # VALIDATION FIX #13: Safe page extraction
        page = InputValidator.extract_page_from_callback(callback.data)
        if page is None:
            page = 0  # Default to first page
        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        # Проверяем партнёра по role ИЛИ по partner_payment_split
        is_partner = user and (is_user_partner(user))
        if not is_partner:
            return

        lang = user.get('lang', 'ru')
        items_per_page = 5

        # Получаем промокоды
        promocodes = await db.get_partner_promocodes_paginated(callback.from_user.id, page, items_per_page)
        total_count = await db.get_partner_promocodes_count(callback.from_user.id)
        total_pages = max(1, (total_count + items_per_page - 1) // items_per_page)

        if not promocodes:
            text = "🎟️ У вас пока нет промокодов" if lang == 'ru' else "🎟️ You don't have any promocodes yet"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="« К панели партнера" if lang == 'ru' else "« Back to Partner Panel",
                    callback_data="partner_panel"
                )]
            ])
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            return

        # Формируем текст
        if lang == 'ru':
            text = f"🎟️ <b>МОИ ПРОМОКОДЫ</b> (страница {page + 1}/{total_pages})\n\n"
        else:
            text = f"🎟️ <b>MY PROMOCODES</b> (page {page + 1}/{total_pages})\n\n"

        for promo in promocodes:
            status = "✅" if promo.get('is_active') else "❌"
            max_uses = promo.get('max_uses') or "∞"
            expires = promo['expires_at'].strftime('%d.%m.%Y') if promo.get('expires_at') else "∞"
            discount = promo.get('discount_percent', 0)
            total_uses = promo.get('total_uses', 0) or promo.get('current_uses', 0)
            split = promo.get('payment_split', 20)
            description = promo.get('description') or ''
            earned = float(promo.get('total_earned', 0) or 0)
            earned_rub = float(promo.get('total_earned_rub', 0) or 0)
            earned_stars = int(promo.get('total_earned_stars', 0) or 0)

            if lang == 'ru':
                text += f"""<b>{status} {promo['code']}</b>"""
                if description:
                    text += f"\n📝 {description}"
                text += f"""
🎁 Скидка пользователю: {discount}%
💸 Ваш процент: {split}%
📊 Использований: {total_uses}/{max_uses}"""
                if earned > 0:
                    text += f"\n💵 Заработано: ${earned:.2f}"
                if earned_rub > 0:
                    text += f"\n💸 Заработано: {earned_rub:.2f}₽"
                if earned_stars > 0:
                    text += f"\n⭐ Заработано звезд: {earned_stars}"
                text += f"\n⏰ Истекает: {expires}\n\n"
            else:
                text += f"""<b>{status} {promo['code']}</b>"""
                if description:
                    text += f"\n📝 {description}"
                text += f"""
🎁 User discount: {discount}%
💸 Your split: {split}%
📊 Uses: {total_uses}/{max_uses}"""
                if earned > 0:
                    text += f"\n💵 Earned: ${earned:.2f}"
                if earned_rub > 0:
                    text += f"\n💸 Earned: {earned_rub:.2f}₽"
                if earned_stars > 0:
                    text += f"\n⭐ Earned stars: {earned_stars}"
                text += f"\n⏰ Expires: {expires}\n\n"

        keyboard = create_pagination_keyboard("partner_promocodes", page, total_pages, lang)
        await safe_edit_message_text(callback, text.strip(), reply_markup=keyboard, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing promocodes: {e}")


@router.callback_query(F.data.startswith("partner_referrals:"))
@enhanced_rate_limit("callback")
async def show_partner_referrals(callback: CallbackQuery):
    """Показать рефералов партнера"""
    await safe_answer_callback(callback)

    try:
        # VALIDATION FIX #13: Safe page extraction
        page = InputValidator.extract_page_from_callback(callback.data)
        if page is None:
            page = 0  # Default to first page
        db = await get_database()
        user = await db.get_user(callback.from_user.id)

        # Проверяем партнёра по role ИЛИ по partner_payment_split
        is_partner = user and (is_user_partner(user))
        if not is_partner:
            return

        lang = user.get('lang', 'ru')
        items_per_page = 10

        # Получаем рефералов
        referrals = await db.get_partner_referrals_paginated(callback.from_user.id, page, items_per_page)
        total_count = await db.get_partner_referrals_count(callback.from_user.id)
        total_pages = max(1, (total_count + items_per_page - 1) // items_per_page)

        if not referrals:
            text = "👥 У вас пока нет рефералов" if lang == 'ru' else "👥 You don't have any referrals yet"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="« К панели партнера" if lang == 'ru' else "« Back to Partner Panel",
                    callback_data="partner_panel"
                )]
            ])
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            return

        # Формируем текст
        if lang == 'ru':
            text = f"👥 <b>МОИ РЕФЕРАЛЫ</b> (страница {page + 1}/{total_pages})\n\n"
        else:
            text = f"👥 <b>MY REFERRALS</b> (page {page + 1}/{total_pages})\n\n"

        for ref in referrals:
            user_name = ref['user_nickname'] or f"@{ref['user_username']}" or f"ID{ref['user_telegram_id']}"
            payment_date = ref['payment_date'].strftime('%d.%m.%Y') if ref['payment_date'] else '—'
            stars = int(ref.get('payment_amount_stars', 0))

            if lang == 'ru':
                text += f"""
👤 <b>{user_name}</b>
🎟️ Промокод: {ref['promocode_code']}
💵 Сумма: ${float(ref['payment_amount']):.2f}
⭐ Звезды: {stars}
📅 Дата: {payment_date}

"""
            else:
                text += f"""
👤 <b>{user_name}</b>
🎟️ Promocode: {ref['promocode_code']}
💵 Amount: ${float(ref['payment_amount']):.2f}
⭐ Stars: {stars}
📅 Date: {payment_date}

"""

        keyboard = create_pagination_keyboard("partner_referrals", page, total_pages, lang)
        await safe_edit_message_text(callback, text.strip(), reply_markup=keyboard, parse_mode='HTML')

    except Exception as e:
        logger.error(f"Error showing referrals: {e}")


@router.callback_query(F.data == "noop")
async def noop_handler(callback: CallbackQuery):
    """Обработчик для неактивных кнопок"""
    await safe_answer_callback(callback)


@router.callback_query(F.data == "back_to_main_menu")
@enhanced_rate_limit("callback")
async def back_to_main_menu_handler(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню из партнерской панели"""
    await safe_answer_callback(callback)

    # Очищаем состояние
    await state.clear()

    # Получаем данные пользователя
    db = await get_database()
    user = await db.get_user(callback.from_user.id)

    if not user:
        await safe_edit_message_text(callback, "❌ Пользователь не найден!")
        return

    lang = user.get('lang', 'ru')

    # Используем menu_service для построения главного меню
    # Передаём user для избежания дублирующего запроса get_user
    # menu_service imported at top level
    menu_data = await menu_service.build_main_menu_data(callback.from_user.id, lang, user=user)

    if not menu_data:
        await safe_edit_message_text(callback, "❌ Ошибка загрузки меню!")
        return

    # Редактируем сообщение
    await safe_edit_message_text(callback, menu_data['text'], reply_markup=menu_data['keyboard'], parse_mode='HTML')
