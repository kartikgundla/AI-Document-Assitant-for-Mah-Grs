"""FAISS vector index over chunk records, with a checked vector <-> chunk mapping.

Design
------
* ``IndexFlatIP`` (exact inner-product search) over **L2-normalised** vectors, so the
  score is cosine similarity in ``[-1, 1]``. Exact search is plenty for the expected
  size (thousands of chunks) and has no training step.
* Vector ``i`` in FAISS corresponds to ``records[i]``; the position is the only link,
  so the two are always saved and verified together.
* Files in the index directory (default ``config.INDEX_DIR``):
    ``faiss.index``      the FAISS index
    ``chunks.json``      chunk records in vector order (UTF-8)
    ``index_meta.json``  schema version, dim, count, model name and checksums
* ``load`` raises :class:`IndexIntegrityError` if the index size, dimension, chunk-id
  checksum or ``chunks.json`` checksum disagree, and :class:`IndexNotBuiltError` if
  the files do not exist yet.
* With a ``gr_id`` filter the whole (flat) index is scored and then filtered, which is
  exact and fast at this scale.

BM25 (mentioned in docs/architecture.md) is not part of this module.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

import numpy as np

__all__ = [
    "IndexNotBuiltError",
    "IndexIntegrityError",
    "FaissUnavailableError",
    "VectorIndex",
    "build_index",
    "load_index",
    "INDEX_FILE",
    "CHUNKS_FILE",
    "META_FILE",
]

INDEX_FILE = "faiss.index"
CHUNKS_FILE = "chunks.json"
META_FILE = "index_meta.json"
SCHEMA_VERSION = 1
_REQUIRED_FIELDS = ("chunk_id", "gr_id", "page", "text")


class IndexNotBuiltError(RuntimeError):
    """The index (or its files) does not exist yet; build it first."""


class IndexIntegrityError(RuntimeError):
    """Index and metadata disagree, or the index does not match the embedding model."""


class FaissUnavailableError(RuntimeError):
    """The ``faiss`` package is not installed."""


def _faiss() -> Any:
    try:
        import faiss  # noqa: WPS433 (deferred so other modules import without it)
    except ImportError as exc:
        raise FaissUnavailableError("faiss is not installed; run `pip install faiss-cpu` (see backend/requirements.txt)") from exc
    return faiss


def _normalise_rows(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    if (norms == 0).any():
        raise ValueError("cannot normalise a zero vector (an embedding is all zeros)")
    return (mat / norms).astype(np.float32, copy=False)


def _as_matrix(vectors: Any, what: str) -> np.ndarray:
    try:
        arr = np.asarray(vectors, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{what} must be numeric: {exc}") from exc
    if arr.ndim != 2 or arr.shape[1] == 0:
        raise ValueError(f"{what} must be a non-empty 2-D array, got shape {arr.shape}")
    if not np.isfinite(arr).all():
        raise ValueError(f"{what} contains NaN or infinite values")
    return np.ascontiguousarray(arr)


def _ids_checksum(records: Sequence[Dict[str, Any]]) -> str:
    return hashlib.sha256("\n".join(str(r["chunk_id"]) for r in records).encode("utf-8")).hexdigest()


def _file_checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _atomic_replace(tmp: Path, final: Path) -> None:
    os.replace(tmp, final)


class VectorIndex:
    """A FAISS index plus the chunk records its vectors came from."""

    def __init__(self, index: Any, records: List[Dict[str, Any]], *, model_name: Optional[str] = None) -> None:
        if index.ntotal != len(records):
            raise IndexIntegrityError(f"index has {index.ntotal} vectors but there are {len(records)} chunk records")
        self.index = index
        self.records = records
        self.model_name = model_name

    @property
    def size(self) -> int:
        return len(self.records)

    @property
    def dim(self) -> int:
        return int(self.index.d)

    # ---------------------------------------------------------------- search
    def search_vector(
        self,
        query_vector: Any,
        top_k: int = 5,
        *,
        gr_id: Optional[str] = None,
        min_score: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Top-``top_k`` chunks for an already-embedded query (cosine similarity).

        Each result has ``rank`` (from 1), ``score`` and the chunk fields: ``chunk_id``,
        ``gr_id``, ``page``, ``text``, ``char_start``, ``char_end``, ``source_pdf``,
        ``bbox`` and ``bbox_xywh`` (both ``None`` when unavailable). Results are ordered best first.
        """
        if self.size == 0:
            raise IndexNotBuiltError("the index is empty; build it before searching")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be an integer >= 1")
        q = np.asarray(query_vector, dtype=np.float32)
        if q.ndim == 1:
            q = q[None, :]
        if q.ndim != 2 or q.shape[0] != 1:
            raise ValueError("query_vector must be one vector")
        if q.shape[1] != self.dim:
            raise ValueError(f"query dimension {q.shape[1]} does not match index dimension {self.dim}")
        if not np.isfinite(q).all():
            raise ValueError("query vector contains NaN or infinite values")
        q = _normalise_rows(np.ascontiguousarray(q))

        k = self.size if gr_id is not None else min(top_k, self.size)
        scores, ids = self.index.search(q, k)
        results: List[Dict[str, Any]] = []
        for score, idx in zip(scores[0], ids[0]):
            if idx < 0:
                continue
            rec = self.records[int(idx)]
            if gr_id is not None and rec["gr_id"] != gr_id:
                continue
            if min_score is not None and float(score) < min_score:
                continue
            results.append(
                {
                    "rank": len(results) + 1,
                    "score": float(score),
                    "chunk_id": rec["chunk_id"],
                    "gr_id": rec["gr_id"],
                    "page": rec["page"],
                    "text": rec["text"],
                    "char_start": rec.get("char_start"),
                    "char_end": rec.get("char_end"),
                    "source_pdf": rec.get("source_pdf"),
                    "bbox": rec.get("bbox"),
                    "bbox_xywh": rec.get("bbox_xywh"),  # None for indexes built before this field existed
                }
            )
            if len(results) == top_k:
                break
        return results

    def search(self, query: str, embedder: Any, top_k: int = 5, *, gr_id: Optional[str] = None, min_score: Optional[float] = None) -> List[Dict[str, Any]]:
        """Embed ``query`` with ``embedder.embed_queries`` and search."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        emb_name = getattr(embedder, "model_name", None)
        if self.model_name and emb_name and emb_name != self.model_name:
            raise IndexIntegrityError(f"index was built with {self.model_name!r} but the query embedder is {emb_name!r}")
        vec = embedder.embed_queries([query])
        return self.search_vector(vec[0], top_k, gr_id=gr_id, min_score=min_score)

    # ------------------------------------------------------------ persistence
    def save(self, index_dir: Union[str, Path]) -> Path:
        """Write index, chunk records and metadata to ``index_dir`` (created if needed)."""
        faiss = _faiss()
        out = Path(index_dir)
        out.mkdir(parents=True, exist_ok=True)
        tmp_index, tmp_chunks, tmp_meta = (out / f"{n}.tmp" for n in (INDEX_FILE, CHUNKS_FILE, META_FILE))
        try:
            faiss.write_index(self.index, str(tmp_index))
            tmp_chunks.write_text(json.dumps(self.records, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            meta = {
                "schema_version": SCHEMA_VERSION,
                "metric": "cosine (inner product on L2-normalised vectors)",
                "model_name": self.model_name,
                "dim": self.dim,
                "count": self.size,
                "chunk_ids_sha256": _ids_checksum(self.records),
                "chunks_file_sha256": _file_checksum(tmp_chunks),
            }
            tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            # Meta last: a crash before this line leaves the previous, self-consistent set.
            _atomic_replace(tmp_index, out / INDEX_FILE)
            _atomic_replace(tmp_chunks, out / CHUNKS_FILE)
            _atomic_replace(tmp_meta, out / META_FILE)
        finally:
            for t in (tmp_index, tmp_chunks, tmp_meta):
                if t.exists():
                    t.unlink()
        return out

    @classmethod
    def load(cls, index_dir: Union[str, Path]) -> "VectorIndex":
        """Load and verify a saved index.

        Raises:
            IndexNotBuiltError: files are missing (index not built yet).
            IndexIntegrityError: files disagree with each other or are unreadable.
        """
        d = Path(index_dir)
        paths = {name: d / name for name in (INDEX_FILE, CHUNKS_FILE, META_FILE)}
        missing = [n for n, p in paths.items() if not p.is_file()]
        if missing:
            raise IndexNotBuiltError(f"index not built: missing {', '.join(missing)} in {d}")
        try:
            meta = json.loads(paths[META_FILE].read_text(encoding="utf-8"))
            records = json.loads(paths[CHUNKS_FILE].read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise IndexIntegrityError(f"cannot read index metadata: {exc}") from exc
        if not isinstance(meta, dict) or not isinstance(records, list):
            raise IndexIntegrityError("index metadata has the wrong structure")
        if meta.get("schema_version") != SCHEMA_VERSION:
            raise IndexIntegrityError(f"unsupported index schema_version {meta.get('schema_version')!r}")
        if meta.get("chunks_file_sha256") != _file_checksum(paths[CHUNKS_FILE]):
            raise IndexIntegrityError("chunks.json does not match the checksum recorded when the index was saved")
        try:
            index = _faiss().read_index(str(paths[INDEX_FILE]))
        except FaissUnavailableError:
            raise
        except Exception as exc:
            raise IndexIntegrityError(f"cannot read FAISS index: {exc}") from exc
        if index.ntotal != len(records) or index.ntotal != meta.get("count"):
            raise IndexIntegrityError(f"size mismatch: index={index.ntotal}, chunk records={len(records)}, metadata={meta.get('count')}")
        if index.d != meta.get("dim"):
            raise IndexIntegrityError(f"dimension mismatch: index={index.d}, metadata={meta.get('dim')}")
        if any(not isinstance(r, dict) or "chunk_id" not in r for r in records) or _ids_checksum(records) != meta.get("chunk_ids_sha256"):
            raise IndexIntegrityError("chunk ids do not match the order recorded when the index was saved")
        return cls(index, records, model_name=meta.get("model_name"))


def build_index(chunks: Sequence[Dict[str, Any]], embeddings: Any, *, model_name: Optional[str] = None) -> VectorIndex:
    """Build a :class:`VectorIndex` from chunk records and their embeddings.

    ``embeddings[i]`` must be the embedding of ``chunks[i]``. Vectors are L2-normalised
    here (idempotent), so inner product equals cosine similarity.

    Raises:
        ValueError: no chunks, count/shape mismatch, NaN/inf or zero vectors,
            missing required chunk fields, or duplicate ``chunk_id``.
    """
    records = [dict(c) for c in chunks]
    if not records:
        raise ValueError("no chunks to index")
    mat = _as_matrix(embeddings, "embeddings")
    if mat.shape[0] != len(records):
        raise ValueError(f"{len(records)} chunks but {mat.shape[0]} embeddings")
    seen = set()
    for i, rec in enumerate(records):
        missing = [f for f in _REQUIRED_FIELDS if f not in rec or rec[f] is None]
        if missing:
            raise ValueError(f"chunk at position {i} is missing field(s): {', '.join(missing)}")
        if rec["chunk_id"] in seen:
            raise ValueError(f"duplicate chunk_id {rec['chunk_id']!r}")
        seen.add(rec["chunk_id"])
    mat = _normalise_rows(mat)
    faiss = _faiss()
    index = faiss.IndexFlatIP(int(mat.shape[1]))
    index.add(mat)
    return VectorIndex(index, records, model_name=model_name)


def load_index(index_dir: Union[str, Path]) -> VectorIndex:
    """Convenience alias for :meth:`VectorIndex.load`."""
    return VectorIndex.load(index_dir)
