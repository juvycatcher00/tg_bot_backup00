-- Add unique constraint to user_files table to prevent duplicate entries
-- This migration adds a constraint that ensures a user cannot have duplicate file_ids

-- First, remove any existing duplicates (keep the first occurrence)
DELETE FROM user_files a
USING user_files b
WHERE a.id > b.id
  AND a.user_id = b.user_id
  AND a.file_id = b.file_id;

-- Add the unique constraint
ALTER TABLE user_files
ADD CONSTRAINT user_files_user_id_file_id_unique
UNIQUE (user_id, file_id);

-- Add index for better performance
CREATE INDEX IF NOT EXISTS idx_user_files_user_id
ON user_files(user_id);

CREATE INDEX IF NOT EXISTS idx_user_files_file_type
ON user_files(file_type);

-- Add missing column if it doesn't exist
ALTER TABLE user_files
ADD COLUMN IF NOT EXISTS artist_producer_name TEXT;

-- Add comment to the table
COMMENT ON TABLE user_files IS 'Stores user uploaded files with deduplication';
COMMENT ON CONSTRAINT user_files_user_id_file_id_unique ON user_files
IS 'Ensures a user cannot have duplicate file entries';