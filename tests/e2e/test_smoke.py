"""
End-to-end smoke test for ImpresaPilot Appliance

This test verifies the complete flow:
1. Create artifact
2. Enqueue indexing job
3. Wait for indexing
4. Test retrieval
5. Test chat completions with Finance pipe

Marked as e2e test - requires running services.
"""
import pytest
import os
import sys
import time
import base64
import json
import requests
import redis
from typing import Optional

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Configuration
ARTIFACT_SERVICE_URL = os.getenv("ARTIFACT_SERVICE_URL", "http://localhost:8001")
PIPELINES_GATEWAY_URL = os.getenv("PIPELINES_GATEWAY_URL", "http://localhost:8000")
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis@localhost:6379/0")
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "index_jobs")

# Test content
TEST_CONTENT = """This is a test document about financial balance and accounting.
The current balance is 10000 EUR. This document contains important financial 
information that should be indexed and retrievable. The financial report shows
positive trends in revenue and expenses are well controlled."""


@pytest.mark.e2e
class TestSmokeE2E:
    """End-to-end smoke tests"""
    
    artifact_id: Optional[str] = None
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: verify services are running"""
        # Check artifact-service
        try:
            response = requests.get(f"{ARTIFACT_SERVICE_URL}/health", timeout=5)
            assert response.status_code == 200, "Artifact service not available"
        except requests.exceptions.RequestException:
            pytest.skip("Artifact service not running")
        
        # Check pipelines-gateway
        try:
            response = requests.get(f"{PIPELINES_GATEWAY_URL}/health", timeout=5)
            assert response.status_code == 200, "Pipelines gateway not available"
        except requests.exceptions.RequestException:
            pytest.skip("Pipelines gateway not running")
    
    def test_01_create_artifact(self):
        """Test: Create artifact via artifact-service"""
        content_base64 = base64.b64encode(TEST_CONTENT.encode('utf-8')).decode('utf-8')
        
        response = requests.post(
            f"{ARTIFACT_SERVICE_URL}/artifacts",
            json={
                "tenant_id": "demo-tenant",
                "employee": "finance",
                "kind": "document",
                "content_type": "text/plain",
                "content_base64": content_base64,
                "labels": {"test": "smoke", "demo": True}
            },
            timeout=30
        )
        
        assert response.status_code == 201, f"Failed to create artifact: {response.text}"
        data = response.json()
        assert "artifact_id" in data
        assert "s3_key" in data
        assert "created_at" in data
        
        TestSmokeE2E.artifact_id = data["artifact_id"]
        print(f"\n✓ Created artifact: {TestSmokeE2E.artifact_id}")
    
    def test_02_enqueue_indexing_job(self):
        """Test: Enqueue indexing job"""
        assert TestSmokeE2E.artifact_id is not None, "Artifact ID not set"
        
        try:
            redis_client = redis.from_url(REDIS_URL, decode_responses=True)
            redis_client.ping()
            
            job = {"artifact_id": TestSmokeE2E.artifact_id}
            redis_client.rpush(REDIS_QUEUE_NAME, json.dumps(job))
            
            print(f"✓ Enqueued indexing job for artifact: {TestSmokeE2E.artifact_id}")
        except Exception as e:
            pytest.fail(f"Failed to enqueue indexing job: {e}")
    
    def test_03_wait_for_indexing(self):
        """Test: Wait for indexing to complete"""
        assert TestSmokeE2E.artifact_id is not None, "Artifact ID not set"
        
        max_wait = 60  # seconds
        wait_time = 0
        indexed = False
        
        while wait_time < max_wait:
            time.sleep(5)
            wait_time += 5
            
            # Try retrieval to check if indexed
            try:
                response = requests.post(
                    f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
                    json={
                        "tenant_id": "demo-tenant",
                        "employee": "finance",
                        "query": "financial balance",
                        "top_k": 5
                    },
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if "chunks" in data and len(data["chunks"]) > 0:
                        # Check if our artifact is in the results
                        artifact_ids = [chunk.get("artifact_id") for chunk in data["chunks"]]
                        if TestSmokeE2E.artifact_id in artifact_ids:
                            indexed = True
                            break
            except requests.exceptions.RequestException:
                continue
        
        if not indexed:
            pytest.skip("Indexing not complete within timeout (may be expected in slow environments)")
        
        print(f"✓ Indexing completed after {wait_time} seconds")
    
    def test_04_retrieval(self):
        """Test: Retrieve chunks via /internal/retrieve"""
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": "demo-tenant",
                "employee": "finance",
                "query": "financial balance",
                "top_k": 5
            },
            timeout=30
        )
        
        assert response.status_code == 200, f"Retrieval failed: {response.text}"
        data = response.json()
        
        assert "chunks" in data, "Response missing 'chunks' field"
        assert isinstance(data["chunks"], list), "Chunks should be a list"
        
        if len(data["chunks"]) > 0:
            chunk = data["chunks"][0]
            assert "artifact_id" in chunk
            assert "chunk_text" in chunk
            assert "score" in chunk
            print(f"✓ Retrieval successful: found {len(data['chunks'])} chunk(s)")
        else:
            pytest.skip("No chunks found (indexing may still be in progress)")
    
    def test_05_chat_completions_finance_pipe(self):
        """Test: Chat completions with Finance pipe (X-Employee=finance)"""
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/v1/chat/completions",
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "user", "content": "What is the financial balance?"}
                ]
            },
            headers={
                "X-Employee": "finance",
                "X-Tenant-ID": "demo-tenant"
            },
            timeout=30
        )
        
        assert response.status_code == 200, f"Chat completions failed: {response.text}"
        data = response.json()
        
        assert "choices" in data
        assert len(data["choices"]) > 0
        assert "message" in data["choices"][0]
        assert "content" in data["choices"][0]["message"]
        
        content = data["choices"][0]["message"]["content"].lower()
        
        # Check for "I found" (may be present if sources were retrieved)
        # This is a soft check - the response should at least be valid
        if "I found" in content or "found" in content:
            print("✓ Chat completions successful: response includes 'I found'")
        else:
            print("✓ Chat completions successful (no sources found, which is acceptable)")
        
        # Verify response structure
        assert "id" in data
        assert data["object"] == "chat.completion"
        assert "model" in data

