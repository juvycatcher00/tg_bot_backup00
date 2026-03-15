"""
Сервис для кэширования file_id фотографий
Ускоряет отправку картинок, используя file_id вместо повторной загрузки
"""

import os
import logging
from typing import Optional, Dict
from aiogram.types import FSInputFile, Message
from aiogram.exceptions import TelegramBadRequest
from pathlib import Path
from config import config

logger = logging.getLogger(__name__)


class PhotoCacheService:
    """Сервис для кэширования file_id фотографий"""

    def __init__(self):
        # Кэш: {путь_к_файлу: file_id}
        self._cache: Dict[str, str] = {}

        # File ID картинки для мгновенной загрузки (загружается из конфига)
        # None or empty string means load from file
        self.MAIN_MENU_FILE_ID = config.MAIN_MENU_FILE_ID if config.MAIN_MENU_FILE_ID else None

        # Путь к локальному файлу (fallback на случай если file_id станет невалидным)
        self.MAIN_MENU_PHOTO = config.MAIN_MENU_PHOTO_PATH

    def get_file_id(self, file_path: str) -> Optional[str]:
        """
        Получить file_id из кэша

        Args:
            file_path: Путь к файлу

        Returns:
            file_id если есть в кэше, иначе None
        """
        return self._cache.get(file_path)

    def save_file_id(self, file_path: str, file_id: str):
        """
        Сохранить file_id в кэш

        Args:
            file_path: Путь к файлу
            file_id: ID файла в Telegram
        """
        self._cache[file_path] = file_id
        logger.info(f"💾 Saved file_id for {Path(file_path).name}")

    async def send_photo(
        self,
        message: Message,
        file_path: str,
        caption: str = None,
        reply_markup = None,
        parse_mode: str = 'HTML',
        use_direct_file_id: bool = True
    ) -> Optional[Message]:
        """
        Отправить фото с кэшированием file_id

        Args:
            message: Сообщение для ответа
            file_path: Путь к файлу
            caption: Подпись к фото
            reply_markup: Клавиатура
            parse_mode: Режим парсинга текста
            use_direct_file_id: Использовать прямой file_id для мгновенной отправки

        Returns:
            Отправленное сообщение или None в случае ошибки
        """
        try:
            # ОПТИМИЗАЦИЯ: Используем готовый file_id для main_menu (МГНОВЕННО!)
            if use_direct_file_id and file_path == self.MAIN_MENU_PHOTO and self.MAIN_MENU_FILE_ID:
                logger.info(f"⚡ Using direct file_id for instant load")
                try:
                    sent_message = await message.answer_photo(
                        photo=self.MAIN_MENU_FILE_ID,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=parse_mode
                    )
                    return sent_message
                except Exception as e:
                    logger.warning(f"⚠️ Direct file_id failed: {e}, trying cached...")

            # Пробуем использовать кэшированный file_id
            file_id = self.get_file_id(file_path)

            if file_id:
                logger.info(f"🚀 Using cached file_id for {Path(file_path).name}")
                try:
                    sent_message = await message.answer_photo(
                        photo=file_id,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=parse_mode
                    )
                    return sent_message
                except Exception as e:
                    logger.warning(f"⚠️ Cached file_id failed: {e}, reloading...")
                    # Если file_id не работает, удаляем из кэша
                    self._cache.pop(file_path, None)

            # Проверяем существование файла
            if not os.path.exists(file_path):
                logger.error(f"❌ Photo not found: {file_path}")
                return None

            # Загружаем файл впервые или если кэш не сработал
            logger.info(f"📤 Uploading new photo: {Path(file_path).name}")
            photo = FSInputFile(file_path)
            sent_message = await message.answer_photo(
                photo=photo,
                caption=caption,
                reply_markup=reply_markup,
                parse_mode=parse_mode
            )

            # Сохраняем file_id в кэш
            if sent_message.photo:
                # Берем самое большое фото (последнее в массиве)
                new_file_id = sent_message.photo[-1].file_id
                self.save_file_id(file_path, new_file_id)

            return sent_message

        except Exception as e:
            logger.error(f"❌ Error sending photo: {e}")
            return None

    async def edit_photo_message(
        self,
        message: Message,
        caption: str,
        reply_markup = None,
        parse_mode: str = 'HTML'
    ) -> bool:
        """
        Редактировать сообщение с фото (меняет caption и клавиатуру)
        Намного быстрее чем удаление и отправка нового сообщения

        Args:
            message: Сообщение с фото
            caption: Новая подпись
            reply_markup: Клавиатура
            parse_mode: Режим парсинга текста

        Returns:
            True если успешно, False иначе
        """
        try:
            if message.photo:
                # Редактируем caption у фото
                await message.edit_caption(
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode
                )
            else:
                # Если это не фото, редактируем текст
                await message.edit_text(
                    text=caption,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode
                )
            return True
        except TelegramBadRequest as e:
            error_msg = str(e).lower()
            if "message is not modified" in error_msg:
                # Контент не изменился, возвращаем успех
                logger.debug(f"Message not modified (same content)")
                return True
            elif "message to edit not found" in error_msg or "message to delete not found" in error_msg:
                # Сообщение удалено или недоступно
                logger.debug(f"Message not found (already deleted or expired)")
                return False
            else:
                logger.error(f"❌ Telegram error editing photo message: {e}")
                return False
        except Exception as e:
            logger.error(f"❌ Error editing photo message: {e}")
            return False

    async def send_or_edit_photo(
        self,
        callback_or_message,
        file_path: str,
        caption: str,
        reply_markup = None,
        parse_mode: str = 'HTML',
        force_new: bool = False
    ) -> Optional[Message]:
        """
        Умная отправка/редактирование фото сообщения
        - Если callback и сообщение с фото - редактирует caption (быстро!)
        - Если callback и сообщение без фото - удаляет и отправляет новое
        - Если message - отправляет новое

        Args:
            callback_or_message: CallbackQuery или Message
            file_path: Путь к файлу
            caption: Подпись к фото
            reply_markup: Клавиатура
            parse_mode: Режим парсинга текста
            force_new: Принудительно отправить новое сообщение

        Returns:
            Отправленное/отредактированное сообщение или None
        """
        from aiogram.types import CallbackQuery, Message
        from aiogram.exceptions import TelegramBadRequest

        try:
            # Если это callback и можно редактировать
            if isinstance(callback_or_message, CallbackQuery) and not force_new:
                message = callback_or_message.message

                # Если сообщение уже с фото - просто редактируем caption (БЫСТРО!)
                if message.photo:
                    success = await self.edit_photo_message(
                        message=message,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=parse_mode
                    )
                    if success:
                        await callback_or_message.answer()
                        return message

                # Если текстовое сообщение - нужно удалить и отправить новое с фото
                try:
                    await message.delete()
                except Exception:
                    # BARE EXCEPT FIX #8: Message may already be deleted or not accessible
                    pass

                # Создаем временный объект для отправки
                class TempMessage:
                    def __init__(self, bot, chat_id):
                        self.bot = bot
                        self.chat_id = chat_id

                    async def answer_photo(self, photo, caption=None, reply_markup=None, parse_mode=None):
                        return await self.bot.send_photo(
                            chat_id=self.chat_id,
                            photo=photo,
                            caption=caption,
                            reply_markup=reply_markup,
                            parse_mode=parse_mode
                        )

                temp_message = TempMessage(callback_or_message.bot, message.chat.id)
                sent = await self.send_photo(
                    message=temp_message,
                    file_path=file_path,
                    caption=caption,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode
                )
                await callback_or_message.answer()
                return sent

            # Обычная отправка для Message
            else:
                if isinstance(callback_or_message, CallbackQuery):
                    # Если force_new для callback - удаляем старое
                    try:
                        await callback_or_message.message.delete()
                    except Exception:
                        # BARE EXCEPT FIX #8: Message may already be deleted or not accessible
                        pass

                    class TempMessage:
                        def __init__(self, bot, chat_id):
                            self.bot = bot
                            self.chat_id = chat_id

                        async def answer_photo(self, photo, caption=None, reply_markup=None, parse_mode=None):
                            return await self.bot.send_photo(
                                chat_id=self.chat_id,
                                photo=photo,
                                caption=caption,
                                reply_markup=reply_markup,
                                parse_mode=parse_mode
                            )

                    temp_message = TempMessage(callback_or_message.bot, callback_or_message.message.chat.id)
                    return await self.send_photo(
                        message=temp_message,
                        file_path=file_path,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=parse_mode
                    )
                else:
                    # Обычная отправка для Message
                    return await self.send_photo(
                        message=callback_or_message,
                        file_path=file_path,
                        caption=caption,
                        reply_markup=reply_markup,
                        parse_mode=parse_mode
                    )

        except Exception as e:
            logger.error(f"❌ Error in send_or_edit_photo: {e}")
            return None

    def clear_cache(self):
        """Очистить весь кэш"""
        self._cache.clear()
        logger.info("🗑️ Photo cache cleared")

    def remove_from_cache(self, file_path: str):
        """
        Удалить file_id из кэша

        Args:
            file_path: Путь к файлу
        """
        if file_path in self._cache:
            self._cache.pop(file_path)
            logger.info(f"🗑️ Removed from cache: {Path(file_path).name}")


# Глобальный экземпляр сервиса
photo_cache = PhotoCacheService()
