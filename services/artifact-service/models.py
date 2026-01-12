"""
Pydantic models for API requests and responses
"""
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class ArtifactCreateRequest(BaseModel):
    """Request model for creating an artifact"""
    tenant_id: str = Field(..., description="Tenant identifier")
    employee: str = Field(..., description="Employee identifier")
    kind: str = Field(..., description="Artifact kind/type")
    content_type: str = Field(..., description="Content type (MIME type)")
    content_base64: str = Field(..., description="Base64 encoded content")
    labels: Optional[Dict[str, Any]] = Field(default=None, description="Labels/metadata dictionary")
    policy_version: Optional[str] = Field(default='v1', description="Policy version (default: v1)")


class ArtifactCreateResponse(BaseModel):
    """Response model for artifact creation"""
    artifact_id: str = Field(..., description="Artifact UUID")
    s3_key: str = Field(..., description="S3 key for the artifact")
    created_at: str = Field(..., description="Creation timestamp (ISO format)")


class ArtifactMetadataResponse(BaseModel):
    """Response model for artifact metadata"""
    artifact_id: str
    tenant_id: str
    employee: str
    kind: str
    content_type: str
    s3_key: str
    labels: Dict[str, Any]
    content_sha256: Optional[str] = None
    policy_version: Optional[str] = None
    created_at: str
    updated_at: str


class ArtifactDownloadResponse(BaseModel):
    """Response model for artifact download"""
    download_url: str = Field(..., description="Presigned URL for download")
    expires_in: int = Field(default=3600, description="URL expiration time in seconds")

