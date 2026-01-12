"""
Fake deterministic embeddings for MVP
Shared module for consistent embeddings across services

Uses hash-based approach to generate deterministic vectors.
This ensures that the same text produces the same embedding
in both indexer-worker and pipelines-gateway.
"""
import hashlib
from typing import List

EMBEDDING_DIMENSION = 64


def generate_embedding(text: str) -> List[float]:
    """
    Generate a fake deterministic embedding from text.
    
    Uses SHA256 hash to create a deterministic vector of floats.
    The same text will always produce the same embedding.
    
    Args:
        text: Input text to embed
        
    Returns:
        List of floats (embedding vector) of length EMBEDDING_DIMENSION
    """
    # Create hash from text
    hash_obj = hashlib.sha256(text.encode('utf-8'))
    hash_hex = hash_obj.hexdigest()
    
    # Convert hash to floats
    # Use pairs of hex characters to create float values
    embedding = []
    for i in range(0, min(len(hash_hex), EMBEDDING_DIMENSION * 2), 2):
        # Convert hex pair to int (0-255), then normalize to [-1, 1]
        hex_pair = hash_hex[i:i+2]
        value = int(hex_pair, 16)
        normalized = (value / 127.5) - 1.0  # Normalize to [-1, 1]
        embedding.append(normalized)
    
    # Pad or truncate to exact dimension
    while len(embedding) < EMBEDDING_DIMENSION:
        # Use hash again with offset for padding
        offset = len(embedding)
        hex_pair = hash_hex[(offset * 2) % len(hash_hex):((offset * 2) + 2) % len(hash_hex)]
        if len(hex_pair) < 2:
            hex_pair = hash_hex[:2]
        value = int(hex_pair, 16)
        normalized = (value / 127.5) - 1.0
        embedding.append(normalized)
    
    return embedding[:EMBEDDING_DIMENSION]

