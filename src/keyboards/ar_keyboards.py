#!/usr/bin/env python3
"""
Keyboards for A&R Beat Packs system
"""

from typing import List, Dict, Optional
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def ar_main_menu_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Main A&R menu - select content type"""
    buttons = [
        [
            InlineKeyboardButton(
                text="🎵 Биты" if lang == 'ru' else "🎵 Beats",
                callback_data="ar_type_beats"
            ),
            InlineKeyboardButton(
                text="🔁 Лупы" if lang == 'ru' else "🔁 Loops",
                callback_data="ar_type_loops"
            )
        ],
        [
            InlineKeyboardButton(
                text="❔ Как это работает?" if lang == 'ru' else "❔ How it works?",
                callback_data="ar_how_it_works"
            )
        ],
        [
            InlineKeyboardButton(
                text="◀️ Назад" if lang == 'ru' else "◀️ Back",
                callback_data="main_menu"
            )
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_sections_keyboard(sections: List[Dict], content_type: str, lang: str = 'ru') -> InlineKeyboardMarkup:
    """Sections menu (DARK, RNB, MELODIC, etc.)"""
    buttons = []

    # Create rows of 2 buttons
    row = []
    for section in sections:
        row.append(
            InlineKeyboardButton(
                text=section['name'],
                callback_data=f"ar_section_{section['id']}"
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []

    # Add remaining button if odd number
    if row:
        buttons.append(row)

    # Back button
    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад" if lang == 'ru' else "◀️ Back",
            callback_data="ar_menu"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_categories_keyboard(
    categories: List[Dict],
    section_id: int,
    section_name: str,
    lang: str = 'ru',
    content_type: str = 'beats'
) -> InlineKeyboardMarkup:
    """Categories menu (DARK [PIANO], RNB [SLOW], etc.)"""
    buttons = []

    for category in categories:
        buttons.append([
            InlineKeyboardButton(
                text=category['name'],
                callback_data=f"ar_category_{category['id']}"
            )
        ])

    # Back button - go back to content type selection (sections)
    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад" if lang == 'ru' else "◀️ Back",
            callback_data=f"ar_type_{content_type}"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_packs_keyboard(
    packs: List[Dict],
    category_id: int,
    category_name: str,
    lang: str = 'ru'
) -> InlineKeyboardMarkup:
    """Packs menu (BEATPACK 01.24.2026, etc.)"""
    buttons = []

    for pack in packs:
        # Format: "BEATPACK 01.24.2026 (8 files)"
        files_text = f"({pack['files_count']} файлов)" if lang == 'ru' else f"({pack['files_count']} files)"
        buttons.append([
            InlineKeyboardButton(
                text=f"📦 {pack['name']} {files_text}",
                callback_data=f"ar_pack_{pack['id']}"
            )
        ])

    if not packs:
        buttons.append([
            InlineKeyboardButton(
                text="😔 Пусто" if lang == 'ru' else "😔 Empty",
                callback_data="ar_empty"
            )
        ])

    # Back button - go to section
    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад" if lang == 'ru' else "◀️ Back",
            callback_data=f"ar_back_to_section_{category_id}"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_pack_confirm_keyboard(pack_id: int, lang: str = 'ru') -> InlineKeyboardMarkup:
    """Confirm pack download"""
    buttons = [
        [
            InlineKeyboardButton(
                text="✅ Получить" if lang == 'ru' else "✅ Get Pack",
                callback_data=f"ar_confirm_{pack_id}"
            )
        ],
        [
            InlineKeyboardButton(
                text="◀️ Назад" if lang == 'ru' else "◀️ Back",
                callback_data=f"ar_back_to_category_{pack_id}"
            )
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_cancel_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Cancel button during nickname input"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="❌ Отмена" if lang == 'ru' else "❌ Cancel",
                callback_data="ar_cancel_nickname"
            )
        ]
    ])


def ar_download_complete_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """After download complete"""
    buttons = [
        [
            InlineKeyboardButton(
                text="📦 Ещё паки" if lang == 'ru' else "📦 More Packs",
                callback_data="ar_menu"
            )
        ],
        [
            InlineKeyboardButton(
                text="🏠 Главное меню" if lang == 'ru' else "🏠 Main Menu",
                callback_data="main_menu"
            )
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_history_keyboard(downloads: List[Dict], lang: str = 'ru') -> InlineKeyboardMarkup:
    """Download history"""
    buttons = []

    for dl in downloads[:5]:  # Show last 5
        date_str = dl['downloaded_at'].strftime('%d.%m.%Y')
        buttons.append([
            InlineKeyboardButton(
                text=f"📦 {dl['pack_name']} - {date_str}",
                callback_data=f"ar_history_item_{dl['id']}"
            )
        ])

    if not downloads:
        buttons.append([
            InlineKeyboardButton(
                text="📭 История пуста" if lang == 'ru' else "📭 History empty",
                callback_data="ar_empty"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад" if lang == 'ru' else "◀️ Back",
            callback_data="ar_menu"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ==================== Admin Keyboards ====================

def ar_admin_content_type_keyboard() -> InlineKeyboardMarkup:
    """Admin - select content type (beats or loops)"""
    buttons = [
        [
            InlineKeyboardButton(
                text="🎵 Биты",
                callback_data="ar_admin_type_beats"
            ),
            InlineKeyboardButton(
                text="🔁 Лупы",
                callback_data="ar_admin_type_loops"
            )
        ],
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data="ar_admin_menu"
            )
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_menu_keyboard(lang: str = 'ru') -> InlineKeyboardMarkup:
    """Admin A&R management menu"""
    buttons = [
        [
            InlineKeyboardButton(
                text="➕ Создать пак",
                callback_data="ar_admin_create_pack"
            )
        ],
        [
            InlineKeyboardButton(
                text="📋 Список паков",
                callback_data="ar_admin_list_packs"
            )
        ],
        [
            InlineKeyboardButton(
                text="📊 Статистика",
                callback_data="ar_admin_stats"
            )
        ],
        [
            InlineKeyboardButton(
                text="◀️ Назад",
                callback_data="moderation_panel"
            )
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_sections_keyboard(sections: List[Dict], action: str = 'create') -> InlineKeyboardMarkup:
    """Admin - select section"""
    buttons = []

    row = []
    for section in sections:
        row.append(
            InlineKeyboardButton(
                text=section['name'],
                callback_data=f"ar_admin_{action}_section_{section['id']}"
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []

    if row:
        buttons.append(row)

    buttons.append([
        InlineKeyboardButton(
            text="❌ Отмена",
            callback_data="ar_admin_menu"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_categories_keyboard(categories: List[Dict], action: str = 'create') -> InlineKeyboardMarkup:
    """Admin - select category"""
    buttons = []

    for cat in categories:
        buttons.append([
            InlineKeyboardButton(
                text=cat['name'],
                callback_data=f"ar_admin_{action}_category_{cat['id']}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад",
            callback_data="ar_admin_create_pack"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_pack_created_keyboard(pack_id: int) -> InlineKeyboardMarkup:
    """After pack created - add files or cancel"""
    buttons = [
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data=f"ar_admin_delete_pack_{pack_id}"
            )
        ]
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_files_uploaded_keyboard(pack_id: int, files: List[Dict]) -> InlineKeyboardMarkup:
    """After files uploaded - confirm or edit"""
    buttons = []

    # Show ALL parsed files for editing (up to 10 max in pack anyway)
    for f in files:
        bpm_str = f"({f['bpm']} BPM)" if f['bpm'] else "(? BPM)"
        # Truncate name if too long
        name = f['parsed_name'][:25] if len(f['parsed_name']) > 25 else f['parsed_name']
        buttons.append([
            InlineKeyboardButton(
                text=f"✏️ {name} {bpm_str}",
                callback_data=f"ar_admin_edit_file_{f['id']}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="📤 Добавить ещё",
            callback_data=f"ar_admin_upload_{pack_id}"
        )
    ])

    buttons.append([
        InlineKeyboardButton(
            text="✅ Сохранить пак",
            callback_data=f"ar_admin_save_pack_{pack_id}"
        ),
        InlineKeyboardButton(
            text="🗑 Удалить пак",
            callback_data=f"ar_admin_delete_pack_{pack_id}"
        )
    ])

    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад",
            callback_data="ar_admin_menu"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_packs_list_keyboard(packs: List[Dict], page: int = 0, per_page: int = 10) -> InlineKeyboardMarkup:
    """List of packs for admin"""
    buttons = []

    start = page * per_page
    end = start + per_page
    page_packs = packs[start:end]

    for pack in page_packs:
        buttons.append([
            InlineKeyboardButton(
                text=f"📦 {pack['name']} ({pack['files_count']} files)",
                callback_data=f"ar_admin_view_pack_{pack['id']}"
            )
        ])

    # Pagination
    nav_row = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton(text="◀️", callback_data=f"ar_admin_packs_page_{page-1}")
        )
    if end < len(packs):
        nav_row.append(
            InlineKeyboardButton(text="▶️", callback_data=f"ar_admin_packs_page_{page+1}")
        )
    if nav_row:
        buttons.append(nav_row)

    buttons.append([
        InlineKeyboardButton(
            text="◀️ Назад",
            callback_data="ar_admin_menu"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def ar_admin_cancel_keyboard() -> InlineKeyboardMarkup:
    """Cancel button for admin operations"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data="ar_admin_menu"
            )
        ]
    ])
