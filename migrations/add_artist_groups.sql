-- Add artist_groups table for MP3 forwarding feature
CREATE TABLE IF NOT EXISTS artist_groups (
    id SERIAL PRIMARY KEY,
    artist_name TEXT NOT NULL,
    artist_name_lower TEXT NOT NULL, -- For case-insensitive matching
    group_id BIGINT NOT NULL,
    group_type TEXT DEFAULT 'artist', -- 'artist' or 'producer'
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for fast lookups
CREATE INDEX IF NOT EXISTS idx_artist_groups_name_lower ON artist_groups(artist_name_lower);
CREATE INDEX IF NOT EXISTS idx_artist_groups_group_id ON artist_groups(group_id);
CREATE INDEX IF NOT EXISTS idx_artist_groups_active ON artist_groups(is_active) WHERE is_active = true;

-- Create table for MP3 forwarding history
CREATE TABLE IF NOT EXISTS mp3_forwarding_history (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    file_id TEXT NOT NULL,
    file_name TEXT,
    artist_names TEXT[], -- Array of detected artist names
    groups_forwarded BIGINT[], -- Array of group IDs where file was forwarded
    forwarding_status TEXT DEFAULT 'pending', -- 'pending', 'success', 'partial', 'failed'
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for forwarding history
CREATE INDEX IF NOT EXISTS idx_mp3_forwarding_user ON mp3_forwarding_history(user_id);
CREATE INDEX IF NOT EXISTS idx_mp3_forwarding_status ON mp3_forwarding_history(forwarding_status);
CREATE INDEX IF NOT EXISTS idx_mp3_forwarding_created ON mp3_forwarding_history(created_at DESC);

-- Function to update updated_at timestamp
CREATE OR REPLACE FUNCTION update_artist_groups_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger for updated_at
DROP TRIGGER IF EXISTS update_artist_groups_updated_at ON artist_groups;
CREATE TRIGGER update_artist_groups_updated_at
    BEFORE UPDATE ON artist_groups
    FOR EACH ROW
    EXECUTE FUNCTION update_artist_groups_updated_at();

-- Add unique constraint to prevent duplicates
ALTER TABLE artist_groups
    ADD CONSTRAINT unique_artist_group
    UNIQUE (artist_name_lower, group_id);

-- Grant permissions (adjust as needed)
GRANT SELECT, INSERT, UPDATE, DELETE ON artist_groups TO juvydbuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON mp3_forwarding_history TO juvydbuser;
GRANT USAGE, SELECT ON SEQUENCE artist_groups_id_seq TO juvydbuser;
GRANT USAGE, SELECT ON SEQUENCE mp3_forwarding_history_id_seq TO juvydbuser;