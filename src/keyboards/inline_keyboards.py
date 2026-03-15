from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from typing import List, Dict, Any, Optional
from texts import Buttons, get_text
import logging
import asyncio

logger = logging.getLogger(__name__)


def back_button(lang: str) -> InlineKeyboardButton:
    """Universal back button"""
    from texts import Buttons
    return InlineKeyboardButton(
        text=Buttons.BACK[lang],
        callback_data="back_button"
    )


def back_to_artist_producer_selection_button(lang: str) -> InlineKeyboardButton:
    """Back button for artist/producer selection"""
    from texts import Buttons
    return InlineKeyboardButton(
        text=Buttons.BACK[lang],
        callback_data="back_to_artist_producer_selection"
    )


def main_menu_button(lang: str) -> InlineKeyboardButton:
    """Universal main menu button"""
    return InlineKeyboardButton(
        text=Buttons.MAIN_MENU[lang],
        callback_data="main_menu"
    )


def cancel_inline_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Cancel operation inline keyboard"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=Buttons.CANCEL[lang],
                    callback_data="cancel_operation"
                )
            ]
        ]
    )


def dismiss_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard with OK button to dismiss/delete message"""
    ok_text = "OK" if lang == 'en' else "ОК"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=ok_text,
                    callback_data="dismiss_message"
                )
            ]
        ]
    )


def language_keyboard() -> InlineKeyboardMarkup:
    """Language selection keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=Buttons.LANGUAGE_RU, callback_data="lang_ru"),
            InlineKeyboardButton(text=Buttons.LANGUAGE_EN, callback_data="lang_en")
        ],
    ])
    return keyboard


def agreement_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Agreement acceptance keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=get_text(Buttons.ACCEPT_AGREEMENT, lang),
                callback_data="accept_agreement"
            )
        ]
    ])
    return keyboard


def continue_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Continue button keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.CONTINUE[lang],
                callback_data="continue_to_main"
            )
        ]
    ])
    return keyboard


def renew_subscription_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Renew subscription keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.RENEW_SUBSCRIPTION[lang],
                callback_data="main_subscriptions"
            )
        ]
    ])
    return keyboard


def subscription_info_keyboard(subscription_id: int, lang: str) -> InlineKeyboardMarkup:
    """Keyboard for subscription info display"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.PAY_WITH_CARD[lang],
                callback_data=f"subscription_{subscription_id}" if subscription_id is not None else "subscription_0"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data="back_to_main"
            )
        ]
    ])
    return keyboard


def main_menu_keyboard(lang: str, is_admin: bool = False, has_ar_access: bool = False, subscription_info: Dict[str, Any] = None, is_partner: bool = False, is_moderator: bool = False, subscription_level: int = None, show_partner_button: bool = True) -> InlineKeyboardMarkup:
    """Main menu keyboard with subscription expiry display"""

    buttons = [
        [
            InlineKeyboardButton(
                text=get_text(Buttons.SEND, lang),
                callback_data="main_send"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.MY_SUBMISSIONS, lang),
                callback_data="my_submissions"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.SUBSCRIPTIONS, lang),
                callback_data="main_subscriptions"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.RATING, lang),
                callback_data="rating_menu"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.SETTINGS, lang),
                callback_data="main_settings"
            )
        ]
    ]

    # How To Use Bot button only for English users
    if lang == 'en':
        buttons.append([
            InlineKeyboardButton(
                text="❔ How To Use Bot",
                url="https://www.notion.so/Bot-Usage-Guide-2eecc46492ce8088b99ec58d752be0b4"
            )
        ])

    # Partner button only for Russian language users (if enabled in settings)
    if lang == 'ru' and show_partner_button:
        buttons.append([
            InlineKeyboardButton(
                text=get_text(Buttons.PARTNER, lang),
                callback_data="show_partner_ad"
            )
        ])

    # Optional A&R access button (only for users with A&R access)
    # DISABLED: A&R Channel functionality temporarily disabled
    # if has_ar_access:
    #     buttons.insert(2, [
    #         InlineKeyboardButton(
    #             text=get_text(Buttons.AR, lang),
    #             callback_data="main_ar"
    #         )
    #     ])

    # Partner panel button (only for partners)
    if is_partner and lang == 'ru':
        buttons.append([
            InlineKeyboardButton(
                text="🛡 Партнерская панель" if lang == 'ru' else "🛡 Partner Panel",
                callback_data="partner_panel"
            )
        ])

    # Moderation panel button (for moderators and admins)
    if is_moderator or is_admin:
        buttons.append([
            InlineKeyboardButton(
                text="🛡 Модерация" if lang == 'ru' else "🛡 Moderation",
                callback_data="moderation_panel"
            )
        ])

    # Wheel button (for moderators and admins)
    if is_moderator or is_admin:
        buttons.append([
            InlineKeyboardButton(
                text="🎰 Ракетка" if lang == "ru" else "🎰 Wheel",
                web_app=WebAppInfo(url="https://juvycatcher.ru/wheel")
            )
        ])

    # Admin panel button (only shown when ADMIN_PANEL_ENABLED=true in .env)
    if is_admin:
        from config import config
        if config.ADMIN_PANEL_ENABLED:
            buttons.append([
                InlineKeyboardButton(
                    text=get_text(Buttons.ADMIN_PANEL, lang),
                    callback_data="admin_panel"
                )
            ])

    # Add refresh profile button for everyone
    buttons.append([
        InlineKeyboardButton(
            text=get_text(Buttons.REFRESH_PROFILE, lang),
            callback_data="refresh_profile"
        )
    ])
    
    # NOTE: НЕ добавляем кнопку "Главное меню" в само главное меню
    # так как это корневой уровень навигации
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def rating_menu_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Rating menu keyboard (Artists/Producers/Main Menu)"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=get_text(Buttons.ARTISTS_RATING, lang),
                callback_data="artists_rating"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.PRODUCERS_RATING, lang),
                callback_data="producers_rating"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.MAIN_MENU, lang),
                callback_data="main_menu"
            )
        ]
    ])
    return keyboard


def send_type_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Send type selection keyboard (Beats/Loops/Rating)"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=get_text(Buttons.BEATS, lang),
                callback_data="send_beats"
            ),
            InlineKeyboardButton(
                text=get_text(Buttons.LOOPS, lang),
                callback_data="send_loops"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.RATING, lang),
                callback_data="rating_menu"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data="back_to_main"
            )
        ]
    ])
    return keyboard


def instruction_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Instruction confirmation keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=get_text(Buttons.OK, lang),
                callback_data="instruction_ok"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data="back_to_main"
            )
        ]
    ])
    return keyboard


def artists_keyboard(artists: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Artists selection keyboard"""
    buttons = []
    
    # Add artists in rows of 2
    for i in range(0, len(artists), 2):
        row = []
        for j in range(i, min(i + 2, len(artists))):
            artist = artists[j]
            row.append(InlineKeyboardButton(
                text=artist['name'],
                callback_data=f"artist_{artist['id']}"
            ))
        buttons.append(row)
    
    # Add back button
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def producers_keyboard(producers: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Producers selection keyboard"""
    buttons = []

    # Add producers in rows of 2
    for i in range(0, len(producers), 2):
        row = []
        for j in range(i, min(i + 2, len(producers))):
            producer = producers[j]
            row.append(InlineKeyboardButton(
                text=producer['name'],
                callback_data=f"producer_{producer['id']}"
            ))
        buttons.append(row)

    # Add back button
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def artists_keyboard_paginated(artists: List[Dict[str, Any]], lang: str, page: int = 1, items_per_page: int = 10, viewing_favorites: bool = False) -> InlineKeyboardMarkup:
    """Artists selection keyboard with pagination"""
    buttons = []

    # Calculate pagination
    total_items = len(artists)
    total_pages = (total_items + items_per_page - 1) // items_per_page
    start_idx = (page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, total_items)

    # Get artists for current page
    page_artists = artists[start_idx:end_idx]

    # Add artists in rows of 2
    for i in range(0, len(page_artists), 2):
        row = []
        for j in range(i, min(i + 2, len(page_artists))):
            artist = page_artists[j]
            # ===== ДОБАВЛЕНО: Маркер и проверка блокировки =====
            marker = artist.get('marker', '') or ''
            if marker and not marker.endswith(' '):
                marker = f"{marker} "
            lock_prefix = "🔒 " if artist.get('is_locked', False) else ""
            button_text = f"{marker}{lock_prefix}{artist['name']}"
            # ===== КОНЕЦ ДОБАВЛЕНИЯ =====
            row.append(InlineKeyboardButton(
                text=button_text,
                callback_data=f"artist_{artist['id']}"
            ))
        buttons.append(row)

    # Add page indicator as a separate row
    if total_pages > 1:
        page_info_row = [InlineKeyboardButton(
            text=f"📄 Страница {page} / {total_pages}" if lang == 'ru' else f"📄 Page {page} / {total_pages}",
            callback_data="ignore"
        )]
        buttons.append(page_info_row)

    # Add navigation buttons
    nav_row = []

    # On first page, add back button
    if page == 1:
        # If viewing favorites, return to previous artists list
        # Otherwise return to artist category selection
        callback = "exit_favorite_artists" if viewing_favorites else "show_artists"
        nav_row.append(InlineKeyboardButton(
            text="⬅️",
            callback_data=callback
        ))
    # Previous button on other pages
    elif total_pages > 1 and page > 1:
        nav_row.append(InlineKeyboardButton(
            text="⬅️",
            callback_data=f"artists_page_{page - 1}"
        ))

    # Main menu button (always present)
    nav_row.append(InlineKeyboardButton(
        text=Buttons.MAIN_MENU[lang],
        callback_data="main_menu"
    ))

    # Next button
    if total_pages > 1 and page < total_pages:
        nav_row.append(InlineKeyboardButton(
            text="➡️",
            callback_data=f"artists_page_{page + 1}"
        ))

    buttons.append(nav_row)

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def producers_keyboard_paginated(producers: List[Dict[str, Any]], lang: str, page: int = 1, items_per_page: int = 10, viewing_favorites: bool = False) -> InlineKeyboardMarkup:
    """Producers selection keyboard with pagination"""
    buttons = []

    # Add "Favorite Producers" button on ALL pages
    buttons.append([
        InlineKeyboardButton(
            text="⭐ Избранные Продюсеры" if lang == 'ru' else "⭐ Favorite Producers",
            callback_data="favorite_producers"
        )
    ])

    # Calculate pagination
    total_items = len(producers)
    total_pages = (total_items + items_per_page - 1) // items_per_page
    start_idx = (page - 1) * items_per_page
    end_idx = min(start_idx + items_per_page, total_items)

    # Get producers for current page
    page_producers = producers[start_idx:end_idx]

    # Add producers in rows of 2
    for i in range(0, len(page_producers), 2):
        row = []
        for j in range(i, min(i + 2, len(page_producers))):
            producer = page_producers[j]
            # ===== ДОБАВЛЕНО: Маркер и проверка блокировки =====
            marker = producer.get('marker', '') or ''
            if marker and not marker.endswith(' '):
                marker = f"{marker} "
            lock_prefix = "🔒 " if producer.get('is_locked', False) else ""
            button_text = f"{marker}{lock_prefix}{producer['name']}"
            # ===== КОНЕЦ ДОБАВЛЕНИЯ =====
            row.append(InlineKeyboardButton(
                text=button_text,
                callback_data=f"producer_{producer['id']}"
            ))
        buttons.append(row)

    # Add page indicator as a separate row
    if total_pages > 1:
        page_info_row = [InlineKeyboardButton(
            text=f"📄 Страница {page} / {total_pages}" if lang == 'ru' else f"📄 Page {page} / {total_pages}",
            callback_data="ignore"
        )]
        buttons.append(page_info_row)

    # Add navigation buttons
    nav_row = []

    # On first page, add back button
    if page == 1:
        # If viewing favorites, return to previous producers list
        # Otherwise return to artist/producer selection
        callback = "exit_favorite_producers" if viewing_favorites else "back_to_artist_producer_selection"
        nav_row.append(InlineKeyboardButton(
            text="⬅️",
            callback_data=callback
        ))
    # Previous button on other pages
    elif total_pages > 1 and page > 1:
        nav_row.append(InlineKeyboardButton(
            text="⬅️",
            callback_data=f"producers_page_{page - 1}"
        ))

    # Main menu button (always present)
    nav_row.append(InlineKeyboardButton(
        text=Buttons.MAIN_MENU[lang],
        callback_data="main_menu"
    ))

    # Next button
    if total_pages > 1 and page < total_pages:
        nav_row.append(InlineKeyboardButton(
            text="➡️",
            callback_data=f"producers_page_{page + 1}"
        ))

    buttons.append(nav_row)

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def file_sent_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard after file is sent"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=get_text(Buttons.SEND_MORE, lang),
                callback_data="send_more"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data="back_to_main"
            )
        ]
    ])
    return keyboard


def subscriptions_keyboard(subscriptions: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Subscriptions selection keyboard"""
    buttons = []
    
    for subscription in subscriptions:
        # Get subscription ID safely
        sub_id = subscription.get('id') if subscription else None
        if sub_id == 0:  # Skip free subscription in purchase menu
            continue

        name_key = 'name_ru' if lang == 'ru' else 'name_en'
        price_key = 'price_ru' if lang == 'ru' else 'price_en'

        button_text = subscription.get(name_key, "Unknown")
        if sub_id is not None:
            buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"subscription_{sub_id}"
                )
            ])
    
    # Add back button
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    # Add main menu button
    buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def payment_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Payment confirmation keyboard"""
    keyboard_buttons = []
    
    # Добавляем кнопку "Подтвердить оплату" только для английского языка
    if lang != 'ru':
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="✅ Confirm Payment",
                callback_data="confirm_payment"
            )
        ])
    
    # Добавляем кнопку оплаты звёздами
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.PAY_WITH_STARS[lang],
            callback_data="pay_with_stars"
        )
    ])
    
    # Добавляем кнопку "Назад"
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def subscription_payment_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for subscription payment method selection

    Args:
        lang: Language code
        has_promocode: Whether a promocode has been applied (not used anymore, kept for compatibility)
    """
    keyboard_buttons = []

    # Кнопка оплаты звёздами (для всех языков)
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.PAY_WITH_STARS[lang],
            callback_data="pay_with_stars"
        )
    ])

    # Кнопка оплаты криптовалютой через CryptoCloud (для всех языков)
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.PAY_WITH_CRYPTO[lang],
            callback_data="pay_with_crypto"
        )
    ])

    # Кнопка оплаты через ЮMoney (ТОЛЬКО для русского языка!)
    if lang == 'ru':
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 ЮMoney (Карта / Кошелёк)",
                callback_data="pay_with_yoomoney"
            )
        ])

    # Для английской версии добавляем другие методы оплаты
    if lang == 'en':
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 Pay with PayPal, CashApp, Stripe, Apple Pay",
                callback_data="eng_payment_methods"
            )
        ])

    # Добавляем кнопку "Назад" (возврат к информации о выбранной подписке)
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_subscription"
        )
    ])

    # Добавляем кнопку "Главное Меню"
    keyboard_buttons.append([main_menu_button(lang)])

    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


# Duplicate function removed - using the one defined later in the file


def eng_payment_details_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for English payment details with promocode option"""
    keyboard_buttons = []
    
    # Add promocode button if not already applied
    if has_promocode:
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="❌ Cancel Promocode",
                callback_data="cancel_promocode"
            )
        ])
    else:
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="🎟️ Enter Promocode",
                callback_data="enter_promocode"
            )
        ])
    
    # Confirm payment button
    keyboard_buttons.append([
        InlineKeyboardButton(
            text="✅ Confirm Payment",
            callback_data="eng_confirm_payment"
        )
    ])
    
    # Back button - go back to English payment methods list (PayPal, CashApp, Stripe, Apple Pay)
    keyboard_buttons.append([
        InlineKeyboardButton(
            text="⬅️ Back",
            callback_data="eng_payment_methods"
        )
    ])
    
    # Add main menu button
    keyboard_buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def payment_keyboard_with_promocode(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Payment confirmation keyboard with dynamic promocode button"""
    keyboard_buttons = []
    
    if lang == 'ru':
        # Русская версия - только кнопка "Оплатить Звёздами"
        keyboard_buttons.append([
            InlineKeyboardButton(
                text=Buttons.PAY_WITH_STARS[lang],
                callback_data="pay_with_stars"
            )
        ])
    else:
        # Английская версия - новая логика с отдельными кнопками
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 Pay with PayPal, CashApp, Stripe, Apple Pay",
                callback_data="eng_payment_methods"
            )
        ])
        
        # Добавляем кнопку оплаты звёздами
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="⭐ Pay with Stars",
                callback_data="pay_with_stars"
            )
        ])
        
        # Add promocode button based on state for English users
        if has_promocode:
            # Show cancel promocode button if promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="❌ Cancel Promocode",
                    callback_data="cancel_promocode"
                )
            ])
        else:
            # Show enter promocode button if no promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="🎟 Enter Promocode",
                    callback_data="enter_promocode"
                )
            ])
    
    # Add back button
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_subscription_list"
        )
    ])
    
    # Add main menu button
    keyboard_buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def payment_details_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for payment details with promocode support"""
    keyboard_buttons = []

    if lang == 'ru':
        # Кнопка оплаты звёздами
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="⭐ Оплата звёздами",
                callback_data="pay_with_stars"
            )
        ])
        # Кнопка оплаты через ЮMoney
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 ЮMoney (Карта / Кошелёк)",
                callback_data="pay_with_yoomoney"
            )
        ])
        # Кнопка промокода
        if has_promocode:
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="❌ Отменить промокод",
                    callback_data="cancel_promocode"
                )
            ])
        else:
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="🎟 Ввести промокод",
                    callback_data="enter_promocode"
                )
            ])
    else:
        # Добавляем кнопку "Подтвердить оплату" только для английского языка
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="✅ Confirm Payment",
                callback_data="confirm_payment"
            )
        ])

        # Add promocode button based on state for English users
        if has_promocode:
            # Show cancel promocode button if promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="❌ Cancel Promocode",
                    callback_data="cancel_promocode"
                )
            ])
        else:
            # Show enter promocode button if no promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="🎟 Enter Promocode",
                    callback_data="enter_promocode"
                )
            ])
    
    # Add back button
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_subscription_payment"
        )
    ])
    
    # Add main menu button
    keyboard_buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def downgrade_confirmation_keyboard(lang: str, subscription_id: int, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Downgrade confirmation keyboard"""
    logger.debug(f"Creating downgrade keyboard for subscription {subscription_id}")
    
    callback_data = f"confirm_downgrade_{subscription_id}"
    logger.debug(f"Callback data for confirm button: '{callback_data}'")
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.CONFIRM_DOWNGRADE[lang],
                callback_data=callback_data
            )
        ]
    ])
    
    # Add promocode button based on state (only for English users)
    if lang != 'ru':
        if has_promocode:
            # Show cancel promocode button if promocode is applied
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text="❌ Cancel Promocode",
                    callback_data="cancel_promocode"
                )
            ])
        else:
            # Show enter promocode button if no promocode is applied
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text="🎟 Enter Promocode",
                    callback_data="enter_promocode"
                )
            ])
    
    # Add back button
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    # Add main menu button
    keyboard.inline_keyboard.append([main_menu_button(lang)])
    
    logger.debug(f"Final keyboard: {keyboard}")
    return keyboard


def settings_keyboard(lang: str, notify_enabled: bool = None) -> InlineKeyboardMarkup:
    """Settings menu keyboard. Optionally show notify toggle when notify_enabled is provided."""
    rows = [
        [
            InlineKeyboardButton(
                text=get_text(Buttons.CHANGE_LANGUAGE, lang),
                callback_data="settings_language"
            )
        ],
        [
            InlineKeyboardButton(
                text=get_text(Buttons.VIEW_AGREEMENT, lang),
                callback_data="settings_agreement"
            )
        ]
    ]
    # FAQ row
    rows.append([
        InlineKeyboardButton(
            text=get_text(Buttons.FAQ, lang),
            callback_data="settings_faq"
        )
    ])
    # Community row
    rows.append([
        InlineKeyboardButton(
            text=get_text(Buttons.COMMUNITY, lang),
            url="https://t.me/jcanrbot"
        )
    ])
    # Referral program row
    rows.append([
        InlineKeyboardButton(
            text=get_text(Buttons.REFERRAL_PROGRAM, lang),
            callback_data="settings_referral"
        )
    ])
    # Notification settings row
    rows.append([
        InlineKeyboardButton(
            text="🔔 Уведомления" if lang == 'ru' else "🔔 Notifications",
            callback_data="settings_notifications"
        )
    ])
    # Support row
    rows.append([
        InlineKeyboardButton(
            text=get_text(Buttons.SUPPORT, lang),
            url="https://t.me/AnR_Support"
        )
    ])
    # Main menu button only (back button removed as redundant)
    rows.append([main_menu_button(lang)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_panel_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin panel main keyboard with role-based access control"""
    buttons = []
    
    # Кнопки для всех ролей (модератор и выше)
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.USER_MANAGEMENT[lang],
            callback_data="admin_users"
        )
    ])

    # Модерация - для модераторов и выше
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.MODERATION.get(lang, "Moderation"),
            callback_data="admin_moderation"
        )
    ])

    # Кнопки только для администраторов и выше (не для модераторов)
    if user_role in ['admin', 'super_admin']:
        buttons.append([
            InlineKeyboardButton(
                text=Buttons.SUBSCRIPTIONS[lang],
                callback_data="admin_subscriptions"
            )
        ])
        
        buttons.append([
            InlineKeyboardButton(
                text=Buttons.LIMITS_MANAGEMENT[lang],
                callback_data="admin_limits"
            )
        ])
        
        buttons.append([
            InlineKeyboardButton(
                text=Buttons.PROMOCODE_MANAGEMENT[lang],
                callback_data="admin_promocodes"
            )
        ])
    
    # Кнопка контента для модераторов и выше
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.MANAGE_CONTENT[lang],
            callback_data="admin_content"
        )
    ])
    
    # Кнопка управления администраторами только для супер-администраторов
    if user_role == 'super_admin':
        buttons.append([
            InlineKeyboardButton(
                text=Buttons.ADMIN_ROLE_MANAGEMENT[lang],
                callback_data="admin_roles"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    buttons.append([main_menu_button(lang)])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_roles_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Admin roles management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.ADD_ADMIN[lang],
                callback_data="admin_add_role"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.REMOVE_ADMIN[lang],
                callback_data="admin_remove_role"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.LIST_ADMINS[lang],
                callback_data="admin_list_roles"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_role_selection_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Admin role selection keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.MODERATOR[lang],
                callback_data="role_moderator"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.ADMINISTRATOR[lang],
                callback_data="role_admin"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.SUPER_ADMINISTRATOR[lang],
                callback_data="role_super_admin"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_add_method_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Admin addition method selection keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.BY_TELEGRAM_ID[lang],
                callback_data="add_by_telegram_id"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BY_USERNAME[lang],
                callback_data="add_by_username"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BY_NICKNAME[lang],
                callback_data="add_by_nickname"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_remove_method_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Admin removal method selection keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.BY_TELEGRAM_ID[lang],
                callback_data="remove_by_telegram_id"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_list_keyboard(admin_roles: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Interactive admin list keyboard with action buttons"""
    buttons = []
    
    for admin in admin_roles:
        # Create button for each admin
        role_display = {
            'moderator': '🛡️' if lang == 'ru' else '🛡️',
            'admin': '👑' if lang == 'ru' else '👑',
            'super_admin': '⚡' if lang == 'ru' else '⚡'
        }
        
        username = admin['username'] or 'без username'
        button_text = f"{role_display.get(admin['role'], '👤')} {admin['nickname']} (@{username})"
        
        buttons.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"admin_select_{admin['telegram_id']}"
            )
        ])
    
    # Add back button
    buttons.append([back_to_admin_button(lang)])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_actions_keyboard(admin_data: Dict[str, Any], lang: str) -> InlineKeyboardMarkup:
    """Admin actions keyboard for selected admin"""
    buttons = []
    
    # Show admin info
    role_display = {
        'moderator': '🛡️ Модератор' if lang == 'ru' else '🛡️ Moderator',
        'admin': '👑 Администратор' if lang == 'ru' else '👑 Administrator',
        'super_admin': '⚡ Супер-администратор' if lang == 'ru' else '⚡ Super Administrator'
    }
    
    current_role = admin_data['role']
    
    # Role change buttons (only for non-super-admin users)
    if current_role != 'super_admin':
        if current_role == 'moderator':
            buttons.append([
                InlineKeyboardButton(
                    text=Buttons.PROMOTE[lang] + " до администратора",
                    callback_data=f"admin_promote_{admin_data['telegram_id']}"
                )
            ])
        elif current_role == 'admin':
            buttons.append([
                InlineKeyboardButton(
                    text=Buttons.DEMOTE[lang] + " до модератора",
                    callback_data=f"admin_demote_{admin_data['telegram_id']}"
                )
            ])
    
    # Remove admin button (only for non-super-admin users)
    if current_role != 'super_admin':
        buttons.append([
            InlineKeyboardButton(
                text=Buttons.DELETE[lang] + " администратора",
                callback_data=f"admin_remove_{admin_data['telegram_id']}"
            )
        ])
    
    # Back to admin list
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK_TO_LIST[lang],
            callback_data="admin_list_roles"
        )
    ])
    
    # Back to admin management
    buttons.append([back_to_admin_button(lang)])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_confirmation_keyboard(action: str, admin_data: Dict[str, Any], lang: str) -> InlineKeyboardMarkup:
    """Confirmation keyboard for admin actions"""
    action_texts = {
        'promote': {
            'ru': f"⬆️ Повысить {admin_data['nickname']} до администратора?",
            'en': f"⬆️ Promote {admin_data['nickname']} to Administrator?"
        },
        'demote': {
            'ru': f"⬇️ Понизить {admin_data['nickname']} до модератора?",
            'en': f"⬇️ Demote {admin_data['nickname']} to Moderator?"
        },
        'remove': {
            'ru': f"🗑️ Удалить {admin_data['nickname']} из администраторов?",
            'en': f"🗑️ Remove {admin_data['nickname']} from administrators?"
        }
    }
    
    buttons = [
        [
            InlineKeyboardButton(
                text=Buttons.YES[lang],
                callback_data=f"admin_confirm_{action}_{admin_data['telegram_id']}"
            ),
            InlineKeyboardButton(
                text=Buttons.NO[lang],
                callback_data=f"admin_cancel_{action}_{admin_data['telegram_id']}"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data=f"admin_select_{admin_data['telegram_id']}"
            )
        ]
    ]
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_promocodes_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin promocodes management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.CREATE_PROMOCODE[lang],
                callback_data="admin_create_promocode"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.QUICK_PROMOCODE[lang],
                callback_data="admin_create_short_promocode"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.LIST_PROMOCODES[lang],
                callback_data="admin_list_promocodes"
            )
        ],
        # Кнопка "Редактировать промокоды" удалена по запросу
        [
            InlineKeyboardButton(
                text=Buttons.DELETE_PROMOCODE[lang],
                callback_data="admin_delete_promocode"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_limits_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin limits management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.RESET_LIMITS[lang],
                callback_data="admin_reset_limits"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.ADD_LIMITS[lang],
                callback_data="admin_add_limits"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_subscriptions_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin subscriptions management keyboard"""
    buttons = []
    
    # Основные кнопки подписок
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.ASSIGN_SUBSCRIPTION[lang],
            callback_data="admin_assign_subscription"
        )
    ])
    
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.EDIT_SUBSCRIPTIONS[lang],
            callback_data="admin_edit_subscriptions"
        )
    ])
    
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.EDIT_LIMITS[lang],
            callback_data="admin_edit_subscription_limits"
        )
    ])
    
    # Кнопка цен в звёздах для администраторов и выше
    if user_role in ['admin', 'super_admin']:
        buttons.append([
            InlineKeyboardButton(
                text="⭐ Цены в звёздах" if lang == 'ru' else "⭐ Stars Prices",
                callback_data="admin_stars_prices"
            )
        ])
    
    # Кнопка редактирования цен подписок в USD для администраторов и выше
    if user_role in ['admin', 'super_admin']:
        buttons.append([
            InlineKeyboardButton(
                text="💰 Цены подписок ($)" if lang == 'ru' else "💰 Subscription Prices ($)",
                callback_data="admin_edit_subscription_prices"
            )
        ])
    
    # Кнопка английских реквизитов для администраторов и выше
    if user_role in ['admin', 'super_admin']:
        buttons.append([
            InlineKeyboardButton(
                text="💳 Английские реквизиты" if lang == 'ru' else "💳 English Requisites",
                callback_data="admin_eng_requisites"
            )
        ])
    
    
    buttons.append([back_to_admin_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def admin_content_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin content management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🎤 Управление артистами" if lang == 'ru' else "🎤 Manage artists",
                callback_data="admin_artists"
            )
        ],
        [
            InlineKeyboardButton(
                text="🎛️ Управление продюсерами" if lang == 'ru' else "🎛️ Manage producers",
                callback_data="admin_producers"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_artists_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin artists management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="➕ Добавить артиста" if lang == 'ru' else "➕ Add artist",
                callback_data="admin_add_artist"
            )
        ],
        [
            InlineKeyboardButton(
                text="📋 Список артистов" if lang == 'ru' else "📋 Artists list",
                callback_data="admin_list_artists"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_producers_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin producers management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="➕ Добавить продюсера" if lang == 'ru' else "➕ Add producer",
                callback_data="admin_add_producer"
            )
        ],
        [
            InlineKeyboardButton(
                text="📋 Список продюсеров" if lang == 'ru' else "📋 Producers list",
                callback_data="admin_list_producers"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def admin_requisites_keyboard(lang: str, user_role: str = None) -> InlineKeyboardMarkup:
    """Admin requisites management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="💳 Edit Payment Requisites" if lang == 'ru' else "💳 Edit Payment Requisites",
                callback_data="admin_edit_eng_requisites"
            )
        ],
        [
            InlineKeyboardButton(
                text="💰 Edit Subscription Prices" if lang == 'ru' else "💰 Edit Subscription Prices",
                callback_data="admin_edit_subscription_prices"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def artists_list_keyboard(artists: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Artists list with delete buttons"""
    buttons = []
    
    for artist in artists:
        buttons.append([
            InlineKeyboardButton(
                text=f"❌ {artist['name']}",
                callback_data=f"delete_artist_{artist['id']}"
            )
        ])
    
    # Add back button
    buttons.append([back_to_admin_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def producers_list_keyboard(producers: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Producers list with delete buttons"""
    buttons = []
    
    for producer in producers:
        buttons.append([
            InlineKeyboardButton(
                text=f"❌ {producer['name']}",
                callback_data=f"delete_producer_{producer['id']}"
            )
        ])
    
    # Add back button
    buttons.append([back_to_admin_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def confirm_keyboard(lang: str, action: str) -> InlineKeyboardMarkup:
    """Generic confirmation keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.YES[lang],
                callback_data=f"confirm_{action}"
            ),
            InlineKeyboardButton(
                text=Buttons.NO[lang],
                callback_data=f"cancel_{action}"
            )
        ],
        [main_menu_button(lang)]
    ])
    return keyboard


def create_payment_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """Create payment confirmation keyboard markup"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Подтвердить подписку",
                callback_data=f"payment_confirm_{payment_id}"
            ),
            InlineKeyboardButton(
                text="❌ Отклонить подписку", 
                callback_data=f"payment_reject_{payment_id}"
            )
        ]
    ])
    return keyboard


def subscription_options_keyboard(lang: str, user_info: Dict[str, Any]) -> InlineKeyboardMarkup:
    """Keyboard for users with active subscriptions"""
    buttons = []

    # Check if current subscription is free (subscription_id == 1)
    subscription = user_info.get('subscription', {})
    subscription_id = subscription.get('id', 0)

    # Show "Extend" button only for paid subscriptions (not Free with id=1)
    if subscription_id != 1:
        buttons.append([
            InlineKeyboardButton(
                text="✅ Продлить подписку (Скидка 10%)" if lang == 'ru' else "✅ Extend subscription (Discount 10%)",
                callback_data="extend_subscription"
            )
        ])
    
    buttons.append([
        InlineKeyboardButton(
            text="🔄 Перейти на новую подписку" if lang == 'ru' else "🔄 Switch to new subscription",
            callback_data="switch_subscription"
        )
    ])
    
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    # Add main menu button
    buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def subscriptions_list_keyboard(subscriptions: List[Dict[str, Any]], lang: str, current_subscription_id: int = None) -> InlineKeyboardMarkup:
    """Subscriptions list with current subscription indicator"""
    buttons = []
    
    for subscription in subscriptions:
        # Get subscription ID safely
        sub_id = subscription.get('id') if subscription else None
        if sub_id == 0:  # Skip free subscription in purchase menu
            continue

        name_key = 'name_ru' if lang == 'ru' else 'name_en'
        price_key = 'price_ru' if lang == 'ru' else 'price_en'

        # Don't show current subscription in the list
        if current_subscription_id and sub_id == current_subscription_id:
            continue  # Skip current subscription

        button_text = subscription.get(name_key, "Unknown")

        if sub_id is not None:
            buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"subscription_{sub_id}"
                )
            ])
    
    # Add back button
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    # Add main menu button
    buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def add_main_menu_button(keyboard: InlineKeyboardMarkup, lang: str) -> InlineKeyboardMarkup:
    """Add main menu button to any keyboard"""
    buttons = keyboard.inline_keyboard.copy()
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.MAIN_MENU[lang],
            callback_data="main_menu"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def main_menu_button_only(lang: str) -> InlineKeyboardMarkup:
    """Keyboard with only main menu button"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.MAIN_MENU[lang],
                callback_data="main_menu"
            )
        ]
    ])
    return keyboard


def smart_subscription_options_keyboard(lang: str, available_actions: List[Dict[str, Any]], current_subscription: Dict[str, Any] = None) -> InlineKeyboardMarkup:
    """Smart subscription options keyboard based on user's current level"""
    buttons = []

    # Debug information
    logger.info(f"⌨️ Creating keyboard with {len(available_actions)} available actions")
    logger.info(f"  Available actions: {available_actions}")
    logger.info(f"  Current subscription: {current_subscription}")

    # Add extend current subscription button only for paid subscriptions (not Free with id=1)
    if current_subscription and current_subscription.get('id', 0) != 1:
        extend_button = InlineKeyboardButton(
            text="✅ Продлить подписку (Скидка 10%)" if lang == 'ru' else "✅ Extend subscription (Discount 10%)",
            callback_data="extend_subscription"
        )
        buttons.append([extend_button])
        logger.debug(f"Added extend button: {extend_button}")
    else:
        logger.debug(f"Skipping extend button for free subscription (ID 1)")
    
    # Add upgrade options based on available actions
    for action in available_actions:
        subscription = action.get('subscription')
        action_type = action.get('action')
        discount = action.get('discount')
        level = action.get('level')

        logger.debug(f"Processing action: {action_type} for level {level}")

        if action_type == 'upgrade':
            # Handle both dict and asyncpg Record objects
            sub_id = subscription.get('id') if subscription else None
            if sub_id is None:
                logger.error(f"Subscription ID is None for subscription: {subscription}")
                continue  # Skip this button if no valid ID

            # ВАЖНО: Не показываем кнопку апгрейда на текущую подписку
            if current_subscription and sub_id == current_subscription.get('id'):
                logger.debug(f"Skipping upgrade button for current subscription (ID={sub_id})")
                continue

            # Upgrade option
            name_key = 'name_ru' if lang == 'ru' else 'name_en'
            price_key = 'price_ru' if lang == 'ru' else 'price_en'

            if discount > 0:
                # Show discount percentage
                sub_name = subscription.get(name_key, 'Unknown')
                discount_percent = int(discount * 100)

                if lang == 'ru':
                    button_text = f"⬆️ Перейти на {sub_name} (Скидка {discount_percent}%)"
                else:
                    button_text = f"⬆️ Upgrade to {sub_name} (Discount {discount_percent}%)"
            else:
                # No discount - show only name
                sub_name = subscription.get(name_key, 'Unknown')

                if lang == 'ru':
                    button_text = f"⬆️ Перейти на {sub_name}"
                else:
                    button_text = f"⬆️ Upgrade to {sub_name}"

            upgrade_button = InlineKeyboardButton(
                text=button_text,
                callback_data=f"subscription_{sub_id}"
            )
            buttons.append([upgrade_button])
            logger.debug(f"Added upgrade button: {upgrade_button}")

    # Add yearly subscription button
    yearly_text = "📅 Годовая подписка" if lang == 'ru' else "📅 Yearly Subscription"
    buttons.append([
        InlineKeyboardButton(
            text=yearly_text,
            callback_data="yearly_subscriptions"
        )
    ])
    logger.debug(f"Added yearly subscription button")

    # Add main menu button (back button)
    buttons.append([main_menu_button(lang)])
    logger.debug(f"Added main menu button")

    logger.debug(f"Final keyboard has {len(buttons)} rows")
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def create_simple_extend_keyboard(lang: str, current_subscription: Dict[str, Any] = None) -> InlineKeyboardMarkup:
    """Create simple keyboard with only extend button for A&R level users"""
    buttons = []
    
    logger.debug(f"Creating simple extend keyboard for language: {lang}")
    
    # Add extend current subscription button only for paid subscriptions (not Free with id=1)
    if current_subscription and current_subscription.get('id', 0) != 1:
        extend_button = InlineKeyboardButton(
            text="✅ Продлить подписку (Скидка 10%)" if lang == 'ru' else "✅ Extend subscription (Discount 10%)",
            callback_data="extend_subscription"
        )
        buttons.append([extend_button])
        logger.debug(f"Added extend button: {extend_button}")
    else:
        logger.debug(f"Skipping extend button for free subscription (ID 1)")
    
    # Add back button
    back_btn = InlineKeyboardButton(
        text=Buttons.BACK[lang],
        callback_data="back_to_main"
    )
    buttons.append([back_btn])
    logger.debug(f"Added back button: {back_btn}")
    
    # Add main menu button
    buttons.append([main_menu_button(lang)])
    logger.debug(f"Added main menu button")
    
    logger.debug(f"Created simple extend keyboard with {len(buttons)} rows")
    logger.debug(f"Buttons: {buttons}")
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def create_subscription_keyboard_with_extend(lang: str, current_level: int, available_actions: List[Dict[str, Any]], current_subscription: Dict[str, Any] = None) -> InlineKeyboardMarkup:
    """Create subscription keyboard with appropriate buttons based on available actions"""
    buttons = []
    
    # Process available actions from database
    for action in available_actions:
        action_type = action.get('action')
        subscription = action.get('subscription')
        level = action.get('level')
        
        if action_type == 'renew':
            # Add extend/renew button only for paid subscriptions (not Free with id=1)
            if current_subscription and current_subscription.get('id', 0) != 1:
                extend_button = InlineKeyboardButton(
                    text="✅ Продлить подписку (Скидка 10%)" if lang == 'ru' else "✅ Extend subscription (Discount 10%)",
                    callback_data="extend_subscription"
                )
                buttons.append([extend_button])
            
        elif action_type == 'upgrade':
            # Add upgrade button
            name_key = 'name_ru' if lang == 'ru' else 'name_en'
            price_key = 'price_ru' if lang == 'ru' else 'price_en'
            
            button_text = f"⬆️ Перейти на {subscription.get(name_key, 'Unknown')}" if lang == 'ru' else f"⬆️ Upgrade to {subscription.get(name_key, 'Unknown')}"
            
            # Handle both dict and asyncpg Record objects
            sub_id = subscription.get('id') if subscription else None
            if sub_id is None:
                logger.error(f"Subscription ID is None for subscription: {subscription}")
                continue  # Skip this button if no valid ID

            upgrade_button = InlineKeyboardButton(
                text=button_text,
                callback_data=f"subscription_{sub_id}"
            )
            buttons.append([upgrade_button])
    
    # Add back button
    back_btn = InlineKeyboardButton(
        text=Buttons.BACK[lang],
        callback_data="back_to_main"
    )
    buttons.append([back_btn])
    
    # Add main menu button
    buttons.append([main_menu_button(lang)])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def smart_subscriptions_list_keyboard(subscriptions: List[Dict[str, Any]], lang: str, 
                                    current_subscription_id: int = None, 
                                    available_actions: Dict[str, Any] = None,
                                    db = None) -> InlineKeyboardMarkup:
    """
    Smart subscriptions list keyboard that only shows available options
    
    Args:
        subscriptions: List of all subscriptions
        lang: User language
        current_subscription_id: Current subscription ID
        available_actions: Result from db.get_available_subscription_actions()
    """
    buttons = []

    # Get current subscription level from available_actions or default to 1
    current_level = 1
    if available_actions:
        # Check if available_actions is a dict (old format) or list (new format)
        if isinstance(available_actions, dict):
            current_level = available_actions.get('current_level', 1)
        else:
            # For list format from database_postgresql_pgbouncer
            # Determine level from current_subscription_id
            if current_subscription_id is not None:
                # ПРАВИЛЬНАЯ логика: ID = level (1:1 mapping)
                # ID 1 = Free (уровень 1)
                # ID 2 = PRO (уровень 2)
                # ID 3 = PREMIUM (уровень 3)
                # ID 4 = UNLIMITED (уровень 4)
                if current_subscription_id == 0 or current_subscription_id == 1:
                    current_level = 1  # Free (ID=1, уровень 1)
                elif current_subscription_id == 2:
                    current_level = 2  # PRO (ID=2, уровень 2)
                elif current_subscription_id == 3:
                    current_level = 3  # PREMIUM (ID=3, уровень 3)
                elif current_subscription_id == 4:
                    current_level = 4  # UNLIMITED (ID=4, уровень 4)
                else:
                    current_level = 1
            else:
                current_level = 1  # Default for no subscription
    
    # Use provided db or create a simple fallback
    if db is None:
        # Simple fallback - determine level by ID
        def get_subscription_level_fallback(subscription):
            subscription_id = subscription.get('id') if isinstance(subscription, dict) else None

            # Skip if subscription_id is None or not a valid integer
            if subscription_id is None:
                return 1  # Default level
            # ПРАВИЛЬНАЯ логика: ID = уровень (1:1 mapping)
            # ID 1 = Free (уровень 1)
            # ID 2 = PRO (уровень 2)
            # ID 3 = PREMIUM (уровень 3)
            # ID 4 = UNLIMITED (уровень 4)
            if subscription_id == 0 or subscription_id == 1:
                return 1  # Free (уровень 1)
            elif subscription_id == 2:
                return 2  # PRO (уровень 2)
            elif subscription_id == 3:
                return 3  # PREMIUM (уровень 3)
            elif subscription_id == 4:
                return 4  # UNLIMITED (уровень 4)
            else:
                return 1  # Минимальный
        get_subscription_level = get_subscription_level_fallback
    else:
        get_subscription_level = db.get_subscription_level
    
    for subscription in subscriptions:
        # Проверяем тип subscription
        if isinstance(subscription, str):
            # Если subscription - строка, пропускаем
            continue
        subscription_id = subscription.get('id') if isinstance(subscription, dict) else None

        # Skip if subscription_id is None or not a valid integer
        if subscription_id is None:
            continue

        # Skip free subscription (ID 0) but allow basic subscription (ID 1)
        if subscription_id == 0:
            continue

        # Get subscription level based on subscription ID
        if hasattr(get_subscription_level, '__call__') and not asyncio.iscoroutinefunction(get_subscription_level):
            # If it's a sync function (fallback)
            subscription_level = get_subscription_level(subscription)
        else:
            # Use direct mapping for subscription level based on ID
            # ПРАВИЛЬНАЯ логика: ID = уровень (1:1 mapping)
            if subscription_id == 0 or subscription_id == 1:
                subscription_level = 1  # Free (ID=1, уровень 1)
            elif subscription_id == 2:
                subscription_level = 2  # PRO (ID=2, уровень 2)
            elif subscription_id == 3:
                subscription_level = 3  # PREMIUM (ID=3, уровень 3)
            elif subscription_id == 4:
                subscription_level = 4  # UNLIMITED (ID=4, уровень 4)
            else:
                subscription_level = 1  # По умолчанию

        # Show available subscriptions based on current level
        # For level 1 (free), show all paid subscriptions (level 2+)
        if current_level == 1 and subscription_level <= 1:
            logger.info(f"  ⏭️ SKIP: Free user, subscription is not paid (level {subscription_level} <= 1)")
            continue
        elif current_level > 1 and subscription_level <= current_level:
            # For existing subscribers, also show same level for renewals
            # but only skip lower levels
            if subscription_level < current_level:
                logger.info(f"  ⏭️ SKIP: Paid user, subscription is lower level ({subscription_level} < {current_level})")
                continue
            else:
                logger.info(f"  ✅ SHOW: Same level for renewal ({subscription_level} == {current_level})")
        
        name_key = 'name_ru' if lang == 'ru' else 'name_en'
        price_key = 'price_ru' if lang == 'ru' else 'price_en'
        
        # Check for discounts based on current level and target level
        has_discount = False
        discount_percent = 0
        discounted_price = ""

        # Discount logic for upgrades:
        # PRO (2) → PREMIUM (3): 10%
        # PRO (2) → UNLIMITED (4): 5%
        # PREMIUM (3) → UNLIMITED (4): 15%
        if current_level == 2 and subscription_level == 3:
            has_discount = True
            discount_percent = 10
            discount_multiplier = 0.90  # 10% off
        elif current_level == 2 and subscription_level == 4:
            has_discount = True
            discount_percent = 5
            discount_multiplier = 0.95  # 5% off
        elif current_level == 3 and subscription_level == 4:
            has_discount = True
            discount_percent = 15
            discount_multiplier = 0.85  # 15% off
        else:
            discount_multiplier = 1.0

        if has_discount:
            # Calculate discounted price
            original_price = subscription.get(price_key, "0")
            try:
                if lang == 'ru':
                    if original_price.isdigit():
                        original_amount = int(original_price)
                        discounted_amount = int(original_amount * discount_multiplier)
                        discounted_price = f"{discounted_amount} ₽"
                    else:
                        discounted_price = original_price
                else:
                    if original_price.startswith('$'):
                        original_amount = float(original_price[1:])
                        discounted_amount = round(original_amount * discount_multiplier, 2)
                        discounted_price = f"${discounted_amount}"
                    else:
                        discounted_price = original_price
            except Exception as e:
                logger.warning(f"Exception occurred: {e}")
                discounted_price = original_price
        
        if has_discount:
            # Show discounted price
            if lang == 'ru':
                button_text = f"{subscription.get(name_key, 'Unknown')} (скидка {discount_percent}%)"
            else:
                button_text = f"{subscription.get(name_key, 'Unknown')} ({discount_percent}% off)"
            logger.info(f"  📝 BUTTON with discount: '{button_text}' (ID={subscription_id})")
        else:
            # Regular subscription button
            if current_subscription_id and subscription_id == current_subscription_id:
                button_text = f"{subscription.get(name_key, 'Unknown')} – Ваша подписка" if lang == 'ru' else f"{subscription.get(name_key, 'Unknown')} – Your subscription"
            else:
                button_text = subscription.get(name_key, "Unknown")
            logger.info(f"  📝 BUTTON regular: '{button_text}' (ID={subscription_id})")

        if subscription_id is not None and subscription_id != 0:
            logger.info(f"  ➕ ADDING button to keyboard: '{button_text}'")
            buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"subscription_{subscription_id}"
                )
            ])

    # Safety check: if no subscription buttons were added, add at least one
    if len(buttons) == 0:
        # Add a fallback button to show all subscriptions without filtering
        for subscription in subscriptions:
            if isinstance(subscription, dict) and subscription.get('id') is not None:
                subscription_id = subscription.get('id')
                if subscription_id == 0:  # Still skip completely free subscription
                    continue
                name_key = 'name_ru' if lang == 'ru' else 'name_en'
                button_text = subscription.get(name_key, "Unknown")
                buttons.append([
                    InlineKeyboardButton(
                        text=button_text,
                        callback_data=f"subscription_{subscription_id}"
                    )
                ])
                # Only add first valid subscription as fallback
                break

    # Add yearly subscription button
    yearly_text = "📅 Годовая подписка" if lang == 'ru' else "📅 Yearly Subscription"
    buttons.append([
        InlineKeyboardButton(
            text=yearly_text,
            callback_data="yearly_subscriptions"
        )
    ])

    # Add back button
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])

    # Add main menu button
    buttons.append([main_menu_button(lang)])

    return InlineKeyboardMarkup(inline_keyboard=buttons)



def back_button_only(callback_data: str, lang: str) -> InlineKeyboardMarkup:
    """Keyboard with only back button"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data=callback_data
            )
        ]
    ])
    return keyboard


def add_back_button(keyboard: InlineKeyboardMarkup, callback_data: str, lang: str) -> InlineKeyboardMarkup:
    """Add back button to any keyboard"""
    buttons = keyboard.inline_keyboard.copy()
    buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data=callback_data
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def promocodes_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Promocodes management keyboard"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.CREATE_PROMOCODE[lang],
                callback_data="admin_create_promocode"
            )
        ],
        [
            InlineKeyboardButton(
                text="⚡ Создать быстрый промокод" if lang == 'ru' else "⚡ Create Quick Promocode",
                callback_data="admin_create_short_promocode"
            )
        ],
        [
            InlineKeyboardButton(
                text="📋 Список промокодов" if lang == 'ru' else "📋 List Promocodes",
                callback_data="admin_list_promocodes"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def promocodes_list_keyboard(promocodes: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Promocodes list keyboard with extended information"""
    buttons = []
    
    for promocode in promocodes:
        # Show status indicator and basic info
        status_icon = "✅" if promocode.get('is_active', True) else "❌"
        button_text = f"{status_icon} {promocode['code']} - {promocode['discount_percent']}%"
        
        # Add additional info if available
        additional_info = []
        
        # Expiration info
        if promocode.get('expires_at'):
            try:
                from datetime import datetime
                expires_at = datetime.fromisoformat(promocode['expires_at'])
                if lang == 'ru':
                    additional_info.append(f"⏰ Истекает: {expires_at.strftime('%d.%m.%Y %H:%M')}")
                else:
                    additional_info.append(f"⏰ Expires: {expires_at.strftime('%d.%m.%Y %H:%M')}")
            except Exception as e:
                logger.debug(f"Ignoring exception: {e}")  # Usage limit info
        if promocode.get('max_uses'):
            if lang == 'ru':
                additional_info.append(f"📊 Лимит: {promocode['max_uses']} использований")
            else:
                additional_info.append(f"📊 Limit: {promocode['max_uses']} uses")
        
        # Subscription restriction info
        if promocode.get('subscription_id'):
            if lang == 'ru':
                additional_info.append(f"🎯 Подписка: ID {promocode['subscription_id']}")
            else:
                additional_info.append(f"🎯 Subscription: ID {promocode['subscription_id']}")
        
        # Add info button with extended text
        if additional_info:
            button_text += f"\n{' | '.join(additional_info)}"
        
        buttons.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"promocode_info_{promocode['code']}"
            )
        ])
        
        # Add action buttons row
        action_buttons = []
        
        # Toggle status button
        toggle_text = "❌ Деактивировать" if promocode.get('is_active', True) else "✅ Активировать"
        if lang != 'ru':
            toggle_text = "❌ Deactivate" if promocode.get('is_active', True) else "✅ Activate"
        
        action_buttons.append(
            InlineKeyboardButton(
                text=toggle_text,
                callback_data=f"promocode_toggle_{promocode['code']}"
            )
        )
        
        # Delete button
        delete_text = "🗑️ Удалить" if lang == 'ru' else "🗑️ Delete"
        action_buttons.append(
            InlineKeyboardButton(
                text=delete_text,
                callback_data=f"promocode_delete_{promocode['code']}"
            )
        )
        
        buttons.append(action_buttons)

    # Add back button to promocodes menu
    buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
            callback_data="admin_promocodes"
        )
    ])

    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard


def promocode_enter_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for entering promocode"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.ENTER_PROMOCODE[lang],
                callback_data="enter_promocode"
            )
        ],
        [back_to_admin_button(lang)]
    ])
    return keyboard


def promocode_applied_keyboard(lang: str, discount: int, original_price: str, discounted_price: str) -> InlineKeyboardMarkup:
    """Keyboard shown after promocode is applied"""
    keyboard_buttons = []
    
    if lang != 'ru':
        # Add promocode buttons only for English users
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="❌ Cancel Promocode",
                callback_data="cancel_promocode"
            )
        ])
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 Proceed to Payment",
                callback_data="proceed_with_promocode"
            )
        ])
    else:
        # For Russian users - only back button
        pass
    
    # Add back button
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def payment_screenshot_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for payment screenshot request message"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🔙 Назад" if lang == 'ru' else "🔙 Back",
                callback_data="back_to_subscription_payment"
            )
        ]
    ])
    return keyboard


def short_promocode_duration_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for selecting short promocode duration"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="⏰ 10 минут" if lang == 'ru' else "⏰ 10 minutes",
                callback_data="short_promocode_duration_10"
            )
        ],
        [
            InlineKeyboardButton(
                text="⏰ 15 минут" if lang == 'ru' else "⏰ 15 minutes",
                callback_data="short_promocode_duration_15"
            )
        ],
        [
            InlineKeyboardButton(
                text="⏰ 20 минут" if lang == 'ru' else "⏰ 20 minutes",
                callback_data="short_promocode_duration_20"
            )
        ],
        [
            InlineKeyboardButton(
                text="⏰ 25 минут" if lang == 'ru' else "⏰ 25 minutes",
                callback_data="short_promocode_duration_25"
            )
        ],
        [
            InlineKeyboardButton(
                text="⏰ 30 минут" if lang == 'ru' else "⏰ 30 minutes",
                callback_data="short_promocode_duration_30"
            )
        ],
        [
            InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data="admin_promocodes"
            )
        ]
    ])
    return keyboard


def payment_confirmation_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Payment confirmation keyboard after showing requisites"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.CONFIRM_PAYMENT[lang],
                callback_data="confirm_payment_confirmed"
            )
        ]
    ])
    
    # Add promocode button based on state (only for English users)
    if lang != 'ru':
        if has_promocode:
            # Show cancel promocode button if promocode is applied
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text="❌ Cancel Promocode",
                    callback_data="cancel_promocode"
                )
            ])
        else:
            # Show enter promocode button if no promocode is applied
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text="🎟 Enter Promocode",
                    callback_data="enter_promocode"
                )
            ])
    
    # Add back button
    keyboard.inline_keyboard.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    keyboard.inline_keyboard.append([main_menu_button(lang)])
    
    return keyboard


def eng_payment_methods_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for English payment method selection (PayPal, CashApp, Stripe, Apple Pay)"""
    if lang != 'ru':
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🍎 Apple Pay",
                    callback_data="eng_apple_pay"
                ),
                InlineKeyboardButton(
                    text="💰 CashApp",
                    callback_data="eng_cashapp"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔗 Stripe",
                    callback_data="eng_stripe"
                ),
                InlineKeyboardButton(
                    text="📧 PayPal",
                    callback_data="eng_paypal"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Back",
                    callback_data="back_to_subscription_payment"
                )
            ]
        ])
        return keyboard
    else:
        # Fallback for Russian users
        return payment_keyboard(lang)


def eng_payment_methods_keyboard_with_promo(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for English payment method selection with promo code applied"""
    if lang != 'ru':
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🍎 Apple Pay",
                    callback_data="eng_apple_pay"
                ),
                InlineKeyboardButton(
                    text="💰 CashApp",
                    callback_data="eng_cashapp"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔗 Stripe",
                    callback_data="eng_stripe"
                ),
                InlineKeyboardButton(
                    text="📧 PayPal",
                    callback_data="eng_paypal"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Cancel promo code",
                    callback_data="cancel_promocode"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Back",
                    callback_data="back_to_subscription_payment"
                )
            ]
        ])
        return keyboard
    else:
        # Fallback for Russian users
        return payment_keyboard(lang)


def payment_confirmed_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for payment confirmation message"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.MAIN_MENU[lang],
                callback_data="main_menu"
            )
        ]
    ])
    return keyboard


def payment_rejected_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for payment rejection message"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🆘 Поддержка" if lang == 'ru' else "🆘 Support",
                callback_data="support_contact"
            )
        ],
        [
            InlineKeyboardButton(
                text=Buttons.MAIN_MENU[lang],
                callback_data="main_menu"
            )
        ]
    ])
    return keyboard


def payment_verification_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """
    Keyboard for admin payment verification.

    Shown to admins when a new payment screenshot is received.
    """
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Подтвердить",
                callback_data=f"admin_approve_payment:{payment_id}"
            ),
            InlineKeyboardButton(
                text="❌ Отклонить",
                callback_data=f"admin_reject_payment:{payment_id}"
            )
        ]
    ])
    return keyboard


def payment_screenshot_sent_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for payment screenshot sent confirmation"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.MAIN_MENU[lang],
                callback_data="main_menu"
            )
        ]
    ])
    return keyboard


def back_to_admin_button(lang: str) -> InlineKeyboardButton:
    """Back to admin panel button"""
    return InlineKeyboardButton(
        text=Buttons.BACK[lang],
        callback_data="admin_panel"
    )


# Stars payment keyboards
def stars_payment_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """Keyboard for stars payment with promocode support"""
    keyboard_buttons = []
    
    if lang == 'ru':
        # Для русского языка - вертикальная структура кнопок
        # 1. Кнопка "Оплатить"
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 Оплатить",
                callback_data="create_stars_invoice"
            )
        ])

        # 2. Кнопка промокода (в зависимости от наличия промокода)
        if has_promocode:
            # Show cancel promocode button if promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text=Buttons.CANCEL_PROMOCODE[lang],
                    callback_data="cancel_stars_promocode"
                )
            ])
        else:
            # Show enter promocode button if no promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text=Buttons.ENTER_PROMOCODE[lang],
                    callback_data="enter_stars_promocode"
                )
            ])

        # 3. Кнопка помощи "Как оплатить звездами"
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="❔ Как оплатить звездами",
                callback_data="show_stars_payment_help"
            )
        ])
    else:
        # Для английского языка - старая логика с кнопками оплаты и промокода
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 Pay",
                callback_data="create_stars_invoice"
            )
        ])

        # Add promocode button based on state
        if has_promocode:
            # Show cancel promocode button if promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="❌ Cancel Promocode",
                    callback_data="cancel_stars_promocode"
                )
            ])
        else:
            # Show enter promocode button if no promocode is applied
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text="🎟 Enter Promocode",
                    callback_data="enter_stars_promocode"
                )
            ])

        # Добавляем кнопку помощи "How to pay with stars"
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="❔ How to pay with stars",
                callback_data="show_stars_payment_help"
            )
        ])

    # Add back button - return to payment method selection for all languages
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_payment_method"
        )
    ])
    
    # Add main menu button
    keyboard_buttons.append([main_menu_button(lang)])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def stars_payment_applied_keyboard(lang: str, discount: int, original_price: int, discounted_price: int) -> InlineKeyboardMarkup:
    """Keyboard shown after stars promocode is applied"""
    keyboard_buttons = []
    
    if lang == 'ru':
        # For Russian users - show promocode buttons in one row
        keyboard_buttons.append([
            InlineKeyboardButton(
                text=Buttons.CANCEL_PROMOCODE[lang],
                callback_data="cancel_stars_promocode"
            ),
            InlineKeyboardButton(
                text="💳 Продолжить",
                callback_data="proceed_with_stars_promocode"
            )
        ])
    else:
        # For English users - show promocode buttons
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="❌ Cancel Promocode",
                callback_data="cancel_stars_promocode"
            )
        ])
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="💳 Continue",
                callback_data="proceed_with_stars_promocode"
            )
        ])
    
    # Add back button
    keyboard_buttons.append([
        InlineKeyboardButton(
            text=Buttons.BACK[lang],
            callback_data="back_to_main"
        )
    ])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
    return keyboard


def stars_invoice_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Keyboard for stars invoice display"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=Buttons.BACK[lang],
                callback_data="back_from_stars_invoice"
            )
        ]
    ])
    return keyboard


def admin_stars_prices_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Admin keyboard for managing stars prices"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="⭐ Редактировать цены в звёздах" if lang == 'ru' else "⭐ Edit Stars Prices",
                callback_data="admin_edit_stars_prices"
            )
        ],
        [
            InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data="admin_subscriptions"
            )
        ]
    ])
    return keyboard


def admin_stars_subscription_selection_keyboard(subscriptions: List[Dict[str, Any]], lang: str) -> InlineKeyboardMarkup:
    """Keyboard for selecting subscription to edit stars price"""
    buttons = []

    for subscription in subscriptions:
        name_key = 'name_ru' if lang == 'ru' else 'name_en'

        button_text = subscription.get(name_key, "Unknown")
        buttons.append([
            InlineKeyboardButton(
                text=button_text,
                callback_data=f"edit_stars_price_{subscription.get('id') if isinstance(subscription, dict) else None}"
            )
        ])

    # Add back button to stars prices menu
    buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
            callback_data="admin_stars_prices"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_users_list_keyboard(users: List[Dict[str, Any]], page: int, total_pages: int, lang: str) -> InlineKeyboardMarkup:
    """Admin users list keyboard with pagination"""
    buttons = []
    
    # Add user buttons (25 per page)
    for user in users:
        # Create user display name
        display_name = user.get('nickname') or user.get('username') or f"ID: {user['telegram_id']}"
        
        # Truncate if too long
        if len(display_name) > 30:
            display_name = display_name[:27] + "..."
        
        buttons.append([
            InlineKeyboardButton(
                text=display_name,
                callback_data=f"admin_user_{user['telegram_id']}"
            )
        ])
    
    # Add pagination buttons
    pagination_buttons = []
    
    if page > 1:
        pagination_buttons.append(
            InlineKeyboardButton(
                text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
                callback_data=f"admin_users_page_{page - 1}"
            )
        )
    
    if page < total_pages:
        pagination_buttons.append(
            InlineKeyboardButton(
                text="Вперёд ▶️" if lang == 'ru' else "Next ▶️",
                callback_data=f"admin_users_page_{page + 1}"
            )
        )
    
    if pagination_buttons:
        buttons.append(pagination_buttons)
    
    # Add back button
    buttons.append([back_to_admin_button(lang)])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_user_card_keyboard(user: Dict[str, Any], current_page: int, lang: str) -> InlineKeyboardMarkup:
    """Admin user card keyboard with back to list button"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="⬅️ Назад к списку" if lang == 'ru' else "⬅️ Back to list",
                callback_data=f"admin_users_page_{current_page}"
            )
        ]
    ])
    return keyboard


# ============================================================
# SELFWORK.RU PAYMENT KEYBOARDS (Оплата картой)
# ============================================================

def card_payment_keyboard(lang: str, has_promocode: bool = False) -> InlineKeyboardMarkup:
    """
    Клавиатура для оплаты через Selfwork.ru

    Args:
        lang: Язык интерфейса
        has_promocode: Применен ли промокод
    """
    keyboard_buttons = []

    # Кнопка ввода/отмены промокода
    if has_promocode:
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="❌ Отменить промокод" if lang == 'ru' else "❌ Cancel Promocode",
                callback_data="cancel_promocode_card"
            )
        ])
    else:
        keyboard_buttons.append([
            InlineKeyboardButton(
                text="🎟️ Ввести промокод" if lang == 'ru' else "🎟️ Enter Promocode",
                callback_data="enter_promocode_card"
            )
        ])

    # Кнопка оплаты
    keyboard_buttons.append([
        InlineKeyboardButton(
            text="💳 Оплатить картой" if lang == 'ru' else "💳 Pay with Card",
            callback_data="confirm_card_payment"
        )
    ])

    # Назад к выбору метода оплаты
    keyboard_buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад" if lang == 'ru' else "⬅️ Back",
            callback_data="back_to_payment_method"
        )
    ])

    # Главное меню
    keyboard_buttons.append([main_menu_button(lang)])

    return InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)


def card_payment_link_keyboard(lang: str, payment_url: str) -> InlineKeyboardMarkup:
    """
    Клавиатура с ссылкой на оплату

    Args:
        lang: Язык интерфейса
        payment_url: URL для перехода к оплате
    """
    keyboard_buttons = []

    # Кнопка перехода к оплате (URL button)
    keyboard_buttons.append([
        InlineKeyboardButton(
            text="💳 Перейти к оплате" if lang == 'ru' else "💳 Proceed to Payment",
            url=payment_url
        )
    ])

    # Кнопка проверки статуса
    keyboard_buttons.append([
        InlineKeyboardButton(
            text="🔄 Проверить статус" if lang == 'ru' else "🔄 Check Status",
            callback_data="check_payment_status"
        )
    ])

    # Главное меню
    keyboard_buttons.append([main_menu_button(lang)])

    return InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
