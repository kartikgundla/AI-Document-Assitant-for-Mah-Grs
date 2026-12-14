"""End-to-end tests of backend/ingestion/run_pipeline.py on the synthetic dataset.

Uses HashingEmbedder (offline, lexical): these tests check the plumbing, not retrieval quality.
"""
import json
from pathlib import Path

import pytest

pytest.importorskip("faiss")

from ingestion.build_index import load_index  # noqa: E402
from ingestion.chunk import ChunkConfig  # noqa: E402
from ingestion.embed import HashingEmbedder  # noqa: E402
from ingestion.normalise import prepare_text  # noqa: E402
from ingestion.run_pipeline import ingest_pages, load_pages, main  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples" / "synthetic_pages.json"


def test_dataset_is_labelled_synthetic_and_covers_required_cases():
    pages = load_pages(SAMPLES)
    assert all(p["synthetic"] is True and p["gr_id"].startswith("SYNTH") for p in pages)
    assert len({p["gr_id"] for p in pages}) >= 2
    assert any(len([q for q in pages if q["gr_id"] == g]) > 1 for g in {p["gr_id"] for p in pages})
    assert any(not (p["text"] or "").strip() for p in pages)  # empty pages
    assert any(p.get("words") for p in pages) and any(p["text"] and not p.get("words") for p in pages)  # with / without coordinates
    texts = " ".join(p["text"] or "" for p in pages)
    assert any("\u0900" <= ch <= "\u097f" for ch in texts) and any(ch.isascii() and ch.isalpha() for ch in texts)


def test_full_pipeline_on_synthetic_dataset(tmp_path):
    report, index = ingest_pages(load_pages(SAMPLES), tmp_path / "idx", embedder=HashingEmbedder(256))
    assert (report.pages_in, report.pages_invalid, report.pages_duplicate, report.pages_empty) == (9, 0, 0, 3)
    assert report.chunks == index.size > 6
    assert report.words_invalid_box == 1 and report.words_unmatched == 0
    assert report.chunks_with_bbox == 3 and report.index_dir == str(tmp_path / "idx")

    pages = {(p["gr_id"], p["page"]): prepare_text(p["text"]) for p in load_pages(SAMPLES)}
    loaded = load_index(tmp_path / "idx")
    assert loaded.size == index.size
    for rec in loaded.records:
        page_text = pages[(rec["gr_id"], rec["page"])]  # chunk belongs to exactly this page
        assert page_text[rec["char_start"] : rec["char_end"]] == rec["text"]
        assert rec["source_pdf"] == f"synthetic/{rec['gr_id']}.pdf"
    assert not any(pages[(r["gr_id"], r["page"])] == "" for r in loaded.records)  # empty pages produce nothing


def test_retrieval_plumbing_returns_expected_chunk_metadata(tmp_path):
    emb = HashingEmbedder(256)
    _, index = ingest_pages(load_pages(SAMPLES), tmp_path, embedder=emb)
    hit = index.search("Approval of a sample proposal of the Test Department", emb, top_k=1)[0]
    assert (hit["gr_id"], hit["page"]) == ("SYNTH0002", 1)
    assert hit["bbox"] is not None and hit["source_pdf"] == "synthetic/SYNTH0002.pdf" and hit["score"] > 0
    assert hit["bbox_xywh"]["page"] == hit["page"] == 1  # frontend box carries the one-based page
    assert hit["bbox_xywh"]["x"] == hit["bbox"]["x0"] and hit["bbox_xywh"]["y"] == hit["bbox"]["y0"]
    hit = index.search("अटींचे उल्लंघन झाल्यास मंजुरी रद्द", emb, top_k=1)[0]
    assert (hit["gr_id"], hit["page"]) == ("SYNTH0001", 2) and hit["bbox"] is None and hit["bbox_xywh"] is None
    only_g3 = index.search("sample", emb, top_k=5, gr_id="SYNTH0003")
    assert only_g3 and {h["gr_id"] for h in only_g3} == {"SYNTH0003"}


def test_bad_records_are_skipped_and_reported_not_fatal(tmp_path):
    pages = [
        {"gr_id": "A", "page": 1, "text": "Valid page one."},
        {"gr_id": "A", "page": 1, "text": "Duplicate of page one."},
        {"gr_id": "A", "page": 0, "text": "zero-based page"},
        {"page": 2, "text": "no gr id"},
        "not a dict",
        {"gr_id": "A", "page": 2, "text": None},
    ]
    report, index = ingest_pages(pages, tmp_path, embedder=HashingEmbedder(64))
    assert (report.pages_in, report.pages_invalid, report.pages_duplicate, report.pages_empty, report.chunks) == (6, 3, 1, 1, 1)
    assert len(report.warnings) >= 4 and index.size == 1


def test_no_chunks_means_no_index_and_nothing_saved(tmp_path):
    report, index = ingest_pages([{"gr_id": "A", "page": 1, "text": "  "}], tmp_path / "out", embedder=HashingEmbedder(64))
    assert index is None and report.chunks == 0 and not (tmp_path / "out").exists()
    report, index = ingest_pages([], tmp_path / "out", embedder=HashingEmbedder(64))
    assert index is None


def test_custom_chunk_config_and_save_false(tmp_path):
    cfg = ChunkConfig(min_tokens=8, target_tokens=12, max_tokens=18, overlap_tokens=4)
    big, _ = ingest_pages(load_pages(SAMPLES), tmp_path / "a", embedder=HashingEmbedder(64), save=False)
    small, _ = ingest_pages(load_pages(SAMPLES), tmp_path / "a", embedder=HashingEmbedder(64), chunk_config=cfg, save=False)
    assert small.chunks > big.chunks and not (tmp_path / "a").exists()


def test_load_pages_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_pages(tmp_path / "missing.json")
    bad = tmp_path / "pages.json"
    bad.write_text('{"not": "a list"}', encoding="utf-8")
    with pytest.raises(ValueError):
        load_pages(bad)


def test_command_line_runs_offline_with_hashing_embedder(tmp_path, capsys=None):
    out = tmp_path / "cli_idx"
    code = main(["--pages", str(SAMPLES), "--out", str(out), "--embedder", "hashing", "--query", "Test Department sample"])
    assert code == 0 and load_index(out).size > 0


def test_bbox_xywh_survives_save_and_load_and_old_indexes_still_load(tmp_path):
    emb = HashingEmbedder(64)
    report, index = ingest_pages(load_pages(SAMPLES), tmp_path / "idx", embedder=emb)
    loaded = load_index(tmp_path / "idx")
    with_box = [r for r in loaded.records if r["bbox"] is not None]
    assert len(with_box) == report.chunks_with_bbox == 3
    assert all(r["bbox_xywh"] is not None and r["bbox_xywh"]["page"] == r["page"] for r in with_box)
    assert all(r["bbox_xywh"] is None for r in loaded.records if r["bbox"] is None)
    # A chunk record from an index built before bbox_xywh existed must still be searchable.
    legacy = [{k: v for k, v in r.items() if k != "bbox_xywh"} for r in loaded.records]
    from ingestion.build_index import build_index

    old_index = build_index(legacy, emb.embed_passages([r["text"] for r in legacy]), model_name=emb.model_name)
    hits = old_index.search("sample", emb, top_k=3)
    assert hits and all(h["bbox_xywh"] is None for h in hits)
