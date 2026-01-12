#!/bin/bash
# Performance Verification Script

set -e

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Configuration
MAX_TIME_MINUTES="${BENCHMARK_MAX_TIME_MINUTES:-10}"
MAX_TIME_SECONDS=$((MAX_TIME_MINUTES * 60))
COMPOSE_FILE="${COMPOSE_FILE:-infra/compose/docker-compose.yml}"
OUTPUT_DIR="artifacts/verification_logs"

echo -e "${YELLOW}========================================${NC}"
echo -e "${YELLOW}Performance Verification${NC}"
echo -e "${YELLOW}========================================${NC}"
echo -e "Max time: ${MAX_TIME_MINUTES} minutes"
echo -e ""

# Track container states before benchmark
echo -e "${YELLOW}[1/5] Checking initial container states...${NC}"
./scripts/collect_container_stats.sh
INITIAL_STATS="${OUTPUT_DIR}/container_stats_$(date +%Y%m%d_%H%M%S).json"

# Get initial container IDs
INITIAL_CONTAINER_IDS=$(docker ps --format "{{.ID}}" --filter "name=pipelines-gateway" --filter "name=artifact-service" --filter "name=indexer-worker" 2>/dev/null || echo "")

echo -e "${GREEN}✓ Initial state captured${NC}"
echo ""

# Run benchmark
echo -e "${YELLOW}[2/5] Running baseline benchmark...${NC}"
BENCHMARK_START=$(date +%s)

if ! python3 scripts/benchmark_baseline.py; then
    echo -e "${RED}✗ Benchmark failed${NC}"
    exit 1
fi

BENCHMARK_END=$(date +%s)
BENCHMARK_DURATION=$((BENCHMARK_END - BENCHMARK_START))

echo -e "${GREEN}✓ Benchmark completed in ${BENCHMARK_DURATION}s${NC}"
echo ""

# Check time limit
if [ $BENCHMARK_DURATION -gt $MAX_TIME_SECONDS ]; then
    echo -e "${RED}✗ Benchmark exceeded time limit: ${BENCHMARK_DURATION}s > ${MAX_TIME_SECONDS}s${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Benchmark completed within time limit${NC}"
echo ""

# Collect final stats
echo -e "${YELLOW}[3/5] Collecting final container statistics...${NC}"
./scripts/collect_container_stats.sh
FINAL_STATS="${OUTPUT_DIR}/container_stats_$(date +%Y%m%d_%H%M%S).json"

echo -e "${GREEN}✓ Final state captured${NC}"
echo ""

# Check for container restarts/crashes
echo -e "${YELLOW}[4/5] Checking for container restarts/crashes...${NC}"
FINAL_CONTAINER_IDS=$(docker ps --format "{{.ID}}" --filter "name=pipelines-gateway" --filter "name=artifact-service" --filter "name=indexer-worker" 2>/dev/null || echo "")

RESTARTED=false
if [ -n "$INITIAL_CONTAINER_IDS" ] && [ -n "$FINAL_CONTAINER_IDS" ]; then
    for initial_id in $INITIAL_CONTAINER_IDS; do
        if ! echo "$FINAL_CONTAINER_IDS" | grep -q "$initial_id"; then
            RESTARTED=true
            break
        fi
    done
fi

if [ "$RESTARTED" = true ]; then
    echo -e "${RED}✗ Container restart detected${NC}"
    exit 1
fi

echo -e "${GREEN}✓ No container restarts detected${NC}"
echo ""

# Verify Redis queue is empty
echo -e "${YELLOW}[5/5] Verifying Redis queue is empty...${NC}"
REDIS_URL="${REDIS_URL:-redis://:redis@localhost:6379/0}"
REDIS_QUEUE_NAME="${REDIS_QUEUE_NAME:-index_jobs}"

QUEUE_SIZE=$(python3 -c "
import redis
import sys
try:
    r = redis.from_url('${REDIS_URL}', decode_responses=True)
    size = r.llen('${REDIS_QUEUE_NAME}')
    print(size)
except Exception as e:
    print(f'Error: {e}', file=sys.stderr)
    sys.exit(1)
" 2>/dev/null || echo "-1")

if [ "$QUEUE_SIZE" = "-1" ]; then
    echo -e "${RED}✗ Error checking Redis queue${NC}"
    exit 1
fi

if [ "$QUEUE_SIZE" -ne 0 ]; then
    echo -e "${RED}✗ Redis queue not empty: ${QUEUE_SIZE} items remaining${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Redis queue is empty${NC}"
echo ""

# Summary
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Performance Verification PASSED${NC}"
echo -e "${GREEN}========================================${NC}"
echo -e "Benchmark duration: ${BENCHMARK_DURATION}s"
echo -e "Time limit: ${MAX_TIME_SECONDS}s"
echo -e "Container restarts: None"
echo -e "Redis queue: Empty"
echo -e ""
echo -e "Results saved in: ${OUTPUT_DIR}/"
echo -e ""

exit 0

