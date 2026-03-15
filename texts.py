from typing import Dict, Any


class Texts:
    """Text constants for the bot in Russian and English"""
    
    # Language selection
    LANGUAGE_SELECTION = {
        'ru': '<tg-emoji emoji-id="5447410659077661506">🌍</tg-emoji> Выберите язык:',
        'en': '<tg-emoji emoji-id="5447410659077661506">🌍</tg-emoji> Choose language:'
    }
    
    # Welcome messages
    WELCOME = {
        'ru': "🎶 A&R помощник для продюсеров\n\nОтправляйте:\n🎵 Биты\n🔁 Лупы\n\n👤 @juvycatcher",
        'en': "🎶 A&R assistant for producers\n\nSubmit:\n🎵 Beats\n🔁 Loops\n\n👤 @juvycatcher"
    }
    
    # Agreement messages
    AGREEMENT = {
        'ru': "Пользовательское Соглашение:\nhttps://telegra.ph/POLZOVATELSKOE-SOGLASHENIE-08-18-7",
        'en': "User Agreement:\nhttps://telegra.ph/USER-AGREEMENT-08-18-12"
    }
    
    AGREEMENT_ACCEPTED = {
        'ru': "✅ Соглашение принято!\n\nТеперь введите ваш никнейм:",
        'en': "✅ Agreement accepted!\n\nNow enter your nickname:"
    }
    
    NICKNAME_ENTERED = {
        'ru': "✅ Никнейм сохранен: {nickname}\n\nНажмите 'Продолжить' для перехода в главное меню:",
        'en': "✅ Nickname saved: {nickname}\n\nClick 'Continue' to go to main menu:"
    }
    
    NICKNAME_TAKEN = {
        'ru': "❌ Этот никнейм уже занят. Пожалуйста, введите другой.",
        'en': "❌ This nickname is already taken. Please enter another one."
    }
    
    NICKNAME_SAVED_SUCCESS = {
        'ru': "✅ Никнейм успешно сохранён.",
        'en': "✅ Nickname saved successfully."
    }
    
    LIMITS_RESET_NOTIFICATION = {
        'ru': "🔄 Ваши лимиты обновлены!\n\n🎵 Биты: {beats_left}\n🔄 Лупы: {loops_left}\n\nПриятного использования!",
        'en': "🔄 Your limits have been refreshed!\n\n🎵 Beats: {beats_left}\n🔄 Loops: {loops_left}\n\nEnjoy using the service!"
    }
    
    SUBSCRIPTION_EXPIRED = {
        'ru': "❌ Ваша подписка истекла!\n\nНажмите кнопку ниже для продления:",
        'en': "❌ Your subscription has expired!\n\nClick the button below to renew:"
    }
    
    # Nickname request
    NICKNAME_REQUEST = {
        'ru': "✏️ Введите никнейм:",
        'en': "✏️ Enter nickname:"
    }
    
    # Registration complete
    REGISTRATION_COMPLETE = {
        'ru': "✅ Регистрация завершена!\n\nНикнейм: {nickname}",
        'en': "✅ Registration complete!\n\nNickname: {nickname}"
    }
    
    # Main menu
    MAIN_MENU = {
        'ru': "",
        'en': ""
    }
    
    # Send type selection
    SEND_TYPE_SELECTION = {
        'ru': "📤 Что отправляете?",
        'en': "📤 What are you sending?"
    }
    
    # Instructions
    BEATS_INSTRUCTION = {
        'ru': "🎵 Формат названия файла:\n\nNAME OF BEAT ***BPM JUVY X (ВАШ НИК)",
        'en': "🎵 File name format:\n\nNAME OF BEAT ***BPM JUVY X (YOUR NICK)"
    }
    
    LOOPS_INSTRUCTION = {
        'ru': "🔄 Формат названия файла:\n\nNAME OF LOOP ***BPM JUVY X (ВАШ НИК)",
        'en': "🔄 File name format:\n\nNAME OF LOOP ***BPM JUVY X (YOUR NICK)"
    }
    
    # File request
    FILE_REQUEST = {
        'ru': "🎧 Отправьте MP3 файл:",
        'en': "🎧 Send MP3 file:"
    }

    # File format guide (shown before upload)
    FILE_FORMAT_GUIDE = {
        'ru': """📝 <b>Формат названия файла:</b>

<code>*название бита* ***bpm @ваш_ник x @второй_ник</code>

<b>Пример:</b>
<code>Midnight Vibes 140bpm @producer123 x @beatmaker</code>

Это помогает нам идентифицировать ваш бит.

<b>ВСЕ БИТЫ ДОЛЖНЫ БЫТЬ БЕЗ ТЭГОВ ‼️</b>""",
        'en': """📝 <b>File naming format:</b>

<code>*name of beat* ***bpm @your_nick x @second_nick</code>

<b>Example:</b>
<code>Midnight Vibes 140bpm @producer123 x @beatmaker</code>

This helps us identify your beat.

<b>ALL BEATS MUST BE TAGLESS ‼️</b>"""
    }

    # File name validation error (strict mode - blocks upload)
    FILE_NAME_INVALID = {
        'ru': """❌ <b>Неверный формат названия!</b>

Твой файл: <code>{filename}</code>

{errors}

<b>Формат:</b>
<code>название BPM @ник</code>
или для коллаба:
<code>название BPM @ник x @ник</code>

<b>Пример:</b>
<code>Midnight Vibes 140 @producer</code>
<code>Dark Trap 128bpm @prod1 x @prod2</code>

Переименуй файл и отправь снова.""",
        'en': """❌ <b>Invalid file name format!</b>

Your file: <code>{filename}</code>

{errors}

<b>Format:</b>
<code>name BPM @nickname</code>
or for collab:
<code>name BPM @nick x @nick</code>

<b>Example:</b>
<code>Midnight Vibes 140 @producer</code>
<code>Dark Trap 128bpm @prod1 x @prod2</code>

Rename the file and send again."""
    }

    # Specific validation error messages
    FILE_NAME_MISSING_BPM = {
        'ru': "• Не указан BPM (например: 140, 140bpm или 140 bpm)",
        'en': "• Missing BPM (e.g.: 140, 140bpm or 140 bpm)"
    }

    FILE_NAME_MISSING_MENTION = {
        'ru': "• Не указан @ник продюсера",
        'en': "• Missing @producer nickname"
    }

    FILE_NAME_MISSING_NAME = {
        'ru': "• Не указано название бита",
        'en': "• Missing beat name"
    }

    # Partner advertisement (FREE subscription only)
    PARTNER_AD = {
        'ru': """<tg-emoji emoji-id="5447410659077661506">💰</tg-emoji> Обменник by Ali - быстро, удобно, надёжно!

Ищете выгодный и простой способ обмена средств?
Обменник by Ali предлагает лучшие условия для ваших финансовых операций!

<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Комиссия всего 15%
<tg-emoji emoji-id="5328150786046175119">✅</tg-emoji> Поддержка популярных сервисов:
• PayPal
• CashApp
• Apple Pay
• Visa/Mastercard/другие карты
• Получение авансов/паблишинга
• YouTube Monetization

❔Почему выбирают нас?
• Быстрые транзакции
• Надёжность и прозрачность операций
• Эксклюзивная возможность — рассрочка для ваших клиентов!

<tg-emoji emoji-id="5330503766699418227">💬</tg-emoji> Напишите прямо сейчас и совершите обмен без лишних хлопот!""",
        'en': """💰 Exchange by Ali — fast, convenient, reliable! 💰

Looking for a profitable and easy way to exchange funds?
Exchange by Ali offers the best conditions for your financial operations!

✅ Commission only 15%
✅ Support for popular services:
• PayPal
• CashApp
• Apple Pay
• Visa/Mastercard/other cards
• Receiving advances/publishing
• YouTube Monetization

🚀 Why choose us?
• Fast transactions
• Reliability and transparency
• Exclusive opportunity — installment plans for your clients!

💬 Write now and make an exchange without any hassle!"""
    }

    # Artist/Producer selection
    ARTIST_SELECTION = {
        'ru': "🎤 Выберите артиста:",
        'en': "🎤 Choose artist:"
    }
    
    PRODUCER_SELECTION = {
        'ru': "🎛️ Выберите продюсера:",
        'en': "🎛️ Choose producer:"
    }
    
    # File sent confirmation
    FILE_SENT = {
        'ru': "✅ Файл отправлен!\n\n📊 Лимиты:\n🎵 Биты: {beats_left}/{beats_total}\n🔄 Лупы: {loops_left}/{loops_total}",
        'en': "✅ File sent!\n\n📊 Limits:\n🎵 Beats: {beats_left}/{beats_total}\n🔄 Loops: {loops_left}/{loops_total}"
    }
    
    # Limits exceeded
    LIMITS_EXCEEDED = {
        'ru': "❌ Лимит исчерпан!\n\n💡 Купите подписку для отправки файлов.",
        'en': "❌ Limit exceeded!\n\n💡 Buy subscription to send files."
    }
    
    # Subscriptions
    SUBSCRIPTIONS_MENU = {
        'ru': "💎 Подписки\n\n💡 Выберите тариф:",
        'en': "💎 Subscriptions\n\n💡 Choose plan:"
    }
    
    SUBSCRIPTION_INFO = {
        'ru': "💎 {name}\n\n⭐ Стоимость: {price_xtr} XTR\n📊 Биты: {beats_limit}\n📊 Лупы: {loops_limit}\n\n📝 {description}",
        'en': "💎 {name}\n\n💰 Price: ${price_en}\n⭐️ Star Price: {price_xtr} XTR\n📊 Beats: {beats_limit}\n📊 Loops: {loops_limit}\n\n📝 {description}"
    }
    
    # Payment
    PAYMENT_REQUISITES_RU = {
        'ru': "💳 Реквизиты для оплаты:\n\n🏦 Банк: {bank_name}\n\n💳 Номер карты:\n<code>{card_number}</code>\n\n👤 Получатель: {cardholder_name}\n💰 Сумма: {amount}\n\nНажмите 'Подтвердить оплату' после оплаты",
        'en': "💳 Payment details:\n\n🏦 Bank: {bank_name}\n\n💳 Card number:\n<code>{card_number}</code>\n\n👤 Recipient: {cardholder_name}\n💰 Amount: {amount}\n\nClick 'Confirm payment' after payment"
    }
    
    PAYMENT_REQUISITES_ENG = {
        'ru': "💳 Детали оплаты:\n\n📧 PayPal: <code>{paypal_email}</code>\n🔗 Stripe: <code>{stripe_link}</code>\n💰 CashApp: <code>{cashapp_username}</code>\n🍎 Apple Pay: <code>{apple_pay_info}</code>\n\n💰 Сумма: {amount}\n\n💡 Нажмите на реквизит для копирования\nНажмите 'Подтвердить оплату' после оплаты",
        'en': "💳 Payment details:\n\n📧 PayPal: <code>{paypal_email}</code>\n🔗 Stripe: <code>{stripe_link}</code>\n💰 CashApp: <code>{cashapp_username}</code>\n🍎 Apple Pay: <code>{apple_pay_info}</code>\n\n💰 Amount: {amount}\n\n💡 Tap on requisites to copy\nClick 'Confirm payment' after payment"
    }
    
    PAYMENT_SCREENSHOT_REQUEST = {
        'ru': "📸 Отправьте скриншот оплаты:",
        'en': "📸 Send payment screenshot:"
    }
    
    PAYMENT_SCREENSHOT_SENT = {
        'ru': "✅ Скриншот отправлен!\n\nОжидайте подтверждения от администратора.",
        'en': "✅ Screenshot sent!\n\nWait for admin confirmation."
    }
    
    # Settings
    SETTINGS_MENU = {
        'ru': "⚙️ Настройки\n\n💡 Выберите действие:",
        'en': "⚙️ Settings\n\n💡 Choose action:"
    }
    
    LANGUAGE_CHANGED = {
        'ru': "🌍 Язык изменен на русский",
        'en': "🌍 Language changed to English"
    }
    
    # Admin panel
    ADMIN_PANEL = {
        'ru': "🔐 Панель администратора\n\nВыберите раздел:",
        'en': "🔐 Admin Panel\n\nChoose section:"
    }
    
    # Admin users list
    ADMIN_USERS_LIST = {
        'ru': "👥 Список пользователей\n\nВсего пользователей: {total}\nСтраница: {page}",
        'en': "👥 Users List\n\nTotal users: {total}\nPage: {page}"
    }
    
    # Admin role management
    ADMIN_ROLE_MANAGEMENT = {
        'ru': "👥 Управление администраторами\n\nВыберите действие:",
        'en': "👥 Admin Management\n\nChoose action:"
    }
    
    ADD_ADMIN = {
        'ru': "➕ Добавить администратора",
        'en': "➕ Add Administrator"
    }
    
    REMOVE_ADMIN = {
        'ru': "➖ Удалить администратора",
        'en': "➖ Remove Administrator"
    }
    
    LIST_ADMINS = {
        'ru': "📋 Список администраторов",
        'en': "📋 List of Administrators"
    }
    
    SELECT_ADMIN_ROLE = {
        'ru': "🎭 Выберите роль:",
        'en': "🎭 Choose role:"
    }
    
    MODERATOR_ROLE = {
        'ru': "🛡️ Модератор",
        'en': "🛡️ Moderator"
    }
    
    ADMIN_ROLE = {
        'ru': "👑 Администратор",
        'en': "👑 Administrator"
    }
    
    SUPER_ADMIN_ROLE = {
        'ru': "⚡ Супер-администратор",
        'en': "⚡ Super Administrator"
    }
    
    ENTER_TELEGRAM_ID = {
        'ru': "📱 Введите Telegram ID пользователя:",
        'en': "📱 Enter user's Telegram ID:"
    }
    
    ENTER_USERNAME = {
        'ru': "👤 Введите username пользователя (без @):",
        'en': "👤 Enter user's username (without @):"
    }
    
    ENTER_NICKNAME = {
        'ru': "🏷️ Введите никнейм пользователя:",
        'en': "🏷️ Enter user's nickname:"
    }
    
    ADMIN_ADDED_SUCCESS = {
        'ru': "✅ Администратор успешно добавлен!\n\n👤 Пользователь: {user_info}\n🎭 Роль: {role}",
        'en': "✅ Administrator added successfully!\n\n👤 User: {user_info}\n🎭 Role: {role}"
    }
    
    ADMIN_REMOVED_SUCCESS = {
        'ru': "✅ Администратор успешно удален!\n\n👤 Пользователь: {user_info}",
        'en': "✅ Administrator removed successfully!\n\n👤 User: {user_info}"
    }
    
    ADMIN_NOT_FOUND = {
        'ru': "❌ Администратор не найден!",
        'en': "❌ Administrator not found!"
    }
    
    INSUFFICIENT_PERMISSIONS = {
        'ru': "❌ Недостаточно прав для выполнения этого действия!",
        'en': "❌ Insufficient permissions to perform this action!"
    }
    
    ADMIN_LIST_HEADER = {
        'ru': "👥 Список администраторов:\n\n",
        'en': "👥 List of Administrators:\n\n"
    }
    
    ADMIN_LIST_ITEM = {
        'ru': "👤 {nickname} (@{username})\n🎭 Роль: {role}\n📅 Добавлен: {added_at}\n➕ Кем: {added_by}\n\n",
        'en': "👤 {nickname} (@{username})\n🎭 Role: {role}\n📅 Added: {added_at}\n➕ By: {added_by}\n\n"
    }
    
    NO_ADMINS = {
        'ru': "📭 Администраторы не найдены.",
        'en': "📭 No administrators found."
    }
    
    ACCESS_DENIED = {
        'ru': "❌ Доступ запрещен! У вас недостаточно прав для просмотра этого раздела.",
        'en': "❌ Access denied! You don't have sufficient permissions to view this section."
    }
    
    # Errors
    ERROR_INVALID_FILE = {
        'ru': "❌ Неверный формат файла!\n\n💡 Отправьте MP3 файл.",
        'en': "❌ Invalid file format!\n\n💡 Send MP3 file."
    }

    ERROR_ONLY_MP3 = {
        'ru': "❌ Отправить можно только .mp3 файл(ы)",
        'en': "❌ Only .mp3 file(s) can be sent"
    }

    ERROR_GENERIC = {
        'ru': "❌ Произошла ошибка.\n\n💡 Попробуйте еще раз.",
        'en': "❌ An error occurred.\n\n💡 Please try again."
    }
    
    # Promocode messages
    PROMOCODE_ENTER = {
        'ru': "🎟️ Введите промокод:",
        'en': "🎟️ Enter promocode:"
    }
    
    PROMOCODE_APPLIED = {
        'ru': "✅ Промокод применен!\n\n💰 Скидка: {discount}%\n💵 Было: {original_price}\n💵 Стало: {discounted_price}",
        'en': "✅ Promocode applied!\n\n💰 Discount: {discount}%\n💵 Was: {original_price}\n💵 Now: {discounted_price}"
    }
    
    PROMOCODE_INVALID = {
        'ru': "❌ Неверный промокод!",
        'en': "❌ Invalid promocode!"
    }
    
    PROMOCODE_EXPIRED = {
        'ru': "❌ Промокод истек!",
        'en': "❌ Promocode expired!"
    }
    
    PROMOCODE_USED_UP = {
        'ru': "❌ Промокод исчерпан!",
        'en': "❌ Promocode used up!"
    }
    
    # Stars payment
    STARS_PAYMENT_INFO = {
        'ru': "⭐ Оплата звездами\n\n💰 Стоимость: {price} XTR\n\nНажмите 'Оплатить Звёздами' для создания инвойса",
        'en': "⭐ Pay with Stars\n\n💰 Price: {price} XTR\n\nClick 'Pay with Stars' to create invoice"
    }
    
    STARS_INVOICE_CREATED = {
        'ru': "✅ Инвойс создан!\n\n💰 Сумма: {amount} XTR\n\nОплатите через Telegram",
        'en': "✅ Invoice created!\n\n💰 Amount: {amount} XTR\n\nPay through Telegram"
    }
    
    # Subscription renewal
    SUBSCRIPTION_RENEWAL = {
        'ru': "🔄 Продление подписки\n\n💎 {name}\n⭐ Стоимость: {price_xtr} XTR\n\nВыберите способ оплаты:",
        'en': "🔄 Subscription Renewal\n\n💎 {name}\n💰 Price: ${price_en}\n⭐️ Star Price: {price_xtr} XTR\n\nChoose payment method:"
    }
    
    # Downgrade confirmation
    DOWNGRADE_CONFIRMATION = {
        'ru': "⬇️ Подтверждение понижения\n\n💎 Текущая подписка: {current_name}\n💎 Новая подписка: {new_name}\n\n⚠️ Это действие нельзя отменить!",
        'en': "⬇️ Downgrade Confirmation\n\n💎 Current subscription: {current_name}\n💎 New subscription: {new_name}\n\n⚠️ This action cannot be undone!"
    }
    
    # Content management
    CONTENT_MANAGEMENT = {
        'ru': "🎵 Управление контентом\n\nВыберите действие:",
        'en': "🎵 Content Management\n\nChoose action:"
    }
    
    # Limits management
    LIMITS_MANAGEMENT = {
        'ru': "📊 Управление лимитами\n\nВыберите действие:",
        'en': "📊 Limits Management\n\nChoose action:"
    }
    
    # Promocode management
    PROMOCODE_MANAGEMENT = {
        'ru': "🎟️ Управление промокодами\n\nВыберите действие:",
        'en': "🎟️ Promocode Management\n\nChoose action:"
    }
    
    # User management
    USER_MANAGEMENT = {
        'ru': "👥 Управление пользователями\n\nВыберите действие:",
        'en': "👥 User Management\n\nChoose action:"
    }


# Button texts
class Buttons:
    """Button text constants"""
    
    # Language buttons
    LANGUAGE_RU = "🇷🇺 Русский"
    LANGUAGE_EN = "🇺🇸 English"
    
    # Agreement buttons
    ACCEPT_AGREEMENT = {
        'ru': "Принять",
        'en': "Accept"
    }
    
    # Main menu buttons
    SEND = {
        'ru': "📤 Отправить",
        'en': "📤 Send"
    }

    MY_SUBMISSIONS = {
        'ru': "📋 Мои отправки",
        'en': "📋 My submissions"
    }

    SUBSCRIPTIONS = {
        'ru': "💎 Подписки",
        'en': "💎 Subscriptions"
    }
    
    SETTINGS = {
        'ru': "⚙️ Настройки",
        'en': "⚙️ Settings"
    }
    
    # A&R button
    AR = {
        'ru': "🎧 A&R канал",
        'en': "🎧 A&R channel"
    }
    
    FAQ = {
        'ru': "📚 FAQ",
        'en': "📚 FAQ"
    }

    PARTNER = {
        'ru': "🤝 Партнер Проекта",
        'en': "🤝 Project Partner"
    }

    RATING = {
        'ru': "📊 Рейтинг",
        'en': "📊 Rating"
    }

    ARTISTS_RATING = {
        'ru': "🎤 Артисты",
        'en': "🎤 Artists"
    }

    PRODUCERS_RATING = {
        'ru': "🎹 Продюсеры",
        'en': "🎹 Producers"
    }

    # Send type buttons
    BEATS = {
        'ru': "🎵 Биты",
        'en': "🎵 Beats"
    }
    
    LOOPS = {
        'ru': "🔄 Лупы",
        'en': "🔄 Loops"
    }
    
    # Navigation buttons
    OK = {
        'ru': "✅ ОК",
        'en': "✅ OK"
    }
    
    BACK = {
        'ru': "⬅️ Назад",
        'en': "⬅️ Back"
    }
    
    CONTINUE = {
        'ru': "➡️ Продолжить",
        'en': "➡️ Continue"
    }
    
    CANCEL = {
        'ru': "❌ Отмена",
        'en': "❌ Cancel"
    }
    
    YES = {
        'ru': "✅ Да",
        'en': "✅ Yes"
    }
    
    NO = {
        'ru': "❌ Нет",
        'en': "❌ No"
    }
    
    REFRESH_PROFILE = {
        'ru': "🔄 Обновить профиль",
        'en': "🔄 Refresh Profile"
    }
    
    SEND_MORE = {
        'ru': "📤 Отправить ещё",
        'en': "📤 Send more"
    }
    
    BACK_TO_MENU = {
        'ru': "🏠 Назад к меню",
        'en': "🏠 Back to menu"
    }
    
    # Payment buttons
    PAY_WITH_STARS = {
        'ru': "⭐ Оплатить Звёздами",
        'en': "⭐ Pay with Stars"
    }
    
    PAY_WITH_CARD = {
        'ru': "💳 Оплатить картой",
        'en': "💳 Pay with Card"
    }

    PAY_WITH_CRYPTO = {
        'ru': "₿ Оплатить Криптовалютой",
        'en': "₿ Pay with Crypto"
    }

    PAY_WITH_AAIO = {
        'ru': "💳 Оплата Картой / СБП",
        'en': "💳 Pay with Card"
    }

    SHOW_PAYMENT_DETAILS = {
        'ru': "💳 Показать реквизиты",
        'en': "💳 Show Payment Details"
    }
    
    CONFIRM_PAYMENT = {
        'ru': "✅ Подтвердить оплату",
        'en': "✅ Confirm Payment"
    }
    
    # Promocode buttons
    ENTER_PROMOCODE = {
        'ru': "🎟️ Ввести промокод",
        'en': "🎟️ Enter Promocode"
    }
    
    CANCEL_PROMOCODE = {
        'ru': "❌ Отменить промокод",
        'en': "❌ Cancel Promocode"
    }
    
    # Settings buttons
    CHANGE_LANGUAGE = {
        'ru': "🌍 Сменить язык",
        'en': "🌍 Change language"
    }
    
    SUPPORT = {
        'ru': "🆘 Поддержка",
        'en': "🆘 Support"
    }
    
    VIEW_AGREEMENT = {
        'ru': "📋 Соглашение",
        'en': "📋 Agreement"
    }

    COMMUNITY = {
        'ru': "👥 Сообщество",
        'en': "👥 Community"
    }

    REFERRAL_PROGRAM = {
        'ru': "🎁 Реферальная программа",
        'en': "🎁 Referral program"
    }

    # Admin buttons
    ADMIN_PANEL = {
        'ru': "👨‍💼 Админ-панель",
        'en': "👨‍💼 Admin Panel"
    }
    
    # Subscription buttons
    RENEW_SUBSCRIPTION = {
        'ru': "🔄 Продлить подписку",
        'en': "🔄 Renew Subscription"
    }
    
    # Downgrade buttons
    CONFIRM_DOWNGRADE = {
        'ru': "✅ Подтвердить понижение",
        'en': "✅ Confirm Downgrade"
    }
    
    # Content buttons
    UPLOAD_CONTENT = {
        'ru': "📤 Загрузить контент",
        'en': "📤 Upload Content"
    }
    
    MANAGE_CONTENT = {
        'ru': "🎵 Управление контентом",
        'en': "🎵 Content Management"
    }
    
    # Limits buttons
    RESET_LIMITS = {
        'ru': "🔄 Сбросить лимиты",
        'en': "🔄 Reset Limits"
    }
    
    ADD_LIMITS = {
        'ru': "➕ Добавить лимиты",
        'en': "➕ Add Limits"
    }
    
    # Promocode buttons
    CREATE_PROMOCODE = {
        'ru': "➕ Создать промокод",
        'en': "➕ Create Promocode"
    }
    
    QUICK_PROMOCODE = {
        'ru': "⚡ Быстрый промокод",
        'en': "⚡ Quick Promocode"
    }
    
    LIST_PROMOCODES = {
        'ru': "📋 Список промокодов",
        'en': "📋 Promocodes List"
    }
    
    EDIT_PROMOCODES = {
        'ru': "📝 Редактировать промокоды",
        'en': "📝 Edit Promocodes"
    }
    
    DELETE_PROMOCODE = {
        'ru': "🗑️ Удалить промокод",
        'en': "🗑️ Delete Promocode"
    }
    
    # User management buttons
    USER_MANAGEMENT = {
        'ru': "👥 Пользователи",
        'en': "👥 Users"
    }

    MODERATION = {
        'ru': "📋 Модерация",
        'en': "📋 Moderation"
    }

    LIMITS_MANAGEMENT = {
        'ru': "📊 Лимиты",
        'en': "📊 Limits"
    }
    
    PROMOCODE_MANAGEMENT = {
        'ru': "🎟 Промокоды",
        'en': "🎟 Promocodes"
    }
    
    ADMIN_ROLE_MANAGEMENT = {
        'ru': "👥 Управление администраторами",
        'en': "👥 Admin Management"
    }
    
    ASSIGN_SUBSCRIPTION = {
        'ru': "➕ Назначить подписку",
        'en': "➕ Assign Subscription"
    }
    
    EDIT_SUBSCRIPTIONS = {
        'ru': "📝 Редактировать подписки",
        'en': "📝 Edit Subscriptions"
    }
    
    EDIT_LIMITS = {
        'ru': "🔢 Редактировать лимиты",
        'en': "🔢 Edit Limits"
    }
    
    # Role buttons
    MODERATOR = {
        'ru': "🛡️ Модератор",
        'en': "🛡️ Moderator"
    }
    
    ADMINISTRATOR = {
        'ru': "👑 Администратор",
        'en': "👑 Administrator"
    }
    
    SUPER_ADMINISTRATOR = {
        'ru': "⚡ Супер-администратор",
        'en': "⚡ Super Administrator"
    }
    
    # Action buttons
    ADD = {
        'ru': "➕ Добавить",
        'en': "➕ Add"
    }
    
    ADD_ADMIN = {
        'ru': "➕ Добавить администратора",
        'en': "➕ Add Administrator"
    }
    
    REMOVE_ADMIN = {
        'ru': "➖ Удалить администратора",
        'en': "➖ Remove Administrator"
    }
    
    LIST_ADMINS = {
        'ru': "📋 Список администраторов",
        'en': "📋 List of Administrators"
    }
    
    REMOVE = {
        'ru': "➖ Удалить",
        'en': "➖ Remove"
    }
    
    EDIT = {
        'ru': "📝 Редактировать",
        'en': "📝 Edit"
    }
    
    DELETE = {
        'ru': "🗑️ Удалить",
        'en': "🗑️ Delete"
    }
    
    LIST = {
        'ru': "📋 Список",
        'en': "📋 List"
    }
    
    PROMOTE = {
        'ru': "⬆️ Повысить",
        'en': "⬆️ Promote"
    }
    
    DEMOTE = {
        'ru': "⬇️ Понизить",
        'en': "⬇️ Demote"
    }
    
    # Search buttons
    BY_TELEGRAM_ID = {
        'ru': "📱 По Telegram ID",
        'en': "📱 By Telegram ID"
    }
    
    BY_USERNAME = {
        'ru': "👤 По username",
        'en': "👤 By username"
    }
    
    BY_NICKNAME = {
        'ru': "🏷️ По никнейму",
        'en': "🏷️ By nickname"
    }
    
    # Main menu
    MAIN_MENU = {
        'ru': "🏠 Главное меню",
        'en': "🏠 Main Menu"
    }
    
    # Back buttons
    BACK_TO_ADMIN = {
        'ru': "⬅️ К админ-панели",
        'en': "⬅️ Back to Admin"
    }
    
    BACK_TO_LIST = {
        'ru': "⬅️ К списку администраторов",
        'en': "⬅️ Back to Admin List"
    }
    
    BACK_TO_SELECTION = {
        'ru': "⬅️ К выбору",
        'en': "⬅️ Back to Selection"
    }


def get_text(text_dict: Dict[str, str], lang: str) -> str:
    """Get text by language"""
    return text_dict.get(lang, text_dict.get('ru', ''))


def format_text(text_dict: Dict[str, str], lang: str, **kwargs) -> str:
    """Get and format text by language"""
    text = get_text(text_dict, lang)
    if kwargs:
        text = text.format(**kwargs)
    return text

    # ========== SELFWORK PAYMENT TEXTS ==========

    PAY_WITH_CARD = {
        'ru': '💳 Оплата Картой',
        'en': '💳 Pay with Card'
    }

    PROCEED_TO_PAYMENT = {
        'ru': '💳 Перейти к оплате',
        'en': '💳 Proceed to Payment'
    }

    ENTER_PROMOCODE_CARD = {
        'ru': '🎟️ Ввести промокод',
        'en': '🎟️ Enter Promocode'
    }

    CANCEL_PROMOCODE_CARD = {
        'ru': '❌ Отменить промокод',
        'en': '❌ Cancel Promocode'
    }

    CONFIRM_CARD_PAYMENT = {
        'ru': '💳 Оплатить картой',
        'en': '💳 Pay with Card'
    }

    CHECK_PAYMENT_STATUS = {
        'ru': '🔄 Проверить статус',
        'en': '🔄 Check Status'
    }



# ========== SELFWORK PAYMENT MESSAGES ==========

class CardPaymentMessages:
    """Messages for Selfwork.ru card payment"""

    CARD_PAYMENT_INFO = {
        'ru': (
            "💳 <b>Оплата картой через Selfwork.ru</b>\n\n"
            "📊 <b>Подписка:</b> {subscription_name}\n"
            "💰 <b>Стоимость:</b> {price} ₽\n"
            "{discount_info}"
            "💸 <b>К оплате:</b> <b>{final_price} ₽</b>\n\n"
            "ℹ️ После нажатия кнопки \"Оплатить\" вы будете "
            "перенаправлены на безопасную страницу оплаты.\n\n"
            "🔒 Все платежи защищены и обрабатываются через "
            "сервис Selfwork.ru"
        ),
        'en': (
            "💳 <b>Card Payment via Selfwork.ru</b>\n\n"
            "📊 <b>Subscription:</b> {subscription_name}\n"
            "💰 <b>Price:</b> {price} ₽\n"
            "{discount_info}"
            "💸 <b>Total:</b> <b>{final_price} ₽</b>\n\n"
            "ℹ️ After clicking \"Pay\" button you will be "
            "redirected to secure payment page.\n\n"
            "🔒 All payments are secure and processed via "
            "Selfwork.ru service"
        )
    }

    PAYMENT_LINK_SENT = {
        'ru': (
            "✅ <b>Ссылка на оплату создана!</b>\n\n"
            "Нажмите на кнопку ниже для перехода к оплате.\n\n"
            "⏰ Ссылка действительна <b>30 минут</b>.\n\n"
            "После успешной оплаты подписка активируется "
            "<b>автоматически</b> и вы получите уведомление."
        ),
        'en': (
            "✅ <b>Payment link created!</b>\n\n"
            "Click the button below to proceed with payment.\n\n"
            "⏰ Link is valid for <b>30 minutes</b>.\n\n"
            "Your subscription will be activated <b>automatically</b> "
            "after successful payment and you will receive a notification."
        )
    }

    PAYMENT_PROCESSING = {
        'ru': "⏳ Создаем платеж, пожалуйста подождите...",
        'en': "⏳ Creating payment, please wait..."
    }

    PAYMENT_ERROR = {
        'ru': (
            "❌ <b>Ошибка создания платежа</b>\n\n"
            "Не удалось создать платеж. Возможные причины:\n"
            "• Временные проблемы с сервисом оплаты\n"
            "• Проблемы с интернет-соединением\n\n"
            "Пожалуйста, попробуйте позже или выберите другой метод оплаты."
        ),
        'en': (
            "❌ <b>Payment creation error</b>\n\n"
            "Failed to create payment. Possible reasons:\n"
            "• Temporary payment service issues\n"
            "• Internet connection problems\n\n"
            "Please try again later or choose another payment method."
        )
    }

    PAYMENT_SUCCESS_NOTIFICATION = {
        'ru': (
            "✅ <b>Подписка успешно активирована!</b>\n\n"
            "План: {subscription_name}\n"
            "Период: до {expires_at}\n"
            "Оплачено: {amount} ₽\n\n"
            "🎉 Спасибо за оплату!"
        ),
        'en': (
            "✅ <b>Subscription activated successfully!</b>\n\n"
            "Plan: {subscription_name}\n"
            "Period: until {expires_at}\n"
            "Paid: {amount} ₽\n\n"
            "🎉 Thank you for your payment!"
        )
    }

    PAYMENT_FAILED_NOTIFICATION = {
        'ru': (
            "❌ <b>Оплата не прошла</b>\n\n"
            "К сожалению, платеж не был завершен успешно.\n\n"
            "Возможные причины:\n"
            "• Недостаточно средств на карте\n"
            "• Карта заблокирована банком\n"
            "• Платеж отклонен банком\n\n"
            "Вы можете попробовать еще раз или выбрать другой метод оплаты."
        ),
        'en': (
            "❌ <b>Payment failed</b>\n\n"
            "Unfortunately, the payment was not completed successfully.\n\n"
            "Possible reasons:\n"
            "• Insufficient funds on card\n"
            "• Card blocked by bank\n"
            "• Payment declined by bank\n\n"
            "You can try again or choose another payment method."
        )
    }

    CHECKING_PAYMENT_STATUS = {
        'ru': "🔄 Проверяем статус платежа...",
        'en': "🔄 Checking payment status..."
    }

    PAYMENT_PENDING = {
        'ru': (
            "⏳ <b>Платеж в обработке</b>\n\n"
            "Ваш платеж все еще обрабатывается.\n"
            "Пожалуйста, подождите несколько минут и проверьте снова."
        ),
        'en': (
            "⏳ <b>Payment pending</b>\n\n"
            "Your payment is still being processed.\n"
            "Please wait a few minutes and check again."
        )
    }


# ========== CRYPTOCLOUD PAYMENT MESSAGES ==========

class CryptoPaymentMessages:
    """Messages for CryptoCloud crypto payment"""

    CRYPTO_PAYMENT_INFO = {
        'ru': (
            "₿ <b>Оплата криптовалютой</b>\n\n"
            "Вы выбрали оплату через криптовалюту.\n"
            "Доступные валюты: BTC, ETH, USDT, LTC и другие.\n\n"
            "После нажатия кнопки вы получите ссылку для оплаты."
        ),
        'en': (
            "₿ <b>Crypto Payment</b>\n\n"
            "You have selected cryptocurrency payment.\n"
            "Available currencies: BTC, ETH, USDT, LTC and others.\n\n"
            "After clicking the button you will receive a payment link."
        )
    }

    CREATING_CRYPTO_INVOICE = {
        'ru': "⏳ Создаем счет для оплаты криптовалютой...",
        'en': "⏳ Creating crypto invoice..."
    }

    CRYPTO_INVOICE_CREATED = {
        'ru': (
            "₿ <b>Счет создан!</b>\n\n"
            "Подписка: <b>{subscription_name}</b>\n"
            "Сумма: <b>{amount} {currency}</b>\n\n"
            "Нажмите кнопку ниже чтобы перейти к оплате.\n"
            "Счет действителен 30 минут."
        ),
        'en': (
            "₿ <b>Invoice created!</b>\n\n"
            "Subscription: <b>{subscription_name}</b>\n"
            "Amount: <b>{amount} {currency}</b>\n\n"
            "Click the button below to proceed to payment.\n"
            "Invoice is valid for 30 minutes."
        )
    }

    CRYPTO_PAYMENT_ERROR = {
        'ru': (
            "❌ <b>Ошибка создания счета</b>\n\n"
            "Не удалось создать счет для оплаты криптовалютой.\n"
            "Попробуйте позже или выберите другой метод оплаты."
        ),
        'en': (
            "❌ <b>Invoice creation error</b>\n\n"
            "Failed to create crypto invoice.\n"
            "Please try again later or choose another payment method."
        )
    }

    PAYMENT_SUCCESS_NOTIFICATION = {
        'ru': (
            "✅ <b>Криптоплатеж получен!</b>\n\n"
            "Подписка: {subscription_name}\n"
            "Период: до {expires_at}\n"
            "Оплачено: {amount} ₽\n\n"
            "🎉 Спасибо за оплату криптовалютой!"
        ),
        'en': (
            "✅ <b>Crypto payment received!</b>\n\n"
            "Subscription: {subscription_name}\n"
            "Period: until {expires_at}\n"
            "Paid: {amount}\n\n"
            "🎉 Thank you for your crypto payment!"
        )
    }

    PAYMENT_FAILED_NOTIFICATION = {
        'ru': (
            "❌ <b>Криптоплатеж не прошел</b>\n\n"
            "К сожалению, платеж не был получен.\n"
            "Вы можете попробовать еще раз или выбрать другой метод оплаты."
        ),
        'en': (
            "❌ <b>Crypto payment failed</b>\n\n"
            "Unfortunately, the payment was not received.\n"
            "You can try again or choose another payment method."
        )
    }

    PAY_CRYPTO_BUTTON = {
        'ru': "₿ Перейти к оплате",
        'en': "₿ Proceed to Payment"
    }
