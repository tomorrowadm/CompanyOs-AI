#!/bin/bash
# Verification Gate Script
# Executes all verification tests and generates gate manifest

set -e

# Colors
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
LOG_DIR="$PROJECT_ROOT/artifacts/verification_logs"
MANIFEST_FILE="$LOG_DIR/gate_manifest.json"

# Create log directory
mkdir -p "$LOG_DIR"

# Blocking tests (must pass)
BLOCKING_TESTS=(
    "verify-tenant"
    "verify-artifacts"
    "verify-indexer"
    "verify-restart"
)

# Non-blocking tests (warnings allowed)
NON_BLOCKING_TESTS=(
    "verify-perf"
    "verify-dlp"
)

# All tests in order
ALL_TESTS=(
    "verify-e2e"
    "verify-artifacts"
    "verify-indexer"
    "verify-retrieve"
    "verify-tenant"
    "verify-policy"
    "verify-dlp"
    "verify-approvals"
    "verify-perf"
    "verify-restart"
)

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Verification Gate${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Initialize manifest
manifest=$(cat <<EOF
{
  "timestamp": "$(date -u +"%Y-%m-%dT%H:%M:%SZ")",
  "commit_hash": "$(cd "$PROJECT_ROOT" && git rev-parse HEAD 2>/dev/null || echo "unknown")",
  "tests": [],
  "summary": {
    "total": 0,
    "passed": 0,
    "failed": 0,
    "warned": 0,
    "blocking_failed": 0,
    "status": "UNKNOWN"
  }
}
EOF
)

# Function to run a test and record result
run_test() {
    local test_name=$1
    local is_blocking=$2
    
    echo -e "${YELLOW}Running ${test_name}...${NC}"
    
    start_time=$(date +%s)
    exit_code=0
    status="PASS"
    
    # Run test (capture output but don't show unless it fails)
    if make "$test_name" > "$LOG_DIR/${test_name}.log" 2>&1; then
        duration=$(($(date +%s) - start_time))
        echo -e "${GREEN}✓ ${test_name} PASSED (${duration}s)${NC}"
    else
        exit_code=$?
        duration=$(($(date +%s) - start_time))
        
        if [ "$is_blocking" = "true" ]; then
            status="FAIL"
            echo -e "${RED}✗ ${test_name} FAILED (${duration}s)${NC}"
            echo -e "${RED}  (Blocking test - this will cause gate failure)${NC}"
        else
            status="WARN"
            echo -e "${YELLOW}⚠ ${test_name} FAILED (${duration}s)${NC}"
            echo -e "${YELLOW}  (Non-blocking test - warning only)${NC}"
        fi
    fi
    
    # Add to manifest
    manifest=$(echo "$manifest" | jq --arg name "$test_name" \
        --arg status "$status" \
        --argjson duration "$duration" \
        --argjson exit_code "$exit_code" \
        '.tests += [{
            "name": $name,
            "status": $status,
            "duration_seconds": $duration,
            "exit_code": $exit_code,
            "is_blocking": ($name | IN($ARGS.positional[]))
        }]' --args "${BLOCKING_TESTS[@]}")
    
    return $exit_code
}

# Run all tests
cd "$PROJECT_ROOT"

total_tests=${#ALL_TESTS[@]}
passed=0
failed=0
warned=0
blocking_failed=0

for test in "${ALL_TESTS[@]}"; do
    is_blocking=false
    for blocking in "${BLOCKING_TESTS[@]}"; do
        if [ "$test" = "$blocking" ]; then
            is_blocking=true
            break
        fi
    done
    
    if run_test "$test" "$is_blocking"; then
        passed=$((passed + 1))
    else
        if [ "$is_blocking" = "true" ]; then
            failed=$((failed + 1))
            blocking_failed=$((blocking_failed + 1))
        else
            warned=$((warned + 1))
        fi
    fi
    
    echo ""
done

# Calculate final status
final_status="GO"
if [ $blocking_failed -gt 0 ]; then
    final_status="NO_GO"
elif [ $warned -gt 0 ]; then
    final_status="GO_WITH_WARN"
fi

# Update manifest summary
manifest=$(echo "$manifest" | jq --argjson total "$total_tests" \
    --argjson passed "$passed" \
    --argjson failed "$failed" \
    --argjson warned "$warned" \
    --argjson blocking_failed "$blocking_failed" \
    --arg status "$final_status" \
    '.summary = {
        "total": $total,
        "passed": $passed,
        "failed": $failed,
        "warned": $warned,
        "blocking_failed": $blocking_failed,
        "status": $status
    }')

# Save manifest
echo "$manifest" | jq '.' > "$MANIFEST_FILE"

# Print summary
echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Verification Gate Summary${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""
echo -e "Total tests: ${total_tests}"
echo -e "${GREEN}Passed: ${passed}${NC}"
if [ $failed -gt 0 ]; then
    echo -e "${RED}Failed: ${failed}${NC}"
fi
if [ $warned -gt 0 ]; then
    echo -e "${YELLOW}Warned: ${warned}${NC}"
fi
echo ""
echo -e "Final Status: ${final_status}"
echo -e "Manifest saved to: ${MANIFEST_FILE}"
echo ""

# Exit with appropriate code
if [ "$final_status" = "NO_GO" ]; then
    echo -e "${RED}✗ Gate FAILED - blocking tests failed${NC}"
    exit 1
elif [ "$final_status" = "GO_WITH_WARN" ]; then
    echo -e "${YELLOW}⚠ Gate PASSED with warnings${NC}"
    exit 0
else
    echo -e "${GREEN}✓ Gate PASSED${NC}"
    exit 0
fi

