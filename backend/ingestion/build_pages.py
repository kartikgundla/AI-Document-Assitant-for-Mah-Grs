"""Merge the extraction/OCR output into the single ``data/pages/pages.json`` that
``run_pipeline`` reads (docs/data-format.md, section 2).

Inputs (written by extract.py and ocr.py)
    data/pages/<gr_id>.json       one list of page records per GR (PyMuPDF text layer)
    data/pages_ocr/<gr_id>.json   OCR page records (with word boxes), if OCR was run
    data/pdfs/<gr_id>.pdf         used to read word boxes for pages that did not need OCR

Rules
    * a page is replaced by its OCR record when OCR text exists and its confidence is at least
      ``--min-ocr-conf`` (default 70), or when the page was flagged ``needs_ocr``. Many GR PDFs use
      legacy fonts whose text layer has wrong letters ("शासि" for "शासन") that extract.py cannot
      detect, while the OCR text is clean. ``--text-layer-only`` restores the old behaviour;
    * ``needs_ocr`` / ``ocr_reason`` are dropped (not part of the page-record format);
    * pages that did not need OCR get ``words`` from PyMuPDF so chunks get highlight boxes;
    * every record gets ``source_pdf``.

Run from ``backend/``::

    python -m ingestion.build_pages
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from ingestion.bbox import words_from_pymupdf

__all__ = ["build_pages", "main"]

DROP_KEYS = {"needs_ocr", "ocr_reason"}


def _load_list(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON list of page records")
    return data


def _round_words(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for w in words:
        out.append({"text": w["text"], **{k: round(float(w[k]), 2) for k in ("x0", "y0", "x1", "y1")}})
    return out


def build_pages(
    text_dir: Path,
    ocr_dir: Path,
    pdf_dir: Path,
    out_path: Path,
    *,
    with_words: bool = True,
    pdf_ref_prefix: str = "data/pdfs",
    prefer_ocr: bool = True,
    min_ocr_conf: float = 70.0,
) -> Dict[str, Any]:
    """Write ``out_path`` and return a report dict."""
    report: Dict[str, Any] = {
        "grs": 0, "pages": 0, "ocr_pages_used": 0, "ocr_missing": [],
        "text_pages_with_words": 0, "warnings": [],
    }
    pages: List[Dict[str, Any]] = []

    pymupdf = None
    if with_words:
        try:
            import pymupdf  # noqa: WPS433
        except ImportError:
            report["warnings"].append("pymupdf not installed: text pages get no word boxes")

    for text_file in sorted(text_dir.glob("*.json")):
        if text_file.name == out_path.name:  # never read our own output
            continue
        gr_id = text_file.stem
        try:
            records = _load_list(text_file)
        except (OSError, ValueError) as exc:
            report["warnings"].append(f"{text_file.name}: skipped ({exc})")
            continue
        report["grs"] += 1

        ocr_by_page: Dict[int, Dict[str, Any]] = {}
        ocr_file = ocr_dir / text_file.name
        if ocr_file.is_file():
            try:
                ocr_by_page = {r["page"]: r for r in _load_list(ocr_file)}
            except (OSError, ValueError, KeyError) as exc:
                report["warnings"].append(f"{ocr_file.name}: OCR file unreadable ({exc})")

        pdf_path = pdf_dir / f"{gr_id}.pdf"
        doc = None
        if pymupdf is not None and pdf_path.is_file():
            try:
                doc = pymupdf.open(pdf_path)
            except Exception as exc:  # corrupt PDF: keep going without boxes
                report["warnings"].append(f"{pdf_path.name}: cannot open for word boxes ({exc})")

        try:
            for rec in records:
                page_no = rec.get("page")
                ocr_rec = ocr_by_page.get(page_no)
                ocr_has_text = bool(ocr_rec and str(ocr_rec.get("text") or "").strip())
                conf = (ocr_rec or {}).get("ocr_confidence")
                good_ocr = ocr_has_text and isinstance(conf, (int, float)) and conf >= min_ocr_conf
                if ocr_has_text and (rec.get("needs_ocr") or (prefer_ocr and good_ocr)):
                    out = {k: v for k, v in ocr_rec.items() if k not in DROP_KEYS}
                    report["ocr_pages_used"] += 1
                elif rec.get("needs_ocr"):
                    out = {k: v for k, v in rec.items() if k not in DROP_KEYS}
                    report["ocr_missing"].append(f"{gr_id} p{page_no}")
                else:
                    out = {k: v for k, v in rec.items() if k not in DROP_KEYS}
                    if doc is not None and isinstance(page_no, int) and 1 <= page_no <= len(doc):
                        words = words_from_pymupdf(doc[page_no - 1].get_text("words"))
                        if words:
                            out["words"] = _round_words(words)
                            report["text_pages_with_words"] += 1
                out["source_pdf"] = f"{pdf_ref_prefix}/{gr_id}.pdf"
                pages.append(out)
        finally:
            if doc is not None:
                doc.close()

    pages.sort(key=lambda r: (str(r.get("gr_id")), r.get("page") or 0))
    report["pages"] = len(pages)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out_path)
    return report


def main(argv: Optional[List[str]] = None) -> int:
    import config

    ap = argparse.ArgumentParser(description="Merge per-GR page files into pages.json.")
    ap.add_argument("--text-dir", default=str(config.DATA_DIR / "pages"))
    ap.add_argument("--ocr-dir", default=str(config.DATA_DIR / "pages_ocr"))
    ap.add_argument("--pdf-dir", default=str(config.DATA_DIR / "pdfs"))
    ap.add_argument("--out", default=str(config.PAGES_PATH))
    ap.add_argument("--no-words", action="store_true", help="skip PyMuPDF word boxes for text pages")
    ap.add_argument("--text-layer-only", action="store_true", help="use OCR only for pages flagged needs_ocr (old behaviour)")
    ap.add_argument("--min-ocr-conf", type=float, default=70.0, help="minimum OCR confidence to prefer OCR over the text layer")
    args = ap.parse_args(argv)

    report = build_pages(Path(args.text_dir), Path(args.ocr_dir), Path(args.pdf_dir), Path(args.out),
                         with_words=not args.no_words, prefer_ocr=not args.text_layer_only, min_ocr_conf=args.min_ocr_conf)
    print(f"GRs: {report['grs']}  pages: {report['pages']}  -> {args.out}")
    print(f"OCR pages used: {report['ocr_pages_used']}   text pages with word boxes: {report['text_pages_with_words']}")
    if report["ocr_missing"]:
        print(f"WARNING: {len(report['ocr_missing'])} page(s) need OCR but have no OCR record "
              f"(run ocr.py): {', '.join(report['ocr_missing'][:10])}{' ...' if len(report['ocr_missing']) > 10 else ''}")
    for w in report["warnings"]:
        print("WARNING:", w)
    return 0


if __name__ == "__main__":
    sys.exit(main())