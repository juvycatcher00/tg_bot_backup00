-- Update English subscription descriptions
-- PRO subscription (ID=2)
UPDATE subscriptions
SET description_en = '• Limits reset daily (00:00 MSK).

• Optimal balance of price and features.

• For active users who create regularly.

• Partial access to all artists.'
WHERE id = 2 OR name_en = 'PRO' OR name_ru = 'PRO';

-- PREMIUM subscription (ID=3)
UPDATE subscriptions
SET description_en = '• Limits reset daily (00:00 MSK).

• Maximum limits for professionals.

• Priority moderation.

• Full access to all artists.'
WHERE id = 3 OR name_en = 'PREMIUM' OR name_ru = 'PREMIUM';

-- UNLIMITED subscription (ID=4)
UPDATE subscriptions
SET description_en = '• Enhanced priority moderation.

• Full access to all artists.

• Perfect for professional work.'
WHERE id = 4 OR name_en = 'UNLIMITED' OR name_ru = 'UNLIMITED';

-- Verify updates
SELECT id, name_ru, name_en, description_en FROM subscriptions WHERE id IN (2, 3, 4);
