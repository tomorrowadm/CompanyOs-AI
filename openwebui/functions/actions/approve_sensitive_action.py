"""
Open WebUI Action Function: Approve Sensitive Request

This action creates an approval request for sensitive operations.

Title: Approve Sensitive Action
Version: 1.0.0
Author: ImpresaPilot Team
"""

import os
import httpx
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Get PIPELINES_URL from environment
PIPELINES_URL = os.getenv("PIPELINES_URL", "http://pipelines-gateway:8000/v1")
TIMEOUT = 30.0  # seconds


async def action(
    user: Dict[str, Any],
    body: Dict[str, Any],
    model: str,
    messages: list,
    response: Optional[Dict[str, Any]] = None
) -> Optional[Dict[str, Any]]:
    """
    Action function that creates an approval request for sensitive operations.
    
    This action can be triggered manually or automatically based on conditions.
    It sends a request to the pipelines-gateway approval endpoint.
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        messages: List of messages
        response: Optional response from the model
        
    Returns:
        Modified response with approval request info, or None
    """
    try:
        # Extract relevant information
        user_id = user.get("id", "unknown")
        user_name = user.get("name", "Unknown User")
        
        # Get the last user message as context
        user_message = None
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_message = msg.get("content", "")
                break
        
        # Prepare approval request payload
        approval_request = {
            "user_id": user_id,
            "user_name": user_name,
            "model": model,
            "context": user_message[:500] if user_message else "",  # Truncate for MVP
            "status": "pending",
            "request_type": "sensitive_operation"
        }
        
        logger.info(f"Creating approval request for user {user_id}")
        
        # Send approval request to pipelines-gateway
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            try:
                response_http = await client.post(
                    f"{PIPELINES_URL.replace('/v1', '')}/internal/approval_requests",
                    json=approval_request,
                    headers={"Content-Type": "application/json"}
                )
                response_http.raise_for_status()
                approval_data = response_http.json()
                
                logger.info(f"Approval request created: {approval_data.get('request_id')}")
                
                # Add approval info to response if available
                if response:
                    modified_response = response.copy()
                    approval_note = f"\n\n✅ Richiesta di approvazione creata (ID: {approval_data.get('request_id', 'N/A')})"
                    
                    for choice in modified_response.get("choices", []):
                        if "message" in choice and "content" in choice["message"]:
                            choice["message"]["content"] += approval_note
                    
                    return modified_response
                
                return None
                
            except httpx.TimeoutException:
                logger.error(f"Timeout while sending approval request to {PIPELINES_URL}")
                return None
            except httpx.HTTPStatusError as e:
                logger.error(f"HTTP error {e.response.status_code} from approval endpoint: {e.response.text}")
                return None
            except Exception as e:
                logger.error(f"Error sending approval request: {e}")
                return None
                
    except Exception as e:
        logger.error(f"Unexpected error in approve_sensitive_action: {str(e)}")
        return None

