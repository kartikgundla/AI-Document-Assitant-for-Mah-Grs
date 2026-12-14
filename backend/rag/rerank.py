"""Optional second-stage reranking of the fused candidates.

Off by default (``GR_RERANK_MODEL`` unset): the hybrid score is already decent and a
cross-encoder is a large extra download. Turn it on once the evaluation set
(evaluation/questions.json) shows retrieval misses that a reranker fixes.

A multilingual cross-encoder is needed for Marathi, for example ``BAAI/bge-reranker-v2-m3``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol, Sequence

__all__ = ["Reranker", "CrossEncoderReranker", "rerank"]


class Reranker(Protocol):
    def score(self, query: str, texts: Sequence[str]) -> Sequence[float]: ...


class CrossEncoderReranker:
    """sentence-transformers ``CrossEncoder`` loaded on first use."""

    def __init__(self, model_name: str, *, max_length: int = 512) -> None:
        self.model_name = model_name
        self.max_length = max_length
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import CrossEncoder  # deferred: heavy import

            self._model = CrossEncoder(self.model_name, max_length=self.max_length)
        return self._model

    def score(self, query: str, texts: Sequence[str]) -> List[float]:
        pairs = [(query, t) for t in texts]
        return [float(s) for s in self._load().predict(pairs)]


def rerank(query: str, candidates: List[Dict[str, Any]], top_k: int, reranker: Optional[Reranker] = None) -> List[Dict[str, Any]]:
    """Return the best ``top_k`` candidates, best first, with ``rank`` renumbered from 1.

    Without a reranker the incoming order (fused score) is kept. With one, candidates are
    re-sorted by ``rerank_score``; ties keep the earlier (fused) order.
    """
    if not candidates:
        return []
    if reranker is None:
        ordered = list(candidates)
    else:
        scores = list(reranker.score(query, [c["text"] for c in candidates]))
        if len(scores) != len(candidates):
            raise ValueError("reranker returned a different number of scores than candidates")
        pairs = sorted(zip(range(len(candidates)), scores), key=lambda p: (-p[1], p[0]))
        ordered = [{**candidates[i], "rerank_score": s} for i, s in pairs]
    out = ordered[:top_k]
    for rank, c in enumerate(out, start=1):
        c["rank"] = rank
    return out