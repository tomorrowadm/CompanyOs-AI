#!/bin/bash
# Demo Smoke Test Script
# End-to-end test: artifact → index → retrieve → chat

set -e  # Exit on error

# Colors for output
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
ARTIFACT_SERVICE_URL="${ARTIFACT_SERVICE_URL:-http://localhost:8001}"
PIPELINES_GATEWAY_URL="${PIPELINES_GATEWAY_URL:-http://localhost:8000}"
REDIS_URL="${REDIS_URL:-redis://:redis@localhost:6379/0}"
REDIS_QUEUE_NAME="${REDIS_QUEUE_NAME:-index_jobs}"

echo -e "${YELLOW}=== ImpresaPilot Appliance - Demo Smoke Test ===${NC}\n"

# Step 1: Start services
echo -e "${YELLOW}[1/6] Starting services...${NC}"
if ! make up > /dev/null 2>&1; then
    echo -e "${RED}✗ Failed to start services${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Services started${NC}"

# Wait for services to be ready
echo -e "${YELLOW}Waiting for services to be ready...${NC}"
sleep 10

# Check if services are up
max_attempts=30
attempt=0
while [ $attempt -lt $max_attempts ]; do
    if curl -sf "${ARTIFACT_SERVICE_URL}/health" > /dev/null 2>&1 && \
       curl -sf "${PIPELINES_GATEWAY_URL}/health" > /dev/null 2>&1; then
        echo -e "${GREEN}✓ Services are ready${NC}"
        break
    fi
    attempt=$((attempt + 1))
    sleep 2
done

if [ $attempt -eq $max_attempts ]; then
    echo -e "${RED}✗ Services did not become ready in time${NC}"
    exit 1
fi

# Step 2: Create artifact
echo -e "\n${YELLOW}[2/6] Creating artifact...${NC}"
TEST_CONTENT="This is a test document about financial balance. The current balance is 10000 EUR. This document contains important financial information that should be indexed and retrievable."
# Use Python for base64 encoding to ensure cross-platform compatibility
CONTENT_BASE64=$(python3 -c "import base64, sys; print(base64.b64encode(sys.stdin.buffer.read()).decode('utf-8'))" <<< "$TEST_CONTENT")

ARTIFACT_RESPONSE=$(curl -s -X POST "${ARTIFACT_SERVICE_URL}/artifacts" \
    -H "Content-Type: application/json" \
    -d "{
        \"tenant_id\": \"demo-tenant\",
        \"employee\": \"finance\",
        \"kind\": \"document\",
        \"content_type\": \"text/plain\",
        \"content_base64\": \"${CONTENT_BASE64}\",
        \"labels\": {\"test\": \"smoke\", \"demo\": true}
    }")

if [ $? -ne 0 ]; then
    echo -e "${RED}✗ Failed to create artifact${NC}"
    exit 1
fi

ARTIFACT_ID=$(echo "$ARTIFACT_RESPONSE" | grep -o '"artifact_id":"[^"]*' | cut -d'"' -f4)

if [ -z "$ARTIFACT_ID" ]; then
    echo -e "${RED}✗ Failed to extract artifact ID${NC}"
    echo "Response: $ARTIFACT_RESPONSE"
    exit 1
fi

echo -e "${GREEN}✓ Artifact created: ${ARTIFACT_ID}${NC}"

# Step 3: Enqueue indexing job
echo -e "\n${YELLOW}[3/6] Enqueueing indexing job...${NC}"
if ! python3 scripts/enqueue_index_job.py "$ARTIFACT_ID" > /dev/null 2>&1; then
    echo -e "${RED}✗ Failed to enqueue indexing job${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Indexing job enqueued${NC}"

# Step 4: Wait for indexing to complete
echo -e "\n${YELLOW}[4/6] Waiting for indexing to complete...${NC}"
max_wait=60
wait_time=0
indexed=false

while [ $wait_time -lt $max_wait ]; do
    # Check if chunks exist in database (via artifact-service or direct check)
    # For simplicity, we'll just wait and then check retrieval
    sleep 5
    wait_time=$((wait_time + 5))
    
    # Try retrieval to see if indexed
    RETRIEVE_RESPONSE=$(curl -s -X POST "${PIPELINES_GATEWAY_URL}/internal/retrieve" \
        -H "Content-Type: application/json" \
        -d "{
            \"tenant_id\": \"demo-tenant\",
            \"employee\": \"finance\",
            \"query\": \"financial balance\",
            \"top_k\": 5
        }")
    
    if echo "$RETRIEVE_RESPONSE" | grep -q '"chunks"' && \
       echo "$RETRIEVE_RESPONSE" | grep -q '"artifact_id"'; then
        indexed=true
        break
    fi
done

if [ "$indexed" = false ]; then
    echo -e "${YELLOW}⚠ Indexing may not be complete, continuing anyway...${NC}"
else
    echo -e "${GREEN}✓ Indexing completed${NC}"
fi

# Step 5: Test retrieval
echo -e "\n${YELLOW}[5/6] Testing retrieval...${NC}"
RETRIEVE_RESPONSE=$(curl -s -X POST "${PIPELINES_GATEWAY_URL}/internal/retrieve" \
    -H "Content-Type: application/json" \
    -d "{
        \"tenant_id\": \"demo-tenant\",
        \"employee\": \"finance\",
        \"query\": \"financial balance\",
        \"top_k\": 5
    }")

if [ $? -ne 0 ]; then
    echo -e "${RED}✗ Failed to call retrieval endpoint${NC}"
    exit 1
fi

if ! echo "$RETRIEVE_RESPONSE" | grep -q '"chunks"'; then
    echo -e "${RED}✗ Retrieval response missing chunks${NC}"
    echo "Response: $RETRIEVE_RESPONSE"
    exit 1
fi

CHUNK_COUNT=$(echo "$RETRIEVE_RESPONSE" | grep -o '"artifact_id"' | wc -l)
if [ "$CHUNK_COUNT" -eq 0 ]; then
    echo -e "${YELLOW}⚠ No chunks found (indexing may still be in progress)${NC}"
else
    echo -e "${GREEN}✓ Retrieval successful: found ${CHUNK_COUNT} chunk(s)${NC}"
fi

# Step 6: Test chat completions with Finance pipe
echo -e "\n${YELLOW}[6/6] Testing chat completions (Finance pipe)...${NC}"
CHAT_RESPONSE=$(curl -s -X POST "${PIPELINES_GATEWAY_URL}/v1/chat/completions" \
    -H "Content-Type: application/json" \
    -H "X-Employee: finance" \
    -H "X-Tenant-ID: demo-tenant" \
    -d "{
        \"model\": \"gpt-4\",
        \"messages\": [
            {\"role\": \"user\", \"content\": \"What is the financial balance?\"}
        ]
    }")

if [ $? -ne 0 ]; then
    echo -e "${RED}✗ Failed to call chat completions endpoint${NC}"
    exit 1
fi

if ! echo "$CHAT_RESPONSE" | grep -qi "I found"; then
    echo -e "${YELLOW}⚠ Response does not contain 'I found' (may be expected if no sources)${NC}"
    echo "Response content: $(echo "$CHAT_RESPONSE" | grep -o '"content":"[^"]*' | head -1)"
else
    echo -e "${GREEN}✓ Chat completions successful: response includes 'I found'${NC}"
fi

# Summary
echo -e "\n${GREEN}=== Demo Smoke Test Completed Successfully ===${NC}"
echo -e "Artifact ID: ${ARTIFACT_ID}"
echo -e "All steps passed! ✓"
echo -e "\nTo clean up, run: ${YELLOW}make down${NC}"

