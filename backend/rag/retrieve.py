"""Retrieval for the answer step: a thin wrapper around ``ingestion.build_index.Index``.

``Index.search`` already does the hybrid search (FAISS + BM25, merged by reciprocal-rank
fusion). This wrapper adds three things the answer step needs:

  * flat hit dicts (the chunk fields + ``rank``, ``score``, ``dense_score``);
  * a search limited to one GR sees EVERY chunk of the index before filtering (the plain
    ``Index.search`` filters after taking its top 30, which can leave a selected GR empty);
  * an 18-digit GR id typed in the question limits the search to that GR.

``dense_score`` is the cosine similarity, used by verification.confidence for the optional
"not found" cutoff. E5 cosines sit in a narrow high band, so calibrate it with
``python evaluation/run_eval.py --calibrate`` instead of guessing.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

__all__ = ["Retriever"]

_GR_ID_RE = re.compile(r"(?<!\d)\d{18}(?!\d)")


class Retriever:
    def __init__(self, index: Any, embedder: Any, *, pool: int = 30) -> None:
        self.index, self.embedder, self.pool = index, embedder, pool
        self._known_gr_ids = {c["gr_id"] for c in index.chunks}

    @classmethod
    def from_config(cls) -> "Retriever":
        import json

        import config
        from ingestion.build_index import Index
        from ingestion.embed import get_embedder

        # Use the same embedder the index was built with (so a --embedder hash test index works too)
        name = "e5"
        try:
            meta = json.loads(config.INDEX_META_FILE.read_text(encoding="utf-8"))
            name = "hash" if meta.get("embedder") == "hash" else "e5"
        except (OSError, ValueError):
            pass
        return cls(Index(), get_embedder(name))

    def _gr_id_in_question(self, question: str) -> Optional[str]:
        found = {g for g in _GR_ID_RE.findall(question) if g in self._known_gr_ids}
        return found.pop() if len(found) == 1 else None

    def retrieve(self, question: str, top_k: int = 5, *, gr_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Up to ``top_k`` chunks for ``question``, best first (``[]`` if nothing matched)."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be an integer >= 1")
        gr_id = gr_id or self._gr_id_in_question(question)
        pool = len(self.index.chunks) if gr_id else self.pool
        hits = self.index.search(question, self.embedder, k=top_k, gr_id=gr_id, pool=pool)
        return [
            {**h["chunk"], "rank": rank, "score": h["score"], "dense_score": h["cosine"]}
            for rank, h in enumerate(hits, start=1)
        ]