-- Remove old limit columns from users table
-- These columns are now calculated dynamically from user_subscriptions

-- First, let's backup the current values (just in case)
CREATE TABLE IF NOT EXISTS users_backup_limits AS
SELECT telegram_id, beats_left, loops_left, updated_at
FROM users;

-- Now remove the columns as they're no longer needed
-- Limits are now tracked in user_subscriptions table
ALTER TABLE users
DROP COLUMN IF EXISTS beats_left,
DROP COLUMN IF EXISTS loops_left;

-- Add comment to clarify the new structure
COMMENT ON TABLE users IS 'User profiles - limits are now tracked in user_subscriptions';
COMMENT ON TABLE user_subscriptions IS 'Tracks user subscription usage including bits_used and loops_used';