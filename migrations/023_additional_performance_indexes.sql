-- Migration: Additional performance indexes for N+1 query optimization
-- Created: 2025-01-04
-- Purpose: FIX #19 - Add indexes for batch query patterns identified in N+1 audit

-- 1. Index for batch user lookups by internal ID (used in prefetch_related)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_id_covering
ON users(id)
INCLUDE (telegram_id, subscription_id, is_active, is_blocked);

-- 2. Index for payment status checks with method filter
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_method_status_created
ON payments(payment_method, status, created_at DESC)
WHERE status = 'pending';

-- 3. Partial index for pending CryptoBot payments (high-frequency query)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_cryptobot_pending
ON payments(external_payment_id, user_id, subscription_id)
WHERE payment_method = 'cryptobot' AND status = 'pending';

-- 4. Index for SLA breach queries (moderator lookups)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_sla_breach
ON submissions(assigned_moderator_id, sla_deadline, status)
WHERE status = 'pending' AND assigned_moderator_id IS NOT NULL;

-- 5. Index for referral upgrades expiry checks
-- Note: Only create if unlimited_upgrades table exists
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'unlimited_upgrades') THEN
        EXECUTE 'CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_unlimited_upgrades_expiry
            ON unlimited_upgrades(expires_at, user_id)
            WHERE is_reverted = false';
    END IF;
END $$;

-- 6. Composite index for user subscription with expiry check
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_user_subscriptions_active_limits
ON user_subscriptions(user_id, subscription_id, expires_at)
WHERE expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP;

-- 7. Index for batch moderator notifications
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_users_moderators
ON users(telegram_id, id)
WHERE role IN ('moderator', 'admin', 'superadmin');

-- 8. Update statistics for query planner
ANALYZE users;
ANALYZE payments;
ANALYZE submissions;
ANALYZE user_subscriptions;

-- Add comments explaining index purpose
COMMENT ON INDEX idx_users_id_covering IS 'FIX #19: Covering index for batch user fetches by ID';
COMMENT ON INDEX idx_payments_method_status_created IS 'FIX #19: Optimizes pending payment queries by method';
COMMENT ON INDEX idx_payments_cryptobot_pending IS 'FIX #19: Fast lookup for CryptoBot payment polling';
COMMENT ON INDEX idx_submissions_sla_breach IS 'FIX #19: Optimizes SLA breach detection queries';
COMMENT ON INDEX idx_user_subscriptions_active_limits IS 'FIX #19: Optimizes batch limit reset queries';
COMMENT ON INDEX idx_users_moderators IS 'FIX #19: Fast moderator lookup for notifications';
