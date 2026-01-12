"""
Open WebUI Filter Function: Citations Check

This filter checks if responses that used sources properly cite artifact IDs.

Title: Citations Filter
Version: 1.0.0
Author: ImpresaPilot Team
"""

import logging
import re
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

# Pattern to detect artifact IDs (UUID format)
ARTIFACT_ID_PATTERN = re.compile(
    r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b',
    re.IGNORECASE
)

# Keywords that suggest sources were used
SOURCES_KEYWORDS = [
    "source", "sources", "fonte", "fonti",
    "document", "documento", "artifact", "artefatto",
    "reference", "riferimento", "based on", "secondo"
]


def filter(user: Dict[str, Any], body: Dict[str, Any], model: str, response: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Filter function that checks if responses with sources properly cite artifact IDs.
    
    This is an OPT-IN filter. It must be explicitly activated in Open WebUI.
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        response: Response dictionary from the model
        
    Returns:
        Modified response with citation warning if needed, or None to pass through unchanged
    """
    try:
        # Extract response content
        if "choices" not in response or not response["choices"]:
            return None
        
        response_content = ""
        for choice in response["choices"]:
            if "message" in choice and "content" in choice["message"]:
                response_content += choice["message"]["content"] + " "
        
        if not response_content:
            return None
        
        # Check if response mentions sources (indicating sources were used)
        mentions_sources = any(
            keyword.lower() in response_content.lower()
            for keyword in SOURCES_KEYWORDS
        )
        
        if not mentions_sources:
            # No sources mentioned, no need to check citations
            return None
        
        # Check if response contains artifact IDs
        artifact_ids = ARTIFACT_ID_PATTERN.findall(response_content)
        
        if not artifact_ids:
            # Sources mentioned but no artifact IDs found - add warning
            logger.warning("Response mentions sources but does not cite artifact IDs")
            
            # Add warning note to response
            warning_note = "\n\n⚠️ Fonti non citate correttamente"
            
            # Modify response to include warning
            modified_response = response.copy()
            for choice in modified_response.get("choices", []):
                if "message" in choice and "content" in choice["message"]:
                    choice["message"]["content"] += warning_note
            
            return modified_response
        
        # Artifact IDs found - citations are present
        logger.debug(f"Response properly cites {len(artifact_ids)} artifact IDs")
        return None
        
    except Exception as e:
        logger.error(f"Error in citations filter: {str(e)}")
        # On error, pass through unchanged
        return None

