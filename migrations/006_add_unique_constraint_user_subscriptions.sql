-- Add unique constraint to prevent duplicate user_subscription records
-- This prevents race conditions when creating subscription records

-- First, remove any duplicate records (keep the most recent)
DELETE FROM user_subscriptions a
USING user_subscriptions b
WHERE a.id < b.id
  AND a.user_id = b.user_id
  AND a.subscription_id = b.subscription_id
  AND (a.expires_at > NOW() OR a.expires_at IS NULL)
  AND (b.expires_at > NOW() OR b.expires_at IS NULL);

-- Add unique constraint on (user_id, subscription_id) for active subscriptions
-- We'll use a simple unique constraint on the pair

CREATE UNIQUE INDEX IF NOT EXISTS idx_user_subscriptions_unique_active
ON user_subscriptions (user_id, subscription_id);

-- Drop old duplicates first
DELETE FROM user_subscriptions
WHERE id NOT IN (
    SELECT MAX(id)
    FROM user_subscriptions
    GROUP BY user_id, subscription_id
);

-- Add index for performance
CREATE INDEX IF NOT EXISTS idx_user_subscriptions_expires_at
ON user_subscriptions (expires_at)
WHERE expires_at IS NOT NULL;

-- Add check constraint to ensure positive values
ALTER TABLE user_subscriptions
ADD CONSTRAINT check_positive_usage
CHECK (bits_used >= 0 AND loops_used >= 0);

-- Add comment
COMMENT ON TABLE user_subscriptions IS 'Tracks user subscription usage with concurrency control';
COMMENT ON INDEX idx_user_subscriptions_unique_active IS 'Ensures one active subscription per user';