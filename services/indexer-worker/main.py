"""
Indexer Worker Service
Processes indexing jobs from Redis queue
"""
import json
import time
import sys
import logging
import traceback
from typing import Optional
import redis
from redis.exceptions import ConnectionError, TimeoutError

from config import (
    REDIS_URL, REDIS_QUEUE_NAME, MAX_RETRIES, RETRY_DELAY,
    WORKER_POLL_INTERVAL, REDIS_DLQ_NAME
)
from artifact_client import get_artifact_metadata, download_artifact, extract_text
from chunking import chunk_text
from embedding import generate_embedding
from database import save_chunks, artifact_already_indexed

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,  # Changed to DEBUG for more detailed logs
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)


class IndexerWorker:
    """Indexer worker that processes jobs from Redis queue"""
    
    def __init__(self):
        self.redis_client = None
        self.running = True
        
    def connect_redis(self) -> bool:
        """Connect to Redis with retry"""
        for attempt in range(MAX_RETRIES):
            try:
                self.redis_client = redis.from_url(REDIS_URL, decode_responses=True)
                # Test connection
                self.redis_client.ping()
                logger.info("Connected to Redis")
                return True
            except (ConnectionError, TimeoutError, Exception) as e:
                logger.warning(f"Redis connection attempt {attempt + 1}/{MAX_RETRIES} failed: {e}")
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY)
                else:
                    logger.error("Failed to connect to Redis after retries")
                    return False
        return False
    
    def process_job(self, job_data: dict) -> bool:
        """
        Process a single indexing job.
        
        Args:
            job_data: Job dictionary with artifact_id, embedding_version (optional), chunking_version (optional)
            
        Returns:
            True if successful, False otherwise
        """
        artifact_id = job_data.get("artifact_id")
        if not artifact_id:
            logger.error("Job missing artifact_id")
            return False
        
        # Get versions from job or use defaults
        embedding_version = job_data.get("embedding_version", "fake-v1")
        chunking_version = job_data.get("chunking_version", "chunk-v1")
        
        logger.info(f"Processing indexing job for artifact {artifact_id}")
        
        # Check if already indexed
        if artifact_already_indexed(artifact_id):
            logger.info(f"Artifact {artifact_id} already indexed, skipping")
            return True
        
        # Get artifact metadata
        logger.debug(f"Fetching metadata for artifact {artifact_id}")
        metadata = get_artifact_metadata(artifact_id)
        if not metadata:
            logger.error(f"Failed to get metadata for artifact {artifact_id}")
            return False
        
        logger.debug(f"Got metadata for artifact {artifact_id}: {metadata.get('content_type', 'unknown')}")
        content_type = metadata.get("content_type", "")
        
        # Download artifact
        logger.debug(f"Downloading artifact {artifact_id}")
        content = download_artifact(artifact_id)
        if not content:
            logger.error(f"Failed to download artifact {artifact_id}")
            return False
        
        logger.debug(f"Downloaded {len(content)} bytes for artifact {artifact_id}")
        
        # Extract text
        logger.debug(f"Extracting text from artifact {artifact_id}")
        text = extract_text(content, content_type)
        if not text:
            logger.warning(f"Could not extract text from artifact {artifact_id} (content_type: {content_type})")
            return False
        
        logger.debug(f"Extracted {len(text)} characters from artifact {artifact_id}")
        
        # Chunk text
        logger.debug(f"Chunking text for artifact {artifact_id} (text length: {len(text)})")
        chunks = chunk_text(text)
        logger.debug(f"chunk_text returned {len(chunks) if chunks else 0} chunks")
        if not chunks:
            logger.warning(f"No chunks created for artifact {artifact_id} (text length: {len(text)})")
            return False
        
        logger.info(f"Created {len(chunks)} chunks for artifact {artifact_id}")
        
        # Generate embeddings and prepare for database
        logger.debug(f"Generating embeddings for {len(chunks)} chunks")
        chunk_data = []
        for idx, chunk in enumerate(chunks):
            embedding = generate_embedding(chunk)
            chunk_data.append((idx, chunk, embedding))
        
        logger.debug(f"Generated embeddings, saving {len(chunk_data)} chunks to database")
        # Save to database with versions
        success = save_chunks(artifact_id, chunk_data, embedding_version, chunking_version)
        if success:
            logger.info(f"Successfully indexed artifact {artifact_id} with {len(chunks)} chunks (embedding: {embedding_version}, chunking: {chunking_version})")
        else:
            logger.error(f"Failed to save chunks for artifact {artifact_id}")
        
        return success
    
    def process_job_with_retry(self, job_data: dict, retry_count: int = 0) -> bool:
        """
        Process job with exponential backoff retry.
        
        Args:
            job_data: Job dictionary
            retry_count: Current retry attempt
            
        Returns:
            True if successful, False otherwise
        """
        try:
            return self.process_job(job_data)
        except Exception as e:
            if retry_count < MAX_RETRIES:
                # Exponential backoff
                delay = RETRY_DELAY * (2 ** retry_count)
                logger.warning(f"Job failed (attempt {retry_count + 1}/{MAX_RETRIES}), retrying in {delay}s: {e}")
                time.sleep(delay)
                return self.process_job_with_retry(job_data, retry_count + 1)
            else:
                logger.error(f"Job failed after {MAX_RETRIES} retries: {e}")
                return False
    
    def send_to_dlq(self, job_data: dict, error: str):
        """Send failed job to Dead Letter Queue"""
        try:
            dlq_entry = {
                "job": job_data,
                "error": error,
                "timestamp": time.time()
            }
            self.redis_client.rpush(REDIS_DLQ_NAME, json.dumps(dlq_entry))
            logger.warning(f"Sent job to DLQ: {job_data.get('artifact_id', 'unknown')} - {error}")
        except Exception as e:
            logger.error(f"Failed to send job to DLQ: {e}")
    
    def run(self):
        """Main worker loop"""
        logger.info("Indexer Worker starting...")
        
        if not self.connect_redis():
            logger.error("Cannot start worker: Redis connection failed")
            sys.exit(1)
        
        logger.info(f"Listening for jobs on queue: {REDIS_QUEUE_NAME}")
        
        while self.running:
            try:
                # Blocking pop from queue (timeout = poll interval)
                job_str = self.redis_client.blpop(
                    REDIS_QUEUE_NAME,
                    timeout=WORKER_POLL_INTERVAL
                )
                
                if job_str is None:
                    # Timeout, continue loop
                    continue
                
                # Parse job
                queue_name, job_data_str = job_str
                try:
                    job_data = json.loads(job_data_str)
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON in job: {e}")
                    continue
                
                # Process job with retry
                try:
                    success = self.process_job_with_retry(job_data)
                    if not success:
                        # Send to DLQ after max retries
                        self.send_to_dlq(job_data, "Max retries exceeded")
                except Exception as e:
                    logger.error(f"Error processing job: {e}")
                    logger.error(traceback.format_exc())
                    # Send to DLQ on exception
                    try:
                        self.send_to_dlq(job_data, str(e))
                    except:
                        pass  # Don't fail if DLQ send fails
                
            except KeyboardInterrupt:
                logger.info("Received shutdown signal")
                self.running = False
                break
            except (ConnectionError, TimeoutError) as e:
                logger.error(f"Redis connection error: {e}")
                logger.info("Attempting to reconnect...")
                if not self.connect_redis():
                    logger.error("Reconnection failed, waiting before retry...")
                    time.sleep(RETRY_DELAY)
            except Exception as e:
                logger.error(f"Unexpected error in worker loop: {e}")
                logger.error(traceback.format_exc())
                time.sleep(RETRY_DELAY)
        
        logger.info("Indexer Worker shutting down...")


def main():
    """Entry point"""
    worker = IndexerWorker()
    try:
        worker.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
