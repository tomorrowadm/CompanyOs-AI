-- Add content_sha256 column to artifacts table for integrity verification
-- This migration adds the column if it doesn't exist (idempotent)

DO $$ 
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns 
        WHERE table_name = 'artifacts' AND column_name = 'content_sha256'
    ) THEN
        ALTER TABLE artifacts ADD COLUMN content_sha256 VARCHAR(64);
        CREATE INDEX IF NOT EXISTS idx_artifacts_content_sha256 ON artifacts(content_sha256);
    END IF;
END $$;

