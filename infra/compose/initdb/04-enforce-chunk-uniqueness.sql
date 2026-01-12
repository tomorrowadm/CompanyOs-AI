-- Ensure unique constraint on artifact_chunks for idempotency
-- This migration ensures the constraint exists (idempotent)

DO $$ 
BEGIN
    -- Check if unique constraint already exists
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint 
        WHERE conname = 'artifact_chunks_artifact_id_chunk_index_key'
        AND conrelid = 'artifact_chunks'::regclass
    ) THEN
        -- Add unique constraint if it doesn't exist
        ALTER TABLE artifact_chunks 
        ADD CONSTRAINT artifact_chunks_artifact_id_chunk_index_key 
        UNIQUE (artifact_id, chunk_index);
    END IF;
END $$;

