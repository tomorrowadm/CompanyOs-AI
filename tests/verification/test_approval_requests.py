"""
Approval Requests Persistence Verification Tests

Tests that verify approval requests are persisted correctly:
- Creation and retrieval
- Unique IDs
- Persistence across container restarts
"""
import pytest
import os
import sys
import time
import requests
import psycopg2
import subprocess
from typing import List, Dict, Optional

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Configuration from environment
PIPELINES_GATEWAY_URL = os.getenv("PIPELINES_GATEWAY_URL", "http://localhost:8000")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/impresapilot"
)
COMPOSE_FILE = os.getenv("COMPOSE_FILE", "infra/compose/docker-compose.yml")


@pytest.fixture(scope="module")
def db_connection():
    """Create database connection"""
    conn = psycopg2.connect(DATABASE_URL)
    yield conn
    conn.close()


@pytest.fixture(scope="module", autouse=True)
def cleanup_approval_requests(db_connection):
    """Cleanup approval requests before and after tests"""
    cur = db_connection.cursor()
    # Cleanup before tests
    cur.execute("DELETE FROM approval_requests WHERE tenant_id LIKE 'test-%'")
    db_connection.commit()
    cur.close()
    
    yield
    
    # Cleanup after tests
    cur = db_connection.cursor()
    cur.execute("DELETE FROM approval_requests WHERE tenant_id LIKE 'test-%'")
    db_connection.commit()
    cur.close()


def wait_for_service_ready(url: str, max_wait: int = 60) -> bool:
    """Wait for service to be ready"""
    start_time = time.time()
    while time.time() - start_time < max_wait:
        try:
            response = requests.get(f"{url}/health", timeout=2)
            if response.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def restart_pipelines_gateway():
    """Restart pipelines-gateway container"""
    try:
        # Try docker compose (newer) first, then docker-compose (older)
        for cmd in [["docker", "compose"], ["docker-compose"]]:
            try:
                subprocess.run(
                    cmd + ["-f", COMPOSE_FILE, "restart", "pipelines-gateway"],
                    check=True,
                    capture_output=True,
                    timeout=30
                )
                print("✓ Restarted pipelines-gateway")
                return True
            except (subprocess.CalledProcessError, FileNotFoundError):
                continue
        return False
    except Exception as e:
        print(f"Warning: Could not restart pipelines-gateway: {e}")
        return False


@pytest.mark.verification
class TestApprovalRequests:
    """Approval requests persistence verification tests"""
    
    def test_01_create_approval_requests(self):
        """Create 10 approval requests and verify unique IDs"""
        created_ids = []
        
        for i in range(1, 11):
            payload = {
                "test": "approval_persistence",
                "index": i,
                "action_type": "test_action",
                "details": f"Test approval request number {i}"
            }
            
            response = requests.post(
                f"{PIPELINES_GATEWAY_URL}/internal/approval_requests",
                json={
                    "tenant_id": f"test-tenant-{i % 3}",  # 3 different tenants
                    "employee": f"test-employee-{i % 2}",  # 2 different employees
                    "action": f"test_action_{i}",
                    "payload": payload,
                    "created_by": f"test-user-{i}",
                    "metadata": {"test": True, "iteration": i}
                },
                timeout=30
            )
            
            assert response.status_code == 201, \
                f"Failed to create approval request {i}: {response.text}"
            
            data = response.json()
            assert "id" in data, f"Response missing 'id' for request {i}"
            assert data["status"] == "pending", f"Status should be 'pending' for request {i}"
            assert data["tenant_id"] == f"test-tenant-{i % 3}", f"Wrong tenant_id for request {i}"
            assert data["employee"] == f"test-employee-{i % 2}", f"Wrong employee for request {i}"
            assert data["action"] == f"test_action_{i}", f"Wrong action for request {i}"
            assert "created_at" in data, f"Response missing 'created_at' for request {i}"
            
            created_ids.append(data["id"])
            print(f"✓ Created approval request {i}: {data['id']}")
        
        # Verify all IDs are unique
        assert len(created_ids) == len(set(created_ids)), \
            f"Found duplicate IDs: {created_ids}"
        
        print(f"✓ All {len(created_ids)} approval requests created with unique IDs")
        return created_ids
    
    def test_02_verify_approval_requests_in_database(self, db_connection):
        """Verify approval requests exist in database"""
        cur = db_connection.cursor()
        
        cur.execute(
            "SELECT COUNT(*) FROM approval_requests WHERE tenant_id LIKE 'test-%'"
        )
        count = cur.fetchone()[0]
        
        assert count >= 10, f"Expected at least 10 approval requests, found {count}"
        
        # Verify structure
        cur.execute(
            """
            SELECT id, tenant_id, employee, action, payload_hash, status, created_at, created_by
            FROM approval_requests
            WHERE tenant_id LIKE 'test-%'
            LIMIT 5
            """
        )
        rows = cur.fetchall()
        
        for row in rows:
            assert row[0] is not None, "ID should not be NULL"
            assert row[1] is not None, "tenant_id should not be NULL"
            assert row[2] is not None, "employee should not be NULL"
            assert row[3] is not None, "action should not be NULL"
            assert row[4] is not None, "payload_hash should not be NULL"
            assert row[5] == "pending", "Status should be 'pending'"
            assert row[6] is not None, "created_at should not be NULL"
        
        cur.close()
        print(f"✓ Verified {count} approval requests in database")
    
    def test_03_get_approval_requests_by_id(self):
        """Test GET endpoint for individual approval requests"""
        # Create a test approval request
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/approval_requests",
            json={
                "tenant_id": "test-get-tenant",
                "employee": "test-get-employee",
                "action": "test_get_action",
                "payload": {"test": "get_endpoint"},
                "created_by": "test-user"
            },
            timeout=30
        )
        
        assert response.status_code == 201
        created_data = response.json()
        request_id = created_data["id"]
        
        # Get the approval request
        get_response = requests.get(
            f"{PIPELINES_GATEWAY_URL}/internal/approval_requests/{request_id}",
            timeout=30
        )
        
        assert get_response.status_code == 200, \
            f"Failed to get approval request: {get_response.text}"
        
        retrieved_data = get_response.json()
        
        assert retrieved_data["id"] == request_id, "ID should match"
        assert retrieved_data["tenant_id"] == "test-get-tenant", "tenant_id should match"
        assert retrieved_data["employee"] == "test-get-employee", "employee should match"
        assert retrieved_data["action"] == "test_get_action", "action should match"
        assert retrieved_data["status"] == "pending", "status should be pending"
        assert "payload_hash" in retrieved_data, "Should contain payload_hash"
        assert "created_at" in retrieved_data, "Should contain created_at"
        
        print(f"✓ Successfully retrieved approval request {request_id}")
    
    def test_04_persistence_across_restart(self, db_connection):
        """Test that approval requests persist across container restart"""
        # Create test approval requests
        created_ids = []
        for i in range(1, 6):
            response = requests.post(
                f"{PIPELINES_GATEWAY_URL}/internal/approval_requests",
                json={
                    "tenant_id": "test-persistence-tenant",
                    "employee": "test-persistence-employee",
                    "action": f"persistence_test_{i}",
                    "payload": {"test": "persistence", "index": i},
                    "created_by": "test-user"
                },
                timeout=30
            )
            
            assert response.status_code == 201
            created_ids.append(response.json()["id"])
        
        print(f"✓ Created {len(created_ids)} approval requests before restart")
        
        # Verify they exist in database before restart
        cur = db_connection.cursor()
        # Use string array and cast to uuid[] in SQL
        cur.execute(
            """
            SELECT id FROM approval_requests
            WHERE id = ANY(%s::text[]::uuid[])
            """,
            (created_ids,)
        )
        before_restart = {row[0] for row in cur.fetchall()}
        cur.close()
        
        assert len(before_restart) == len(created_ids), \
            f"Not all requests found before restart. Expected {len(created_ids)}, found {len(before_restart)}"
        
        # Restart pipelines-gateway
        print("Restarting pipelines-gateway container...")
        restart_success = restart_pipelines_gateway()
        
        if not restart_success:
            pytest.skip("Could not restart pipelines-gateway container")
        
        # Wait for service to be ready
        print("Waiting for pipelines-gateway to be ready...")
        if not wait_for_service_ready(PIPELINES_GATEWAY_URL, max_wait=60):
            pytest.fail("Pipelines gateway did not become ready after restart")
        
        # Verify requests still exist in database after restart
        cur = db_connection.cursor()
        # Use string array and cast to uuid[] in SQL
        cur.execute(
            """
            SELECT id FROM approval_requests
            WHERE id = ANY(%s::text[]::uuid[])
            """,
            (created_ids,)
        )
        after_restart = {row[0] for row in cur.fetchall()}
        cur.close()
        
        assert len(after_restart) == len(created_ids), \
            f"Not all requests found after restart. Expected {len(created_ids)}, found {len(after_restart)}"
        
        assert before_restart == after_restart, \
            "Request IDs should match before and after restart"
        
        # Verify we can retrieve them via API
        for request_id in created_ids:
            get_response = requests.get(
                f"{PIPELINES_GATEWAY_URL}/internal/approval_requests/{request_id}",
                timeout=30
            )
            
            assert get_response.status_code == 200, \
                f"Failed to retrieve request {request_id} after restart: {get_response.text}"
            
            data = get_response.json()
            assert data["id"] == str(request_id), "ID should match"
            assert data["status"] == "pending", "Status should still be pending"
        
        print(f"✓ All {len(created_ids)} approval requests persisted across restart")
    
    def test_05_verify_payload_hash(self, db_connection):
        """Verify that payload_hash is calculated correctly"""
        payload = {"test": "hash_verification", "value": 12345}
        
        response = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/approval_requests",
            json={
                "tenant_id": "test-hash-tenant",
                "employee": "test-hash-employee",
                "action": "test_hash_action",
                "payload": payload
            },
            timeout=30
        )
        
        assert response.status_code == 201
        created_data = response.json()
        request_id = created_data["id"]
        payload_hash = created_data["payload_hash"]
        
        # Verify hash in database
        cur = db_connection.cursor()
        # request_id is a string UUID, cast it in SQL
        cur.execute(
            "SELECT payload_hash FROM approval_requests WHERE id = %s::uuid",
            (request_id,)
        )
        db_hash = cur.fetchone()[0]
        cur.close()
        
        assert db_hash == payload_hash, "Hash should match between API and database"
        assert len(payload_hash) == 64, "SHA256 hash should be 64 characters"
        
        # Verify hash is consistent (same payload = same hash)
        response2 = requests.post(
            f"{PIPELINES_GATEWAY_URL}/internal/approval_requests",
            json={
                "tenant_id": "test-hash-tenant-2",
                "employee": "test-hash-employee-2",
                "action": "test_hash_action_2",
                "payload": payload  # Same payload
            },
            timeout=30
        )
        
        assert response2.status_code == 201
        hash2 = response2.json()["payload_hash"]
        
        assert hash2 == payload_hash, "Same payload should produce same hash"
        
        print(f"✓ Payload hash verified: {payload_hash[:16]}...")
    
    def test_06_get_nonexistent_request(self):
        """Test that getting non-existent request returns 404"""
        fake_id = "00000000-0000-0000-0000-000000000000"
        
        response = requests.get(
            f"{PIPELINES_GATEWAY_URL}/internal/approval_requests/{fake_id}",
            timeout=30
        )
        
        assert response.status_code == 404, \
            f"Should return 404 for non-existent request, got {response.status_code}"
        
        data = response.json()
        assert "detail" in data, "Error response should contain 'detail'"
        assert fake_id in data["detail"], "Error message should mention the request ID"
        
        print(f"✓ Non-existent request correctly returns 404")

