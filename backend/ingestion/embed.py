"""Embedding models. get_embedder("e5") for real use, get_embedder("hash") for tests/offline.

Both return float32 arrays, L2-normalised, so inner product == cosine similarity.
"""
import hashlib

import numpy as np

from config import EMBED_BATCH_SIZE, EMBED_MODEL


class E5Embedder:
    """intfloat/multilingual-e5-*: needs 'query: ' / 'passage: ' prefixes."""

    def __init__(self, model_name=EMBED_MODEL):
        from sentence_transformers import SentenceTransformer   # heavy import, only when used
        self.name = model_name
        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_embedding_dimension()

    def _encode(self, texts, prefix):
        
        vecs = self.model.encode([prefix + t for t in texts], batch_size=EMBED_BATCH_SIZE,
                                 normalize_embeddings=True, show_progress_bar=len(texts) > 64)
        return np.asarray(vecs, dtype="float32")

    def count_tokens(self, text):
        return len(self.model.tokenizer.tokenize(text))

    def encode_passages(self, texts):
        return self._encode(texts, "passage: ")

    def encode_queries(self, texts):
        return self._encode(texts, "query: ")


class HashEmbedder:
    """Deterministic character-n-gram hashing. No download, no API key. For tests only."""

    def __init__(self, dim=256):
        self.name, self.dim = "hash", dim

    def _vec(self, text):
        from ingestion.normalise import fold_for_match
        t = f" {fold_for_match(text)} "
        v = np.zeros(self.dim, dtype="float32")
        for k in range(len(t) - 2):
            h = int(hashlib.md5(t[k:k + 3].encode("utf-8")).hexdigest()[:8], 16)
            v[h % self.dim] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def encode_passages(self, texts):
        return np.stack([self._vec(t) for t in texts]).astype("float32") if texts \
            else np.zeros((0, self.dim), "float32")

    encode_queries = encode_passages


def get_embedder(name="e5"):
    if name == "hash":
        return HashEmbedder()
    return E5Embedder(EMBED_MODEL if name in ("e5", "default") else name)
