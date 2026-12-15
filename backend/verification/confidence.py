"""The "not found" gate that runs BEFORE the LLM is called.

Cosine scores from the E5 model are squeezed into a narrow high band, so the score alone
cannot prove an answer exists. It is only used to drop questions that are clearly
unrelated to every GR (saving a Gemini call). The real checks are: the model must say
``found: true``, and its quote must be found on the cited page (verification.cite).

Pick the threshold from data, not by guessing:  python evaluation/run_eval.py --calibrate
"""

from __future__ import annotations

from typing import Any, Dict, Sequence

__all__ = ["top_dense_score", "enough_evidence"]


def top_dense_score(hits: Sequence[Dict[str, Any]]) -> float:
    scores = [h["dense_score"] for h in hits if h.get("dense_score") is not None]
    return max(scores) if scores else 0.0


def enough_evidence(hits: Sequence[Dict[str, Any]], min_dense_score: float) -> bool:
    """False when there are no hits, or the best cosine score is below ``min_dense_score``."""
    if not hits:
        return False
    return top_dense_score(hits) >= min_dense_score