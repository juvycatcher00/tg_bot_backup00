-- Migration: Add critical indexes for submissions and payments tables
-- Created: 2026-01-05
-- Purpose: PERFORMANCE FIX - Add missing indexes identified in code audit
--
-- Issues fixed:
-- - submissions.artist_id missing index for rating calculations
-- - submissions.producer_id missing index for rating calculations
-- - payments.external_payment_id (order_id) missing index for webhook lookup

-- =====================================================
-- 1. SUBMISSIONS TABLE INDEXES
-- =====================================================

-- Index on user_id for user submission counts
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_user_id
ON submissions(user_id);

-- Index on artist_id for rating calculations
-- Partial index excludes NULL values for efficiency
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_artist_id
ON submissions(artist_id)
WHERE artist_id IS NOT NULL;

-- Index on producer_id for rating calculations
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_producer_id
ON submissions(producer_id)
WHERE producer_id IS NOT NULL;

-- Index on created_at for time-based queries
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_created_at
ON submissions(created_at);

-- Composite index for artist rating queries (optimizes: WHERE artist_id = ? AND created_at >= ?)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_artist_month
ON submissions(artist_id, created_at)
WHERE artist_id IS NOT NULL;

-- Composite index for producer rating queries
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_submissions_producer_month
ON submissions(producer_id, created_at)
WHERE producer_id IS NOT NULL;

-- =====================================================
-- 2. PAYMENTS TABLE INDEXES
-- =====================================================

-- UNIQUE index on external_payment_id (order_id) for webhook deduplication
-- Also serves as fast lookup index for payment status checks
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_external_payment_id_unique
ON payments(external_payment_id)
WHERE external_payment_id IS NOT NULL;

-- Composite index for status checks by external_payment_id
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_external_id_status
ON payments(external_payment_id, status)
WHERE external_payment_id IS NOT NULL;

-- =====================================================
-- 3. UPDATE STATISTICS
-- =====================================================

ANALYZE submissions;
ANALYZE payments;

-- =====================================================
-- 4. VERIFY INDEXES WERE CREATED
-- =====================================================

-- Run this query to verify:
-- SELECT indexname, tablename
-- FROM pg_indexes
-- WHERE tablename IN ('submissions', 'payments')
-- ORDER BY tablename, indexname;
