"""
Client for artifact-service API
"""
import requests
import logging
from typing import Optional, Dict, Any
from config import ARTIFACT_SERVICE_URL

logger = logging.getLogger(__name__)


def get_artifact_metadata(artifact_id: str) -> Optional[Dict[str, Any]]:
    """
    Get artifact metadata from artifact-service.
    
    Args:
        artifact_id: Artifact UUID
        
    Returns:
        Artifact metadata dict or None if not found
    """
    try:
        url = f"{ARTIFACT_SERVICE_URL}/artifacts/{artifact_id}"
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching artifact metadata {artifact_id}: {e}")
        return None


def download_artifact(artifact_id: str) -> Optional[bytes]:
    """
    Download artifact content from artifact-service.
    
    Args:
        artifact_id: Artifact UUID
        
    Returns:
        Artifact content as bytes or None if error
    """
    try:
        # Get presigned URL
        url = f"{ARTIFACT_SERVICE_URL}/artifacts/{artifact_id}/download"
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        download_data = response.json()
        download_url = download_data.get("download_url")
        
        if not download_url:
            logger.error(f"No download URL in response for {artifact_id}")
            return None
        
        # Download actual content
        content_response = requests.get(download_url, timeout=60)
        content_response.raise_for_status()
        return content_response.content
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error downloading artifact {artifact_id}: {e}")
        return None


def extract_text(content: bytes, content_type: str) -> Optional[str]:
    """
    Extract text from artifact content based on content type.
    
    Args:
        content: Binary content
        content_type: MIME type
        
    Returns:
        Extracted text or None if unsupported type
    """
    try:
        if content_type == "text/plain":
            return content.decode('utf-8')
        elif content_type == "application/json":
            import json
            data = json.loads(content.decode('utf-8'))
            # Convert JSON to string representation
            return json.dumps(data, indent=2)
        else:
            logger.warning(f"Unsupported content type for text extraction: {content_type}")
            return None
    except Exception as e:
        logger.error(f"Error extracting text: {e}")
        return None

