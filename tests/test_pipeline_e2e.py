"""End-to-end test of the whole ingest chain on the golden PDFs, with the REAL extractor:

    golden PDFs -> extract (text layer or OCR) -> quality gate -> register -> index
                -> ask a question -> run the pipeline again: nothing happens

Everything happens in a temporary folder, so your real data/ is never touched.
It is skipped when the golden PDFs or Tesseract (with Marathi and English) are missing,
and it takes a few minutes because it does real OCR.
Mahi's tests/test_pipeline.py covers the same steps with a fake extractor.

    python -m pytest tests/test_pipeline_e2e.py -q
"""
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

import config
from ingestion import pipeline
from ingestion.embed import get_embedder

GOLDEN_DIR = Path(os.getenv("GR_GOLDEN_DIR") or config.DATA_DIR / "pdfs_golden")
MAX_PDFS = 6


def _skip_reason():
    if not (GOLDEN_DIR.is_dir() and list(GOLDEN_DIR.glob("*.pdf"))):
        return f"no golden PDFs in {GOLDEN_DIR}"
    try:
        import ingestion.ocr  # noqa: F401  (also tells pytesseract where Tesseract is)
        import pytesseract

        langs = set(pytesseract.get_languages())
    except Exception as e:
        return f"Tesseract is not usable: {type(e).__name__}: {e}"
    if not {"mar", "eng"} <= langs:
        return f"Tesseract needs the 'mar' and 'eng' language packs, found {sorted(langs)}"
    return None


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _snapshot(data):
    """The files that must stay byte-for-byte the same when a run has nothing to do."""
    files = ["state.json", "gr_register.json", "index/chunks.jsonl"]
    return {name: (data / name).read_bytes() for name in files}


@pytest.fixture(scope="module")
def e2e(tmp_path_factory):
    """Copy the golden PDFs to a temp folder and run the pipeline twice. The tests only look at the results."""
    reason = _skip_reason()
    if reason:
        pytest.skip(reason)
    from ingestion import extract

    data = tmp_path_factory.mktemp("e2e") / "data"
    pdf_dir = data / "pdfs"
    pdf_dir.mkdir(parents=True)

    # The pipeline only accepts files named like a GR id. A golden PDF with another name
    # (clean_test.pdf, ...) is copied under a made-up id.
    ids = []
    for n, src in enumerate(sorted(GOLDEN_DIR.glob("*.pdf"))[:MAX_PDFS], start=1):
        gr_id = src.stem if pipeline.GR_ID_RE.match(src.stem) else f"2000010100000000{n:02d}"
        shutil.copy(src, pdf_dir / f"{gr_id}.pdf")
        ids.append(gr_id)

    # count how often the real extractor is called
    calls = []
    real_extract = extract.extract_pdf

    def counting_extract(pdf, *args, **kwargs):
        calls.append(Path(pdf).stem)
        return real_extract(pdf, *args, **kwargs)

    mp = pytest.MonkeyPatch()
    mp.setattr(extract, "extract_pdf", counting_extract)
    try:
        embedder = get_embedder("hash")            # no 1 GB model download; only the search quality differs
        first = pipeline.run_once(data_dir=data, embedder=embedder)
        calls_first = list(calls)
        report = _read_json(data / "ingest_report.json")
        before = _snapshot(data)

        calls.clear()
        second = pipeline.run_once(data_dir=data, embedder=embedder)
        calls_second = list(calls)
        yield SimpleNamespace(data=data, ids=ids, first=first, second=second, report=report,
                              calls_first=calls_first, calls_second=calls_second, before=before)
    finally:
        mp.undo()


def test_first_run_accounts_for_every_golden_pdf(e2e):
    assert e2e.first["status"] == "ok", e2e.first
    assert sorted(e2e.calls_first) == sorted(e2e.ids)          # each PDF was extracted exactly once
    totals = e2e.report["totals"]
    assert totals["grs"] == len(e2e.ids), totals
    assert totals["failed"] == 0 and totals["quarantined"] == 0, totals
    assert totals["ok"] + totals["review"] == len(e2e.ids), totals
    assert totals["ok"] >= 1, f"no golden PDF passed the quality gate: {totals}"


def test_good_pdfs_are_registered_and_indexed_and_weak_ones_are_held_back(e2e):
    ok_ids = {p.stem for p in (e2e.data / "pages" / "raw").glob("*.json")}
    review_ids = {p.stem for p in (e2e.data / "pages" / "review").glob("*.json")}
    assert ok_ids and ok_ids | review_ids == set(e2e.ids)
    assert not ok_ids & review_ids

    register = _read_json(e2e.data / "gr_register.json")
    register = {r["gr_id"]: r for r in (register if isinstance(register, list) else register["grs"])}
    assert ok_ids <= set(register)
    for gr_id in ok_ids:
        assert register[gr_id]["num_pages"] >= 1 and register[gr_id]["language"], register[gr_id]

    chunks = (e2e.data / "index" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    indexed = {json.loads(line)["gr_id"] for line in chunks if line.strip()}
    assert indexed and indexed <= ok_ids          # nothing from a GR in review reaches the index


def test_a_question_finds_its_page_and_the_citation_is_verified(e2e):
    from ingestion.build_index import Index
    from ingestion.clean import clean_pages
    from ingestion.load_pages import merge_raw_pages
    from rag.pipeline import AnswerPipeline
    from rag.retrieve import Retriever
    from verification.highlight import PageStore

    pages, words = merge_raw_pages(e2e.data / "pages" / "raw")
    store = PageStore(clean_pages(pages, words))
    index = Index(e2e.data / "index")
    retriever = Retriever(index, get_embedder("hash"))

    # Ask about the longest chunk, in its own words, so the right answer is known in advance.
    target = max(index.chunks, key=lambda c: len(c["text"]))
    words_in_chunk = target["text"].split()
    question = " ".join(words_in_chunk[:12])
    quote = " ".join(words_in_chunk[:8])

    hits = retriever.retrieve(question, 5)
    assert (target["gr_id"], target["page"]) in {(h["gr_id"], h["page"]) for h in hits}

    class FakeLLM:                      # stands in for Gemini: answers with a quote from the right page
        def generate(self, system, prompt):
            return json.dumps({"found": True, "answer": "ok", "gr_id": target["gr_id"],
                               "page": target["page"], "quote": quote}, ensure_ascii=False)

    out = AnswerPipeline(retriever, FakeLLM(), store, None, top_k=5).ask(question)
    assert out["status"] == "ok", out
    citation = out["citations"][0]
    assert (citation["gr_id"], citation["page"]) == (target["gr_id"], target["page"])
    assert citation["verified"] is True


def test_second_run_does_nothing(e2e):
    assert e2e.calls_second == []                               # no PDF was extracted again
    assert e2e.second["status"] == "ok", e2e.second
    assert e2e.second["counts"]["done"] == 0 and e2e.second["counts"]["failed"] == 0
    assert e2e.second["build"]["status"] == "skipped" and e2e.second["new_chunks"] == 0
    for name, before in e2e.before.items():
        assert (e2e.data / name).read_bytes() == before, f"{name} changed on the second run"