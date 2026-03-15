"""
Bot Settings - Username, Name, Version
Настройки бота - имя пользователя, название, версия
"""

import os
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# ========== BOT IDENTITY ==========
BOT_USERNAME = os.getenv('BOT_USERNAME', 'jc_anr_bot')  # Без @
BOT_NAME = "A&R Bot"
BOT_VERSION = "1.0.0"

# ========== BOT DESCRIPTION ==========
BOT_DESCRIPTION_RU = "Бот для работы с битами и лупами"
BOT_DESCRIPTION_EN = "Bot for working with beats and loops"

# ========== REFERRAL SYSTEM ==========
REFERRAL_DISCOUNT_PERCENT = 30  # Скидка для приглашенных (30%)
REFERRAL_REWARD_DAYS = 1  # Дней UNLIMITED для реферера
REFERRAL_MONTHLY_MAX = 10  # Максимум рефералов в месяц
REFERRAL_DISCOUNT_DAYS = 30  # Срок действия скидки (дней с регистрации)
