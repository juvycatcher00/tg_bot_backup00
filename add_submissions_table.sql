-- Migration: Add submissions table for artist/producer rating system
-- Created: 2025-11-09

CREATE TABLE IF NOT EXISTS submissions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    artist_id INTEGER REFERENCES artists(id) ON DELETE CASCADE,
    producer_id INTEGER REFERENCES producers(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,

    -- Ensure either artist_id or producer_id is set, but not both
    CONSTRAINT check_submission_target CHECK (
        (artist_id IS NOT NULL AND producer_id IS NULL) OR
        (artist_id IS NULL AND producer_id IS NOT NULL)
    )
);

-- Indexes for performance
CREATE INDEX idx_submissions_user_id ON submissions(user_id);
CREATE INDEX idx_submissions_artist_id ON submissions(artist_id) WHERE artist_id IS NOT NULL;
CREATE INDEX idx_submissions_producer_id ON submissions(producer_id) WHERE producer_id IS NOT NULL;
CREATE INDEX idx_submissions_created_at ON submissions(created_at);

-- Composite indexes for rating calculations
CREATE INDEX idx_submissions_artist_month ON submissions(artist_id, created_at) WHERE artist_id IS NOT NULL;
CREATE INDEX idx_submissions_producer_month ON submissions(producer_id, created_at) WHERE producer_id IS NOT NULL;

-- Add rating columns to artists table
ALTER TABLE artists ADD COLUMN IF NOT EXISTS rating NUMERIC(3, 1) DEFAULT 0.0;
ALTER TABLE artists ADD COLUMN IF NOT EXISTS rating_updated_at TIMESTAMP WITH TIME ZONE;

-- Add rating columns to producers table
ALTER TABLE producers ADD COLUMN IF NOT EXISTS rating NUMERIC(3, 1) DEFAULT 0.0;
ALTER TABLE producers ADD COLUMN IF NOT EXISTS rating_updated_at TIMESTAMP WITH TIME ZONE;

-- Add comment for documentation
COMMENT ON TABLE submissions IS 'Tracks user submissions to artists/producers for rating calculation';
COMMENT ON COLUMN submissions.artist_id IS 'References artist if submission is to an artist';
COMMENT ON COLUMN submissions.producer_id IS 'References producer if submission is to a producer';
COMMENT ON COLUMN artists.rating IS 'Difficulty rating from 0-10 based on submission competition';
COMMENT ON COLUMN producers.rating IS 'Difficulty rating from 0-10 based on submission competition';
