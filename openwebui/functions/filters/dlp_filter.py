"""
Open WebUI Filter Function: DLP (Data Loss Prevention)

This filter masks sensitive data (IBAN and Italian Tax Code - Codice Fiscale) in user input.

Title: DLP Filter
Version: 1.0.0
Author: ImpresaPilot Team
"""

import sys
import os
import logging
from typing import Dict, Any, Optional

# Add filters directory to path for imports
filters_dir = os.path.dirname(os.path.abspath(__file__))
if filters_dir not in sys.path:
    sys.path.insert(0, filters_dir)

from dlp_utils import mask_sensitive_data

logger = logging.getLogger(__name__)


def filter(user: Dict[str, Any], body: Dict[str, Any], model: str, messages: list) -> Optional[Dict[str, Any]]:
    """
    Filter function that masks IBAN and Codice Fiscale in user messages.
    
    This is an OPT-IN filter. It must be explicitly activated in Open WebUI.
    
    Args:
        user: User information dictionary
        body: Request body dictionary
        model: Model name
        messages: List of messages
        
    Returns:
        Modified body with masked sensitive data, or None to pass through unchanged
    """
    try:
        # Process messages to mask sensitive data
        modified_messages = []
        modified = False
        
        for message in messages:
            if message.get("role") == "user" and "content" in message:
                content = message["content"]
                original_content = content
                
                # Use utility function to mask sensitive data
                masked_content, stats = mask_sensitive_data(content)
                
                if stats["total_masked"] > 0:
                    modified = True
                    logger.info(
                        f"DLP filter masked {stats['iban_masked']} IBAN(s) and "
                        f"{stats['cf_masked']} CF(s) in user message"
                    )
                    content = masked_content
                
                modified_messages.append({
                    **message,
                    "content": content
                })
            else:
                modified_messages.append(message)
        
        # If modifications were made, return updated body
        if modified:
            return {
                **body,
                "messages": modified_messages
            }
        
        # No modifications, pass through
        return None
        
    except Exception as e:
        logger.error(f"Error in DLP filter: {str(e)}")
        # On error, pass through unchanged
        return None

