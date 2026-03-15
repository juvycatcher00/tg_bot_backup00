-- Migration: Add index for last_activity_at column
-- Date: 2025-09-25
-- Description: Improve query performance for active users

-- Add index on last_activity_at for faster sorting and filtering
CREATE INDEX IF NOT EXISTS idx_users_last_activity_at ON users(last_activity_at DESC NULLS LAST);

-- Add composite index for active users queries
CREATE INDEX IF NOT EXISTS idx_users_active_activity ON users(is_active, last_activity_at DESC NULLS LAST)
WHERE is_active = true;

-- Add index on is_active for filtering
CREATE INDEX IF NOT EXISTS idx_users_is_active ON users(is_active);

-- Update statistics for query planner
ANALYZE users;

-- Comment on indexes
COMMENT ON INDEX idx_users_last_activity_at IS 'Index for sorting users by last activity';
COMMENT ON INDEX idx_users_active_activity IS 'Composite index for active users with recent activity';
COMMENT ON INDEX idx_users_is_active IS 'Index for filtering active/inactive users';