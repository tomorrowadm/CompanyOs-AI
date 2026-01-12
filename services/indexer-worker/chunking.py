"""
Text chunking utilities
"""
import logging
from typing import List
from config import CHUNK_MIN_SIZE, CHUNK_MAX_SIZE, CHUNK_OVERLAP

logger = logging.getLogger(__name__)


def chunk_text(text: str) -> List[str]:
    """
    Split text into chunks with overlap.
    
    Args:
        text: Input text to chunk
        
    Returns:
        List of text chunks
    """
    if not text:
        logger.debug("chunk_text: empty text, returning empty list")
        return []
    
    chunks = []
    start = 0
    text_length = len(text)
    logger.debug(f"chunk_text: starting with text_length={text_length}, CHUNK_MAX_SIZE={CHUNK_MAX_SIZE}, CHUNK_MIN_SIZE={CHUNK_MIN_SIZE}, CHUNK_OVERLAP={CHUNK_OVERLAP}")
    
    while start < text_length:
        # Determine chunk end
        end = min(start + CHUNK_MAX_SIZE, text_length)
        
        # Try to break at word boundary if possible
        if end < text_length:
            # Look for space or newline near the end
            for i in range(end, max(start + CHUNK_MIN_SIZE, end - 100), -1):
                if text[i] in [' ', '\n', '\t']:
                    end = i + 1
                    break
        
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
            if len(chunks) <= 5:  # Log only first 5 chunks to avoid spam
                logger.debug(f"chunk_text: added chunk {len(chunks)} (start={start}, end={end}, length={len(chunk)})")
        
        # Move start with overlap - ensure we always advance
        new_start = end - CHUNK_OVERLAP
        if new_start <= start:
            # If we didn't advance, force advance by at least 1
            new_start = start + 1
        start = new_start
        
        if start >= text_length:
            break
        if start < 0:
            logger.warning(f"chunk_text: start became negative ({start}), breaking")
            break
    
    logger.debug(f"chunk_text: returning {len(chunks)} chunks")
    return chunks

