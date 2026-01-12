#!/bin/bash
# Script to run make verify and automatically fix issues recursively

set -e

MAX_ITERATIONS=10
ITERATION=0

echo "=========================================="
echo "Running Master Verification Gate with Auto-Fix"
echo "=========================================="
echo ""

while [ $ITERATION -lt $MAX_ITERATIONS ]; do
    ITERATION=$((ITERATION + 1))
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "Iteration $ITERATION/$MAX_ITERATIONS"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""
    
    # Run make verify and capture output
    if make verify 2>&1 | tee /tmp/verify_iteration_${ITERATION}.log; then
        echo ""
        echo "=========================================="
        echo "✓ All verifications PASSED after $ITERATION iteration(s)"
        echo "=========================================="
        exit 0
    else
        echo ""
        echo "✗ Some verifications failed. Analyzing failures..."
        
        # Check for common issues and try to fix them
        FAILED=false
        
        # Check if services need to be started
        if grep -q "Connection refused\|connection to server.*failed" /tmp/verify_iteration_${ITERATION}.log; then
            echo "  → Services not running. Starting services..."
            make up > /dev/null 2>&1 || true
            sleep 15
            FAILED=true
        fi
        
        # Check for pytest not found
        if grep -q "pytest.*command not found\|pytest.*not found" /tmp/verify_iteration_${ITERATION}.log; then
            echo "  → pytest not found. Installing dependencies..."
            pip3 install -q pytest requests psycopg2-binary boto3 pyyaml 2>&1 | tail -5 || true
            FAILED=true
        fi
        
        # Check for docker compose issues
        if grep -q "docker compose.*failed\|docker-compose.*failed" /tmp/verify_iteration_${ITERATION}.log; then
            echo "  → Docker compose issues detected. Checking..."
            FAILED=true
        fi
        
        if [ "$FAILED" = false ]; then
            echo "  → No auto-fixable issues detected. Manual intervention may be required."
            echo ""
            echo "Last iteration log saved to: /tmp/verify_iteration_${ITERATION}.log"
            exit 1
        fi
        
        echo "  → Applied fixes. Retrying..."
        echo ""
        sleep 5
    fi
done

echo ""
echo "=========================================="
echo "✗ Maximum iterations reached ($MAX_ITERATIONS)"
echo "=========================================="
echo "Last iteration log saved to: /tmp/verify_iteration_${ITERATION}.log"
exit 1

