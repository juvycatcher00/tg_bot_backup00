-- Migration: Add audit columns to audit_logs table
-- Date: 2025-09-25
-- Description: Add entity tracking and value change columns for better audit trail

-- Add entity tracking columns
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS entity_type VARCHAR(50);
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS entity_id INTEGER;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS old_value JSONB;
ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS new_value JSONB;

-- Add indexes for performance
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(entity_type, entity_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON audit_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action);

-- Add composite index for common queries
CREATE INDEX IF NOT EXISTS idx_audit_logs_composite ON audit_logs(entity_type, entity_id, created_at DESC);

-- Add constraint to ensure entity_id is positive
ALTER TABLE audit_logs ADD CONSTRAINT audit_logs_entity_id_positive CHECK (entity_id > 0 OR entity_id IS NULL);

-- Comment on new columns
COMMENT ON COLUMN audit_logs.entity_type IS 'Type of entity being audited (user, payment, subscription, etc.)';
COMMENT ON COLUMN audit_logs.entity_id IS 'ID of the entity being audited';
COMMENT ON COLUMN audit_logs.old_value IS 'Previous value before change (JSON format)';
COMMENT ON COLUMN audit_logs.new_value IS 'New value after change (JSON format)';