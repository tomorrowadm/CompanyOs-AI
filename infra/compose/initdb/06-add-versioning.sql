-- Add versioning columns for policy, embedding, and chunking

-- Add policy_version to artifacts table
ALTER TABLE artifacts ADD COLUMN IF NOT EXISTS policy_version VARCHAR(50) DEFAULT 'v1';

-- Add embedding_version and chunking_version to artifact_chunks table
ALTER TABLE artifact_chunks ADD COLUMN IF NOT EXISTS embedding_version VARCHAR(50) DEFAULT 'fake-v1';
ALTER TABLE artifact_chunks ADD COLUMN IF NOT EXISTS chunking_version VARCHAR(50) DEFAULT 'chunk-v1';

-- Create indexes for version filtering
CREATE INDEX IF NOT EXISTS idx_artifacts_policy_version ON artifacts(policy_version);
CREATE INDEX IF NOT EXISTS idx_artifact_chunks_embedding_version ON artifact_chunks(embedding_version);
CREATE INDEX IF NOT EXISTS idx_artifact_chunks_chunking_version ON artifact_chunks(chunking_version);

-- Composite index for retrieval filtering
CREATE INDEX IF NOT EXISTS idx_artifact_chunks_embedding_version_artifact ON artifact_chunks(embedding_version, artifact_id);

