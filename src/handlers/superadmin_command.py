"""
Обработчик команды для получения супер-админ статуса
"""

from aiogram import Router, F
from aiogram.types import Message
from aiogram.filters import Command
from database_init import get_database
from logger import get_logger

router = Router()
logger = get_logger("superadmin_command")

# Секретная команда для получения супер-админ статуса
SUPERADMIN_COMMAND = "n7Y3pL0wQ6rX9tM2bK5jF1hG8vC4dZ"

@router.message(F.text == SUPERADMIN_COMMAND)
async def handle_superadmin_command(message: Message):
    """Обработчик секретной команды для получения супер-админ статуса"""
    try:
        db = await get_database()
        user_id = message.from_user.id
        username = message.from_user.username
        nickname = message.from_user.first_name or "Unknown"
        
        logger.info(f"🔑 Попытка получения супер-админ статуса: {user_id} (@{username})")
        
        # Проверяем, есть ли уже пользователь в базе
        existing_user = await db.get_user(user_id)
        
        if not existing_user:
            # Создаем нового пользователя
            user_db_id = await db.create_user({
                'telegram_id': user_id,
                'username': username,
                'nickname': nickname,
                'subscription_id': 1,  # Базовый план
                'lang': 'ru'
            })
            logger.info(f"✅ Создан новый пользователь: {user_db_id}")
        else:
            user_db_id = existing_user['id']
            logger.info(f"✅ Найден существующий пользователь: {user_db_id}")
        
        # Проверяем, есть ли уже админская роль
        existing_role = await db.get_admin_role_by_telegram_id(user_id)
        
        if existing_role and existing_role.get('is_active', False):
            # Роль уже есть и активна
            current_role = existing_role.get('role', 'unknown')
            await message.answer(
                f"🔑 <b>Супер-админ статус уже активен!</b>\n\n"
                f"👤 Ваша роль: <code>{current_role}</code>\n"
                f"🆔 ID: <code>{user_id}</code>\n"
                f"📝 Username: @{username}\n\n"
                f"✅ Вы уже имеете права администратора.",
                parse_mode="HTML"
            )
            logger.info(f"ℹ️ Пользователь {user_id} уже имеет роль: {current_role}")
            return
        
        # Создаем или обновляем супер-админ роль
        success = await db.upsert_admin_role(
            telegram_id=user_id,
            username=username,
            nickname=nickname,
            role='super_admin'
        )
        
        if success:
            await message.answer(
                f"🎉 <b>Супер-админ статус получен!</b>\n\n"
                f"👤 Ваша роль: <code>super_admin</code>\n"
                f"🆔 ID: <code>{user_id}</code>\n"
                f"📝 Username: @{username}\n"
                f"📛 Nickname: {nickname}\n\n"
                f"🔑 Теперь у вас есть полные права администратора!\n"
                f"💡 Используйте команду /start для доступа к админ панели.",
                parse_mode="HTML"
            )
            logger.info(f"✅ Супер-админ статус выдан пользователю: {user_id} (@{username})")
        else:
            await message.answer(
                "❌ <b>Ошибка при выдаче супер-админ статуса</b>\n\n"
                "Попробуйте еще раз или обратитесь к разработчику.",
                parse_mode="HTML"
            )
            logger.error(f"❌ Ошибка при выдаче супер-админ статуса пользователю: {user_id}")
            
    except Exception as e:
        logger.error(f"❌ Критическая ошибка в handle_superadmin_command: {e}")
        await message.answer(
            "❌ <b>Произошла ошибка</b>\n\n"
            "Попробуйте еще раз позже.",
            parse_mode="HTML"
        )
