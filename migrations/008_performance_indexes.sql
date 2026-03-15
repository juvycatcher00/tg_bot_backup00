-- Migration: Performance optimization indexes
-- Created: 2025-09-26
-- Purpose: Improve query performance with strategic indexes

-- 1. Composite indexes for frequent queries
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_telegram_active
ON users(telegram_id, is_active)
WHERE is_active = true;

-- 2. Index for user subscription lookups
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_subscriptions_user_expires
ON user_subscriptions(user_id, expires_at)
WHERE expires_at IS NULL OR expires_at > NOW();

-- 3. Index for file queries by user and type
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_files_user_type_date
ON user_files(user_id, file_type, upload_date DESC);

-- 4. Partial index for active subscriptions
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_subscriptions_active
ON subscriptions(id, beats_limit, loops_limit)
WHERE is_active = true;

-- 5. Index for payment queries
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_user_status_date
ON payments(user_id, status, timestamp DESC)
WHERE status = 'completed';

-- 6. Index for promocode lookups
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_promocodes_code_active
ON promocodes(code, is_active, expires_at)
WHERE is_active = true;

-- 7. Covering index for user limits view
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_limits_covering
ON users(telegram_id)
INCLUDE (id, subscription_id, is_active, last_activity_at);

-- 8. Index for AR invite links
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_ar_invite_user_created
ON ar_invite_links(user_id, created_at DESC);

-- 9. Analyze tables to update statistics
ANALYZE users;
ANALYZE user_subscriptions;
ANALYZE user_files;
ANALYZE payments;
ANALYZE subscriptions;

-- 10. Update table statistics for query planner
ALTER TABLE users SET (autovacuum_analyze_scale_factor = 0.05);
ALTER TABLE user_subscriptions SET (autovacuum_analyze_scale_factor = 0.05);
ALTER TABLE user_files SET (autovacuum_vacuum_scale_factor = 0.1);

COMMENT ON INDEX idx_users_telegram_active IS 'Optimizes user lookups by telegram_id for active users';
COMMENT ON INDEX idx_user_subscriptions_user_expires IS 'Optimizes active subscription queries';
COMMENT ON INDEX idx_user_files_user_type_date IS 'Optimizes file listing queries';