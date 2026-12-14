"""Tests for backend/ingestion/build_index.py with fixed vectors (needs the faiss package)."""
import json

import numpy as np
import pytest

faiss = pytest.importorskip("faiss")

from ingestion.build_index import (  # noqa: E402
    CHUNKS_FILE,
    INDEX_FILE,
    META_FILE,
    IndexIntegrityError,
    IndexNotBuiltError,
    VectorIndex,
    build_index,
    load_index,
)
from ingestion.embed import HashingEmbedder  # noqa: E402

BOX = {"x0": 1.0, "y0": 2.0, "x1": 30.0, "y1": 12.0}


def make_chunks():
    return [
        {"chunk_id": "G1_p1_c1", "gr_id": "G1", "page": 1, "text": "निधी वितरणास मान्यता", "char_start": 0, "char_end": 21, "bbox": BOX, "source_pdf": "a.pdf"},
        {"chunk_id": "G1_p2_c1", "gr_id": "G1", "page": 2, "text": "Funds shall be released", "char_start": 0, "char_end": 23, "bbox": None, "source_pdf": "a.pdf"},
        {"chunk_id": "G2_p1_c1", "gr_id": "G2", "page": 1, "text": "mixed मजकूर text", "char_start": 0, "char_end": 16, "bbox": None, "source_pdf": None},
        {"chunk_id": "G2_p3_c1", "gr_id": "G2", "page": 3, "text": "अटी व शर्ती", "char_start": 0, "char_end": 11, "bbox": None, "source_pdf": None},
    ]


VECS = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]], dtype=np.float32)


def built(model_name="fixed"):
    return build_index(make_chunks(), VECS, model_name=model_name)


def test_build_maps_each_vector_to_its_chunk():
    idx = built()
    assert (idx.size, idx.dim) == (4, 3)
    for pos, chunk in enumerate(make_chunks()):
        top = idx.search_vector(VECS[pos], 1)[0]
        assert top["chunk_id"] == chunk["chunk_id"] and top["text"] == chunk["text"]


def test_top_k_ordering_scores_and_fields():
    res = built().search_vector([1, 0.1, 0], 3)
    assert [r["rank"] for r in res] == [1, 2, 3]
    assert [r["chunk_id"] for r in res] == ["G1_p1_c1", "G2_p3_c1", "G1_p2_c1"]
    assert res[0]["score"] >= res[1]["score"] >= res[2]["score"]
    top = res[0]
    assert {"rank", "score", "chunk_id", "gr_id", "page", "text", "source_pdf", "bbox", "char_start", "char_end"} <= set(top)
    assert (top["gr_id"], top["page"], top["source_pdf"], top["bbox"]) == ("G1", 1, "a.pdf", BOX)
    assert isinstance(top["score"], float)


def test_scores_are_cosine_similarity_regardless_of_vector_length():
    idx = build_index(make_chunks(), VECS * 50)
    res = idx.search_vector(np.array([2, 0, 0]) * 7, 4)
    assert res[0]["score"] == pytest.approx(1.0, abs=1e-5)
    by_id = {r["chunk_id"]: r["score"] for r in res}
    assert by_id["G1_p2_c1"] == pytest.approx(0.0, abs=1e-6)
    assert by_id["G2_p3_c1"] == pytest.approx(1 / np.sqrt(2), abs=1e-5)


def test_missing_bbox_stays_null_in_results():
    res = built().search_vector([0, 1, 0], 1)
    assert res[0]["bbox"] is None


def test_top_k_larger_than_index_returns_everything_and_invalid_k_rejected():
    assert len(built().search_vector([1, 1, 1], 50)) == 4
    for bad in (0, -1, 2.5, "3", True):
        with pytest.raises(ValueError):
            built().search_vector([1, 1, 1], bad)


def test_gr_id_filter_and_min_score():
    idx = built()
    res = idx.search_vector([1, 1, 1], 10, gr_id="G2")
    assert {r["gr_id"] for r in res} == {"G2"} and [r["rank"] for r in res] == [1, 2]
    assert [r["chunk_id"] for r in idx.search_vector([1, 0, 0], 10, gr_id="G2", min_score=0.5)] == ["G2_p3_c1"]
    assert idx.search_vector([1, 1, 1], 10, gr_id="NOPE") == []
    assert all(r["score"] >= 0.9 for r in idx.search_vector([1, 0, 0], 4, min_score=0.9))


def test_query_validation():
    idx = built()
    with pytest.raises(ValueError, match="dimension"):
        idx.search_vector([1, 0], 1)
    with pytest.raises(ValueError, match="NaN"):
        idx.search_vector([1, np.nan, 0], 1)
    with pytest.raises(ValueError):
        idx.search_vector([[1, 0, 0], [0, 1, 0]], 1)
    with pytest.raises(ValueError, match="zero"):
        idx.search_vector([0, 0, 0], 1)


# ---------------------------------------------------------------- build-time validation
def test_build_rejects_bad_inputs():
    with pytest.raises(ValueError, match="no chunks"):
        build_index([], np.zeros((0, 3)))
    with pytest.raises(ValueError, match="4 chunks but 3"):
        build_index(make_chunks(), VECS[:3])
    with pytest.raises(ValueError, match="NaN"):
        build_index(make_chunks(), np.where(VECS == 1, np.nan, VECS))
    with pytest.raises(ValueError, match="zero"):
        build_index(make_chunks(), np.zeros((4, 3)))
    with pytest.raises(ValueError, match="2-D"):
        build_index(make_chunks(), VECS[:, 0])
    dup = make_chunks()
    dup[1]["chunk_id"] = dup[0]["chunk_id"]
    with pytest.raises(ValueError, match="duplicate"):
        build_index(dup, VECS)
    missing = make_chunks()
    del missing[2]["text"]
    with pytest.raises(ValueError, match="missing field"):
        build_index(missing, VECS)


def test_build_does_not_mutate_inputs():
    chunks, vecs = make_chunks(), VECS.copy()
    build_index(chunks, vecs)
    assert chunks == make_chunks() and np.array_equal(vecs, VECS)


# ---------------------------------------------------------------- persistence / integrity
def test_save_and_reload_gives_identical_results(tmp_path):
    idx = built()
    out = idx.save(tmp_path / "idx")
    assert sorted(p.name for p in out.iterdir()) == sorted([INDEX_FILE, CHUNKS_FILE, META_FILE])  # no temp files left
    loaded = load_index(out)
    assert (loaded.size, loaded.dim, loaded.model_name) == (4, 3, "fixed")
    for q in ([1, 0.1, 0], [0, 0.3, 1], [1, 1, 1]):
        assert loaded.search_vector(q, 4) == idx.search_vector(q, 4)


def test_marathi_text_and_bbox_survive_reload(tmp_path):
    loaded = load_index(built().save(tmp_path))
    top = loaded.search_vector([1, 0, 0], 1)[0]
    assert top["text"] == "निधी वितरणास मान्यता" and top["bbox"] == BOX
    assert "निधी" in (tmp_path / CHUNKS_FILE).read_text(encoding="utf-8")  # stored as UTF-8, not \u escapes


def test_saving_again_overwrites_consistently(tmp_path):
    built().save(tmp_path)
    build_index(make_chunks()[:2], VECS[:2]).save(tmp_path)
    assert load_index(tmp_path).size == 2


def test_load_before_build_reports_not_built(tmp_path):
    with pytest.raises(IndexNotBuiltError):
        load_index(tmp_path / "does_not_exist")
    (tmp_path / "partial").mkdir()
    (tmp_path / "partial" / INDEX_FILE).write_bytes(b"x")
    with pytest.raises(IndexNotBuiltError, match="missing"):
        load_index(tmp_path / "partial")


def test_search_on_an_empty_index_reports_not_built():
    empty = VectorIndex(faiss.IndexFlatIP(3), [])
    with pytest.raises(IndexNotBuiltError):
        empty.search_vector([1, 0, 0], 1)


def test_index_and_metadata_size_mismatch_detected_on_construction():
    idx = built()
    with pytest.raises(IndexIntegrityError, match="4 vectors but there are 3"):
        VectorIndex(idx.index, idx.records[:3])


def test_tampered_or_truncated_chunk_file_detected(tmp_path):
    built().save(tmp_path)
    path = tmp_path / CHUNKS_FILE
    records = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(records[:3]), encoding="utf-8")
    with pytest.raises(IndexIntegrityError, match="checksum"):
        load_index(tmp_path)


def test_reordered_chunk_file_detected(tmp_path):
    built().save(tmp_path)
    path = tmp_path / CHUNKS_FILE
    records = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(records[::-1]), encoding="utf-8")
    with pytest.raises(IndexIntegrityError):
        load_index(tmp_path)


@pytest.mark.parametrize("field,value,message", [("count", 5, "size mismatch"), ("dim", 9, "dimension mismatch"), ("schema_version", 99, "schema_version")])
def test_inconsistent_metadata_detected(tmp_path, field, value, message):
    built().save(tmp_path)
    meta_path = tmp_path / META_FILE
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta[field] = value
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(IndexIntegrityError, match=message):
        load_index(tmp_path)


def test_corrupt_metadata_json_detected(tmp_path):
    built().save(tmp_path)
    (tmp_path / META_FILE).write_text("{not json", encoding="utf-8")
    with pytest.raises(IndexIntegrityError):
        load_index(tmp_path)


# ---------------------------------------------------------------- text search with an embedder
def test_search_with_embedder_and_model_name_check():
    emb = HashingEmbedder(128)
    chunks = make_chunks()
    idx = build_index(chunks, emb.embed_passages([c["text"] for c in chunks]), model_name=emb.model_name)
    hit = idx.search("Funds released", emb, top_k=1)[0]
    assert hit["chunk_id"] == "G1_p2_c1"
    hit = idx.search("निधी वितरणास", emb, top_k=1)[0]
    assert hit["chunk_id"] == "G1_p1_c1"
    with pytest.raises(IndexIntegrityError, match="built with"):
        idx.search("x", HashingEmbedder(64), top_k=1)
    with pytest.raises(ValueError):
        idx.search("   ", emb)
