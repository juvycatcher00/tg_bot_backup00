#!/usr/bin/env python3
"""
Admin handlers for encryption key rotation
"""

import logging
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command
from database_postgresql import get_database
from src.core.key_rotation_service import get_key_rotation_service

logger = logging.getLogger(__name__)
router = Router()


@router.message(Command("rotation_status"))
async def rotation_status_command(message: Message):
    """Показать статус ротации ключей (только для админов)"""
    db = await get_database()

    # Проверка прав админа
    is_admin = await db.is_admin(message.from_user.id)
    if not is_admin:
        await message.answer("❌ Эта команда доступна только администраторам")
        return

    rotation_service = get_key_rotation_service()
    if not rotation_service:
        await message.answer("⚠️ Сервис ротации ключей не инициализирован")
        return

    status = rotation_service.get_rotation_status()

    # Формируем статус
    status_icon = "✅" if not status['rotation_needed'] else "⚠️"
    warning_text = ""

    if status['rotation_needed']:
        warning_text = "\n🚨 <b>ВНИМАНИЕ: Требуется ротация ключа!</b>"
    elif status['warning']:
        warning_text = f"\n⚠️ <b>Ротация через {status['days_until_rotation']} дней</b>"

    text = f"""
🔐 <b>Статус ротации ключей шифрования</b>

{status_icon} <b>Текущая версия:</b> {status['current_version']}
📅 <b>Последняя ротация:</b> {status['last_rotation']}
⏰ <b>Следующая ротация:</b> {status['next_rotation']}

📊 <b>Статистика:</b>
• Дней с последней ротации: {status['days_since_rotation']}
• Дней до следующей: {status['days_until_rotation']}
• Всего ротаций: {status['total_rotations']}
• Зашифрованных полей: {status['encrypted_fields_count']}
{warning_text}
"""

    # Кнопки управления
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="🔄 Выполнить ротацию",
                callback_data="admin_rotate_key_confirm"
            )
        ],
        [
            InlineKeyboardButton(
                text="📊 Детальная информация",
                callback_data="admin_rotation_details"
            )
        ]
    ])

    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data == "admin_rotate_key_confirm")
async def confirm_key_rotation(callback: CallbackQuery):
    """Подтверждение ротации ключа"""
    db = await get_database()

    # Проверка прав
    is_admin = await db.is_admin(callback.from_user.id)
    if not is_admin:
        await callback.answer("❌ Недостаточно прав", show_alert=True)
        return

    text = """
⚠️ <b>ВНИМАНИЕ: Ротация ключей шифрования</b>

Эта операция выполнит следующие действия:
1. Генерация нового ключа шифрования
2. Расшифровка всех данных старым ключом
3. Перешифрование новым ключом
4. Обновление базы данных
5. Создание резервной копии старого ключа

<b>Процесс может занять несколько минут.</b>

Вы уверены что хотите продолжить?
"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Да, выполнить ротацию",
                callback_data="admin_rotate_key_execute"
            )
        ],
        [
            InlineKeyboardButton(
                text="❌ Отмена",
                callback_data="admin_rotation_cancel"
            )
        ]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin_rotate_key_execute")
async def execute_key_rotation(callback: CallbackQuery):
    """Выполнить ротацию ключа"""
    db = await get_database()

    # Проверка прав
    is_admin = await db.is_admin(callback.from_user.id)
    if not is_admin:
        await callback.answer("❌ Недостаточно прав", show_alert=True)
        return

    rotation_service = get_key_rotation_service()
    if not rotation_service:
        await callback.answer("⚠️ Сервис ротации не доступен", show_alert=True)
        return

    # Отправляем уведомление о начале
    await callback.message.edit_text(
        "🔄 <b>Выполняется ротация ключей...</b>\n\n"
        "⏳ Пожалуйста, подождите. Это может занять несколько минут.",
        parse_mode="HTML"
    )
    await callback.answer()

    # Выполняем ротацию
    try:
        success = await rotation_service.manual_rotate()

        if success:
            status = rotation_service.get_rotation_status()
            text = f"""
✅ <b>Ротация ключей успешно завершена!</b>

🔐 <b>Новая версия ключа:</b> {status['current_version']}
📅 <b>Дата ротации:</b> {status['last_rotation']}
📊 <b>Перешифровано полей:</b> {status['encrypted_fields_count']}
⏰ <b>Следующая ротация:</b> {status['next_rotation']}

💾 Резервная копия старого ключа сохранена.
"""
            await callback.message.edit_text(text, parse_mode="HTML")

            # Логируем в audit log
            logger.info(
                f"🔐 Key rotation completed by admin {callback.from_user.id} "
                f"(@{callback.from_user.username})"
            )
        else:
            await callback.message.edit_text(
                "❌ <b>Ошибка при ротации ключей!</b>\n\n"
                "Проверьте логи для получения детальной информации.",
                parse_mode="HTML"
            )

    except Exception as e:
        logger.error(f"Key rotation failed: {e}", exc_info=True)
        await callback.message.edit_text(
            f"❌ <b>Критическая ошибка при ротации:</b>\n\n"
            f"<code>{str(e)}</code>",
            parse_mode="HTML"
        )


@router.callback_query(F.data == "admin_rotation_details")
async def show_rotation_details(callback: CallbackQuery):
    """Показать детальную информацию о ротациях"""
    db = await get_database()

    # Проверка прав
    is_admin = await db.is_admin(callback.from_user.id)
    if not is_admin:
        await callback.answer("❌ Недостаточно прав", show_alert=True)
        return

    rotation_service = get_key_rotation_service()
    if not rotation_service:
        await callback.answer("⚠️ Сервис ротации не доступен", show_alert=True)
        return

    history = rotation_service.key_history

    # Формируем историю ротаций
    rotations_text = ""
    for rotation in history['rotations'][-5:]:  # Последние 5 ротаций
        rotations_text += f"\n• v{rotation['version']}: {rotation['timestamp'][:10]} ({rotation['data_migrated']} полей)"

    if not rotations_text:
        rotations_text = "\n<i>История ротаций пуста</i>"

    text = f"""
📊 <b>Детальная информация о ротации ключей</b>

🔐 <b>Текущая версия:</b> {history['current_version']}
📅 <b>Последняя ротация:</b> {history['last_rotation'][:19]}
⏰ <b>Следующая ротация:</b> {history['next_rotation'][:19]}
📦 <b>Зашифрованных полей:</b> {history['encrypted_fields_count']}

<b>История последних ротаций:</b>{rotations_text}
"""

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="◀️ Назад",
                callback_data="admin_rotation_status_back"
            )
        ]
    ])

    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "admin_rotation_cancel")
async def cancel_rotation(callback: CallbackQuery):
    """Отменить ротацию"""
    await callback.message.edit_text(
        "❌ Ротация ключей отменена",
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "admin_rotation_status_back")
async def back_to_status(callback: CallbackQuery):
    """Вернуться к статусу ротации"""
    # Вызываем обработчик статуса
    await rotation_status_command(callback.message)
    await callback.answer()
