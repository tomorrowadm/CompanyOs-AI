"""
Open WebUI Pipe Function: Employee Commercialista

This pipe function adds the X-Employee header for commercialista (accountant)
and forwards requests to the Pipelines Gateway.

Title: Employee Commercialista Pipe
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
EMPLOYEE = "commercialista"
TIMEOUT = 30.0  # seconds


async def pipe(user: Dict[str, Any], body: Dict[str, Any], model: str, messages: list) -> Optional[Dict[str, Any]]:
    """
    Pipe function for commercialista employee.
    
    Adds X-Employee header and forwards request to Pipelines Gateway.
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        messages: List of messages
        
    Returns:
        Response dictionary from Pipelines Gateway or None on error
    """
    try:
        # Prepare the request payload
        payload = {
            "model": model,
            "messages": messages,
            "stream": False
        }
        
        # Add any additional parameters from body
        if "temperature" in body:
            payload["temperature"] = body["temperature"]
        if "max_tokens" in body:
            payload["max_tokens"] = body["max_tokens"]
        
        # Prepare headers
        headers = {
            "Content-Type": "application/json",
            "X-Employee": EMPLOYEE
        }
        
        # Add correlation ID if present in body
        if "correlation_id" in body:
            headers["X-Correlation-ID"] = body["correlation_id"]
        
        logger.info(f"Forwarding commercialista request to {PIPELINES_URL}/chat/completions")
        
        # Make request to Pipelines Gateway
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.post(
                f"{PIPELINES_URL}/chat/completions",
                json=payload,
                headers=headers
            )
            response.raise_for_status()
            result = response.json()
            
            logger.info(f"Received response from Pipelines Gateway for commercialista")
            return result
            
    except httpx.TimeoutException:
        logger.error(f"Timeout while forwarding commercialista request to {PIPELINES_URL}")
        return {
            "error": {
                "message": "Request timeout while forwarding to Pipelines Gateway",
                "type": "timeout_error"
            }
        }
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error {e.response.status_code} from Pipelines Gateway: {e.response.text}")
        return {
            "error": {
                "message": f"Error from Pipelines Gateway: {e.response.status_code}",
                "type": "http_error",
                "status_code": e.response.status_code
            }
        }
    except Exception as e:
        logger.error(f"Unexpected error in commercialista pipe: {str(e)}")
        return {
            "error": {
                "message": f"Unexpected error: {str(e)}",
                "type": "internal_error"
            }
        }

