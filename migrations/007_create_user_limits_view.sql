-- Migration: Create materialized view for user limits to optimize performance
-- Created: 2025-09-26
-- Purpose: Avoid N+1 queries in get_user method

-- Drop existing view if exists
DROP MATERIALIZED VIEW IF EXISTS user_limits_view CASCADE;

-- Create materialized view for efficient user limit queries
CREATE MATERIALIZED VIEW user_limits_view AS
SELECT
    u.id as user_id,
    u.telegram_id,
    u.nickname,
    u.lang as language,
    u.is_active,
    u.created_at as registration_date,
    u.last_activity_at,
    u.subscription_id,
    s.name as subscription_name,
    s.beats_limit,
    s.loops_limit,
    -- Calculate actual limits based on usage
    GREATEST(0, s.beats_limit - COALESCE(
        (SELECT SUM(bits_used)
         FROM user_subscriptions us
         WHERE us.user_id = u.id
         AND us.subscription_id = s.id
         AND (us.expires_at IS NULL OR us.expires_at > NOW())), 0)
    ) as beats_left,
    GREATEST(0, s.loops_limit - COALESCE(
        (SELECT SUM(loops_used)
         FROM user_subscriptions us
         WHERE us.user_id = u.id
         AND us.subscription_id = s.id
         AND (us.expires_at IS NULL OR us.expires_at > NOW())), 0)
    ) as loops_left,
    -- Additional useful aggregated data
    COALESCE(
        (SELECT SUM(bits_used)
         FROM user_subscriptions us
         WHERE us.user_id = u.id
         AND (us.expires_at IS NULL OR us.expires_at > NOW())), 0
    ) as total_beats_used,
    COALESCE(
        (SELECT SUM(loops_used)
         FROM user_subscriptions us
         WHERE us.user_id = u.id
         AND (us.expires_at IS NULL OR us.expires_at > NOW())), 0
    ) as total_loops_used,
    COALESCE(
        (SELECT COUNT(*)
         FROM user_files uf
         WHERE uf.user_id = u.id), 0
    ) as file_count,
    COALESCE(
        (SELECT MAX(upload_date)
         FROM user_files uf
         WHERE uf.user_id = u.id), u.created_at
    ) as last_upload_date
FROM users u
LEFT JOIN subscriptions s ON u.subscription_id = s.id;

-- Create indexes for fast lookups
CREATE UNIQUE INDEX idx_user_limits_view_telegram_id
ON user_limits_view(telegram_id);

CREATE INDEX idx_user_limits_view_user_id
ON user_limits_view(user_id);

CREATE INDEX idx_user_limits_view_active
ON user_limits_view(is_active)
WHERE is_active = true;

-- Create refresh function for the materialized view
CREATE OR REPLACE FUNCTION refresh_user_limits_view()
RETURNS void AS $$
BEGIN
    -- Use CONCURRENTLY to avoid locking the view during refresh
    -- This allows reads to continue while refresh is in progress
    REFRESH MATERIALIZED VIEW CONCURRENTLY user_limits_view;
END;
$$ LANGUAGE plpgsql;

-- Grant permissions
GRANT SELECT ON user_limits_view TO juvycatcher;

-- Initial refresh
REFRESH MATERIALIZED VIEW user_limits_view;

-- Add comment
COMMENT ON MATERIALIZED VIEW user_limits_view IS
'Optimized view for user limits and statistics to avoid N+1 queries.
Refreshed every 5 minutes via scheduled task.';