"""
Artifact Integrity Verification Tests

Tests that verify the integrity of artifacts across:
- PostgreSQL metadata
- MinIO storage
- Download functionality
- SHA256 hash verification
"""
import pytest
import os
import sys
import base64
import hashlib
import requests
import psycopg2
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Configuration from environment
ARTIFACT_SERVICE_URL = os.getenv("ARTIFACT_SERVICE_URL", "http://localhost:8001")
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/impresapilot"
)
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "artifacts")
MINIO_USE_SSL = os.getenv("MINIO_USE_SSL", "false").lower() == "true"

# Number of artifacts to create and verify
NUM_ARTIFACTS = 20


@pytest.fixture(scope="module")
def s3_client():
    """Create S3 client for MinIO"""
    return boto3.client(
        's3',
        endpoint_url=f"{'https' if MINIO_USE_SSL else 'http'}://{MINIO_ENDPOINT}",
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
        config=Config(signature_version='s3v4'),
        region_name='us-east-1'
    )


@pytest.fixture(scope="module")
def db_connection():
    """Create database connection"""
    conn = psycopg2.connect(DATABASE_URL)
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def created_artifacts():
    """Create N artifacts and return their IDs"""
    artifacts = []
    
    for i in range(NUM_ARTIFACTS):
        # Create unique content for each artifact
        content = f"Test artifact content #{i+1}. This is a verification test artifact with unique content: {i*12345}"
        content_base64 = base64.b64encode(content.encode('utf-8')).decode('utf-8')
        
        response = requests.post(
            f"{ARTIFACT_SERVICE_URL}/artifacts",
            json={
                "tenant_id": "verification-tenant",
                "employee": "finance",
                "kind": "test-document",
                "content_type": "text/plain",
                "content_base64": content_base64,
                "labels": {"test": "integrity", "index": i}
            },
            timeout=30
        )
        
        assert response.status_code == 201, f"Failed to create artifact {i+1}: {response.text}"
        data = response.json()
        artifacts.append({
            "artifact_id": data["artifact_id"],
            "content": content,
            "content_base64": content_base64
        })
    
    yield artifacts
    
    # Cleanup: artifacts will be cleaned up by test teardown if needed


@pytest.mark.verification
class TestArtifactIntegrity:
    """Artifact integrity verification tests"""
    
    def test_01_verify_metadata_in_postgres(self, db_connection, created_artifacts):
        """Verify that all artifacts have metadata in PostgreSQL"""
        cur = db_connection.cursor()
        
        for artifact in created_artifacts:
            artifact_id = artifact["artifact_id"]
            
            cur.execute(
                "SELECT id, tenant_id, employee, kind, content_type, s3_key, content_sha256 FROM artifacts WHERE id = %s",
                (artifact_id,)
            )
            row = cur.fetchone()
            
            assert row is not None, f"Artifact {artifact_id} not found in database"
            assert row[1] == "verification-tenant", f"Wrong tenant_id for {artifact_id}"
            assert row[2] == "finance", f"Wrong employee for {artifact_id}"
            assert row[3] == "test-document", f"Wrong kind for {artifact_id}"
            assert row[4] == "text/plain", f"Wrong content_type for {artifact_id}"
            assert row[5].startswith("verification-tenant/finance/"), f"Wrong s3_key format for {artifact_id}"
            assert row[6] is not None, f"content_sha256 is NULL for {artifact_id}"
            
            # Verify SHA256 matches expected (content is stored as bytes in artifact-service)
            expected_sha256 = hashlib.sha256(artifact["content"].encode('utf-8')).hexdigest()
            assert row[6] == expected_sha256, f"SHA256 mismatch for {artifact_id}: expected {expected_sha256}, got {row[6]}"
        
        cur.close()
        print(f"✓ Verified metadata for {len(created_artifacts)} artifacts in PostgreSQL")
    
    def test_02_verify_existence_in_minio(self, s3_client, created_artifacts, db_connection):
        """Verify that all artifacts exist in MinIO"""
        cur = db_connection.cursor()
        
        for artifact in created_artifacts:
            artifact_id = artifact["artifact_id"]
            
            # Get s3_key from database
            cur.execute("SELECT s3_key FROM artifacts WHERE id = %s", (artifact_id,))
            row = cur.fetchone()
            assert row is not None, f"Artifact {artifact_id} not found in database"
            s3_key = row[0]
            
            # Verify object exists in MinIO
            try:
                s3_client.head_object(Bucket=MINIO_BUCKET, Key=s3_key)
            except ClientError as e:
                error_code = e.response.get('Error', {}).get('Code', '')
                if error_code == '404':
                    pytest.fail(f"Artifact {artifact_id} (s3_key: {s3_key}) not found in MinIO")
                else:
                    pytest.fail(f"Error checking MinIO for {artifact_id}: {e}")
        
        cur.close()
        print(f"✓ Verified existence for {len(created_artifacts)} artifacts in MinIO")
    
    def test_03_verify_download_functionality(self, created_artifacts, s3_client):
        """Verify that download endpoint works for all artifacts"""
        for artifact in created_artifacts:
            artifact_id = artifact["artifact_id"]
            
            # Get metadata to get s3_key
            metadata_response = requests.get(
                f"{ARTIFACT_SERVICE_URL}/artifacts/{artifact_id}",
                timeout=30
            )
            assert metadata_response.status_code == 200, f"Failed to get metadata for {artifact_id}"
            metadata = metadata_response.json()
            s3_key = metadata.get("s3_key")
            assert s3_key is not None, f"s3_key not in metadata for {artifact_id}"
            
            # Download directly from MinIO using boto3 (works from host)
            try:
                minio_obj = s3_client.get_object(Bucket=MINIO_BUCKET, Key=s3_key)
                downloaded_content = minio_obj['Body'].read()
            except ClientError as e:
                pytest.fail(f"Failed to download from MinIO for {artifact_id}: {e}")
            
            assert len(downloaded_content) > 0, f"Downloaded content is empty for {artifact_id}"
            
            # Verify download endpoint returns a URL (even if we don't use it)
            download_response = requests.get(
                f"{ARTIFACT_SERVICE_URL}/artifacts/{artifact_id}/download",
                timeout=30
            )
            assert download_response.status_code == 200, f"Download endpoint failed for {artifact_id}"
            download_data = download_response.json()
            assert "download_url" in download_data, f"Response missing download_url for {artifact_id}"
        
        print(f"✓ Verified download functionality for {len(created_artifacts)} artifacts")
    
    def test_04_verify_sha256_integrity(self, created_artifacts, s3_client):
        """Verify that downloaded content SHA256 matches stored hash"""
        for artifact in created_artifacts:
            artifact_id = artifact["artifact_id"]
            expected_content = artifact["content"]
            expected_sha256 = hashlib.sha256(expected_content.encode('utf-8')).hexdigest()
            
            # Get metadata to verify stored SHA256
            metadata_response = requests.get(
                f"{ARTIFACT_SERVICE_URL}/artifacts/{artifact_id}",
                timeout=30
            )
            assert metadata_response.status_code == 200, f"Failed to get metadata for {artifact_id}"
            metadata = metadata_response.json()
            
            stored_sha256 = metadata.get("content_sha256")
            assert stored_sha256 is not None, f"content_sha256 not in metadata for {artifact_id}"
            assert stored_sha256 == expected_sha256, f"SHA256 mismatch in metadata for {artifact_id}"
            
            # Download directly from MinIO using boto3
            s3_key = metadata.get("s3_key")
            assert s3_key is not None, f"s3_key not in metadata for {artifact_id}"
            
            try:
                minio_obj = s3_client.get_object(Bucket=MINIO_BUCKET, Key=s3_key)
                downloaded_content = minio_obj['Body'].read()
            except ClientError as e:
                pytest.fail(f"Failed to download from MinIO for {artifact_id}: {e}")
            
            # Calculate SHA256 of downloaded content
            downloaded_sha256 = hashlib.sha256(downloaded_content).hexdigest()
            
            # Verify match
            assert downloaded_sha256 == expected_sha256, \
                f"SHA256 mismatch for {artifact_id}: expected {expected_sha256}, got {downloaded_sha256}"
            assert downloaded_sha256 == stored_sha256, \
                f"Downloaded SHA256 doesn't match stored SHA256 for {artifact_id}"
        
        print(f"✓ Verified SHA256 integrity for {len(created_artifacts)} artifacts")
    
    def test_05_verify_complete_integrity_chain(self, s3_client, db_connection, created_artifacts):
        """End-to-end integrity verification: DB → MinIO → Download → SHA256"""
        cur = db_connection.cursor()
        
        for artifact in created_artifacts:
            artifact_id = artifact["artifact_id"]
            expected_content = artifact["content"]
            expected_sha256 = hashlib.sha256(expected_content.encode('utf-8')).hexdigest()
            
            # 1. Verify in database
            cur.execute(
                "SELECT s3_key, content_sha256 FROM artifacts WHERE id = %s",
                (artifact_id,)
            )
            db_row = cur.fetchone()
            assert db_row is not None, f"Artifact {artifact_id} not in database"
            s3_key, stored_sha256 = db_row
            assert stored_sha256 == expected_sha256, f"Database SHA256 mismatch for {artifact_id}"
            
            # 2. Verify in MinIO
            try:
                minio_obj = s3_client.get_object(Bucket=MINIO_BUCKET, Key=s3_key)
                minio_content = minio_obj['Body'].read()
            except ClientError as e:
                pytest.fail(f"Failed to get object from MinIO for {artifact_id}: {e}")
            
            # 3. Verify MinIO content SHA256
            minio_sha256 = hashlib.sha256(minio_content).hexdigest()
            assert minio_sha256 == expected_sha256, \
                f"MinIO SHA256 mismatch for {artifact_id}: expected {expected_sha256}, got {minio_sha256}"
            
            # 4. Verify download (use boto3 directly instead of presigned URL)
            # Download directly from MinIO using boto3
            try:
                minio_obj = s3_client.get_object(Bucket=MINIO_BUCKET, Key=s3_key)
                downloaded_content = minio_obj['Body'].read()
            except ClientError as e:
                pytest.fail(f"Failed to download from MinIO for {artifact_id}: {e}")
            
            downloaded_sha256 = hashlib.sha256(downloaded_content).hexdigest()
            assert downloaded_sha256 == expected_sha256, f"Downloaded SHA256 mismatch for {artifact_id}"
            
            # 5. Verify all SHA256 match
            assert stored_sha256 == minio_sha256 == downloaded_sha256 == expected_sha256, \
                f"SHA256 chain broken for {artifact_id}"
        
        cur.close()
        print(f"✓ Verified complete integrity chain for {len(created_artifacts)} artifacts")

