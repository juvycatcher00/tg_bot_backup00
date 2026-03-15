-- Add channel subscription settings to bot_settings table
INSERT INTO bot_settings (key, value, description, updated_at) VALUES
    ('require_channel_subscription', 'false', 'Требовать подписку на каналы при первом входе', NOW()),
    ('required_channels', '', 'Обязательные каналы для подписки (через запятую)')
ON CONFLICT (key) DO NOTHING;

-- Verify settings
SELECT * FROM bot_settings WHERE key IN ('require_channel_subscription', 'required_channels');
