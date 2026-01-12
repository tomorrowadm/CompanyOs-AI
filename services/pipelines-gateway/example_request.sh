#!/bin/bash
# Example script to test the chat completions endpoint

echo "Testing Pipelines Gateway /v1/chat/completions endpoint"
echo ""

# Test with finance employee
echo "1. Testing with finance employee:"
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Employee: finance" \
  -H "X-Correlation-ID: test-123" \
  -d '{
    "model": "gpt-4",
    "messages": [
      {
        "role": "user",
        "content": "What is the current balance?"
      }
    ]
  }' | jq '.'

echo ""
echo "2. Testing with legal employee:"
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-Employee: legal" \
  -d '{
    "model": "gpt-4",
    "messages": [
      {
        "role": "user",
        "content": "Review this contract"
      }
    ]
  }' | jq '.'

echo ""
echo "3. Testing missing X-Employee header (should fail):"
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "gpt-4",
    "messages": [
      {
        "role": "user",
        "content": "Hello"
      }
    ]
  }' | jq '.'

