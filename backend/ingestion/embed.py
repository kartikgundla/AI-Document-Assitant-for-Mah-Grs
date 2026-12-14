"""Multilingual embeddings (Marathi, English, mixed) with batching and validation.

Default model: ``intfloat/multilingual-e5-base`` (768-dim). E5 models were trained
with prefixes, so documents are embedded as ``"passage: <text>"`` and search
queries as ``"query: <text>"``. Use :meth:`Embedder.embed_passages` for chunks and
:meth:`Embedder.embed_queries` for questions; pass *raw* text, the prefix is added
for you. Models whose name does not contain ``e5`` get no prefix by default (override
with ``query_prefix`` / ``passage_prefix``).

The model is loaded lazily, once per ``Embedder`` (and :func:`get_embedder` caches
one ``Embedder`` per model name), so repeated calls never reload it.

``HashingEmbedder`` is a deterministic, dependency-free *lexical* stand-in for tests
and offline demos. It is NOT semantic and says nothing about retrieval quality.
"""

from __future__ import annotations

import hashlib
import math
import threading
import unicodedata
from functools import lru_cache
from typing import Any, Callable, List, Optional, Sequence

import numpy as np

__all__ = ["EmbeddingError", "Embedder", "HashingEmbedder", "get_embedder", "default_prefixes"]


class EmbeddingError(RuntimeError):
    """Model loading failed or the model produced unusable vectors."""


def default_prefixes(model_name: str) -> tuple[str, str]:
    """Return ``(query_prefix, passage_prefix)`` appropriate for ``model_name``."""
    if "e5" in model_name.lower():
        return "query: ", "passage: "
    return "", ""


def _check_texts(texts: Sequence[str]) -> List[str]:
    if isinstance(texts, str):
        raise TypeError("pass a list of strings, not a single string")
    texts = list(texts)
    bad_type = [i for i, t in enumerate(texts) if not isinstance(t, str)]
    if bad_type:
        raise TypeError(f"non-string input at position(s) {bad_type[:5]}")
    blank = [i for i, t in enumerate(texts) if not t.strip()]
    if blank:
        raise ValueError(f"empty or whitespace-only text at position(s) {blank[:5]}; filter empty chunks first")
    return texts


def _validate_matrix(vecs: Any, n_expected: int, dim_expected: Optional[int]) -> np.ndarray:
    try:
        arr = np.asarray(vecs, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise EmbeddingError(f"model output is not a numeric array: {exc}") from exc
    if arr.ndim != 2:
        raise EmbeddingError(f"expected a 2-D embedding array, got shape {arr.shape}")
    if arr.shape[0] != n_expected:
        raise EmbeddingError(f"expected {n_expected} vectors, got {arr.shape[0]}")
    if arr.shape[1] == 0 or (dim_expected is not None and arr.shape[1] != dim_expected):
        raise EmbeddingError(f"unexpected embedding dimension {arr.shape[1]} (expected {dim_expected})")
    if not np.isfinite(arr).all():
        raise EmbeddingError("embedding contains NaN or infinite values")
    return arr


class Embedder:
    """Thin, validated wrapper around a sentence-transformers model.

    Args:
        model_name: Hugging Face model id (default from ``config.EMBEDDING_MODEL_NAME``).
        batch_size: texts per forward pass.
        device: e.g. ``"cpu"``/``"cuda"``; ``None`` lets the library decide.
        query_prefix / passage_prefix: override the automatic E5 prefixes.
        model_loader: ``callable(model_name, device) -> model`` used instead of
            importing sentence-transformers (for tests). The model must provide
            ``encode(list[str], batch_size=..., ...)`` and may provide
            ``get_sentence_embedding_dimension()`` and ``tokenizer``.
    """

    def __init__(
        self,
        model_name: Optional[str] = None,
        *,
        batch_size: Optional[int] = None,
        device: Optional[str] = None,
        query_prefix: Optional[str] = None,
        passage_prefix: Optional[str] = None,
        model_loader: Optional[Callable[[str, Optional[str]], Any]] = None,
    ) -> None:
        if model_name is None or batch_size is None:
            import config  # local import: keeps this module importable outside backend/

            model_name = model_name or config.EMBEDDING_MODEL_NAME
            batch_size = batch_size or config.EMBED_BATCH_SIZE
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        qp, pp = default_prefixes(model_name)
        self.model_name = model_name
        self.batch_size = batch_size
        self.device = device
        self.query_prefix = qp if query_prefix is None else query_prefix
        self.passage_prefix = pp if passage_prefix is None else passage_prefix
        self._loader = model_loader
        self._model: Any = None
        self._dim: Optional[int] = None
        self._lock = threading.Lock()

    # -- model handling -------------------------------------------------
    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            try:
                if self._loader is not None:
                    model = self._loader(self.model_name, self.device)
                else:
                    from sentence_transformers import SentenceTransformer  # heavy import, deferred

                    model = SentenceTransformer(self.model_name, device=self.device)
            except ImportError as exc:
                raise EmbeddingError("sentence-transformers is not installed; run `pip install -r backend/requirements.txt`") from exc
            except Exception as exc:  # network, missing files, corrupt cache, OOM ...
                raise EmbeddingError(f"could not load embedding model {self.model_name!r}: {exc}") from exc
            getter = getattr(model, "get_sentence_embedding_dimension", None)
            if callable(getter):
                dim = getter()
                if isinstance(dim, int) and dim > 0:
                    self._dim = dim
            self._model = model
            return model

    @property
    def dim(self) -> int:
        """Embedding dimension (loads the model if it is not loaded yet)."""
        self._load()
        if self._dim is None:
            self._dim = int(np.asarray(self._encode(["passage: dimension probe"])).shape[1])
        return self._dim

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def count_tokens(self, text: str) -> int:
        """Token count using the model's own tokenizer (use as ``ChunkConfig.token_counter``)."""
        tok = getattr(self._load(), "tokenizer", None)
        if tok is None or not hasattr(tok, "tokenize"):
            raise EmbeddingError("this model does not expose a tokenizer")
        return len(tok.tokenize(text))

    # -- encoding -------------------------------------------------------
    def _encode(self, prefixed: List[str]) -> Any:
        model = self._load()
        try:
            return model.encode(prefixed, batch_size=self.batch_size, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)
        except Exception as exc:
            raise EmbeddingError(f"embedding failed: {exc}") from exc

    def _embed(self, texts: Sequence[str], prefix: str) -> np.ndarray:
        texts = _check_texts(texts)
        if not texts:
            return np.empty((0, self._dim or 0), dtype=np.float32)
        out = _validate_matrix(self._encode([prefix + t for t in texts]), len(texts), self._dim)
        if self._dim is None:
            self._dim = int(out.shape[1])
        return out

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        """Embed document chunks (adds the passage prefix). Returns float32 ``(n, dim)``."""
        return self._embed(texts, self.passage_prefix)

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        """Embed search queries (adds the query prefix). Returns float32 ``(n, dim)``."""
        return self._embed(texts, self.query_prefix)


class HashingEmbedder:
    """Deterministic bag-of-words hashing embedder (offline/testing only, not semantic).

    Texts sharing words get higher cosine similarity. Same interface as
    :class:`Embedder` so it can be injected into the pipeline.
    """

    def __init__(self, dim: int = 256) -> None:
        if dim < 8:
            raise ValueError("dim must be >= 8")
        self.model_name = f"hashing-{dim}"
        self._dim = dim
        self.batch_size = 64
        self.query_prefix = ""
        self.passage_prefix = ""

    @property
    def dim(self) -> int:
        return self._dim

    @staticmethod
    def _tokens(text: str) -> List[str]:
        toks = []
        for raw in text.lower().split():
            # Strip punctuation/symbols at word edges (str.isalnum/\w would split Devanagari matras).
            lo, hi = 0, len(raw)
            while lo < hi and unicodedata.category(raw[lo])[0] in "PS":
                lo += 1
            while hi > lo and unicodedata.category(raw[hi - 1])[0] in "PS":
                hi -= 1
            if hi > lo:
                toks.append(raw[lo:hi])
        return toks

    def _embed(self, texts: Sequence[str]) -> np.ndarray:
        texts = _check_texts(texts)
        out = np.zeros((len(texts), self._dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for tok in self._tokens(text):
                h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "big")
                out[row, h % self._dim] += 1.0 if (h >> 63) & 1 else -1.0
            norm = math.sqrt(float((out[row] ** 2).sum()))
            if norm > 0:
                out[row] /= norm
        return out

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)

    def embed_queries(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed(texts)

    def count_tokens(self, text: str) -> int:
        return len(text.split())


@lru_cache(maxsize=4)
def get_embedder(model_name: Optional[str] = None) -> Embedder:
    """Return a cached :class:`Embedder` so the model is loaded at most once per name."""
    return Embedder(model_name)
