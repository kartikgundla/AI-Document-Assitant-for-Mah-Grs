"""Retrieval for the answer step: a thin layer on top of ``ingestion.build_index.Index``.

``Index.search`` already does the hybrid search (FAISS + BM25, merged by reciprocal-rank fusion).
This layer adds what the answer step needs:

  * flat hit dicts (the chunk fields + ``rank``, ``score``, ``dense_score``);
  * a search limited to one GR sees EVERY chunk of that GR (plain ``Index.search`` filters after
    taking its top 30, which can leave a selected GR empty);
  * an 18-digit GR id typed in the question limits the search to that GR;
  * OPTIONAL query translation (``expander``): the question is also searched in the other language
    and the result lists are merged;
  * OPTIONAL reranking (``reranker``): a cross-encoder re-orders the top candidates.

``dense_score`` is the best cosine similarity seen for the chunk, used by
verification.confidence for the optional "not found" cutoff (calibrate it with
``python evaluation/run_eval.py --calibrate``).
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional

from rag.glossary import concepts, keyword_ranking

__all__ = ["Retriever"]

_GR_ID_RE = re.compile(r"(?<!\d)\d{18}(?!\d)")
_RRF_K = 60


class Retriever:
    def __init__(
        self,
        index: Any,
        embedder: Any,
        *,
        pool: int = 30,
        expander: Optional[Callable[[str], List[str]]] = None,
        reranker: Any = None,
        rerank_candidates: int = 20,
    ) -> None:
        self.index, self.embedder, self.pool = index, embedder, pool
        self.expander, self.reranker = expander, reranker
        self.rerank_candidates = rerank_candidates
        self._known_gr_ids = {c["gr_id"] for c in index.chunks}

    @classmethod
    def from_config(cls, llm: Any = None) -> "Retriever":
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

        expander = None
        if getattr(config, "QUERY_TRANSLATE", False) and llm is not None:
            from rag.query import make_expander
            expander = make_expander(llm)
        reranker = None
        if getattr(config, "USE_RERANK", False):
            from rag.rerank import CrossEncoderReranker
            reranker = CrossEncoderReranker(config.RERANK_MODEL)
        return cls(Index(), get_embedder(name), expander=expander, reranker=reranker,
                   rerank_candidates=getattr(config, "RERANK_CANDIDATES", 20))

    def _gr_id_in_question(self, question: str) -> Optional[str]:
        found = {g for g in _GR_ID_RE.findall(question) if g in self._known_gr_ids}
        return found.pop() if len(found) == 1 else None

    def _search_all(self, queries: List[str], k: int, gr_id: Optional[str]) -> List[Dict[str, Any]]:
        """Search with every query and merge the lists (reciprocal-rank fusion again)."""
        pool = len(self.index.chunks) if gr_id else self.pool
        merged: Dict[str, Dict[str, Any]] = {}
        for q in queries:
            hits = self.index.search(q, self.embedder, k=k, gr_id=gr_id, pool=pool)
            for rank, h in enumerate(hits):
                cid = h["chunk"]["chunk_id"]
                cur = merged.setdefault(cid, {"chunk": h["chunk"], "score": 0.0, "cosine": h["cosine"]})
                cur["score"] += 1.0 / (_RRF_K + rank)
                cur["cosine"] = max(cur["cosine"], h["cosine"])
        # third list: word-start matching with English <-> Marathi terms (BM25 needs exact words)
        chunks = [c for c in self.index.chunks if not gr_id or c["gr_id"] == gr_id]
        for q in queries:      # one list per language, so each one gets a say
            for rank, chunk in enumerate(keyword_ranking(chunks, concepts(q), k)):
                cur = merged.setdefault(chunk["chunk_id"], {"chunk": chunk, "score": 0.0, "cosine": 0.0})
                cur["score"] += 1.0 / (_RRF_K + rank)
        return sorted(merged.values(), key=lambda m: -m["score"])

    def retrieve(self, question: str, top_k: int = 5, *, gr_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Up to ``top_k`` chunks for ``question``, best first (``[]`` if nothing matched)."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be an integer >= 1")
        gr_id = gr_id or self._gr_id_in_question(question)

        queries = [question]
        if self.expander is not None:
            queries += [q for q in self.expander(question) if q and q != question]

        want = max(top_k, self.rerank_candidates) if self.reranker is not None else top_k
        merged = self._search_all(queries, want, gr_id)[:want]
        hits = [
            {**m["chunk"], "score": round(m["score"], 5), "dense_score": m["cosine"]}
            for m in merged
        ]
        if self.reranker is not None and hits:
            hits = self.reranker.rerank(question, hits, top_k)
        hits = hits[:top_k]
        for rank, h in enumerate(hits, start=1):
            h["rank"] = rank
        return hits