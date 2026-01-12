#!/bin/bash
# Collect container statistics snapshot

set -e

# Configuration
COMPOSE_FILE="${COMPOSE_FILE:-infra/compose/docker-compose.yml}"
OUTPUT_DIR="artifacts/verification_logs"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
JSON_OUTPUT="${OUTPUT_DIR}/container_stats_${TIMESTAMP}.json"
CSV_OUTPUT="${OUTPUT_DIR}/container_stats_${TIMESTAMP}.csv"

# Create output directory
mkdir -p "$OUTPUT_DIR"

# Get container names from docker compose
if command -v docker &> /dev/null; then
    # Try docker compose (newer) first
    if docker compose version &> /dev/null; then
        COMPOSE_CMD="docker compose"
    else
        COMPOSE_CMD="docker-compose"
    fi
else
    echo "Error: docker command not found"
    exit 1
fi

# Get all running container names
CONTAINERS=$($COMPOSE_CMD -f "$COMPOSE_FILE" ps --format json 2>/dev/null | \
    grep -o '"Name":"[^"]*' | \
    sed 's/"Name":"//' | \
    grep -v "^$" || \
    docker ps --format "{{.Names}}" | grep -E "(pipelines-gateway|artifact-service|indexer-worker|postgres|redis|minio)")

if [ -z "$CONTAINERS" ]; then
    echo "Warning: No containers found"
    exit 0
fi

# Collect stats
echo "Collecting container statistics..."
echo "Containers: $CONTAINERS"

# JSON output
echo "[" > "$JSON_OUTPUT"
first=true

# CSV header
echo "timestamp,container,cpu_percent,mem_usage,mem_limit,mem_percent,net_io,block_io,pids" > "$CSV_OUTPUT"

for container in $CONTAINERS; do
    # Get stats for this container
    stats=$(docker stats --no-stream --format "{{.CPUPerc}},{{.MemUsage}},{{.MemPerc}},{{.NetIO}},{{.BlockIO}},{{.PIDs}}" "$container" 2>/dev/null || echo "N/A,N/A,N/A,N/A,N/A,N/A")
    
    if [ "$stats" != "N/A,N/A,N/A,N/A,N/A,N/A" ]; then
        IFS=',' read -r cpu mem_usage mem_percent net_io block_io pids <<< "$stats"
        
        # Parse memory (format: "123.45MiB / 2GiB")
        mem_used=$(echo "$mem_usage" | cut -d'/' -f1 | xargs)
        mem_limit=$(echo "$mem_usage" | cut -d'/' -f2 | xargs)
        
        # Remove % from CPU
        cpu_clean=$(echo "$cpu" | tr -d '%' | xargs)
        mem_percent_clean=$(echo "$mem_percent" | tr -d '%' | xargs)
        
        # JSON entry
        if [ "$first" = false ]; then
            echo "," >> "$JSON_OUTPUT"
        fi
        first=false
        
        cat >> "$JSON_OUTPUT" <<EOF
  {
    "timestamp": "$(date -Iseconds)",
    "container": "$container",
    "cpu_percent": "$cpu_clean",
    "memory": {
      "usage": "$mem_used",
      "limit": "$mem_limit",
      "percent": "$mem_percent_clean"
    },
    "network_io": "$net_io",
    "block_io": "$block_io",
    "pids": "$pids"
  }
EOF
        
        # CSV entry
        echo "$(date -Iseconds),$container,$cpu_clean,$mem_used,$mem_limit,$mem_percent_clean,$net_io,$block_io,$pids" >> "$CSV_OUTPUT"
        
        echo "  ✓ $container: CPU=$cpu, Mem=$mem_usage"
    else
        echo "  ⚠ $container: stats not available"
    fi
done

echo "]" >> "$JSON_OUTPUT"

echo ""
echo "✓ Statistics saved to:"
echo "  JSON: $JSON_OUTPUT"
echo "  CSV:  $CSV_OUTPUT"

