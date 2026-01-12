"""
MinIO client for artifact storage
"""
import os
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
import logging

logger = logging.getLogger(__name__)

# MinIO configuration
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "artifacts")
MINIO_USE_SSL = os.getenv("MINIO_USE_SSL", "false").lower() == "true"

# Create S3 client
s3_client = boto3.client(
    's3',
    endpoint_url=f"{'https' if MINIO_USE_SSL else 'http'}://{MINIO_ENDPOINT}",
    aws_access_key_id=MINIO_ACCESS_KEY,
    aws_secret_access_key=MINIO_SECRET_KEY,
    config=Config(signature_version='s3v4'),
    region_name='us-east-1'  # MinIO doesn't care about region
)


def ensure_bucket_exists():
    """Ensure the bucket exists, create if it doesn't"""
    try:
        s3_client.head_bucket(Bucket=MINIO_BUCKET)
        logger.info(f"Bucket {MINIO_BUCKET} exists")
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == '404':
            # Bucket doesn't exist, create it
            try:
                s3_client.create_bucket(Bucket=MINIO_BUCKET)
                logger.info(f"Created bucket {MINIO_BUCKET}")
            except ClientError as create_error:
                logger.error(f"Error creating bucket: {create_error}")
                raise
        else:
            logger.error(f"Error checking bucket: {e}")
            raise


def upload_artifact(s3_key: str, content: bytes, content_type: str) -> bool:
    """
    Upload artifact to MinIO
    
    Args:
        s3_key: S3 key (path) for the artifact
        content: Binary content
        content_type: Content type (MIME type)
        
    Returns:
        True if successful, False otherwise
    """
    try:
        ensure_bucket_exists()
        s3_client.put_object(
            Bucket=MINIO_BUCKET,
            Key=s3_key,
            Body=content,
            ContentType=content_type
        )
        logger.info(f"Uploaded artifact to s3://{MINIO_BUCKET}/{s3_key}")
        return True
    except ClientError as e:
        logger.error(f"Error uploading artifact: {e}")
        return False


def get_presigned_url(s3_key: str, expiration: int = 3600, use_localhost: bool = False) -> str:
    """
    Generate presigned URL for artifact download
    
    Args:
        s3_key: S3 key (path) for the artifact
        expiration: URL expiration time in seconds (default: 1 hour)
        use_localhost: If True, replace internal hostname with localhost (for external access)
        
    Returns:
        Presigned URL string
    """
    try:
        # Generate URL with the standard client first
        url = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': MINIO_BUCKET, 'Key': s3_key},
            ExpiresIn=expiration
        )
        
        # If localhost is requested, replace the hostname in the URL
        # This works because MinIO presigned URLs are based on the signature, not the hostname
        if use_localhost:
            # Extract the current hostname from MINIO_ENDPOINT
            endpoint_host = MINIO_ENDPOINT.split(':')[0] if ':' in MINIO_ENDPOINT else MINIO_ENDPOINT
            # Replace hostname in URL with localhost
            url = url.replace(f'://{endpoint_host}:', '://localhost:')
            # Also handle case where port might be in different format
            if f'://{endpoint_host}/' in url:
                url = url.replace(f'://{endpoint_host}/', '://localhost:9000/')
        
        return url
    except ClientError as e:
        logger.error(f"Error generating presigned URL: {e}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error generating presigned URL: {e}")
        raise


def artifact_exists(s3_key: str) -> bool:
    """Check if artifact exists in MinIO"""
    try:
        s3_client.head_object(Bucket=MINIO_BUCKET, Key=s3_key)
        return True
    except ClientError as e:
        error_code = e.response.get('Error', {}).get('Code', '')
        if error_code == '404':
            return False
        logger.error(f"Error checking artifact existence: {e}")
        return False

