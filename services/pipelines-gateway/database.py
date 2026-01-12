"""
Database operations for similarity search
"""
import os
import psycopg2
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@postgres:5432/impresapilot"
)

ACTIVE_EMBEDDING_VERSION = os.getenv("ACTIVE_EMBEDDING_VERSION", "fake-v1")


def similarity_search(
    query_embedding: List[float],
    tenant_id: str,
    employee: str,
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Perform similarity search on artifact_chunks.
    
    Filters by tenant_id and employee, then finds most similar chunks.
    
    Args:
        query_embedding: Query embedding vector
        tenant_id: Tenant identifier
        employee: Employee identifier
        top_k: Number of results to return
        
    Returns:
        List of dictionaries with artifact_id, chunk_text, score
    """
    if not query_embedding or len(query_embedding) != 64:
        logger.error("Invalid embedding dimension")
        return []
    
    conn = None
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        
        # Convert embedding to PostgreSQL vector format
        embedding_str = '[' + ','.join(map(str, query_embedding)) + ']'
        
        # Query with similarity search and filtering
        # Join with artifacts table to filter by tenant_id, employee, and embedding_version
        query = """
            SELECT 
                ac.artifact_id,
                ac.content as chunk_text,
                1 - (ac.embedding <=> %s::vector) as score,
                a.tenant_id
            FROM artifact_chunks ac
            INNER JOIN artifacts a ON ac.artifact_id = a.id
            WHERE a.tenant_id = %s 
              AND a.employee = %s
              AND ac.embedding_version = %s
            ORDER BY ac.embedding <=> %s::vector
            LIMIT %s
        """
        
        cur.execute(query, (embedding_str, tenant_id, employee, ACTIVE_EMBEDDING_VERSION, embedding_str, top_k))
        results = cur.fetchall()
        
        # Format results
        chunks = []
        for artifact_id, chunk_text, score, result_tenant_id in results:
            chunks.append({
                "artifact_id": str(artifact_id),
                "chunk_text": chunk_text,
                "score": float(score) if score is not None else 0.0,
                "tenant_id": str(result_tenant_id)
            })
        
        cur.close()
        logger.info(f"Found {len(chunks)} chunks for tenant={tenant_id}, employee={employee}")
        return chunks
        
    except Exception as e:
        logger.error(f"Error performing similarity search: {e}")
        return []
    finally:
        if conn:
            conn.close()

