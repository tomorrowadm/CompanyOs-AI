"""
Fake deterministic embeddings for MVP
Uses shared module for consistency with pipelines-gateway
"""
import sys
import os
from typing import List

# Add shared directory to path
# Try multiple possible paths
possible_paths = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'shared'),
    os.path.join(os.path.dirname(__file__), '..', '..', '..', 'shared'),
    '/app/shared',  # Docker path
    os.path.join(os.path.dirname(__file__), 'shared'),
]

for shared_path in possible_paths:
    if os.path.exists(os.path.join(shared_path, 'embeddings_fake.py')):
        if shared_path not in sys.path:
            sys.path.insert(0, shared_path)
        break

try:
    from embeddings_fake import generate_embedding, EMBEDDING_DIMENSION
except ImportError:
    # Fallback: define locally if shared module not found
    import hashlib
    EMBEDDING_DIMENSION = 64
    
    def generate_embedding(text: str) -> List[float]:
        """Generate a fake deterministic embedding from text."""
        hash_obj = hashlib.sha256(text.encode('utf-8'))
        hash_hex = hash_obj.hexdigest()
        embedding = []
        for i in range(0, min(len(hash_hex), EMBEDDING_DIMENSION * 2), 2):
            hex_pair = hash_hex[i:i+2]
            value = int(hex_pair, 16)
            normalized = (value / 127.5) - 1.0
            embedding.append(normalized)
        while len(embedding) < EMBEDDING_DIMENSION:
            offset = len(embedding)
            hex_pair = hash_hex[(offset * 2) % len(hash_hex):((offset * 2) + 2) % len(hash_hex)]
            if len(hex_pair) < 2:
                hex_pair = hash_hex[:2]
            value = int(hex_pair, 16)
            normalized = (value / 127.5) - 1.0
            embedding.append(normalized)
        return embedding[:EMBEDDING_DIMENSION]

# Re-export for backward compatibility
__all__ = ['generate_embedding', 'EMBEDDING_DIMENSION']

