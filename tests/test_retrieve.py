"""Tests for rag/bm25.py, rag/rerank.py and rag/retrieve.py. No FAISS, no model download:
a numpy stand-in index and the offline HashingEmbedder are used."""
import numpy as np
import pytest

from ingestion.embed import HashingEmbedder
from rag.bm25 import BM25Index, tokenize
from rag.rerank import rerank
from rag.retrieve import Retriever, reciprocal_rank_fusion

GR_A, GR_B = "202001010000000001", "202002020000000002"
CHUNKS = [
    {"chunk_id": f"{GR_A}_p1_c1", "gr_id": GR_A, "page": 1, "text": "शासकीय कर्मचाऱ्यांच्या बदल्या मे महिन्यात करण्यात येतील"},
    {"chunk_id": f"{GR_A}_p2_c1", "gr_id": GR_A, "page": 2, "text": "अर्ज सादर करण्याची अंतिम मुदत 15 जून 2018 आहे"},
    {"chunk_id": f"{GR_B}_p1_c1", "gr_id": GR_B, "page": 1, "text": "Admission capacity for engineering courses is reduced for the year 2019"},
    {"chunk_id": f"{GR_B}_p3_c1", "gr_id": GR_B, "page": 3, "text": "The fee structure is revised by the Fee Regulating Authority"},
]


class FakeIndex:
    """Same surface as VectorIndex: .records and .search_vector."""

    def __init__(self, records, embedder):
        self.records = records
        self.mat = np.asarray(embedder.embed_passages([r["text"] for r in records]), dtype=np.float32)
        self.mat /= np.linalg.norm(self.mat, axis=1, keepdims=True)

    def search_vector(self, vec, top_k=5, *, gr_id=None, min_score=None):
        q = np.asarray(vec, dtype=np.float32)
        q = q / np.linalg.norm(q)
        sims = self.mat @ q
        out = []
        for i in np.argsort(-sims):
            r = self.records[int(i)]
            if gr_id is not None and r["gr_id"] != gr_id:
                continue
            out.append({"rank": len(out) + 1, "score": float(sims[i]), **r, "bbox": None, "bbox_xywh": None, "source_pdf": None})
            if len(out) == top_k:
                break
        return out


@pytest.fixture()
def retriever():
    emb = HashingEmbedder()
    return Retriever(FakeIndex(CHUNKS, emb), emb, candidates=4)


def test_tokenize_keeps_marathi_words_whole():
    toks = tokenize("शासकीय कर्मचाऱ्यांच्या बदल्या")
    assert "कर्मचाऱ्यांच्या" in toks and "बदल्या" in toks  # not split at vowel signs / virama


def test_tokenize_maps_devanagari_digits_and_drops_stopwords():
    assert "2018" in tokenize("२०१८ साली")
    assert "the" not in tokenize("the fee")


def test_bm25_finds_exact_number():
    bm = BM25Index(CHUNKS)
    pos, score = bm.search("15 जून 2018", 3)[0]
    assert pos == 1 and score > 0


def test_bm25_gr_filter_and_no_match():
    bm = BM25Index(CHUNKS)
    assert all(CHUNKS[p]["gr_id"] == GR_B for p, _ in bm.search("fee admission", 5, gr_id=GR_B))
    assert bm.search("zzzzqqqq", 5) == []
    assert bm.search("", 5) == []


def test_rrf_prefers_chunks_in_both_lists():
    fused = reciprocal_rank_fusion(["a", "b"], ["b", "c"])
    assert fused["b"] > fused["a"] and fused["b"] > fused["c"]


def test_retrieve_returns_ranked_hits_with_scores(retriever):
    hits = retriever.retrieve("अर्ज सादर करण्याची मुदत 15 जून", top_k=2)
    assert hits[0]["chunk_id"] == f"{GR_A}_p2_c1"
    assert [h["rank"] for h in hits] == [1, 2]
    assert all(h["dense_score"] is not None for h in hits)
    assert hits[0]["bm25_score"] is not None


def test_retrieve_respects_gr_id(retriever):
    hits = retriever.retrieve("fee", top_k=4, gr_id=GR_B)
    assert hits and all(h["gr_id"] == GR_B for h in hits)


def test_retrieve_detects_gr_id_in_question(retriever):
    hits = retriever.retrieve(f"what is the fee in {GR_B}", top_k=4)
    assert hits and all(h["gr_id"] == GR_B for h in hits)


def test_retrieve_validates_input(retriever):
    with pytest.raises(ValueError):
        retriever.retrieve("   ")
    with pytest.raises(ValueError):
        retriever.retrieve("fee", top_k=0)


def test_rerank_reorders_and_renumbers():
    class Rev:
        def score(self, q, texts):
            return [float(i) for i in range(len(texts))]  # last candidate scores highest

    cands = [{"chunk_id": "a", "text": "x"}, {"chunk_id": "b", "text": "y"}]
    out = rerank("q", cands, 2, Rev())
    assert [c["chunk_id"] for c in out] == ["b", "a"] and [c["rank"] for c in out] == [1, 2]
    assert rerank("q", [], 3) == []