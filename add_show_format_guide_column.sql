-- Migration: Add show_format_guide column to users table
-- Run this SQL directly on the database

-- Add the column if it doesn't exist
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'users' AND column_name = 'show_format_guide'
    ) THEN
        ALTER TABLE users ADD COLUMN show_format_guide BOOLEAN DEFAULT true;
        RAISE NOTICE 'Column show_format_guide added to users table';
    ELSE
        RAISE NOTICE 'Column show_format_guide already exists';
    END IF;
END $$;

-- Verify the column was added
SELECT column_name, data_type, column_default
FROM information_schema.columns
WHERE table_name = 'users' AND column_name = 'show_format_guide';
