#!/usr/bin/env python3
"""
Baseline Performance Benchmark for MVP

Creates artifacts, indexes them, and measures:
- Total time to drain indexing queue
- Retrieval latency (p50, p95)
"""
import os
import sys
import json
import time
import base64
import random
import string
import requests
import redis
import statistics
import yaml
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path

# Configuration
ARTIFACT_SERVICE_URL = os.getenv("ARTIFACT_SERVICE_URL", "http://localhost:8001")
PIPELINES_GATEWAY_URL = os.getenv("PIPELINES_GATEWAY_URL", "http://localhost:8000")
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis@localhost:6379/0")
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "index_jobs")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/impresapilot"
)

# Benchmark parameters
NUM_ARTIFACTS = int(os.getenv("BENCHMARK_NUM_ARTIFACTS", "200"))
MIN_SIZE_KB = int(os.getenv("BENCHMARK_MIN_SIZE_KB", "1"))
MAX_SIZE_KB = int(os.getenv("BENCHMARK_MAX_SIZE_KB", "5"))
NUM_RETRIEVALS = int(os.getenv("BENCHMARK_NUM_RETRIEVALS", "50"))
MAX_INDEXING_TIME = int(os.getenv("BENCHMARK_MAX_INDEXING_TIME", "600"))  # 10 minutes default

# Output
OUTPUT_DIR = Path("artifacts/verification_logs")
OUTPUT_FILE = OUTPUT_DIR / "benchmark.json"
THRESHOLDS_FILE = Path("configs/thresholds.yaml")


def load_thresholds() -> Dict[str, Any]:
    """Load thresholds from YAML file"""
    if not THRESHOLDS_FILE.exists():
        print(f"Warning: Thresholds file not found: {THRESHOLDS_FILE}")
        print("Using default thresholds")
        return {
            "indexing": {"max_indexing_seconds": 600, "max_queue_drain_seconds": 600},
            "retrieval": {"max_p50_ms": 50, "max_p95_ms": 200, "max_p99_ms": 500},
            "containers": {"max_restarts": 0},
            "queue": {"max_final_size": 0},
            "overall": {"max_time_minutes": 10}
        }
    
    try:
        with open(THRESHOLDS_FILE, 'r') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"Warning: Failed to load thresholds: {e}")
        return {}


def check_thresholds(results: Dict[str, Any], thresholds: Dict[str, Any]) -> tuple[bool, List[str]]:
    """Check if results meet thresholds, return (pass, reasons)"""
    pass_status = True
    reasons = []
    
    # Check indexing thresholds
    if "indexing" in thresholds and "indexing" in results.get("results", {}):
        idx_thresh = thresholds["indexing"]
        idx_results = results["results"]["indexing"]
        
        queue_drain = idx_results.get("queue_drain_time_seconds", 0)
        max_drain = idx_thresh.get("max_queue_drain_seconds", 600)
        if queue_drain > max_drain:
            pass_status = False
            reasons.append(f"Queue drain time {queue_drain:.2f}s exceeds threshold {max_drain}s")
    
    # Check retrieval thresholds
    if "retrieval" in thresholds and "retrieval" in results.get("results", {}):
        ret_thresh = thresholds["retrieval"]
        ret_results = results["results"]["retrieval"]
        
        if "latency_ms" in ret_results:
            latency = ret_results["latency_ms"]
            
            p50 = latency.get("p50", 0)
            max_p50 = ret_thresh.get("max_p50_ms", 50)
            if p50 > max_p50:
                pass_status = False
                reasons.append(f"Retrieval p50 {p50:.2f}ms exceeds threshold {max_p50}ms")
            
            p95 = latency.get("p95", 0)
            max_p95 = ret_thresh.get("max_p95_ms", 200)
            if p95 > max_p95:
                pass_status = False
                reasons.append(f"Retrieval p95 {p95:.2f}ms exceeds threshold {max_p95}ms")
            
            p99 = latency.get("p99", 0)
            max_p99 = ret_thresh.get("max_p99_ms", 500)
            if p99 > max_p99:
                pass_status = False
                reasons.append(f"Retrieval p99 {p99:.2f}ms exceeds threshold {max_p99}ms")
    
    # Check overall time
    if "overall" in thresholds:
        overall_thresh = thresholds["overall"]
        total_time = results.get("results", {}).get("total_time_seconds", 0)
        max_time = overall_thresh.get("max_time_minutes", 10) * 60
        
        if total_time > max_time:
            pass_status = False
            reasons.append(f"Total time {total_time:.2f}s exceeds threshold {max_time}s")
    
    # Check queue
    if "queue" in thresholds:
        queue_thresh = thresholds["queue"]
        queue_empty = results.get("results", {}).get("queue_verification", {}).get("queue_empty", False)
        if not queue_empty:
            pass_status = False
            reasons.append("Queue is not empty at end of benchmark")
    
    return pass_status, reasons


def generate_random_text(size_kb: int) -> str:
    """Generate random text of approximately size_kb KB"""
    target_size = size_kb * 1024
    words = []
    current_size = 0
    
    while current_size < target_size:
        word_length = random.randint(5, 15)
        word = ''.join(random.choices(string.ascii_letters + string.digits, k=word_length))
        words.append(word)
        current_size += word_length + 1  # +1 for space
    
    return ' '.join(words)


def create_artifacts(num_artifacts: int) -> List[str]:
    """Create artifacts and return their IDs"""
    print(f"Creating {num_artifacts} artifacts...")
    artifact_ids = []
    
    for i in range(1, num_artifacts + 1):
        # Random size between MIN_SIZE_KB and MAX_SIZE_KB
        size_kb = random.randint(MIN_SIZE_KB, MAX_SIZE_KB)
        content = generate_random_text(size_kb)
        
        content_base64 = base64.b64encode(content.encode('utf-8')).decode('utf-8')
        
        try:
            response = requests.post(
                f"{ARTIFACT_SERVICE_URL}/artifacts",
                json={
                    "tenant_id": "benchmark-tenant",
                    "employee": "benchmark-employee",
                    "kind": "benchmark-document",
                    "content_type": "text/plain",
                    "content_base64": content_base64,
                    "labels": {"benchmark": True, "index": i, "size_kb": size_kb}
                },
                timeout=30
            )
            
            if response.status_code == 201:
                data = response.json()
                artifact_ids.append(data["artifact_id"])
                if i % 50 == 0:
                    print(f"  Created {i}/{num_artifacts} artifacts...")
            else:
                print(f"  Warning: Failed to create artifact {i}: {response.status_code}")
        except Exception as e:
            print(f"  Warning: Error creating artifact {i}: {e}")
    
    print(f"✓ Created {len(artifact_ids)} artifacts")
    return artifact_ids


def enqueue_indexing_jobs(artifact_ids: List[str]) -> None:
    """Enqueue indexing jobs for all artifacts"""
    print(f"Enqueueing {len(artifact_ids)} indexing jobs...")
    
    try:
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        redis_client.ping()
        
        for i, artifact_id in enumerate(artifact_ids, 1):
            job = {"artifact_id": artifact_id}
            job_json = json.dumps(job)
            redis_client.rpush(REDIS_QUEUE_NAME, job_json)
            
            if i % 50 == 0:
                print(f"  Enqueued {i}/{len(artifact_ids)} jobs...")
        
        print(f"✓ Enqueued {len(artifact_ids)} indexing jobs")
    except Exception as e:
        print(f"✗ Error enqueueing jobs: {e}")
        raise


def wait_for_queue_drain(max_wait: int) -> Dict[str, Any]:
    """Wait for indexing queue to drain and measure time"""
    print(f"Waiting for queue to drain (max {max_wait}s)...")
    
    try:
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        redis_client.ping()
    except Exception as e:
        print(f"✗ Error connecting to Redis: {e}")
        return {"error": str(e)}
    
    start_time = time.time()
    last_queue_size = None
    
    while time.time() - start_time < max_wait:
        queue_size = redis_client.llen(REDIS_QUEUE_NAME)
        
        if queue_size == 0:
            elapsed = time.time() - start_time
            print(f"✓ Queue drained in {elapsed:.2f} seconds")
            return {
                "queue_drain_time_seconds": elapsed,
                "success": True
            }
        
        if last_queue_size != queue_size:
            print(f"  Queue size: {queue_size} (elapsed: {time.time() - start_time:.1f}s)")
            last_queue_size = queue_size
        
        time.sleep(5)
    
    elapsed = time.time() - start_time
    final_queue_size = redis_client.llen(REDIS_QUEUE_NAME)
    print(f"✗ Timeout: Queue not drained after {elapsed:.2f}s (remaining: {final_queue_size})")
    return {
        "queue_drain_time_seconds": elapsed,
        "success": False,
        "final_queue_size": final_queue_size,
        "timeout": True
    }


def measure_retrieval_latency(num_retrievals: int) -> Dict[str, Any]:
    """Measure retrieval latency with p50 and p95"""
    print(f"Measuring retrieval latency ({num_retrievals} requests)...")
    
    latencies = []
    queries = [
        "benchmark test query",
        "performance measurement",
        "retrieval latency test",
        "similarity search",
        "vector search query"
    ]
    
    for i in range(num_retrievals):
        query = random.choice(queries)
        
        start_time = time.time()
        try:
            response = requests.post(
                f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
                json={
                    "tenant_id": "benchmark-tenant",
                    "employee": "benchmark-employee",
                    "query": query,
                    "top_k": 5
                },
                timeout=30
            )
            
            elapsed = time.time() - start_time
            
            if response.status_code == 200:
                latencies.append(elapsed * 1000)  # Convert to milliseconds
            else:
                print(f"  Warning: Retrieval {i+1} returned {response.status_code}")
        except Exception as e:
            print(f"  Warning: Error in retrieval {i+1}: {e}")
        
        if (i + 1) % 10 == 0:
            print(f"  Completed {i+1}/{num_retrievals} retrievals...")
    
    if not latencies:
        return {"error": "No successful retrievals"}
    
    latencies.sort()
    p50 = statistics.median(latencies)
    p95 = latencies[int(len(latencies) * 0.95)] if len(latencies) > 1 else latencies[0]
    p99 = latencies[int(len(latencies) * 0.99)] if len(latencies) > 1 else latencies[0]
    mean = statistics.mean(latencies)
    min_latency = min(latencies)
    max_latency = max(latencies)
    
    print(f"✓ Retrieval latency (ms): mean={mean:.2f}, p50={p50:.2f}, p95={p95:.2f}, p99={p99:.2f}")
    
    return {
        "num_retrievals": len(latencies),
        "latency_ms": {
            "mean": round(mean, 2),
            "p50": round(p50, 2),
            "p95": round(p95, 2),
            "p99": round(p99, 2),
            "min": round(min_latency, 2),
            "max": round(max_latency, 2)
        }
    }


def verify_redis_queue_empty() -> bool:
    """Verify that Redis queue is empty"""
    try:
        redis_client = redis.from_url(REDIS_URL, decode_responses=True)
        redis_client.ping()
        queue_size = redis_client.llen(REDIS_QUEUE_NAME)
        return queue_size == 0
    except Exception as e:
        print(f"✗ Error checking Redis queue: {e}")
        return False


def main():
    """Main benchmark execution"""
    # Load thresholds
    thresholds = load_thresholds()
    
    print("=" * 60)
    print("Baseline Performance Benchmark")
    print("=" * 60)
    print(f"Configuration:")
    print(f"  Artifacts: {NUM_ARTIFACTS}")
    print(f"  Size range: {MIN_SIZE_KB}-{MAX_SIZE_KB} KB")
    print(f"  Retrievals: {NUM_RETRIEVALS}")
    print(f"  Max indexing time: {MAX_INDEXING_TIME}s")
    print()
    
    benchmark_start = time.time()
    results = {
        "timestamp": datetime.utcnow().isoformat(),
        "configuration": {
            "num_artifacts": NUM_ARTIFACTS,
            "min_size_kb": MIN_SIZE_KB,
            "max_size_kb": MAX_SIZE_KB,
            "num_retrievals": NUM_RETRIEVALS,
            "max_indexing_time": MAX_INDEXING_TIME
        },
        "thresholds": thresholds,
        "results": {}
    }
    
    try:
        # Step 1: Create artifacts
        artifact_creation_start = time.time()
        artifact_ids = create_artifacts(NUM_ARTIFACTS)
        artifact_creation_time = time.time() - artifact_creation_start
        results["results"]["artifact_creation"] = {
            "num_created": len(artifact_ids),
            "time_seconds": round(artifact_creation_time, 2)
        }
        
        if not artifact_ids:
            print("✗ No artifacts created, aborting benchmark")
            sys.exit(1)
        
        # Step 2: Enqueue indexing jobs
        enqueue_start = time.time()
        enqueue_indexing_jobs(artifact_ids)
        enqueue_time = time.time() - enqueue_start
        results["results"]["job_enqueue"] = {
            "num_jobs": len(artifact_ids),
            "time_seconds": round(enqueue_time, 2)
        }
        
        # Step 3: Wait for queue to drain
        indexing_results = wait_for_queue_drain(MAX_INDEXING_TIME)
        results["results"]["indexing"] = indexing_results
        
        if not indexing_results.get("success", False):
            print("✗ Indexing did not complete within timeout")
            results["results"]["indexing"]["error"] = "Timeout"
        
        # Step 4: Measure retrieval latency
        retrieval_results = measure_retrieval_latency(NUM_RETRIEVALS)
        results["results"]["retrieval"] = retrieval_results
        
        # Step 5: Verify queue is empty
        queue_empty = verify_redis_queue_empty()
        results["results"]["queue_verification"] = {
            "queue_empty": queue_empty
        }
        
        # Total time
        total_time = time.time() - benchmark_start
        results["results"]["total_time_seconds"] = round(total_time, 2)
        
        # Check thresholds
        pass_thresholds, threshold_reasons = check_thresholds(results, thresholds)
        
        # Success criteria
        success = (
            indexing_results.get("success", False) and
            queue_empty and
            total_time < MAX_INDEXING_TIME and
            pass_thresholds
        )
        results["pass"] = pass_thresholds
        results["success"] = success
        if threshold_reasons:
            results["reasons"] = threshold_reasons
        
        # Save results
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT_FILE, 'w') as f:
            json.dump(results, f, indent=2)
        
        print()
        print("=" * 60)
        print("Benchmark Results")
        print("=" * 60)
        print(f"Total time: {total_time:.2f}s")
        print(f"Indexing: {indexing_results.get('queue_drain_time_seconds', 'N/A')}s")
        if "latency_ms" in retrieval_results:
            print(f"Retrieval p50: {retrieval_results['latency_ms']['p50']}ms")
            print(f"Retrieval p95: {retrieval_results['latency_ms']['p95']}ms")
        print(f"Queue empty: {queue_empty}")
        print(f"Success: {success}")
        print(f"Results saved to: {OUTPUT_FILE}")
        print()
        
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n✗ Benchmark interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Benchmark failed: {e}")
        results["error"] = str(e)
        results["success"] = False
        
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT_FILE, 'w') as f:
            json.dump(results, f, indent=2)
        
        sys.exit(1)


if __name__ == "__main__":
    main()

