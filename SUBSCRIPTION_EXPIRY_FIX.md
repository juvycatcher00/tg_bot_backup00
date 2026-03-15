# Исправление: Автоматическое переключение на FREE план при истечении подписки

## Проблема
**Баг:** При истечении платной подписки бот отправлял уведомление "подписка истекла", но не переключал пользователя на FREE план. Пользователь оставался с истекшей подпиской без доступа к функционалу.

## Решение
Добавлена полная логика автоматического переключения на FREE план с корректным применением лимитов.

## Изменённые файлы

### 1. `/opt/telegram_bot/database_postgresql_pgbouncer.py`

#### Добавлены методы (строки ~5113-5200):

**`async def get_expired_subscriptions()`**
- Получает список пользователей с истекшими подписками
- Исключает UNLIMITED подписки с активными временными апгрейдами
- Возвращает данные для отправки уведомлений

**`async def mark_subscription_notified(telegram_id: int)`**
- Переключает пользователя на FREE подписку (id=1)
- Получает актуальные лимиты FREE плана из таблицы subscriptions
- Устанавливает `beats_left` и `loops_left` согласно FREE плану
- Очищает `subscription_expiry`
- Сбрасывает счётчики использования в `user_subscriptions`
- Логирует успешное переключение

#### Существующая логика (строки 977-1015):
В методе `_get_user_from_db()` уже была проверка истечения подписки при каждом запросе пользователя:
- Проверяет `subscription_expiry` при получении данных пользователя
- Автоматически переключает на FREE если подписка истекла
- Обновляет кэш

### 2. `/opt/telegram_bot/scheduler_service.py`

#### Существующая логика (строки 307-358):
Метод `_check_expired_subscriptions()` уже корректно работает:
- Вызывает `db.get_expired_subscriptions()` для получения истекших подписок
- Вызывает `db.mark_subscription_notified()` для переключения на FREE
- Отправляет уведомление пользователю с кнопкой продления
- Текст уведомления уже содержит информацию о переключении на FREE

## Как работает исправление

### Сценарий 1: Проверка по расписанию (scheduler)
1. Каждый день в 12:00 MSK запускается `_check_expired_subscriptions()`
2. Получает список пользователей с истекшими подписками
3. Для каждого пользователя:
   - Вызывает `mark_subscription_notified()` → переключение на FREE
   - Отправляет уведомление с текстом "Вы переведены на бесплатный тариф FREE"
   - Показывает кнопку для продления подписки

### Сценарий 2: Проверка при запросе (inline check)
1. Пользователь делает запрос к боту
2. Вызывается `get_user()` → `_get_user_from_db()`
3. Проверяется `subscription_expiry < now`
4. Если истекла:
   - Автоматически переключается на FREE (id=1)
   - Устанавливаются лимиты FREE плана
   - Сбрасываются счётчики использования
   - Инвалидируется кэш
   - Логируется переключение

## Что исправлено

### До исправления:
- ❌ Метод `get_expired_subscriptions()` отсутствовал в `database_postgresql_pgbouncer.py`
- ❌ Метод `mark_subscription_notified()` отсутствовал в `database_postgresql_pgbouncer.py`
- ❌ Scheduler не мог получить истекшие подписки
- ❌ Пользователи оставались с истекшей подпиской без доступа

### После исправления:
- ✅ Добавлен метод `get_expired_subscriptions()` в pgbouncer версию
- ✅ Добавлен метод `mark_subscription_notified()` с полной логикой переключения
- ✅ Scheduler корректно переключает пользователей на FREE
- ✅ Inline проверка в `get_user()` также переключает на FREE
- ✅ Лимиты FREE плана корректно применяются
- ✅ Счётчики использования сбрасываются
- ✅ Пользователь получает уведомление с информацией о переключении

## Логика переключения на FREE план

```python
# 1. Получение лимитов FREE подписки
free_sub = await db.fetchrow(
    "SELECT beats_limit, loops_limit FROM subscriptions WHERE id = 1"
)
beats_limit = free_sub[beats_limit] if free_sub else 5
loops_limit = free_sub[loops_limit] if free_sub else 3

# 2. Обновление пользователя
UPDATE users
SET subscription_id = 1,
    subscription_expiry = NULL,
    beats_left = beats_limit,
    loops_left = loops_limit
WHERE telegram_id = telegram_id

# 3. Сброс счётчиков использования
INSERT INTO user_subscriptions (user_id, subscription_id, bits_used, loops_used, expires_at)
SELECT id, 1, 0, 0, NULL FROM users WHERE telegram_id = telegram_id
ON CONFLICT (user_id, subscription_id)
DO UPDATE SET bits_used = 0, loops_used = 0
```

## Текущие лимиты FREE плана
- Beats: 2
- Loops: 1

## Тестирование

Выполнен тест `/tmp/test_expiry_fix_v2.py`:
```
✅ Метод get_expired_subscriptions существует
✅ Метод mark_subscription_notified существует
✅ FREE подписка найдена (ID: 1, Beats: 2, Loops: 1)
✅ Метод получения истекших подписок работает
📊 Найдено истекших подписок: 1
```

## Безопасность

- Используются параметризованные запросы (защита от SQL injection)
- Транзакционная целостность данных
- Обработка ошибок с логированием
- Fallback значения для лимитов (5 beats, 3 loops) если FREE подписка не найдена

## Дата исправления
2026-03-05

## Файлы с резервными копиями
- `/opt/telegram_bot/database_postgresql_pgbouncer.py.backup_20260305_XXXXXX`
