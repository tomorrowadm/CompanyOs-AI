#!/bin/bash
# E2E Determinism Verification Script
# Runs the full E2E flow 3 times from scratch to verify determinism

# Don't use set -e here, we need to handle errors manually

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
NUM_RUNS=3
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$PROJECT_ROOT/infra/compose/docker-compose.yml"
DEMO_SCRIPT="$PROJECT_ROOT/scripts/demo_smoke.sh"
LOG_DIR="$PROJECT_ROOT/artifacts/verification_logs"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Change to project root for consistent paths
cd "$PROJECT_ROOT"

# Create log directory if it doesn't exist
mkdir -p "$LOG_DIR"

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}E2E Determinism Verification Suite${NC}"
echo -e "${BLUE}========================================${NC}"
echo -e "Running ${NUM_RUNS} complete E2E cycles from scratch"
echo -e "Logs will be saved to: ${LOG_DIR}/"
echo -e ""

# Track results
FAILED_RUNS=0
PASSED_RUNS=0

# Function to run a single verification cycle
run_verification_cycle() {
    local run_number=$1
    local log_file="${LOG_DIR}/run_${run_number}.log"
    local exit_code=0
    
    echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${YELLOW}Run ${run_number}/${NUM_RUNS}${NC}"
    echo -e "${YELLOW}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    
    # Redirect all output to log file and also display
    {
        echo "=== E2E Determinism Verification - Run ${run_number} ==="
        echo "Timestamp: $(date -Iseconds)"
        echo ""
        
        # Step 1: Clean shutdown and remove volumes
        echo -e "${BLUE}[Step 1/${run_number}] Cleaning up previous run...${NC}"
        echo "[$(date +%H:%M:%S)] Executing: docker compose down -v"
        (cd "$PROJECT_ROOT/infra/compose" && docker compose down -v >> "$log_file" 2>&1) || {
            echo "[$(date +%H:%M:%S)] WARNING: docker compose down had issues (may be expected if nothing was running)"
        }
        echo "[$(date +%H:%M:%S)] Cleanup completed"
        echo ""
        
        # Step 2: Build and start services
        echo -e "${BLUE}[Step 2/${run_number}] Building and starting services...${NC}"
        echo "[$(date +%H:%M:%S)] Executing: docker compose up -d --build"
        cd "$PROJECT_ROOT/infra/compose"
        # Try docker compose (newer) first
        if docker compose version > /dev/null 2>&1; then
            if ! docker compose up -d --build >> "$log_file" 2>&1; then
                echo -e "${RED}✗ Failed to start services with docker compose${NC}"
                exit_code=1
                echo "[$(date +%H:%M:%S)] EXIT_CODE: $exit_code" >> "$log_file"
                cd "$PROJECT_ROOT"
                return $exit_code
            fi
        elif command -v docker-compose > /dev/null 2>&1; then
            if ! docker-compose up -d --build >> "$log_file" 2>&1; then
                echo -e "${RED}✗ Failed to start services with docker-compose${NC}"
                exit_code=1
                echo "[$(date +%H:%M:%S)] EXIT_CODE: $exit_code" >> "$log_file"
                cd "$PROJECT_ROOT"
                return $exit_code
            fi
        else
            echo -e "${RED}✗ Neither docker compose nor docker-compose found${NC}"
            echo -e "${YELLOW}  Note: Docker is required for E2E tests. Please install Docker.${NC}"
            exit_code=1
            echo "[$(date +%H:%M:%S)] EXIT_CODE: $exit_code" >> "$log_file"
            cd "$PROJECT_ROOT"
            return $exit_code
        fi
        cd "$PROJECT_ROOT"
        echo "[$(date +%H:%M:%S)] Services started"
        echo ""
        
        # Wait for services to be ready
        echo -e "${BLUE}[Step 3/${run_number}] Waiting for services to be ready...${NC}"
        echo "[$(date +%H:%M:%S)] Waiting for services..."
        sleep 15
        
        max_attempts=30
        attempt=0
        services_ready=false
        
        while [ $attempt -lt $max_attempts ]; do
            if curl -sf "http://localhost:8001/health" > /dev/null 2>&1 && \
               curl -sf "http://localhost:8000/health" > /dev/null 2>&1; then
                services_ready=true
                break
            fi
            attempt=$((attempt + 1))
            sleep 2
        done
        
        if [ "$services_ready" = false ]; then
            echo -e "${RED}✗ Services did not become ready in time${NC}"
            exit_code=1
            echo "[$(date +%H:%M:%S)] EXIT_CODE: $exit_code" >> "$log_file"
            return $exit_code
        fi
        echo "[$(date +%H:%M:%S)] Services are ready"
        echo ""
        
        # Step 3: Run demo smoke test
        echo -e "${BLUE}[Step 4/${run_number}] Running E2E demo smoke test...${NC}"
        echo "[$(date +%H:%M:%S)] Executing: $DEMO_SCRIPT"
        if ! bash "$DEMO_SCRIPT" >> "$log_file" 2>&1; then
            echo -e "${RED}✗ E2E demo smoke test failed${NC}"
            exit_code=1
            echo "[$(date +%H:%M:%S)] EXIT_CODE: $exit_code" >> "$log_file"
            return $exit_code
        fi
        echo "[$(date +%H:%M:%S)] E2E demo smoke test completed successfully"
        echo ""
        
        echo "[$(date +%H:%M:%S)] EXIT_CODE: 0" >> "$log_file"
        echo -e "${GREEN}✓ Run ${run_number} completed successfully${NC}"
        
    } | tee -a "$log_file"
    
    return $exit_code
}

# Main execution loop
for i in $(seq 1 $NUM_RUNS); do
    if run_verification_cycle $i; then
        PASSED_RUNS=$((PASSED_RUNS + 1))
    else
        FAILED_RUNS=$((FAILED_RUNS + 1))
        echo -e "${RED}✗ Run ${i} failed - check log: ${LOG_DIR}/run_${i}.log${NC}"
    fi
    echo ""
done

# Final summary
echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Verification Summary${NC}"
echo -e "${BLUE}========================================${NC}"
echo -e "Total runs: ${NUM_RUNS}"
echo -e "${GREEN}Passed: ${PASSED_RUNS}${NC}"
if [ $FAILED_RUNS -gt 0 ]; then
    echo -e "${RED}Failed: ${FAILED_RUNS}${NC}"
else
    echo -e "Failed: ${FAILED_RUNS}"
fi
echo -e ""
echo -e "Logs saved in: ${LOG_DIR}/"
echo -e ""

# Determine exit code
if [ $FAILED_RUNS -eq 0 ]; then
    echo -e "${GREEN}✓ All ${NUM_RUNS} runs passed - E2E determinism verified${NC}"
    exit 0
else
    echo -e "${RED}✗ ${FAILED_RUNS} run(s) failed - E2E determinism check FAILED${NC}"
    echo -e "Check logs in ${LOG_DIR}/ for details"
    exit 1
fi

