"""Unit tests for ingestion/pipeline.py. extract_pdf is replaced by a fake that uses the PDF's text layer,
so no Tesseract is needed; build_all runs for real with the hash embedder (no model download).

Onkar's tests/test_pipeline_e2e.py covers the golden PDFs with the real extractor."""
import json
import os
from pathlib import Path

import pymupdf
import pytest

from ingestion import pipeline
from ingestion.embed import get_embedder

A, B, C = "202401011234567890", "202402021234567891", "202403031234567892"
SENTENCES = ["The department shall transfer the officers listed in the annexure.",
             "Each officer must report to the new office within fifteen days.",
             "Pending salary arrears will be paid from the budget of the department.",
             "This order is issued with the approval of the finance department."]


def make_pdf(path: Path, pages=1, blank=False):
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page()
        if not blank:
            for i, s in enumerate(SENTENCES):
                page.insert_text((72, 100 + 30 * i), f"{s} Page {n + 1}.")
    doc.save(path)
    doc.close()


@pytest.fixture
def env(tmp_path, monkeypatch):
    pdfs = tmp_path / "data" / "pdfs"
    pdfs.mkdir(parents=True)
    calls = []

    def fake_extract(pdf, out_dir=None, force=False):
        from ingestion.extract import ExtractionError, text_layer_page
        calls.append(Path(pdf).stem)
        try:
            with pymupdf.open(pdf) as doc:
                if len(doc) == 0:
                    raise ValueError("PDF has no pages")
                recs = [text_layer_page(p, Path(pdf).stem, i) for i, p in enumerate(doc, start=1)]
        except Exception as e:
            raise ExtractionError(f"{Path(pdf).name}: {type(e).__name__}: {e}") from e
        out = Path(out_dir) / f"{Path(pdf).stem}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
        return out, "text: fake"

    monkeypatch.setattr("ingestion.extract.extract_pdf", fake_extract)

    class Env:
        data = tmp_path / "data"
        pdf_dir = pdfs
        extract_calls = calls

        def run(self, **kw):
            return pipeline.run_once(data_dir=self.data, embedder=get_embedder("hash"), **kw)

        def state(self):
            return json.loads((self.data / "state.json").read_text(encoding="utf-8"))

        def report(self):
            return json.loads((self.data / "ingest_report.json").read_text(encoding="utf-8"))

        def register_ids(self):
            f = self.data / "gr_register.json"
            if not f.exists():
                return set()
            d = json.loads(f.read_text(encoding="utf-8"))
            return {r["gr_id"] for r in (d if isinstance(d, list) else d["grs"])}

        def index_ids(self):
            f = self.data / "index" / "chunks.jsonl"
            return {json.loads(l)["gr_id"] for l in f.read_text(encoding="utf-8").splitlines() if l.strip()}

    return Env()


def test_first_run_then_second_run_does_nothing(env):
    make_pdf(env.pdf_dir / f"{A}.pdf", pages=2)
    make_pdf(env.pdf_dir / f"{B}.pdf")
    r1 = env.run()
    assert r1["counts"]["done"] == 2 and r1["build"]["status"] == "ok" and r1["new_chunks"] > 0
    assert env.index_ids() == {A, B} and env.register_ids() == {A, B}
    assert (env.data / "pages" / "raw" / f"{A}.json").exists()
    reg = {r["gr_id"]: r for r in json.loads((env.data / "gr_register.json").read_text())}
    assert reg[A]["gr_date"] == "2024-01-01" and reg[A]["num_pages"] == 2

    env.extract_calls.clear()
    before = (env.data / "state.json").read_bytes()
    r2 = env.run()
    assert env.extract_calls == []
    assert r2["counts"]["done"] == 0 and r2["build"]["status"] == "skipped" and r2["new_chunks"] == 0
    assert (env.data / "state.json").read_bytes() == before


def test_new_pdf_is_processed_alone(env):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    env.run()
    env.extract_calls.clear()
    make_pdf(env.pdf_dir / f"{C}.pdf")
    r = env.run()
    assert env.extract_calls == [C]
    assert r["counts"]["done"] == 1 and env.index_ids() == {A, C} and C in env.register_ids()


def test_corrupt_pdf_quarantined_after_three_attempts_and_run_continues(env):
    (env.pdf_dir / f"{B}.pdf").write_bytes(b"this is not a pdf")
    make_pdf(env.pdf_dir / f"{A}.pdf")
    for attempt in (1, 2, 3):
        r = env.run()
        assert r["counts"]["done"] == (1 if attempt == 1 else 0)      # the good GR is never blocked
        assert env.state()["grs"][B]["attempts"] == attempt
    assert env.state()["grs"][B]["status"] == "quarantined"
    assert B not in env.index_ids() and B not in env.register_ids()
    env.extract_calls.clear()
    env.run()
    assert env.extract_calls == []                                    # quarantined: no more retries
    assert env.report()["grs"][B]["status"] == "quarantined"
    env.run(retry_failed=True)
    assert env.extract_calls == [B] and env.state()["grs"][B]["attempts"] == 1


def test_changed_hash_reprocesses(env):
    make_pdf(env.pdf_dir / f"{A}.pdf", pages=1)
    env.run()
    env.extract_calls.clear()
    make_pdf(env.pdf_dir / f"{A}.pdf", pages=3)
    env.run()
    assert env.extract_calls == [A]
    assert env.report()["grs"][A]["pages"] == 3


def test_blank_page_goes_to_review_and_stays_out_of_index(env):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    make_pdf(env.pdf_dir / f"{B}.pdf", blank=True)
    r = env.run()
    assert r["counts"] == {"done": 1, "review": 1, "failed": 0, "skipped": 0}
    assert env.index_ids() == {A} and env.register_ids() == {A}
    assert (env.data / "pages" / "review" / f"{B}.json").exists()
    assert not (env.data / "pages" / "raw" / f"{B}.json").exists()
    assert env.report()["grs"][B]["status"] == "review" and "0 words" in env.report()["grs"][B]["reason"]
    env.extract_calls.clear()
    env.run()
    assert env.extract_calls == []                                    # review is not retried either


def test_low_confidence_threshold(env, monkeypatch):
    recs = [{"page": 1, "text": "some words here", "source": "ocr", "ocr_confidence": 55.0, "language": "mr"}]
    assert pipeline._assess(recs, 60)["quality"] == "review"
    assert pipeline._assess(recs, 50)["quality"] == "ok"
    text_page = [{"page": 1, "text": "x y", "source": "text", "ocr_confidence": None, "language": "en"}]
    assert pipeline._assess(text_page, 99)["quality"] == "ok"         # None means fine, not 0


def test_existing_raw_file_is_adopted_not_reextracted(env):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    env.run()
    (env.data / "state.json").unlink()                                # lose the state, keep raw + index
    env.extract_calls.clear()
    r = env.run()
    assert env.extract_calls == [] and r["counts"]["done"] == 1
    assert r["build"]["status"] == "skipped"                          # the index already holds it


def test_failed_build_is_retried_next_run(env, monkeypatch):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    import ingestion.build_all as ba
    real = ba.build_all
    monkeypatch.setattr(ba, "build_all", lambda **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    r = env.run()
    assert r["status"] == "build_failed" and env.state()["index_dirty"] is True
    monkeypatch.setattr(ba, "build_all", real)
    assert env.run()["build"]["status"] == "ok"


def test_ctrl_c_leaves_state_valid(env, monkeypatch):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    make_pdf(env.pdf_dir / f"{B}.pdf")
    real = pipeline._process_one
    seen = []

    def interrupting(ctx, pdf, gid, *a):
        if seen:
            raise KeyboardInterrupt
        seen.append(gid)
        return real(ctx, pdf, gid, *a)

    monkeypatch.setattr(pipeline, "_process_one", interrupting)
    with pytest.raises(KeyboardInterrupt):
        env.run()
    assert set(env.state()["grs"]) == {A}                             # valid JSON, first GR saved
    assert not (env.data / "pipeline.lock").exists()                  # lock released
    monkeypatch.setattr(pipeline, "_process_one", real)
    env.run()
    assert env.index_ids() == {A, B}


def test_lock_busy_and_stale(env):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    lock = env.data / "pipeline.lock"
    lock.write_text(json.dumps({"pid": os.getpid(), "started": "now"}))   # a live process holds it
    assert env.run()["status"] == "busy"
    lock.write_text(json.dumps({"pid": 2 ** 22 + 12345, "started": "long ago"}))   # dead pid
    assert env.run()["status"] == "ok" and not lock.exists()


def test_dry_run_changes_nothing(env):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    r = env.run(dry_run=True)
    assert r["status"] == "dry_run" and r["pending"] == [{"gr_id": A, "action": "new"}]
    assert env.extract_calls == [] and not (env.data / "state.json").exists()


def test_limit_and_bad_file_name(env):
    make_pdf(env.pdf_dir / f"{A}.pdf")
    make_pdf(env.pdf_dir / f"{B}.pdf")
    make_pdf(env.pdf_dir / "notes.pdf")
    r = env.run(limit=1)
    assert env.extract_calls == [A] and r["pending_left"] == 2
    env.run()
    assert env.state()["grs"]["notes"]["status"] == "quarantined"     # bad name: no retries