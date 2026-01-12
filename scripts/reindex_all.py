#!/usr/bin/env python3
"""
Reindex All Artifacts

Re-enqueues all artifacts for reindexing with specified embedding and chunking versions.
"""
import os
import sys
import json
import time
import psycopg2
import redis
from typing import List, Dict, Any
from pathlib import Path

# Configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/impresapilot"
)
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis@localhost:6379/0")
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "index_jobs")

# Reindex parameters
EMBEDDING_VERSION = os.getenv("REINDEX_EMBEDDING_VERSION", "fake-v1")
CHUNKING_VERSION = os.getenv("REINDEX_CHUNKING_VERSION", "chunk-v1")
THROTTLE_DELAY = float(os.getenv("REINDEX_THROTTLE_DELAY", "0.1"))  # seconds between jobs


def get_all_artifacts(conn) -> List[Dict[str, Any]]:
    """Get all artifacts from database"""
    cur = conn.cursor()
    cur.execute("SELECT id, tenant_id, employee FROM artifacts ORDER BY created_at")
    results = cur.fetchall()
    cur.close()
    
    return [
        {"artifact_id": str(row[0]), "tenant_id": row[1], "employee": row[2]}
        for row in results
    ]


def enqueue_reindex_job(
    redis_client: redis.Redis,
    artifact_id: str,
    embedding_version: str,
    chunking_version: str
) -> bool:
    """Enqueue a reindex job with version information"""
    job = {
        "artifact_id": artifact_id,
        "embedding_version": embedding_version,
        "chunking_version": chunking_version
    }
    
    try:
        redis_client.rpush(REDIS_QUEUE_NAME, json.dumps(job))
        return True
    except Exception as e:
        print(f"Error enqueueing job for {artifact_id}: {e}")
        return False


def main():
    """Main reindex execution"""
    print("=" * 60)
    print("Reindex All Artifacts")
    print("=" * 60)
    print(f"Embedding Version: {EMBEDDING_VERSION}")
    print(f"Chunking Version: {CHUNKING_VERSION}")
    print(f"Throttle Delay: {THROTTLE_DELAY}s")
    print()
    
    # Connect to database
    try:
        conn = psycopg2.connect(DATABASE_URL)
        print("✓ Connected to database")
    except Exception as e:
        print(f"✗ Failed to connect to database: {e}")
        sys.exit(1)
    
    # Connect to Redis
    try:
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        redis_client.ping()
        print("✓ Connected to Redis")
    except Exception as e:
        print(f"✗ Failed to connect to Redis: {e}")
        conn.close()
        sys.exit(1)
    
    # Get all artifacts
    print("\nFetching artifacts...")
    artifacts = get_all_artifacts(conn)
    print(f"Found {len(artifacts)} artifacts")
    
    if not artifacts:
        print("No artifacts to reindex")
        conn.close()
        sys.exit(0)
    
    # Enqueue jobs
    print(f"\nEnqueueing reindex jobs...")
    enqueued = 0
    failed = 0
    
    for i, artifact in enumerate(artifacts, 1):
        artifact_id = artifact["artifact_id"]
        
        if enqueue_reindex_job(
            redis_client,
            artifact_id,
            EMBEDDING_VERSION,
            CHUNKING_VERSION
        ):
            enqueued += 1
            if i % 10 == 0:
                print(f"  Enqueued {i}/{len(artifacts)}...")
        else:
            failed += 1
        
        # Throttle
        if i < len(artifacts):
            time.sleep(THROTTLE_DELAY)
    
    print()
    print("=" * 60)
    print("Reindex Summary")
    print("=" * 60)
    print(f"Total artifacts: {len(artifacts)}")
    print(f"Enqueued: {enqueued}")
    print(f"Failed: {failed}")
    print()
    print(f"Jobs enqueued to queue: {REDIS_QUEUE_NAME}")
    print(f"Indexer worker will process jobs with:")
    print(f"  - Embedding version: {EMBEDDING_VERSION}")
    print(f"  - Chunking version: {CHUNKING_VERSION}")
    print()
    
    conn.close()
    
    if failed > 0:
        print(f"⚠ Warning: {failed} jobs failed to enqueue")
        sys.exit(1)
    else:
        print("✓ All jobs enqueued successfully")
        sys.exit(0)


if __name__ == "__main__":
    main()

