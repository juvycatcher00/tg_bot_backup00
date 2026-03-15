#!/usr/bin/env python3
"""
Обработчики пагинации для больших списков
Универсальные обработчики для навигации по страницам
"""

from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
from callback_utils import safe_answer_callback, safe_edit_message_text
from error_handling import callback_error_wrapper, ErrorHandler
from database_init import get_database
from input_validation import InputValidator  # VALIDATION FIX #13
from database_pagination import add_pagination_methods
from pagination_system import pagination_manager
from logger import get_logger

logger = get_logger("pagination_handlers")

router = Router()


# ============================================================================
# ОБРАБОТЧИКИ ПАГИНАЦИИ ПОЛЬЗОВАТЕЛЕЙ
# ============================================================================

@router.callback_query(F.data == "admin_users")
@callback_error_wrapper(context="загрузки списка пользователей")
async def admin_users_list(callback: CallbackQuery):
    """Показать список пользователей с пагинацией"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)

    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return

    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Получаем первую страницу пользователей
    users, total_users, total_pages = await db_with_pagination.get_users_paginated(
        page=1, limit=15
    )

    if not users:
        text = "📋 Список пользователей пуст" if user['lang'] == 'ru' else "📋 Users list is empty"
        text, keyboard = pagination_manager.create_users_pagination(
            [], 1, total_users, user['lang']
        )
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        return

    # Создаем пагинацию
    text, keyboard = pagination_manager.create_users_pagination(
        users, 1, total_users, user['lang']
    )

    await safe_edit_message_text(callback, text, reply_markup=keyboard)
    await safe_answer_callback(callback)


@router.callback_query(F.data.startswith("admin_users_page_"))
@callback_error_wrapper(context="загрузки страницы пользователей")
async def admin_users_page(callback: CallbackQuery):
    """Обработка пагинации списка пользователей"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)

    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return

    # VALIDATION FIX #13: Safe page extraction with validation
    page = InputValidator.extract_page_from_callback(callback.data)
    if page is None:
        await safe_answer_callback(callback, "❌ Invalid page!")
        return

    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    # Получаем пользователей для запрошенной страницы
    users, total_users, total_pages = await db_with_pagination.get_users_paginated(
        page=page, limit=15
    )

    # Создаем пагинацию
    text, keyboard = pagination_manager.create_users_pagination(
        users, page, total_users, user['lang']
    )

    await safe_edit_message_text(callback, text, reply_markup=keyboard)
    await safe_answer_callback(callback)


# ============================================================================
# ОБРАБОТЧИКИ ПАГИНАЦИИ РОЛЕЙ АДМИНОВ
# ============================================================================

@router.callback_query(F.data == "admin_roles")
async def admin_roles_list(callback: CallbackQuery):
    """Показать список ролей админов с пагинацией"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    try:
        # Получаем первую страницу ролей админов
        roles, total_roles, total_pages = await db_with_pagination.get_admin_roles_paginated(
            page=1, limit=10, active_only=True
        )
        
        if not roles:
            text = "📋 Список ролей админов пуст" if user['lang'] == 'ru' else "📋 Admin roles list is empty"
            text, keyboard = pagination_manager.create_admin_roles_pagination(
                [], 1, total_roles, user['lang']
            )
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            await safe_answer_callback(callback)
            return
        
        # Создаем пагинацию
        text, keyboard = pagination_manager.create_admin_roles_pagination(
            roles, 1, total_roles, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_roles_list: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке списка ролей!")


@router.callback_query(F.data.startswith("admin_roles_page_"))
async def admin_roles_page(callback: CallbackQuery):
    """Обработка пагинации списка ролей админов"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    # VALIDATION FIX #13: Safe page extraction with validation
    page = InputValidator.extract_page_from_callback(callback.data)
    if page is None:
        await safe_answer_callback(callback, "❌ Invalid page!")
        return

    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    try:
        # Получаем роли для запрошенной страницы
        roles, total_roles, total_pages = await db_with_pagination.get_admin_roles_paginated(
            page=page, limit=10, active_only=True
        )
        
        # Создаем пагинацию
        text, keyboard = pagination_manager.create_admin_roles_pagination(
            roles, page, total_roles, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_roles_page: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке страницы!")


# ============================================================================
# ОБРАБОТЧИКИ ПАГИНАЦИИ ПРОМОКОДОВ
# ============================================================================

@router.callback_query(F.data == "admin_promocodes")
async def admin_promocodes_list(callback: CallbackQuery):
    """Показать список промокодов с пагинацией"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    try:
        # Получаем первую страницу промокодов
        promocodes, total_promocodes, total_pages = await db_with_pagination.get_promocodes_paginated(
            page=1, limit=12
        )
        
        if not promocodes:
            text = "📋 Список промокодов пуст" if user['lang'] == 'ru' else "📋 Promocodes list is empty"
            text, keyboard = pagination_manager.create_promocodes_pagination(
                [], 1, total_promocodes, user['lang']
            )
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            await safe_answer_callback(callback)
            return
        
        # Создаем пагинацию
        text, keyboard = pagination_manager.create_promocodes_pagination(
            promocodes, 1, total_promocodes, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_promocodes_list: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке списка промокодов!")


@router.callback_query(F.data.startswith("admin_promocodes_page_"))
async def admin_promocodes_page(callback: CallbackQuery):
    """Обработка пагинации списка промокодов"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return

    # VALIDATION FIX #13: Safe page extraction with validation
    page = InputValidator.extract_page_from_callback(callback.data)
    if page is None:
        await safe_answer_callback(callback, "❌ Invalid page!")
        return

    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    try:
        # Получаем промокоды для запрошенной страницы
        promocodes, total_promocodes, total_pages = await db_with_pagination.get_promocodes_paginated(
            page=page, limit=12
        )
        
        # Создаем пагинацию
        text, keyboard = pagination_manager.create_promocodes_pagination(
            promocodes, page, total_promocodes, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_promocodes_page: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке страницы!")


# ============================================================================
# ОБРАБОТЧИКИ ПАГИНАЦИИ АРТИСТОВ
# ============================================================================

@router.callback_query(F.data == "admin_artists")
async def admin_artists_list(callback: CallbackQuery):
    """Показать список артистов с пагинацией"""
    db = await get_database()
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    try:
        # Получаем всех артистов (пока без пагинации в БД)
        artists = await db.get_artists()
        
        if not artists:
            text = "📋 Список артистов пуст" if user['lang'] == 'ru' else "📋 Artists list is empty"
            text, keyboard = pagination_manager.create_artists_pagination(
                [], 1, 0, user['lang']
            )
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            await safe_answer_callback(callback)
            return
        
        # Создаем пагинацию (пока без БД пагинации)
        total_artists = len(artists)
        text, keyboard = pagination_manager.create_artists_pagination(
            artists, 1, total_artists, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_artists_list: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке списка артистов!")


@router.callback_query(F.data.startswith("admin_artists_page_"))
async def admin_artists_page(callback: CallbackQuery):
    """Обработка пагинации списка артистов"""
    db = await get_database()
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return

    # VALIDATION FIX #13: Safe page extraction with validation
    page = InputValidator.extract_page_from_callback(callback.data)
    if page is None:
        await safe_answer_callback(callback, "❌ Invalid page!")
        return

    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    try:
        # Получаем всех артистов (пока без пагинации в БД)
        artists = await db.get_artists()
        
        # Создаем пагинацию (пока без БД пагинации)
        total_artists = len(artists)
        text, keyboard = pagination_manager.create_artists_pagination(
            artists, page, total_artists, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_artists_page: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке страницы!")


# ============================================================================
# ОБРАБОТЧИКИ ПАГИНАЦИИ ПРОДЮСЕРОВ
# ============================================================================

@router.callback_query(F.data == "admin_producers")
async def admin_producers_list(callback: CallbackQuery):
    """Показать список продюсеров с пагинацией"""
    db = await get_database()
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return
    
    try:
        # Получаем всех продюсеров (пока без пагинации в БД)
        producers = await db.get_producers()
        
        if not producers:
            text = "📋 Список продюсеров пуст" if user['lang'] == 'ru' else "📋 Producers list is empty"
            text, keyboard = pagination_manager.create_producers_pagination(
                [], 1, 0, user['lang']
            )
            await safe_edit_message_text(callback, text, reply_markup=keyboard)
            await safe_answer_callback(callback)
            return
        
        # Создаем пагинацию (пока без БД пагинации)
        total_producers = len(producers)
        text, keyboard = pagination_manager.create_producers_pagination(
            producers, 1, total_producers, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_producers_list: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке списка продюсеров!")


@router.callback_query(F.data.startswith("admin_producers_page_"))
async def admin_producers_page(callback: CallbackQuery):
    """Обработка пагинации списка продюсеров"""
    db = await get_database()
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return

    # VALIDATION FIX #13: Safe page extraction with validation
    page = InputValidator.extract_page_from_callback(callback.data)
    if page is None:
        await safe_answer_callback(callback, "❌ Invalid page!")
        return

    user = await db.get_user(callback.from_user.id)
    if not user:
        await safe_answer_callback(callback, "❌ Пользователь не найден!")
        return

    try:
        # Получаем всех продюсеров (пока без пагинации в БД)
        producers = await db.get_producers()
        
        # Создаем пагинацию (пока без БД пагинации)
        total_producers = len(producers)
        text, keyboard = pagination_manager.create_producers_pagination(
            producers, page, total_producers, user['lang']
        )
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в admin_producers_page: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при загрузке страницы!")


# ============================================================================
# УНИВЕРСАЛЬНЫЙ ОБРАБОТЧИК ПАГИНАЦИИ
# ============================================================================

@router.callback_query(F.data.regexp(r"^(.+)_page_(\d+)$"))
async def universal_pagination_handler(callback: CallbackQuery):
    """Универсальный обработчик пагинации для любых списков"""
    
    try:
        # Парсим callback_data
        parts = callback.data.split("_page_")
        if len(parts) != 2:
            await safe_answer_callback(callback, "❌ Invalid pagination data!")
            return
        
        list_type = parts[0]
        page = int(parts[1])
        
        # Проверяем права доступа
        db = await get_database()
        if not await db.is_moderator(callback.from_user.id):
            await safe_answer_callback(callback, "❌ Access denied!")
            return
        
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return
        
        # Обрабатываем различные типы списков
        if list_type == "admin_users":
            await admin_users_page(callback)
        elif list_type == "admin_roles":
            await admin_roles_page(callback)
        elif list_type == "admin_promocodes":
            await admin_promocodes_page(callback)
        elif list_type == "admin_artists":
            await admin_artists_page(callback)
        elif list_type == "admin_producers":
            await admin_producers_page(callback)
        else:
            await safe_answer_callback(callback, "❌ Unknown list type!")
            
    except Exception as e:
        logger.error(f"❌ Ошибка в universal_pagination_handler: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при обработке пагинации!")


# ============================================================================
# ОБРАБОТЧИКИ ПОИСКА И ФИЛЬТРАЦИИ
# ============================================================================

@router.callback_query(F.data.startswith("search_users_"))
async def search_users(callback: CallbackQuery):
    """Поиск пользователей"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    try:
        # Извлекаем поисковый запрос из callback_data
        search_query = callback.data.replace("search_users_", "")
        
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return
        
        # Получаем пользователей с поиском
        users, total_users, total_pages = await db_with_pagination.get_users_paginated(
            page=1, limit=15, search_query=search_query
        )
        
        # Создаем пагинацию
        text, keyboard = pagination_manager.create_users_pagination(
            users, 1, total_users, user['lang']
        )
        
        # Добавляем информацию о поиске
        if search_query:
            search_info = f"\n🔍 Поиск: '{search_query}'" if user['lang'] == 'ru' else f"\n🔍 Search: '{search_query}'"
            text = search_info + "\n\n" + text
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в search_users: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при поиске!")


@router.callback_query(F.data.startswith("filter_users_subscription_"))
async def filter_users_by_subscription(callback: CallbackQuery):
    """Фильтрация пользователей по подписке"""
    db = await get_database()
    db_with_pagination = await add_pagination_methods(db)
    
    if not await db.is_moderator(callback.from_user.id):
        await safe_answer_callback(callback, "❌ Access denied!")
        return
    
    try:
        # Извлекаем ID подписки из callback_data
        subscription_id = int(callback.data.replace("filter_users_subscription_", ""))
        
        user = await db.get_user(callback.from_user.id)
        if not user:
            await safe_answer_callback(callback, "❌ Пользователь не найден!")
            return
        
        # Получаем пользователей с фильтром
        users, total_users, total_pages = await db_with_pagination.get_users_paginated(
            page=1, limit=15, subscription_filter=subscription_id
        )
        
        # Создаем пагинацию
        text, keyboard = pagination_manager.create_users_pagination(
            users, 1, total_users, user['lang']
        )
        
        # Добавляем информацию о фильтре
        filter_info = f"\n📦 Фильтр: Подписка {subscription_id}" if user['lang'] == 'ru' else f"\n📦 Filter: Subscription {subscription_id}"
        text = filter_info + "\n\n" + text
        
        await safe_edit_message_text(callback, text, reply_markup=keyboard)
        await safe_answer_callback(callback)
        
    except Exception as e:
        logger.error(f"❌ Ошибка в filter_users_by_subscription: {e}")
        await safe_answer_callback(callback, "❌ Ошибка при фильтрации!")


# ============================================================================
# ОБРАБОТЧИКИ СБРОСА ФИЛЬТРОВ
# ============================================================================

@router.callback_query(F.data == "reset_users_filters")
async def reset_users_filters(callback: CallbackQuery):
    """Сброс фильтров для списка пользователей"""
    # Перенаправляем на обычный список пользователей
    await admin_users_list(callback)


@router.callback_query(F.data == "reset_promocodes_filters")
async def reset_promocodes_filters(callback: CallbackQuery):
    """Сброс фильтров для списка промокодов"""
    # Перенаправляем на обычный список промокодов
    await admin_promocodes_list(callback)

