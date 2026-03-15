from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from texts import Buttons, get_text


def remove_keyboard() -> ReplyKeyboardRemove:
    """Remove reply keyboard"""
    return ReplyKeyboardRemove()


def cancel_keyboard(lang: str) -> ReplyKeyboardMarkup:
    """Cancel operation keyboard"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(
                    text="❌ Отмена" if lang == 'ru' else "❌ Cancel"
                )
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    return keyboard


def main_menu_reply_keyboard(lang: str) -> ReplyKeyboardMarkup:
    """Main menu reply keyboard (optional, for quick access)"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=get_text(Buttons.SEND, lang)),
                KeyboardButton(text=get_text(Buttons.SUBSCRIPTIONS, lang))
            ],
            [
                KeyboardButton(text=get_text(Buttons.SETTINGS, lang))
            ],
            [
                KeyboardButton(text="🏠 Главное меню" if lang == 'ru' else "🏠 Main Menu")
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=False
    )
    return keyboard


def main_menu_only_reply_keyboard(lang: str) -> ReplyKeyboardMarkup:
    """Reply keyboard with only main menu button"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="🏠 Главное меню" if lang == 'ru' else "🏠 Main Menu")
            ]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    return keyboard