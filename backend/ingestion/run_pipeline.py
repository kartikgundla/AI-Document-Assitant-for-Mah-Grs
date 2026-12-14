"""Ingestion pipeline: page records -> clean + normalise -> chunk -> embed -> FAISS index.

Python use::

    from ingestion.run_pipeline import ingest_pages, load_pages
    report = ingest_pages(load_pages("data/pages/pages.json"), "data/index")

Command line (run from ``backend/``)::

    python -m ingestion.run_pipeline --pages ../data/samples/synthetic_pages.json \
        --out ../data/index_synthetic --embedder hashing

The page records follow ``docs/data-format.md`` section 2 (plus optional ``words`` and
``source_pdf``, see ``chunk.py``). Bad records are skipped and reported, never fatal.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Union

from ingestion.build_index import VectorIndex, build_index
from ingestion.chunk import ChunkConfig, PageRecordError, chunk_page, validate_page_record

__all__ = ["IngestReport", "load_pages", "ingest_pages", "main"]


@dataclass
class IngestReport:
    pages_in: int = 0
    pages_invalid: int = 0
    pages_duplicate: int = 0
    pages_empty: int = 0
    chunks: int = 0
    words: int = 0
    words_invalid_box: int = 0
    words_unmatched: int = 0
    chunks_with_bbox: int = 0
    index_dir: Optional[str] = None
    model_name: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.__dict__)


def load_pages(path: Union[str, Path]) -> List[Dict[str, Any]]:
    """Read a ``pages.json`` file (UTF-8 JSON list of page records)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"pages file not found: {p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{p} must contain a JSON list of page records")
    return data


def ingest_pages(
    pages: Iterable[Dict[str, Any]],
    index_dir: Union[str, Path, None] = None,
    *,
    embedder: Any = None,
    chunk_config: Optional[ChunkConfig] = None,
    save: bool = True,
) -> "tuple[IngestReport, Optional[VectorIndex]]":
    """Run the whole ingestion pipeline and return ``(report, index)``.

    Args:
        pages: page records.
        index_dir: where to save the index (default ``config.INDEX_DIR``).
        embedder: object with ``embed_passages(list[str]) -> ndarray`` and ``model_name``;
            defaults to ``embed.get_embedder()`` (multilingual-e5-base).
        chunk_config: chunk size/overlap; defaults come from ``config.py``.
        save: write the index to ``index_dir``.

    ``index`` is ``None`` when no chunk could be produced (nothing is saved then).
    """
    import config  # local import so modules stay importable without backend/ on the path

    cfg = chunk_config or ChunkConfig(
        min_tokens=config.CHUNK_MIN_TOKENS,
        target_tokens=config.CHUNK_TARGET_TOKENS,
        max_tokens=config.CHUNK_MAX_TOKENS,
        overlap_tokens=config.CHUNK_OVERLAP_TOKENS,
    )
    report = IngestReport()
    chunks: List[Dict[str, Any]] = []
    seen_pages = set()
    stats: Dict[str, int] = {}

    for rec in pages:
        report.pages_in += 1
        try:
            gr_id, page = validate_page_record(rec)
        except PageRecordError as exc:
            report.pages_invalid += 1
            report.warnings.append(f"skipped record #{report.pages_in}: {exc}")
            continue
        if (gr_id, page) in seen_pages:
            report.pages_duplicate += 1
            report.warnings.append(f"skipped duplicate page {gr_id} p{page}")
            continue
        seen_pages.add((gr_id, page))
        page_chunks = chunk_page(rec, cfg, stats=stats)
        if not page_chunks:
            report.pages_empty += 1
        chunks.extend(page_chunks)

    report.chunks = len(chunks)
    report.words = stats.get("words", 0)
    report.words_invalid_box = stats.get("words_invalid_box", 0)
    report.words_unmatched = stats.get("words_unmatched", 0)
    report.chunks_with_bbox = sum(1 for c in chunks if c["bbox"] is not None)
    if report.words_invalid_box:
        report.warnings.append(f"{report.words_invalid_box} word box(es) had invalid coordinates and were ignored")
    if report.words_unmatched:
        report.warnings.append(f"{report.words_unmatched} word(s) could not be located in the page text")
    if not chunks:
        report.warnings.append("no chunks produced; no index built")
        return report, None

    if embedder is None:
        from ingestion.embed import get_embedder

        embedder = get_embedder()
    vectors = embedder.embed_passages([c["text"] for c in chunks])
    index = build_index(chunks, vectors, model_name=getattr(embedder, "model_name", None))
    report.model_name = index.model_name
    if save:
        out = Path(index_dir) if index_dir is not None else config.INDEX_DIR
        index.save(out)
        report.index_dir = str(out)
    return report, index


def main(argv: Optional[List[str]] = None) -> int:
    import config

    ap = argparse.ArgumentParser(description="Build the GR knowledge-base index from page records.")
    ap.add_argument("--pages", default=str(config.PAGES_PATH), help="path to pages.json")
    ap.add_argument("--out", default=str(config.INDEX_DIR), help="index output directory")
    ap.add_argument("--embedder", choices=["e5", "hashing"], default="e5", help="'hashing' = offline lexical stand-in for demos/tests (not semantic)")
    ap.add_argument("--model", default=None, help="embedding model name (default from config.py)")
    ap.add_argument("--query", default=None, help="optional: run a test search after building")
    ap.add_argument("--top-k", type=int, default=3)
    args = ap.parse_args(argv)

    if args.embedder == "hashing":
        from ingestion.embed import HashingEmbedder

        embedder: Any = HashingEmbedder()
    else:
        from ingestion.embed import get_embedder

        embedder = get_embedder(args.model)

    report, index = ingest_pages(load_pages(args.pages), args.out, embedder=embedder)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    if args.query and index is not None:
        for hit in index.search(args.query, embedder, args.top_k):
            print(f"{hit['rank']}. {hit['score']:.3f} {hit['chunk_id']} p{hit['page']} bbox={hit['bbox']}\n   {hit['text'][:100]!r}")
    return 0 if index is not None else 1


if __name__ == "__main__":
    sys.exit(main())
