"""
Artifact Service
FastAPI application for managing artifacts and documents
"""
import os
import base64
import uuid
import hashlib
import logging
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from database import get_db, Artifact
from minio_client import upload_artifact, get_presigned_url, artifact_exists
from models import (
    ArtifactCreateRequest,
    ArtifactCreateResponse,
    ArtifactMetadataResponse,
    ArtifactDownloadResponse
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Artifact Service",
    description="Service for managing artifacts and documents",
    version="0.1.0"
)


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy", "service": "artifact-service"}


@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Artifact Service", "status": "running"}


@app.post("/artifacts", response_model=ArtifactCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_artifact(
    request: ArtifactCreateRequest,
    db: Session = Depends(get_db)
):
    """
    Create a new artifact
    
    Saves the artifact to MinIO and metadata to PostgreSQL
    """
    try:
        # Decode base64 content
        try:
            content = base64.b64decode(request.content_base64)
        except Exception as e:
            logger.error(f"Error decoding base64 content: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid base64 content"
            )
        
        # Calculate SHA256 hash for integrity verification
        content_sha256 = hashlib.sha256(content).hexdigest()
        
        # Get policy_version from request or default to v1
        policy_version = getattr(request, 'policy_version', 'v1') or 'v1'
        
        # Generate deterministic S3 key (UUID)
        artifact_id = uuid.uuid4()
        s3_key = f"{request.tenant_id}/{request.employee}/{artifact_id}"
        
        # Upload to MinIO
        upload_success = upload_artifact(
            s3_key=s3_key,
            content=content,
            content_type=request.content_type
        )
        
        if not upload_success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to upload artifact to storage"
            )
        
        # Save metadata to database
        artifact = Artifact(
            id=artifact_id,
            tenant_id=request.tenant_id,
            employee=request.employee,
            kind=request.kind,
            content_type=request.content_type,
            s3_key=s3_key,
            labels=request.labels or {},
            content_sha256=content_sha256,
            policy_version=policy_version
        )
        
        try:
            db.add(artifact)
            db.commit()
            db.refresh(artifact)
            
            logger.info(f"Created artifact {artifact_id} for tenant {request.tenant_id}")
            
            return ArtifactCreateResponse(
                artifact_id=str(artifact.id),
                s3_key=artifact.s3_key,
                created_at=artifact.created_at.isoformat()
            )
        except Exception as e:
            db.rollback()
            logger.error(f"Error saving artifact to database: {e}")
            # Try to clean up MinIO artifact
            # (In production, you might want to implement a cleanup job)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to save artifact metadata"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error creating artifact: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@app.get("/artifacts/{artifact_id}", response_model=ArtifactMetadataResponse)
async def get_artifact_metadata(
    artifact_id: str,
    db: Session = Depends(get_db)
):
    """
    Get artifact metadata by ID
    """
    try:
        artifact_uuid = uuid.UUID(artifact_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid artifact ID format"
        )
    
    artifact = db.query(Artifact).filter(Artifact.id == artifact_uuid).first()
    
    if not artifact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artifact not found"
        )
    
    return ArtifactMetadataResponse(**artifact.to_dict())


@app.get("/artifacts/{artifact_id}/download", response_model=ArtifactDownloadResponse)
async def download_artifact(
    artifact_id: str,
    expires_in: Optional[int] = 3600,
    db: Session = Depends(get_db)
):
    """
    Get presigned URL for artifact download
    
    Args:
        artifact_id: Artifact UUID
        expires_in: URL expiration time in seconds (default: 3600)
    """
    try:
        artifact_uuid = uuid.UUID(artifact_id)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid artifact ID format"
        )
    
    artifact = db.query(Artifact).filter(Artifact.id == artifact_uuid).first()
    
    if not artifact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artifact not found"
        )
    
    # Verify artifact exists in MinIO
    if not artifact_exists(artifact.s3_key):
        logger.warning(f"Artifact {artifact_id} not found in MinIO storage")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artifact file not found in storage"
        )
    
    try:
        # Check if request is from internal service (Docker network) or external
        # For internal services (like indexer-worker), use minio hostname
        # For external access, use localhost
        # Default: detect based on request origin or use env var
        from fastapi import Request
        request: Request = None
        try:
            from fastapi import Request as Req
            # Try to get request from context if available
            # For now, use env var to control behavior
            use_localhost = os.getenv("MINIO_PRESIGNED_USE_LOCALHOST", "false").lower() == "true"
        except:
            use_localhost = False
        
        download_url = get_presigned_url(
            s3_key=artifact.s3_key,
            expiration=expires_in,
            use_localhost=use_localhost
        )
        
        return ArtifactDownloadResponse(
            download_url=download_url,
            expires_in=expires_in
        )
    except Exception as e:
        logger.error(f"Error generating presigned URL: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate download URL"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
