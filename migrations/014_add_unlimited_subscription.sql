--
-- Миграция 014: Добавление подписки UNLIMITED
-- Дата: 2025-10-15
-- Описание: Безлимитная подписка с полным доступом
--

-- Добавляем новую подписку UNLIMITED (ID = 4)
INSERT INTO subscriptions (
    id,
    name_ru,
    name_en,
    description_ru,
    description_en,
    price,
    price_ru,
    price_en,
    price_xtr,
    duration_days,
    beats_limit,
    loops_limit,
    is_active
) VALUES (
    4,
    'UNLIMITED',
    'UNLIMITED',
    '♾️ Безлимитные биты и лупы | Полный доступ ко всем артистам | Доступ в A&R-канал',
    '♾️ Unlimited beats and loops | Full access to all artists | A&R channel access',
    100.00,
    100.00,
    100.00,
    4800,
    30,
    999999,  -- Большое число для безлимитных битов
    999999,  -- Большое число для безлимитных лупов
    true
)
ON CONFLICT (id) DO UPDATE SET
    name_ru = EXCLUDED.name_ru,
    name_en = EXCLUDED.name_en,
    description_ru = EXCLUDED.description_ru,
    description_en = EXCLUDED.description_en,
    price = EXCLUDED.price,
    price_ru = EXCLUDED.price_ru,
    price_en = EXCLUDED.price_en,
    price_xtr = EXCLUDED.price_xtr,
    duration_days = EXCLUDED.duration_days,
    beats_limit = EXCLUDED.beats_limit,
    loops_limit = EXCLUDED.loops_limit,
    is_active = EXCLUDED.is_active;

-- Добавляем features для UNLIMITED подписки
UPDATE subscriptions
SET
    features_ru = ARRAY[
        '♾️ Безлимитные биты',
        '♾️ Безлимитные лупы',
        '🎵 Доступ ко всем артистам',
        '🎹 Доступ ко всем продюсерам',
        '🎯 Доступ в A&R-канал',
        '⭐ Приоритетная поддержка'
    ],
    features_en = ARRAY[
        '♾️ Unlimited beats',
        '♾️ Unlimited loops',
        '🎵 Access to all artists',
        '🎹 Access to all producers',
        '🎯 A&R channel access',
        '⭐ Priority support'
    ]
WHERE id = 4;

-- Обновляем sequence для автоинкремента
SELECT setval('subscriptions_id_seq', GREATEST(4, (SELECT MAX(id) FROM subscriptions)));

-- Комментарии
COMMENT ON TABLE subscriptions IS 'Типы подписок: 1=Free, 2=PRO, 3=PREMIUM, 4=UNLIMITED';

-- Логирование
DO $$
BEGIN
    RAISE NOTICE '✅ Миграция 014: Добавлена подписка UNLIMITED';
    RAISE NOTICE '💎 ID: 4';
    RAISE NOTICE '💰 Цена: $100 / 4800 XTR';
    RAISE NOTICE '♾️ Лимиты: Безлимитные';
    RAISE NOTICE '🎯 Доступ в A&R-канал';
END $$;
