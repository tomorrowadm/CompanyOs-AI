"""
Database operations for approval requests
"""
import os
import psycopg2
import hashlib
import json
from typing import Dict, Any, Optional
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@postgres:5432/impresapilot"
)


def create_approval_request(
    tenant_id: str,
    employee: str,
    action: str,
    payload: Dict[str, Any],
    created_by: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Create an approval request in the database.
    
    Args:
        tenant_id: Tenant identifier
        employee: Employee identifier
        action: Action type/name
        payload: Request payload (will be hashed)
        created_by: User who created the request
        metadata: Additional metadata
        
    Returns:
        Dictionary with approval request data including id
    """
    conn = None
    try:
        # Calculate payload hash
        payload_str = json.dumps(payload, sort_keys=True)
        payload_hash = hashlib.sha256(payload_str.encode('utf-8')).hexdigest()
        
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        
        # Insert approval request
        query = """
            INSERT INTO approval_requests 
            (tenant_id, employee, action, payload_hash, status, created_by, metadata)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, tenant_id, employee, action, payload_hash, status, created_at, created_by, metadata
        """
        
        cur.execute(
            query,
            (
                tenant_id,
                employee,
                action,
                payload_hash,
                "pending",
                created_by,
                json.dumps(metadata) if metadata else None
            )
        )
        
        row = cur.fetchone()
        conn.commit()
        
        approval_request = {
            "id": str(row[0]),
            "tenant_id": row[1],
            "employee": row[2],
            "action": row[3],
            "payload_hash": row[4],
            "status": row[5],
            "created_at": row[6].isoformat() if row[6] else None,
            "created_by": row[7],
            "metadata": row[8] if row[8] else {}
        }
        
        cur.close()
        logger.info(f"Created approval request {approval_request['id']} for tenant {tenant_id}, employee {employee}")
        return approval_request
        
    except Exception as e:
        logger.error(f"Error creating approval request: {e}")
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            conn.close()


def get_approval_request(request_id: str) -> Optional[Dict[str, Any]]:
    """
    Get an approval request by ID.
    
    Args:
        request_id: Approval request UUID
        
    Returns:
        Dictionary with approval request data or None if not found
    """
    conn = None
    try:
        conn = psycopg2.connect(DATABASE_URL)
        cur = conn.cursor()
        
        query = """
            SELECT id, tenant_id, employee, action, payload_hash, status, created_at, created_by, metadata
            FROM approval_requests
            WHERE id = %s
        """
        
        cur.execute(query, (request_id,))
        row = cur.fetchone()
        cur.close()
        
        if not row:
            return None
        
        return {
            "id": str(row[0]),
            "tenant_id": row[1],
            "employee": row[2],
            "action": row[3],
            "payload_hash": row[4],
            "status": row[5],
            "created_at": row[6].isoformat() if row[6] else None,
            "created_by": row[7],
            "metadata": row[8] if row[8] else {}
        }
        
    except Exception as e:
        logger.error(f"Error getting approval request {request_id}: {e}")
        return None
    finally:
        if conn:
            conn.close()

