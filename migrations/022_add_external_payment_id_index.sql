-- Migration: Add UNIQUE index on payments.external_payment_id
-- Created: 2026-01-04
-- Purpose: SECURITY FIX #7, #13 - Performance and data integrity for payment webhooks
--
-- Issues fixed:
-- - #7 Performance: Missing index on frequently queried external_payment_id
-- - #13 Database: No UNIQUE constraint allowing duplicate payment processing

-- Drop any existing non-unique index first (if exists)
DROP INDEX IF EXISTS idx_payments_external_id;

-- Create UNIQUE index on external_payment_id
-- This serves both as:
-- 1. A performance index for webhook lookups (SELECT ... WHERE external_payment_id = ?)
-- 2. A UNIQUE constraint to prevent duplicate payments
-- Using UNIQUE constraint via index provides both benefits
CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_external_payment_id_unique
ON payments(external_payment_id)
WHERE external_payment_id IS NOT NULL;

-- Add comment for documentation
COMMENT ON INDEX idx_payments_external_payment_id_unique IS
'Unique index for webhook payment lookups and duplicate prevention - SECURITY FIX #7, #13';

-- Create index for payment status queries by external ID
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_payments_external_id_status
ON payments(external_payment_id, status)
WHERE external_payment_id IS NOT NULL;

COMMENT ON INDEX idx_payments_external_id_status IS
'Composite index for checking payment status by external_payment_id';

-- Update statistics for query planner
ANALYZE payments;
