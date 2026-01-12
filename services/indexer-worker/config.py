"""
Configuration for indexer worker
"""
import os

# Redis configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis@redis:6379/0")
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "index_jobs")

# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@postgres:5432/impresapilot"
)

# Artifact service configuration
ARTIFACT_SERVICE_URL = os.getenv(
    "ARTIFACT_SERVICE_URL",
    "http://artifact-service:8000"
)

# Chunking configuration
CHUNK_MIN_SIZE = int(os.getenv("CHUNK_MIN_SIZE", "800"))
CHUNK_MAX_SIZE = int(os.getenv("CHUNK_MAX_SIZE", "1200"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))

# Worker configuration
WORKER_POLL_INTERVAL = int(os.getenv("WORKER_POLL_INTERVAL", "5"))  # seconds
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY = int(os.getenv("RETRY_DELAY", "10"))  # seconds
REDIS_DLQ_NAME = os.getenv("REDIS_DLQ_NAME", "index_jobs_dlq")

# Embedding configuration
EMBEDDING_DIMENSION = 64

