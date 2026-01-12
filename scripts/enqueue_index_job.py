#!/usr/bin/env python3
"""
Enqueue an indexing job to Redis
"""
import sys
import os
import json
import redis

# Configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis@localhost:6379/0")
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "index_jobs")

def enqueue_job(artifact_id: str) -> bool:
    """Enqueue an indexing job for the given artifact_id"""
    try:
        r = redis.from_url(REDIS_URL, decode_responses=False)
        job = {"artifact_id": artifact_id}
        job_json = json.dumps(job)
        r.rpush(REDIS_QUEUE_NAME, job_json)
        return True
    except Exception as e:
        print(f"Error enqueueing job: {e}", file=sys.stderr)
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: enqueue_index_job.py <artifact_id>", file=sys.stderr)
        sys.exit(1)
    
    artifact_id = sys.argv[1]
    if enqueue_job(artifact_id):
        sys.exit(0)
    else:
        sys.exit(1)
