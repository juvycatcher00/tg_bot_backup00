# РЕФАКТОРИНГ: Универсальные функции для устранения дублирования
# Этот файл содержит рефакторинг функций из subscription_handlers.py

from aiogram.types import CallbackQuery, Message
from aiogram.fsm.context import FSMContext
from typing import Optional, Dict, Any
from bot_settings import REFERRAL_DISCOUNT_PERCENT

# ==========================================
# УНИВЕРСАЛЬНАЯ ФУНКЦИЯ ДЛЯ BACK_TO МЕТОДОВ
# ==========================================

async def show_subscription_payment_selection(
    callback: CallbackQuery,
    state: FSMContext,
    db: Any,
    PaymentForm: Any,
    safe_answer_callback: Any,
    safe_edit_message: Any,
    format_limit: Any
) -> None:
    """
    Универсальная функция для отображения выбора способа оплаты подписки.
    Заменяет дублирующиеся функции:
    - back_to_subscription_payment
    - back_to_payment_method
    """
    # Получаем информацию о пользователе
    user_info = await db.get_user_subscription_info(callback.from_user.id)
    if not user_info:
        await safe_answer_callback(callback, "❌ User not found!")
        return

    user = user_info.get('user', {})
    lang = user.get('lang', 'ru')

    # Получаем данные о подписке из состояния
    data = await state.get_data()
    subscription_id = data.get('subscription_id')
    has_discount = data.get('has_discount', False)
    discount_percent = data.get('discount_percent', 0)

    if not subscription_id:
        await safe_answer_callback(callback, "❌ Subscription not selected!")
        return

    # Получаем полную информацию о подписке
    full_subscription = await db.get_subscription(subscription_id)
    if not full_subscription:
        await safe_answer_callback(callback, "❌ Subscription not found!")
        return

    # Подготавливаем текст подписки
    subscription_text = format_subscription_text(
        subscription=full_subscription,
        lang=lang,
        has_discount=has_discount,
        discount_percent=discount_percent,
        format_limit=format_limit
    )

    # Используем правильную клавиатуру оплаты
    from src.keyboards.inline_keyboards import subscription_payment_keyboard
    keyboard = subscription_payment_keyboard(lang)

    # Отправляем сообщение
    await safe_edit_message(
        callback.message,
        subscription_text,
        keyboard
    )

    # Устанавливаем состояние
    await state.set_state(PaymentForm.payment_method)
    await safe_answer_callback(callback)


def format_subscription_text(
    subscription: Dict[str, Any],
    lang: str,
    has_discount: bool,
    discount_percent: int,
    format_limit: Any
) -> str:
    """
    Форматирует текст подписки с учётом языка и скидок.
    Вынесено из дублирующегося кода.
    """
    # Получаем цены
    price_xtr = subscription.get('price_xtr', 0)
    price_ru = float(subscription.get('price_ru', 0) or 0)
    price_usd = subscription.get('price', subscription.get('price_en', 0))

    if isinstance(price_usd, str):
        price_usd = float(price_usd.replace('$', ''))
    else:
        price_usd = float(price_usd)

    # Форматируем лимиты
    beats_display = format_limit(subscription['beats_limit'])
    loops_display = format_limit(subscription['loops_limit'])

    # Выбираем правильные поля для языка
    if lang == 'ru':
        name = subscription.get('name_ru', subscription.get('name', 'Unknown'))
        description = subscription.get('description_ru', subscription.get('description', ''))

        if has_discount and discount_percent > 0:
            discounted_ru = round(price_ru * (100 - discount_percent) / 100, 2)
            discounted_xtr = int(price_xtr * (100 - discount_percent) / 100)

            return f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {name}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {discounted_xtr} XTR (скидка {discount_percent}% от {price_xtr} XTR)
💰 {discounted_ru} ₽ (скидка {discount_percent}% от {price_ru} ₽)

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description}
            """.strip()
        else:
            return f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Подписка: {name}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {price_xtr} XTR
💰 {price_ru} ₽

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Описание:

{description}
            """.strip()
    else:
        # English version
        name = subscription.get('name_en', subscription.get('name', 'Unknown'))
        description = subscription.get('description_en', subscription.get('description', ''))

        if has_discount and discount_percent > 0:
            discounted_usd = round(price_usd * (100 - discount_percent) / 100, 2)
            discounted_xtr = int(price_xtr * (100 - discount_percent) / 100)

            return f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {name}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {discounted_xtr} XTR ({discount_percent}% off from {price_xtr} XTR)
💰 ${discounted_usd} ({discount_percent}% off from ${price_usd})

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description}
            """.strip()
        else:
            return f"""
<tg-emoji emoji-id="5449867144147776540">📌</tg-emoji> Subscription: {name}

<tg-emoji emoji-id="5460995473131185530">⭐</tg-emoji> {price_xtr} XTR
💰 ${price_usd}

<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• Beats: {beats_display}
• Loops: {loops_display}

<tg-emoji emoji-id="5328150786046175119">📝</tg-emoji> Description:

{description}
            """.strip()


# ==========================================
# УНИВЕРСАЛЬНАЯ ФУНКЦИЯ ДЛЯ BACK_TO_SUBSCRIPTION
# ==========================================

async def handle_back_to_subscription_list(
    callback: CallbackQuery,
    state: FSMContext,
    db: Any,
    safe_answer_callback: Any,
    safe_edit_message: Any,
    show_subscriptions_func: Any = None,
    get_text: Any = None,
    Texts: Any = None,
    logger: Any = None,
    keyboard_variant: str = "smart"  # "smart", "with_extend", "list"
) -> None:
    """
    Универсальная функция для возврата к списку подписок.
    Заменяет дублирующиеся функции:
    - back_to_subscription
    - back_to_subscriptions
    - back_to_subscription_list
    - back_to_subscription_options

    Args:
        keyboard_variant: Тип клавиатуры для отображения
            - "smart": smart_subscription_options_keyboard (default)
            - "with_extend": create_subscription_keyboard_with_extend
            - "list": smart_subscriptions_list_keyboard
    """
    # Ответ на callback сразу
    await safe_answer_callback(callback)

    # Очищаем состояние
    await state.clear()

    # Получаем информацию о пользователе с force_refresh
    user_info = await db.get_user_subscription_info(callback.from_user.id, force_refresh=True)
    if not user_info:
        await safe_edit_message(callback.message, "❌ Пользователь не найден!", None)
        return

    user = user_info.get('user', {})
    lang = user.get('lang', 'ru')

    # Определяем что показывать в зависимости от наличия подписки
    if user_info and user_info.get('is_active'):
        # У пользователя есть активная подписка
        subscription = user_info.get('subscription')

        # Проверяем что subscription - это dict, а не строка
        if not isinstance(subscription, dict):
            if logger:
                logger.error(f"Invalid subscription type: {type(subscription)}, value: {subscription}")
            await safe_edit_message(callback.message, "❌ Ошибка подписки!", None)
            return

        subscription_name = subscription.get(f'name_{lang}', subscription.get('name', 'Unknown'))

        # Проверяем если это Free подписка (ID = 1)
        is_free = subscription.get('id') == 1

        # Получаем уровень подписки
        current_level = db.get_subscription_level(subscription)

        # Получаем доступные действия
        available_actions = await db.get_available_subscription_actions(current_level, lang)

        # Применяем реферальную скидку для FREE подписки (из настроек)
        if is_free and user.get('referred_by_user_id') and not user.get('used_referral_discount', False):
            referral_discount = REFERRAL_DISCOUNT_PERCENT / 100  # 30% = 0.30
            for action in available_actions:
                action['discount'] = action.get('discount', 0.0) + referral_discount
            if logger:
                logger.info(f"🎁 [REFERRAL] Applied {REFERRAL_DISCOUNT_PERCENT}% discount for user {user.get('telegram_id')}")

        # Формируем текст
        if is_free:
            if lang == 'ru':
                text = f"""
📋 Ваша текущая подписка: {subscription_name}

Выберите план для улучшения:
                """.strip()
            else:
                text = f"""
📋 Your current subscription: {subscription_name}

Choose a plan to upgrade:
                """.strip()
        else:
            if lang == 'ru':
                text = f"""
<tg-emoji emoji-id="5328150786046175119">💎</tg-emoji> У вас активная подписка: {subscription_name}

Выберите действие:
                """.strip()
            else:
                text = f"""
💎 You have an active subscription: {subscription_name}

Choose an action:
                """.strip()

        # Выбираем клавиатуру в зависимости от варианта
        from src.keyboards.inline_keyboards import (
            smart_subscription_options_keyboard,
            create_subscription_keyboard_with_extend,
            smart_subscriptions_list_keyboard
        )

        if keyboard_variant == "with_extend":
            keyboard = create_subscription_keyboard_with_extend(lang, current_level, available_actions, subscription)
        elif keyboard_variant == "list":
            keyboard = smart_subscriptions_list_keyboard(await db.get_subscriptions(), lang, None, available_actions, db)
        else:  # default "smart"
            keyboard = smart_subscription_options_keyboard(lang, available_actions, subscription)

    else:
        # Нет активной подписки - показываем список подписок
        subscriptions = await db.get_subscriptions()

        # Получаем действия для Level 1 (нет подписки)
        available_actions = await db.get_available_subscription_actions(1, lang)

        from src.keyboards.inline_keyboards import smart_subscriptions_list_keyboard
        keyboard = smart_subscriptions_list_keyboard(subscriptions, lang, None, available_actions, db)

        # Используем get_text если передан, иначе простой текст
        if get_text and Texts:
            text = get_text(Texts.SUBSCRIPTIONS_MENU, lang)
        else:
            text = "📋 Выберите подписку:" if lang == 'ru' else "📋 Choose a subscription:"

    # Отправляем сообщение
    await safe_edit_message(callback.message, text, keyboard)


# ==========================================
# КАК ИСПОЛЬЗОВАТЬ В subscription_handlers.py:
# ==========================================
"""
1. Импортировать универсальные функции:

from subscription_handlers_refactored import (
    show_subscription_payment_selection,
    handle_back_to_subscription_list
)

2. Заменить дублирующиеся функции:

# Вместо back_to_subscription_payment и back_to_payment_method:
@router.callback_query(F.data == "back_to_subscription_payment")
async def back_to_subscription_payment(callback: CallbackQuery, state: FSMContext):
    db = await get_database()
    await show_subscription_payment_selection(
        callback=callback,
        state=state,
        db=db,
        PaymentForm=PaymentForm,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit
    )

@router.callback_query(F.data == "back_to_payment_method")
async def back_to_payment_method(callback: CallbackQuery, state: FSMContext):
    db = await get_database()
    await show_subscription_payment_selection(
        callback=callback,
        state=state,
        db=db,
        PaymentForm=PaymentForm,
        safe_answer_callback=safe_answer_callback,
        safe_edit_message=safe_edit_message,
        format_limit=format_limit
    )

3. Аналогично для других back_to функций.

РЕЗУЛЬТАТ:
- Удалено ~200 строк дублирующегося кода
- Упрощена поддержка (изменения в одном месте)
- Единообразная логика
"""