"""Optional second-stage reranker: re-orders the first-stage candidates with a cross-encoder.

Off by default (config.USE_RERANK). The cross-encoder reads (question, chunk) TOGETHER, so it is
more accurate than the embedding search but slower, so only the top ~20 candidates go through it.
Turn it on only if `python evaluation/run_eval.py --retrieval-only` shows a better hit@5.
"""

from __future__ import annotations

from typing import Any, Dict, List

__all__ = ["CrossEncoderReranker"]


class CrossEncoderReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self.model_name = model_name
        self._model: Any = None  # loaded on first use (heavy import + download)

    def _load(self) -> Any:
        if self._model is None:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(self, question: str, hits: List[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
        """Return the best ``top_k`` of ``hits`` re-sorted by cross-encoder score (adds ``rerank_score``)."""
        if len(hits) <= 1:
            return hits[:top_k]
        scores = self._load().predict([(question, h["text"]) for h in hits])
        scored = [{**h, "rerank_score": float(s)} for h, s in zip(hits, scores)]
        scored.sort(key=lambda h: -h["rerank_score"])
        return scored[:top_k]