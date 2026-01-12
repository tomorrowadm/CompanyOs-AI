"""
Database operations for artifact chunks
"""
import psycopg2
from psycopg2.extras import execute_values
import logging
from typing import List, Tuple
from config import DATABASE_URL, EMBEDDING_DIMENSION

logger = logging.getLogger(__name__)


def save_chunks(
    artifact_id: str, 
    chunks: List[Tuple[int, str, List[float]]],
    embedding_version: str = "fake-v1",
    chunking_version: str = "chunk-v1"
) -> bool:
    """
    Save chunks and embeddings to database.
    
    Args:
        artifact_id: Artifact UUID
        chunks: List of tuples (chunk_index, content, embedding)
        embedding_version: Version of embedding algorithm (default: fake-v1)
        chunking_version: Version of chunking algorithm (default: chunk-v1)
        
    Returns:
        True if successful, False otherwise
    """
    if not chunks:
        return True
    
    conn = None
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        
        # Prepare data for bulk insert
        values = []
        for chunk_index, content, embedding in chunks:
            # Convert embedding list to PostgreSQL vector format
            embedding_str = '[' + ','.join(map(str, embedding)) + ']'
            values.append((artifact_id, chunk_index, content, embedding_str, embedding_version, chunking_version))
        
        # Insert chunks with versioning
        query = """
            INSERT INTO artifact_chunks (artifact_id, chunk_index, content, embedding, embedding_version, chunking_version)
            VALUES %s
            ON CONFLICT (artifact_id, chunk_index) DO UPDATE
            SET content = EXCLUDED.content,
                embedding = EXCLUDED.embedding,
                embedding_version = EXCLUDED.embedding_version,
                chunking_version = EXCLUDED.chunking_version
        """
        
        execute_values(cur, query, values)
        conn.commit()
        cur.close()
        
        logger.info(f"Saved {len(chunks)} chunks for artifact {artifact_id} (embedding: {embedding_version}, chunking: {chunking_version})")
        return True
        
    except Exception as e:
        logger.error(f"Error saving chunks to database: {e}")
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


def artifact_already_indexed(artifact_id: str) -> bool:
    """
    Check if artifact is already indexed.
    
    Args:
        artifact_id: Artifact UUID
        
    Returns:
        True if chunks exist, False otherwise
    """
    conn = None
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        
        cur.execute(
            "SELECT COUNT(*) FROM artifact_chunks WHERE artifact_id = %s",
            (artifact_id,)
        )
        count = cur.fetchone()[0]
        
        cur.close()
        
        return count > 0
        
    except Exception as e:
        logger.error(f"Error checking if artifact is indexed: {e}")
        return False
    finally:
        if conn:
            conn.close()

