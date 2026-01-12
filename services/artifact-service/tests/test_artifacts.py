"""
Tests for artifact service endpoints

Note: These tests use mocks for MinIO and can use either:
- SQLite in-memory database (for unit tests)
- PostgreSQL test database (for integration tests)

Set TEST_DB_URL environment variable to use PostgreSQL, otherwise uses SQLite.
"""
import pytest
import base64
import uuid
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import os
import sys

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app
from database import Base, get_db

# Use SQLite in-memory for tests unless TEST_DB_URL is set
TEST_DATABASE_URL = os.getenv(
    "TEST_DB_URL",
    "sqlite:///:memory:"  # In-memory SQLite for unit tests
)
engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in TEST_DATABASE_URL else {})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    """Create test database session"""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    """Create test client with database override"""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    
    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def mock_minio():
    """Mock MinIO client"""
    with patch('minio_client.s3_client') as mock_s3:
        # Mock bucket exists check
        mock_s3.head_bucket.return_value = True
        # Mock upload
        mock_s3.put_object.return_value = True
        # Mock presigned URL
        mock_s3.generate_presigned_url.return_value = "https://minio.example.com/presigned-url"
        # Mock artifact exists
        mock_s3.head_object.return_value = True
        yield mock_s3


def test_create_artifact_success(client, mock_minio):
    """Test successful artifact creation"""
    content = b"Test artifact content"
    content_base64 = base64.b64encode(content).decode('utf-8')
    
    response = client.post(
        "/artifacts",
        json={
            "tenant_id": "tenant-1",
            "employee": "finance",
            "kind": "document",
            "content_type": "text/plain",
            "content_base64": content_base64,
            "labels": {"category": "report", "year": 2024}
        }
    )
    
    assert response.status_code == 201
    data = response.json()
    assert "artifact_id" in data
    assert "s3_key" in data
    assert "created_at" in data
    assert data["s3_key"].startswith("tenant-1/finance/")
    
    # Verify MinIO upload was called
    mock_minio.put_object.assert_called_once()


def test_create_artifact_invalid_base64(client, mock_minio):
    """Test artifact creation with invalid base64"""
    response = client.post(
        "/artifacts",
        json={
            "tenant_id": "tenant-1",
            "employee": "finance",
            "kind": "document",
            "content_type": "text/plain",
            "content_base64": "invalid-base64!!!"
        }
    )
    
    assert response.status_code == 400
    assert "Invalid base64" in response.json()["detail"]


def test_create_artifact_missing_fields(client, mock_minio):
    """Test artifact creation with missing required fields"""
    response = client.post(
        "/artifacts",
        json={
            "tenant_id": "tenant-1"
            # Missing other required fields
        }
    )
    
    assert response.status_code == 422  # Validation error


def test_get_artifact_metadata_success(client, mock_minio, db_session):
    """Test getting artifact metadata"""
    from database import Artifact
    
    # Create test artifact
    artifact_id = uuid.uuid4()
    artifact = Artifact(
        id=artifact_id,
        tenant_id="tenant-1",
        employee="finance",
        kind="document",
        content_type="text/plain",
        s3_key=f"tenant-1/finance/{artifact_id}",
        labels={"category": "report"}
    )
    db_session.add(artifact)
    db_session.commit()
    
    response = client.get(f"/artifacts/{artifact_id}")
    
    assert response.status_code == 200
    data = response.json()
    assert data["artifact_id"] == str(artifact_id)
    assert data["tenant_id"] == "tenant-1"
    assert data["employee"] == "finance"
    assert data["kind"] == "document"
    assert data["s3_key"] == f"tenant-1/finance/{artifact_id}"


def test_get_artifact_metadata_not_found(client):
    """Test getting metadata for non-existent artifact"""
    fake_id = uuid.uuid4()
    response = client.get(f"/artifacts/{fake_id}")
    
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_get_artifact_metadata_invalid_id(client):
    """Test getting metadata with invalid UUID"""
    response = client.get("/artifacts/invalid-uuid")
    
    assert response.status_code == 400
    assert "Invalid artifact ID" in response.json()["detail"]


def test_download_artifact_success(client, mock_minio, db_session):
    """Test getting presigned URL for artifact download"""
    from database import Artifact
    
    # Create test artifact
    artifact_id = uuid.uuid4()
    artifact = Artifact(
        id=artifact_id,
        tenant_id="tenant-1",
        employee="finance",
        kind="document",
        content_type="text/plain",
        s3_key=f"tenant-1/finance/{artifact_id}",
        labels={}
    )
    db_session.add(artifact)
    db_session.commit()
    
    response = client.get(f"/artifacts/{artifact_id}/download?expires_in=7200")
    
    assert response.status_code == 200
    data = response.json()
    assert "download_url" in data
    assert data["expires_in"] == 7200
    assert "presigned-url" in data["download_url"]
    
    # Verify presigned URL generation was called
    mock_minio.generate_presigned_url.assert_called_once()


def test_download_artifact_not_found(client, mock_minio, db_session):
    """Test download for non-existent artifact"""
    fake_id = uuid.uuid4()
    response = client.get(f"/artifacts/{fake_id}/download")
    
    assert response.status_code == 404


def test_download_artifact_not_in_storage(client, mock_minio, db_session):
    """Test download when artifact doesn't exist in MinIO"""
    from database import Artifact
    
    # Create test artifact
    artifact_id = uuid.uuid4()
    artifact = Artifact(
        id=artifact_id,
        tenant_id="tenant-1",
        employee="finance",
        kind="document",
        content_type="text/plain",
        s3_key=f"tenant-1/finance/{artifact_id}",
        labels={}
    )
    db_session.add(artifact)
    db_session.commit()
    
    # Mock MinIO to return 404
    from botocore.exceptions import ClientError
    error_response = {'Error': {'Code': '404', 'Message': 'Not Found'}}
    mock_minio.head_object.side_effect = ClientError(error_response, 'HeadObject')
    
    response = client.get(f"/artifacts/{artifact_id}/download")
    
    assert response.status_code == 404
    assert "not found in storage" in response.json()["detail"].lower()


def test_health_endpoint(client):
    """Test health endpoint"""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

