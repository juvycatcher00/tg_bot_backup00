# 🖼️ Изображения бота

Эта папка содержит изображения, используемые в боте.

## 📁 Структура

```
pic/
├── main_menu.png       # Картинка главного меню (94KB)
├── artists_prods.png   # Картинка выбора артистов/продюсеров (339KB)
├── settings.png        # Картинка меню настроек (413KB)
└── README.md          # Этот файл
```

## 🎨 Картинки

### main_menu.png
- **Размер:** 94KB
- **Использование:** Отображается в главном меню при команде `/start`
- **Формат:** PNG
- **Код:** `src/handlers/registration_handlers.py` - функция `show_main_menu()`

### artists_prods.png
- **Размер:** 339KB
- **Использование:** Отображается при выборе артистов/продюсеров (кнопка "Send")
- **Формат:** PNG
- **Код:** `src/handlers/user_handlers.py` - функция `send_menu()`

### settings.png
- **Размер:** 413KB
- **Использование:** Отображается в меню настроек (кнопка "Settings")
- **Формат:** PNG
- **Код:** `src/handlers/user_handlers.py` - функция `settings_menu()`

## ➕ Как добавить новую картинку

1. Поместите изображение в эту папку
2. Используйте относительный путь в коде:

```python
import pathlib
from aiogram.types import FSInputFile

# Получаем путь к корню проекта
project_root = pathlib.Path(__file__).parent.parent.parent
image_path = project_root / 'pic' / 'your_image.png'

# Проверяем существование
if image_path.exists():
    photo = FSInputFile(str(image_path))
    await message.answer_photo(
        photo=photo,
        caption="Ваш текст",
        reply_markup=keyboard
    )
```

## 📏 Рекомендации

### Размеры изображений:
- **Фото в сообщениях:** До 10MB (рекомендуется < 1MB для быстрой загрузки)
- **Разрешение:** 1280x720 или меньше для мобильных устройств
- **Формат:** PNG (с прозрачностью) или JPG (для фотографий)

### Оптимизация:
- Используйте инструменты сжатия (TinyPNG, ImageOptim)
- Для иконок используйте PNG с прозрачностью
- Для фото используйте JPG с качеством 80-85%

## 🔧 Troubleshooting

### Картинка не отображается?

1. **Проверьте путь:**
   ```bash
   ls -la pic/main_menu.png
   ```

2. **Проверьте логи:**
   ```bash
   tail -f logs/*.log | grep "Image"
   ```

3. **Проверьте размер файла:**
   - Должен быть < 10MB
   - Рекомендуется < 1MB

4. **Проверьте формат:**
   - PNG, JPG, или WEBP
   - Не поврежден

### Ошибки в логах?

**"Image not found"**
```
Main menu image not found at /path/to/pic/main_menu.png
```
→ Проверьте что файл существует в папке `pic/`

**"Error sending photo"**
```
Error sending photo: ...
```
→ Проверьте размер файла и формат

## 💡 Примеры

### Отправка простого изображения:
```python
from aiogram.types import FSInputFile
import pathlib

project_root = pathlib.Path(__file__).parent.parent.parent
photo = FSInputFile(str(project_root / 'pic' / 'main_menu.png'))
await message.answer_photo(photo=photo)
```

### С подписью и клавиатурой:
```python
await message.answer_photo(
    photo=photo,
    caption="Текст под фото",
    reply_markup=keyboard
)
```

### С обработкой ошибок:
```python
try:
    await message.answer_photo(photo=photo, caption=text)
except Exception as e:
    logger.error(f"Error: {e}")
    # Fallback - отправить текст без фото
    await message.answer(text)
```

## 📚 Документация

- [Aiogram Photo Methods](https://docs.aiogram.dev/en/latest/api/methods/send_photo.html)
- [Telegram Bot API - Photos](https://core.telegram.org/bots/api#sendphoto)

---

**Последнее обновление:** 2025-10-05
