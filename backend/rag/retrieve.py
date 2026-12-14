"""Hybrid retrieval: dense (FAISS) + BM25, fused with reciprocal rank fusion, optional rerank.

    from rag.retrieve import Retriever
    retriever = Retriever.from_config()
    hits = retriever.retrieve("What is the deadline for the transfers?", top_k=5)

Each hit is the chunk record from the index (``chunk_id, gr_id, page, text, char_start,
char_end, source_pdf, bbox, bbox_xywh``) plus:

    rank           1-based position in the returned list
    score          fused score (RRF; only meaningful for ordering)
    dense_score    cosine similarity of the chunk to the question, or None if BM25-only
    bm25_score     BM25 score, or None if the chunk was found by the dense search only
    dense_rank / bm25_rank   1-based rank in each list, or None
    rerank_score   only when a reranker is used

Use ``dense_score`` (not ``score``) for the "information not found" decision in
verification/confidence.py: RRF scores are rank-based and carry no absolute meaning.
E5 cosine scores are compressed into a narrow high band, so the threshold has to be
calibrated on evaluation/questions.json rather than guessed.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ingestion.normalise import prepare_text
from rag.bm25 import BM25Index
from rag.rerank import Reranker, rerank

__all__ = ["Retriever", "reciprocal_rank_fusion"]

_GR_ID_RE = re.compile(r"(?<!\d)\d{18}(?!\d)")


def reciprocal_rank_fusion(
    dense_ids: List[str],
    bm25_ids: List[str],
    *,
    k: int = 60,
    dense_weight: float = 1.0,
    bm25_weight: float = 1.0,
) -> Dict[str, float]:
    """RRF score per chunk id: ``sum(weight / (k + rank))`` over the lists it appears in."""
    fused: Dict[str, float] = {}
    for weight, ids in ((dense_weight, dense_ids), (bm25_weight, bm25_ids)):
        for rank, cid in enumerate(ids, start=1):
            fused[cid] = fused.get(cid, 0.0) + weight / (k + rank)
    return fused


class Retriever:
    """``index`` needs ``.records`` and ``.search_vector(vec, top_k, gr_id=...)``
    (ingestion.build_index.VectorIndex); ``embedder`` needs ``embed_queries``."""

    def __init__(
        self,
        index: Any,
        embedder: Any,
        *,
        reranker: Optional[Reranker] = None,
        candidates: int = 30,
        rrf_k: int = 60,
        dense_weight: float = 1.0,
        bm25_weight: float = 1.0,
    ) -> None:
        self.index = index
        self.embedder = embedder
        self.reranker = reranker
        self.candidates = candidates
        self.rrf_k = rrf_k
        self.dense_weight = dense_weight
        self.bm25_weight = bm25_weight
        self.bm25 = BM25Index(index.records)
        self._known_gr_ids = {r["gr_id"] for r in index.records}

    @classmethod
    def from_config(cls, embedder: Any = None, **kwargs: Any) -> "Retriever":
        """Load the saved index from ``config.INDEX_DIR`` (and the default embedder)."""
        import config
        from ingestion.build_index import load_index

        if embedder is None:
            from ingestion.embed import get_embedder

            embedder = get_embedder()
        reranker = kwargs.pop("reranker", None)
        model = getattr(config, "RERANK_MODEL", None)
        if reranker is None and model:
            from rag.rerank import CrossEncoderReranker

            reranker = CrossEncoderReranker(model)
        return cls(
            load_index(config.INDEX_DIR),
            embedder,
            reranker=reranker,
            candidates=getattr(config, "RETRIEVE_CANDIDATES", 30),
            rrf_k=getattr(config, "RRF_K", 60),
            **kwargs,
        )

    def _gr_id_in_question(self, question: str) -> Optional[str]:
        """A GR id typed in the question (e.g. "in GR 202506101247421908 ...") limits the search to it."""
        found = [g for g in _GR_ID_RE.findall(question) if g in self._known_gr_ids]
        return found[0] if len(set(found)) == 1 else None

    def retrieve(self, question: str, top_k: int = 5, *, gr_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return up to ``top_k`` chunks for ``question``, best first (``[]`` if nothing matched)."""
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be an integer >= 1")

        query = prepare_text(question)  # same cleaning + Unicode form as the indexed chunks
        if not query:
            return []
        gr_id = gr_id or self._gr_id_in_question(query)
        n = max(self.candidates, top_k)

        qvec = self.embedder.embed_queries([query])[0]
        dense_hits = self.index.search_vector(qvec, n, gr_id=gr_id)
        bm25_hits = self.bm25.search(query, n, gr_id=gr_id)

        by_id: Dict[str, Dict[str, Any]] = {}
        for rank, h in enumerate(dense_hits, start=1):
            by_id[h["chunk_id"]] = {**h, "dense_score": h["score"], "dense_rank": rank, "bm25_score": None, "bm25_rank": None}
        for rank, (pos, score) in enumerate(bm25_hits, start=1):
            rec = self.bm25.records[pos]
            cid = rec["chunk_id"]
            if cid not in by_id:
                by_id[cid] = {
                    "chunk_id": cid, "gr_id": rec["gr_id"], "page": rec["page"], "text": rec["text"],
                    "char_start": rec.get("char_start"), "char_end": rec.get("char_end"),
                    "source_pdf": rec.get("source_pdf"), "bbox": rec.get("bbox"), "bbox_xywh": rec.get("bbox_xywh"),
                    "dense_score": None, "dense_rank": None,
                }
            by_id[cid]["bm25_score"], by_id[cid]["bm25_rank"] = score, rank

        fused = reciprocal_rank_fusion(
            [h["chunk_id"] for h in dense_hits],
            [self.bm25.records[pos]["chunk_id"] for pos, _ in bm25_hits],
            k=self.rrf_k, dense_weight=self.dense_weight, bm25_weight=self.bm25_weight,
        )
        ordered = sorted(by_id.values(), key=lambda c: (-fused[c["chunk_id"]], c["chunk_id"]))
        for c in ordered:
            c["score"] = fused[c["chunk_id"]]

        # BM25-only hits have no cosine score; fill it so confidence checks always have one.
        missing = [c for c in ordered if c["dense_score"] is None]
        if missing:
            import numpy as np

            mat = np.asarray(self.embedder.embed_passages([c["text"] for c in missing]), dtype=np.float32)
            q = np.asarray(qvec, dtype=np.float32)
            sims = (mat @ q) / (np.linalg.norm(mat, axis=1) * np.linalg.norm(q) + 1e-12)
            for c, s in zip(missing, sims):
                c["dense_score"] = float(s)

        return rerank(query, ordered, top_k, self.reranker)