"""
Tenant Isolation Verification Tests

Tests that verify multi-tenant isolation:
- Artifacts from different tenants are isolated
- Retrieval only returns artifacts from the requesting tenant
- Tenant context validation prevents cross-tenant access
"""
import pytest
import os
import sys
import time
import base64
import json
import requests
import psycopg2
import redis
from typing import List, Dict, Optional

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Configuration from environment
ARTIFACT_SERVICE_URL = os.getenv("ARTIFACT_SERVICE_URL", "http://localhost:8001")
PIPELINES_GATEWAY_URL = os.getenv("PIPELINES_GATEWAY_URL", "http://localhost:8000")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/impresapilot"
)
REDIS_URL = os.getenv("REDIS_URL", "redis://:redis@localhost:6379/0")
REDIS_QUEUE_NAME = os.getenv("REDIS_QUEUE_NAME", "index_jobs")

# Test tenants
TENANT_A = "tenantA"
TENANT_B = "tenantB"
EMPLOYEE = "finance"


@pytest.fixture(scope="module")
def db_connection():
    """Create database connection"""
    conn = psycopg2.connect(DATABASE_URL)
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def redis_client():
    """Create Redis client"""
    return redis.from_url(REDIS_URL, decode_responses=True)


@pytest.fixture(scope="module")
def tenant_artifacts():
    """Create artifacts for both tenants with similar content"""
    artifacts = {
        TENANT_A: [],
        TENANT_B: []
    }
    
    # Create similar content for both tenants
    base_content = """This is a financial document about quarterly reports and revenue analysis.
The document contains important financial information that should be isolated per tenant.
Quarterly revenue shows positive trends with consistent growth over the past year.
Expenses are well controlled and within budget expectations.
The financial team has prepared detailed analysis for review."""
    
    for tenant_id in [TENANT_A, TENANT_B]:
        # Create 3 artifacts per tenant with similar but distinct content
        for i in range(1, 4):
            # Add tenant-specific marker
            content = f"{base_content}\n\nTenant-specific marker: {tenant_id}_artifact_{i}"
            
            content_base64 = base64.b64encode(content.encode('utf-8')).decode('utf-8')
            
            response = requests.post(
                f"{ARTIFACT_SERVICE_URL}/artifacts",
                json={
                    "tenant_id": tenant_id,
                    "employee": EMPLOYEE,
                    "kind": "financial-document",
                    "content_type": "text/plain",
                    "content_base64": content_base64,
                    "labels": {"test": "tenant_isolation", "tenant": tenant_id, "index": i}
                },
                timeout=30
            )
            
            assert response.status_code == 201, \
                f"Failed to create artifact for {tenant_id}: {response.text}"
            
            data = response.json()
            artifacts[tenant_id].append({
                "artifact_id": data["artifact_id"],
                "tenant_id": tenant_id,
                "content": content,
                "index": i
            })
    
    yield artifacts
    
    # Cleanup: remove chunks
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        for tenant_id in [TENANT_A, TENANT_B]:
            for artifact in artifacts[tenant_id]:
                cur.execute("DELETE FROM artifact_chunks WHERE artifact_id = %s", (artifact["artifact_id"],))
        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        pass


def wait_for_indexing(artifact_ids: List[str], db_connection, max_wait: int = 120) -> bool:
    """Wait for all artifacts to be indexed"""
    cur = db_connection.cursor()
    start_time = time.time()
    
    while time.time() - start_time < max_wait:
        # Use string array and cast to uuid[] in SQL
        cur.execute(
            """
            SELECT artifact_id, COUNT(*) as chunk_count
            FROM artifact_chunks
            WHERE artifact_id = ANY(%s::text[]::uuid[])
            GROUP BY artifact_id
            """,
            (artifact_ids,)
        )
        indexed = {row[0]: row[1] for row in cur.fetchall()}
        
        if len(indexed) == len(artifact_ids):
            all_have_chunks = all(count > 0 for count in indexed.values())
            if all_have_chunks:
                time.sleep(2)
                cur.close()
                return True
        
        time.sleep(2)
    
    cur.close()
    return False


@pytest.mark.verification
class TestTenantIsolation:
    """Tenant isolation verification tests"""
    
    def test_01_create_and_index_artifacts(
        self,
        tenant_artifacts,
        redis_client,
        db_connection
    ):
        """Create and index artifacts for both tenants"""
        all_artifact_ids = []
        for tenant_id in [TENANT_A, TENANT_B]:
            all_artifact_ids.extend([a["artifact_id"] for a in tenant_artifacts[tenant_id]])
        
        # Clear any existing chunks
        cur = db_connection.cursor()
        for artifact_id in all_artifact_ids:
            cur.execute("DELETE FROM artifact_chunks WHERE artifact_id = %s", (artifact_id,))
        db_connection.commit()
        cur.close()
        
        # Enqueue indexing jobs for all artifacts
        print(f"\nEnqueueing indexing jobs for {len(all_artifact_ids)} artifacts...")
        for tenant_id in [TENANT_A, TENANT_B]:
            for artifact in tenant_artifacts[tenant_id]:
                job = {"artifact_id": artifact["artifact_id"]}
                job_json = json.dumps(job)
                redis_client.rpush(REDIS_QUEUE_NAME, job_json)
                print(f"  Enqueued: {tenant_id} - artifact {artifact['index']}")
        
        # Wait for indexing to complete
        print(f"Waiting for indexing to complete (max 120s)...")
        indexed = wait_for_indexing(all_artifact_ids, db_connection, max_wait=120)
        
        assert indexed, "Not all artifacts were indexed within timeout"
        
        # Verify chunk counts per tenant
        cur = db_connection.cursor()
        for tenant_id in [TENANT_A, TENANT_B]:
            artifact_ids = [a["artifact_id"] for a in tenant_artifacts[tenant_id]]
            # Use string array and cast to uuid[] in SQL
            cur.execute(
                """
                SELECT COUNT(*) 
                FROM artifact_chunks ac
                INNER JOIN artifacts a ON ac.artifact_id = a.id
                WHERE a.tenant_id = %s AND a.id = ANY(%s::text[]::uuid[])
                """,
                (tenant_id, artifact_ids)
            )
            chunk_count = cur.fetchone()[0]
            assert chunk_count > 0, f"No chunks found for {tenant_id}"
            print(f"  {tenant_id}: {chunk_count} chunks")
        cur.close()
        
        print(f"✓ All artifacts indexed successfully")
    
    def test_02_retrieve_tenant_a_only(self, tenant_artifacts):
        """Test that tenantA retrieval only returns tenantA artifacts"""
        query = "financial document quarterly reports revenue"
        
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_A,
                "employee": EMPLOYEE,
                "query": query,
                "top_k": 10
            },
            headers={
                "X-Tenant": TENANT_A  # Valid header
            },
            timeout=30
        )
        
        assert response.status_code == 200, \
            f"Retrieval failed for {TENANT_A}: {response.text}"
        
        data = response.json()
        assert "chunks" in data, f"Response missing 'chunks'"
        
        chunks = data["chunks"]
        assert len(chunks) > 0, f"No chunks returned for {TENANT_A}"
        
        # Verify all chunks belong to tenantA
        # Note: We only verify tenant_id, not specific artifact_ids, as there may be other artifacts from the same tenant
        for chunk in chunks:
            assert "tenant_id" in chunk, "Response missing tenant_id field"
            assert chunk["tenant_id"] == TENANT_A, \
                f"Found chunk from wrong tenant: {chunk['tenant_id']} (expected {TENANT_A})"
        
        print(f"✓ {TENANT_A} retrieval returned {len(chunks)} chunks, all from {TENANT_A}")
    
    def test_03_retrieve_tenant_b_only(self, tenant_artifacts):
        """Test that tenantB retrieval only returns tenantB artifacts"""
        query = "financial document quarterly reports revenue"
        
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_B,
                "employee": EMPLOYEE,
                "query": query,
                "top_k": 10
            },
            headers={
                "X-Tenant": TENANT_B  # Valid header
            },
            timeout=30
        )
        
        assert response.status_code == 200, \
            f"Retrieval failed for {TENANT_B}: {response.text}"
        
        data = response.json()
        chunks = data["chunks"]
        assert len(chunks) > 0, f"No chunks returned for {TENANT_B}"
        
        # Verify all chunks belong to tenantB
        # Note: We only verify tenant_id, not specific artifact_ids, as there may be other artifacts from the same tenant
        for chunk in chunks:
            assert chunk["tenant_id"] == TENANT_B, \
                f"Found chunk from wrong tenant: {chunk['tenant_id']} (expected {TENANT_B})"
        
        print(f"✓ {TENANT_B} retrieval returned {len(chunks)} chunks, all from {TENANT_B}")
    
    def test_04_verify_no_cross_tenant_leakage(self, tenant_artifacts):
        """Verify that tenantA cannot see tenantB artifacts and vice versa"""
        query = "financial document quarterly reports"
        
        # Get artifact IDs for both tenants
        tenant_a_ids = {a["artifact_id"] for a in tenant_artifacts[TENANT_A]}
        tenant_b_ids = {a["artifact_id"] for a in tenant_artifacts[TENANT_B]}
        
        # Query as tenantA
        response_a = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_A,
                "employee": EMPLOYEE,
                "query": query,
                "top_k": 20
            },
            headers={"X-Tenant": TENANT_A},
            timeout=30
        )
        
        assert response_a.status_code == 200
        chunks_a = response_a.json()["chunks"]
        
        # Verify no tenantB artifacts
        for chunk in chunks_a:
            assert chunk["tenant_id"] == TENANT_A, \
                f"TenantA query returned chunk from {chunk['tenant_id']}"
            assert chunk["artifact_id"] not in tenant_b_ids, \
                f"TenantA query returned tenantB artifact: {chunk['artifact_id']}"
        
        # Query as tenantB
        response_b = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_B,
                "employee": EMPLOYEE,
                "query": query,
                "top_k": 20
            },
            headers={"X-Tenant": TENANT_B},
            timeout=30
        )
        
        assert response_b.status_code == 200
        chunks_b = response_b.json()["chunks"]
        
        # Verify no tenantA artifacts
        for chunk in chunks_b:
            assert chunk["tenant_id"] == TENANT_B, \
                f"TenantB query returned chunk from {chunk['tenant_id']}"
            assert chunk["artifact_id"] not in tenant_a_ids, \
                f"TenantB query returned tenantA artifact: {chunk['artifact_id']}"
        
        print(f"✓ No cross-tenant leakage: {TENANT_A} sees {len(chunks_a)} chunks, "
              f"{TENANT_B} sees {len(chunks_b)} chunks")
    
    def test_05_tenant_mismatch_rejection(self, tenant_artifacts):
        """Test that tenant mismatch (header vs body) is rejected with 403"""
        # Try to pass tenantB in body but tenantA in header
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_B,  # Body says tenantB
                "employee": EMPLOYEE,
                "query": "financial document",
                "top_k": 5
            },
            headers={
                "X-Tenant": TENANT_A  # Header says tenantA - MISMATCH!
            },
            timeout=30
        )
        
        assert response.status_code == 403, \
            f"Expected 403 for tenant mismatch, got {response.status_code}: {response.text}"
        
        error_data = response.json()
        assert "detail" in error_data
        assert "mismatch" in error_data["detail"].lower() or "tenant" in error_data["detail"].lower()
        
        print(f"✓ Tenant mismatch correctly rejected with 403")
    
    def test_06_tenant_context_validation(self, tenant_artifacts):
        """Test that tenant context validation works correctly"""
        # Test 1: Valid match (both header and body are tenantA)
        response1 = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_A,
                "employee": EMPLOYEE,
                "query": "financial",
                "top_k": 5
            },
            headers={"X-Tenant": TENANT_A},
            timeout=30
        )
        assert response1.status_code == 200, "Valid tenant match should succeed"
        
        # Test 2: Valid match (both header and body are tenantB)
        response2 = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_B,
                "employee": EMPLOYEE,
                "query": "financial",
                "top_k": 5
            },
            headers={"X-Tenant": TENANT_B},
            timeout=30
        )
        assert response2.status_code == 200, "Valid tenant match should succeed"
        
        # Test 3: Missing header (should still work, but header validation is opt-in)
        response3 = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/retrieve",
            json={
                "tenant_id": TENANT_A,
                "employee": EMPLOYEE,
                "query": "financial",
                "top_k": 5
            },
            # No X-Tenant header
            timeout=30
        )
        # Should work (header validation is only enforced if header is present)
        assert response3.status_code == 200, "Missing header should still work (opt-in validation)"
        
        print(f"✓ Tenant context validation working correctly")

