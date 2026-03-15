-- Migration 007: Add Favorites Tables
-- Created: 2025-10-08
-- Description: Add tables for storing user's favorite artists and producers

-- Create favorite_artists table
CREATE TABLE IF NOT EXISTS favorite_artists (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    artist_id INTEGER REFERENCES artists(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, artist_id)
);

-- Create favorite_producers table
CREATE TABLE IF NOT EXISTS favorite_producers (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    producer_id INTEGER REFERENCES producers(id) ON DELETE CASCADE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, producer_id)
);

-- Create indexes for better performance
CREATE INDEX IF NOT EXISTS idx_favorite_artists_user_id ON favorite_artists(user_id);
CREATE INDEX IF NOT EXISTS idx_favorite_artists_artist_id ON favorite_artists(artist_id);
CREATE INDEX IF NOT EXISTS idx_favorite_producers_user_id ON favorite_producers(user_id);
CREATE INDEX IF NOT EXISTS idx_favorite_producers_producer_id ON favorite_producers(producer_id);

-- Add comments
COMMENT ON TABLE favorite_artists IS 'Stores user favorite artists';
COMMENT ON TABLE favorite_producers IS 'Stores user favorite producers';
