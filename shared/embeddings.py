"""
Embedding generation module with dual mode support (fake|http)

Supports:
- Fake mode: deterministic hash-based embeddings (default)
- HTTP mode: calls external embedding service (future)
"""
import os
import hashlib
import logging
import httpx
from typing import List, Optional

logger = logging.getLogger(__name__)

# Configuration
EMBEDDING_MODE = os.getenv("EMBEDDING_MODE", "fake").lower()
EMBEDDING_HTTP_URL = os.getenv("EMBEDDING_HTTP_URL", "http://embedding-service:8000")
ACTIVE_EMBEDDING_VERSION = os.getenv("ACTIVE_EMBEDDING_VERSION", "fake-v1")
EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "64"))
HTTP_TIMEOUT = int(os.getenv("EMBEDDING_HTTP_TIMEOUT", "30"))


def generate_embedding_fake(text: str) -> List[float]:
    """
    Generate deterministic fake embedding from text using SHA256 hash.
    
    Args:
        text: Input text to embed
        
    Returns:
        List of floats representing the embedding vector
    """
    hash_obj = hashlib.sha256(text.encode('utf-8'))
    hash_hex = hash_obj.hexdigest()
    embedding = []
    
    for i in range(0, min(len(hash_hex), EMBEDDING_DIMENSION * 2), 2):
        hex_pair = hash_hex[i:i+2]
        value = int(hex_pair, 16)
        normalized = (value / 127.5) - 1.0
        embedding.append(normalized)
    
    # Pad if needed
    while len(embedding) < EMBEDDING_DIMENSION:
        offset = len(embedding)
        hex_pair = hash_hex[(offset * 2) % len(hash_hex):((offset * 2) + 2) % len(hash_hex)]
        if len(hex_pair) < 2:
            hex_pair = hash_hex[:2]
        value = int(hex_pair, 16)
        normalized = (value / 127.5) - 1.0
        embedding.append(normalized)
    
    return embedding[:EMBEDDING_DIMENSION]


async def generate_embedding_http(text: str) -> List[float]:
    """
    Generate embedding via HTTP call to embedding service.
    
    Args:
        text: Input text to embed
        
    Returns:
        List of floats representing the embedding vector
        
    Raises:
        Exception: If HTTP call fails
    """
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            response = await client.post(
                f"{EMBEDDING_HTTP_URL}/embed",
                json={"text": text},
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            data = response.json()
            
            if "embedding" not in data:
                raise ValueError("Response missing 'embedding' field")
            
            embedding = data["embedding"]
            if len(embedding) != EMBEDDING_DIMENSION:
                raise ValueError(
                    f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSION}, got {len(embedding)}"
                )
            
            return embedding
            
    except httpx.TimeoutException:
        logger.error(f"Timeout calling embedding service: {EMBEDDING_HTTP_URL}")
        raise
    except httpx.HTTPStatusError as e:
        logger.error(f"HTTP error from embedding service: {e.response.status_code}")
        raise
    except Exception as e:
        logger.error(f"Error calling embedding service: {e}")
        raise


def generate_embedding(text: str) -> List[float]:
    """
    Generate embedding based on configured mode.
    
    Args:
        text: Input text to embed
        
    Returns:
        List of floats representing the embedding vector
    """
    if EMBEDDING_MODE == "http":
        # For now, HTTP mode requires async context
        # In sync contexts, we'll use fake mode as fallback
        logger.warning("HTTP embedding mode requires async context, falling back to fake mode")
        return generate_embedding_fake(text)
    else:
        return generate_embedding_fake(text)


async def generate_embedding_async(text: str) -> List[float]:
    """
    Generate embedding (async version).
    
    Args:
        text: Input text to embed
        
    Returns:
        List of floats representing the embedding vector
    """
    if EMBEDDING_MODE == "http":
        return await generate_embedding_http(text)
    else:
        return generate_embedding_fake(text)


# Re-export for backward compatibility
__all__ = [
    'generate_embedding',
    'generate_embedding_async',
    'generate_embedding_fake',
    'EMBEDDING_DIMENSION',
    'ACTIVE_EMBEDDING_VERSION',
    'EMBEDDING_MODE'
]

