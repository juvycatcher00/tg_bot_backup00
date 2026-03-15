"""
Единый сервис для работы с главным меню бота
Устраняет дублирование кода и обеспечивает консистентность
"""

from typing import Dict, Any, Optional
from datetime import datetime
from aiogram.types import InlineKeyboardMarkup, Message, CallbackQuery
import logging

from database_init import get_database
from src.keyboards.inline_keyboards import main_menu_keyboard
from texts import get_text, Texts
from src.services.message_service import MessageService
from src.services.photo_cache_service import photo_cache
from src.utils.formatters import format_limit_with_used

logger = logging.getLogger(__name__)


class MenuService:
    """Сервис для единообразной работы с главным меню"""
    
    def __init__(self):
        self.message_service = MessageService()
    
    async def build_main_menu_data(self, telegram_id: int, lang: str = None, force_refresh: bool = False, user: dict = None) -> Dict[str, Any]:
        """
        Единая функция построения данных главного меню
        Возвращает словарь с текстом, клавиатурой и метаданными

        Args:
            telegram_id: Telegram ID пользователя
            lang: Язык интерфейса
            force_refresh: Принудительное обновление кеша
            user: Опционально - уже загруженные данные пользователя (для избежания дублирующего запроса)
        """
        db = await get_database()

        # Получаем пользователя (НЕ создаём - создание только в registration flow)
        user_info = await db.get_user_subscription_info(telegram_id, force_refresh=force_refresh)
        if not user_info:
            # Пользователь не найден - возвращаем None
            # Создание пользователя должно происходить ТОЛЬКО после принятия соглашения
            return None

        user = user_info['user']

        user_lang = user.get('lang', lang or 'ru')

        # Получаем права доступа (ЕДИНЫЕ ПРОВЕРКИ)
        user_is_admin = await db.is_moderator(telegram_id)
        has_ar_access = await db.get_user_ar_access(telegram_id)

        # Проверяем, является ли пользователь партнером (по role ИЛИ по partner_payment_split)
        from utils import is_user_partner
        is_partner = is_user_partner(user)

        # Получаем настройку показа кнопки "Партнер Проекта"
        show_partner_button = await db.get_bot_setting('show_partner_button', 'true') == 'true'

        # Строим текст меню
        menu_text = await self._build_menu_text(user, user_info, user_lang, db)

        # Строим клавиатуру с флагом is_partner и show_partner_button
        keyboard = main_menu_keyboard(user_lang, user_is_admin, has_ar_access, user_info, is_partner, show_partner_button=show_partner_button)

        return {
            'text': menu_text,
            'keyboard': keyboard,
            'user_is_admin': user_is_admin,
            'has_ar_access': has_ar_access,
            'is_partner': is_partner,
            'user_info': user_info,
            'lang': user_lang
        }
    
    async def _build_menu_text(self, user: Dict[str, Any], user_info: Dict[str, Any],
                              lang: str, db) -> str:
        """Строит текст главного меню с информацией о пользователе"""

        if not user_info or not user_info.get('subscription'):
            return get_text(Texts.MAIN_MENU, lang)

        subscription = user_info.get('subscription', {})

        # Название подписки
        subscription_name = (
            subscription.get('name_ru', '') if lang == 'ru'
            else subscription.get('name_en', '')
        )

        # Форматируем дату окончания подписки
        expiry_text = await self._format_expiry_date(user_info, subscription, lang, db)

        # Получаем роль пользователя для отображения
        user_role = user.get('role', 'user')

        # Получаем актуальные лимиты (включая кастомные)
        user_limits = await db.get_user_limits(user.get('telegram_id'))

        logger.debug(f"📊 menu_service user_limits: {user_limits}")
        logger.debug(f"📊 menu_service subscription limits: beats={subscription.get('beats_limit')}, loops={subscription.get('loops_limit')}")

        # Get limits from get_user_limits (which includes custom limits)
        beats_limit = user_limits.get('beats_limit', subscription.get('beats_limit', 0))
        loops_limit = user_limits.get('loops_limit', subscription.get('loops_limit', 0))

        logger.debug(f"📊 menu_service final limits: beats={beats_limit}, loops={loops_limit}")

        # Use bits_used/loops_used if available, otherwise calculate from beats_left
        if user_limits:
            if 'bits_used' in user_limits:
                beats_used = user_limits.get('bits_used', 0)
            else:
                beats_left = user_limits.get('beats_left', 0)
                beats_used = beats_limit - beats_left

            if 'loops_used' in user_limits:
                loops_used = user_limits.get('loops_used', 0)
            else:
                loops_left = user_limits.get('loops_left', 0)
                loops_used = loops_limit - loops_left
        else:
            beats_used = 0
            loops_used = 0

        # Формируем блок информации о пользователе
        if lang == 'ru':
            # Добавляем отображение роли только для администраторов
            role_display = ""
            if user_role and user_role in ['moderator', 'admin', 'super_admin']:
                role_icons = {
                    'moderator': '🛡️ Модератор',
                    'admin': '👑 Администратор',
                    'super_admin': '⚡ Супер-администратор'
                }
                role_display = f"\n🔐 Статус: {role_icons.get(user_role, user_role)}"

            beats_display = format_limit_with_used(beats_used, beats_limit)
            loops_display = format_limit_with_used(loops_used, loops_limit)
            user_info_text = f"""👤 Ник: {user.get('nickname', '')}
<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Лимиты:
• Биты: {beats_display}
• Лупы: {loops_display}
<tg-emoji emoji-id="5460995473131185530">💎</tg-emoji> Подписка: {subscription_name}
⏳Статус: {expiry_text}{role_display}"""
        else:
            # Добавляем отображение роли только для администраторов
            role_display = ""
            if user_role and user_role in ['moderator', 'admin', 'super_admin']:
                role_icons = {
                    'moderator': '🛡️ Moderator',
                    'admin': '👑 Administrator',
                    'super_admin': '⚡ Super Administrator'
                }
                role_display = f"\n🔐 Status: {role_icons.get(user_role, user_role)}"

            beats_display = format_limit_with_used(beats_used, beats_limit)
            loops_display = format_limit_with_used(loops_used, loops_limit)
            user_info_text = f"""👤 Nickname: {user.get('nickname', '')}
<tg-emoji emoji-id="5462932554921290978">🎵</tg-emoji> Limits:
• <b>Beats: {beats_display}</b>
• <b>Loops: {loops_display}</b>
<tg-emoji emoji-id="5460995473131185530">💎</tg-emoji> Subscription: {subscription_name}
⏳ Status: {expiry_text}{role_display}"""

        return f"{user_info_text}\n\n{get_text(Texts.MAIN_MENU, lang)}"
    
    async def _format_expiry_date(self, user_info: Dict[str, Any],
                                 subscription: Dict[str, Any], lang: str, db) -> str:
        """Форматирует дату окончания подписки в московском времени"""
        import pytz

        # Проверяем, является ли подписка постоянной
        # Постоянные подписки имеют ID 0 или 1
        if subscription.get('id') in [0, 1]:
            return "♾️"

        if not user_info.get('expiry_date'):
            return "❌ Не активна" if lang == 'ru' else "❌ Not active"

        try:
            # Часовой пояс Москвы
            msk_tz = pytz.timezone('Europe/Moscow')

            # Парсим дату из БД
            expiry_date = datetime.fromisoformat(user_info['expiry_date'])

            # Если дата уже с timezone - конвертируем в МСК
            # Если без timezone - считаем что это UTC и конвертируем в МСК
            if expiry_date.tzinfo is not None:
                expiry_date_msk = expiry_date.astimezone(msk_tz)
            else:
                # Считаем что дата в UTC
                utc_tz = pytz.UTC
                expiry_date_utc = utc_tz.localize(expiry_date)
                expiry_date_msk = expiry_date_utc.astimezone(msk_tz)

            # Текущее время по МСК
            now_msk = datetime.now(msk_tz)

            # Сравниваем и форматируем
            if expiry_date_msk < now_msk:
                return "❌ Истекла" if lang == 'ru' else "❌ Expired"
            else:
                # Форматируем дату в московском времени (без метки МСК)
                return f"{expiry_date_msk.strftime('%d.%m.%Y %H:%M')}"

        except Exception as e:
            print(f"Error formatting expiry date: {e}")
            return "❌ Ошибка" if lang == 'ru' else "❌ Error"
    
    async def show_main_menu(self, target, lang: str = None, is_edit: bool = False):
        """
        Универсальная функция показа главного меню

        Args:
            target: Message или CallbackQuery
            lang: Язык интерфейса
            is_edit: Редактировать существующее сообщение или отправить новое
        """
        telegram_id = target.from_user.id
        menu_data = await self.build_main_menu_data(telegram_id, lang)

        if is_edit and hasattr(target, 'message'):
            # Редактируем существующее сообщение (для callback)
            await self.message_service.safe_edit_message(
                target.message,
                menu_data['text'],
                reply_markup=menu_data['keyboard']
            )
        else:
            # Отправляем новое сообщение с картинкой
            message = target.message if hasattr(target, 'message') else target

            # Используем photo_cache для быстрой отправки
            sent_message = await photo_cache.send_photo(
                message=message,
                file_path=photo_cache.MAIN_MENU_PHOTO,
                caption=menu_data['text'],
                reply_markup=menu_data['keyboard'],
                parse_mode='HTML'
            )

            # Fallback: если не удалось отправить фото, отправляем текст
            if not sent_message:
                await self.message_service.safe_send_message(
                    message,
                    menu_data['text'],
                    reply_markup=menu_data['keyboard']
                )
    
    async def refresh_profile(self, callback: CallbackQuery, state):
        """
        Обновление профиля - главная функция для кнопки "Обновить профиль"
        """
        from aiogram.fsm.context import FSMContext
        
        await callback.answer(
            "🔄 Обновляем профиль..." if callback.from_user.language_code == 'ru' 
            else "🔄 Refreshing profile..."
        )
        await state.clear()
        
        db = await get_database()
        user = await db.get_user(callback.from_user.id)
        
        if not user:
            await callback.message.answer("❌ Пользователь не найден!")
            return
        
        lang = user['lang']
        
        # Убрано сообщение о времени для супер-админа
        
        # Обновляем меню (редактируем существующее сообщение)
        await self.show_main_menu(callback, lang, is_edit=True)
    
    async def _show_msk_time(self, callback: CallbackQuery, lang: str):
        """Показывает текущее время МСК для супер-админов"""
        import pytz
        from datetime import datetime
        
        msk_tz = pytz.timezone('Europe/Moscow')
        current_time_msk = datetime.now(msk_tz)
        time_str = current_time_msk.strftime('%d.%m.%Y %H:%M:%S МСК')
        
        time_message = (
            f"⏰ Текущее время по МСК: {time_str}" if lang == 'ru'
            else f"⏰ Current MSK time: {time_str}"
        )
        
        await callback.bot.send_message(callback.message.chat.id, time_message)


# Глобальный экземпляр сервиса
menu_service = MenuService()
