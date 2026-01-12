#!/bin/bash
# Baseline Release Script
# Generates release notes and proposes git tag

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
BENCHMARK_FILE="$LOG_DIR/benchmark.json"
RELEASE_NOTES_FILE="$PROJECT_ROOT/docs/release_notes.md"
DO_TAG="${DO_TAG:-false}"

echo -e "${BLUE}========================================${NC}"
echo -e "${BLUE}Baseline Release${NC}"
echo -e "${BLUE}========================================${NC}"
echo ""

# Check if manifest exists
if [ ! -f "$MANIFEST_FILE" ]; then
    echo -e "${RED}Error: Manifest file not found: ${MANIFEST_FILE}${NC}"
    echo "Run 'make verify' first to generate the manifest."
    exit 1
fi

# Check go/no-go status
cd "$PROJECT_ROOT"
if ! python3 scripts/go_no_go.py > /dev/null 2>&1; then
    echo -e "${RED}✗ Go/No-Go check failed${NC}"
    echo "System is not ready for release. Run 'make go-no-go' for details."
    exit 1
fi

# Load manifest
MANIFEST_STATUS=$(python3 -c "import json; print(json.load(open('$MANIFEST_FILE'))['summary']['status'])")
if [ "$MANIFEST_STATUS" != "GO" ] && [ "$MANIFEST_STATUS" != "GO_WITH_WARN" ]; then
    echo -e "${RED}✗ Gate status is ${MANIFEST_STATUS}, not GO or GO_WITH_WARN${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Gate status: ${MANIFEST_STATUS}${NC}"
echo ""

# Get commit hash
COMMIT_HASH=$(cd "$PROJECT_ROOT" && git rev-parse HEAD 2>/dev/null || echo "unknown")
SHORT_HASH=$(echo "$COMMIT_HASH" | cut -c1-8)

# Get current date
RELEASE_DATE=$(date -u +"%Y-%m-%d")

# Generate release notes
echo -e "${YELLOW}Generating release notes...${NC}"

cat > "$RELEASE_NOTES_FILE" <<EOF
# Release Notes

**Version:** v0.1-mvp-gated  
**Date:** ${RELEASE_DATE}  
**Commit:** ${SHORT_HASH} (${COMMIT_HASH})

## Gate Status

${MANIFEST_STATUS}

## Benchmark Summary

EOF

# Add benchmark summary if available
if [ -f "$BENCHMARK_FILE" ]; then
    python3 <<PYTHON >> "$RELEASE_NOTES_FILE"
import json
with open('$BENCHMARK_FILE', 'r') as f:
    bench = json.load(f)
    
if 'results' in bench:
    results = bench['results']
    
    if 'indexing' in results:
        idx = results['indexing']
        print(f"- **Queue Drain Time:** {idx.get('queue_drain_time_seconds', 'N/A')}s")
    
    if 'retrieval' in results and 'latency_ms' in results['retrieval']:
        ret = results['retrieval']['latency_ms']
        print(f"- **Retrieval p50:** {ret.get('p50', 'N/A')}ms")
        print(f"- **Retrieval p95:** {ret.get('p95', 'N/A')}ms")
    
    if 'total_time_seconds' in results:
        print(f"- **Total Time:** {results['total_time_seconds']}s")
    
    if bench.get('pass', False):
        print("\n✓ All benchmark thresholds met")
    else:
        print("\n✗ Some benchmark thresholds not met")
        if 'reasons' in bench:
            for reason in bench['reasons']:
                print(f"  - {reason}")
PYTHON
else
    echo "Benchmark results not available" >> "$RELEASE_NOTES_FILE"
fi

cat >> "$RELEASE_NOTES_FILE" <<EOF

## Test Summary

EOF

# Add test summary from manifest
python3 <<PYTHON >> "$RELEASE_NOTES_FILE"
import json
with open('$MANIFEST_FILE', 'r') as f:
    manifest = json.load(f)
    
summary = manifest.get('summary', {})
print(f"- **Total Tests:** {summary.get('total', 0)}")
print(f"- **Passed:** {summary.get('passed', 0)}")
print(f"- **Failed:** {summary.get('failed', 0)}")
print(f"- **Warned:** {summary.get('warned', 0)}")
print(f"- **Blocking Failed:** {summary.get('blocking_failed', 0)}")
PYTHON

echo ""
echo -e "${GREEN}✓ Release notes generated: ${RELEASE_NOTES_FILE}${NC}"
echo ""

# Propose tag
TAG_NAME="v0.1-mvp-gated"
echo -e "${YELLOW}Proposed tag: ${TAG_NAME}${NC}"
echo ""
echo "To create the tag, run:"
echo -e "${BLUE}  git tag -a ${TAG_NAME} -m \"Baseline MVP release - Gate ${MANIFEST_STATUS}\"${NC}"
echo -e "${BLUE}  git push origin ${TAG_NAME}${NC}"
echo ""

# Create tag if DO_TAG is true
if [ "$DO_TAG" = "true" ]; then
    echo -e "${YELLOW}Creating tag (DO_TAG=true)...${NC}"
    git tag -a "$TAG_NAME" -m "Baseline MVP release - Gate ${MANIFEST_STATUS}" || {
        echo -e "${RED}✗ Failed to create tag${NC}"
        exit 1
    }
    echo -e "${GREEN}✓ Tag created: ${TAG_NAME}${NC}"
    echo -e "${YELLOW}Note: Tag not pushed. Run 'git push origin ${TAG_NAME}' to push.${NC}"
else
    echo -e "${YELLOW}Tag not created (set DO_TAG=true to create tag)${NC}"
fi

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Baseline Release Complete${NC}"
echo -e "${GREEN}========================================${NC}"

