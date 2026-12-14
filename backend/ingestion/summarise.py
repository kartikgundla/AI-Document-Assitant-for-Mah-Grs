"""Page-linked summaries (``POST /summarize``, docs/data-format.md section 6).

Gemini proposes key points, each with a page and an exact quote. A point is kept only if
its quote is found on that page (same rule as answers), so every point links to a page
where it can be checked. Results are saved to ``data/summaries/<gr_id>.json`` and reused.

Generate ahead of time (uses Gemini quota, one call per GR)::

    python -m ingestion.summarise --gr-id 202110051506205008
    python -m ingestion.summarise --all
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from rag.answer import AnswerFormatError, LLM, extract_json_object
from rag.prompts import SUMMARY_SYSTEM_PROMPT, build_summary_prompt
from verification.cite import find_quote
from verification.highlight import PageStore

__all__ = ["parse_points", "summarise_gr", "load_summary", "save_summary", "get_or_create_summary", "main"]


def parse_points(text: str) -> List[Dict[str, Any]]:
    """Validate the model reply: ``{"points": [{"text", "page", "quote"}, ...]}``."""
    obj = extract_json_object(text)
    points = obj.get("points")
    if not isinstance(points, list):
        raise AnswerFormatError('"points" must be a list')
    out = []
    for p in points:
        if not isinstance(p, dict):
            continue
        page = p.get("page")
        if isinstance(page, str) and page.strip().isdigit():
            page = int(page)
        if (isinstance(p.get("text"), str) and p["text"].strip() and isinstance(p.get("quote"), str)
                and isinstance(page, int) and not isinstance(page, bool) and page >= 1):
            out.append({"text": p["text"].strip(), "page": page, "quote": p["quote"]})
    return out


def summarise_gr(gr_id: str, pages: PageStore, llm: LLM, *, language: str = "auto", min_quote_chars: int = 8) -> List[Dict[str, Any]]:
    """Verified summary points ``[{"text", "page"}]`` for one GR (may be empty)."""
    records = pages.gr_pages(gr_id)
    if not records:
        return []
    prepared = [pages.get(gr_id, r["page"]) for r in records]
    prompt = build_summary_prompt([{"page": p.page, "text": p.text} for p in prepared if p], language)

    last: Optional[AnswerFormatError] = None
    for _ in range(2):  # one retry on a malformed reply, as for answers
        try:
            points = parse_points(llm.generate(SUMMARY_SYSTEM_PROMPT, prompt))
            break
        except AnswerFormatError as exc:
            last = exc
    else:
        raise AnswerFormatError(f"summary reply was malformed: {last}")

    kept = []
    for p in points:
        page = pages.get(gr_id, p["page"])
        if page is not None and find_quote(p["quote"], page.text, min_chars=min_quote_chars) is not None:
            kept.append({"text": p["text"], "page": p["page"]})
    return kept


def _path(gr_id: str, summaries_dir: Path) -> Path:
    return Path(summaries_dir) / f"{gr_id}.json"


def load_summary(gr_id: str, summaries_dir: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(_path(gr_id, summaries_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_summary(gr_id: str, points: List[Dict[str, Any]], summaries_dir: Path) -> None:
    path = _path(gr_id, summaries_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"gr_id": gr_id, "points": points}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def get_or_create_summary(gr_id: str, pages: PageStore, llm: Optional[LLM], summaries_dir: Path, *, language: str = "auto") -> Dict[str, Any]:
    """Saved summary if there is one, else generate (needs ``llm``), save and return it."""
    saved = load_summary(gr_id, summaries_dir)
    if saved is not None:
        return saved
    if llm is None:
        raise RuntimeError("no saved summary and no LLM configured")
    points = summarise_gr(gr_id, pages, llm, language=language)
    if points:  # do not cache an empty result: the next try may work
        save_summary(gr_id, points, summaries_dir)
    return {"gr_id": gr_id, "points": points}


def main(argv: Optional[List[str]] = None) -> int:
    import config
    from rag.answer import build_llm_from_config

    ap = argparse.ArgumentParser(description="Generate page-linked summaries with Gemini.")
    ap.add_argument("--gr-id", action="append", help="GR id (repeatable)")
    ap.add_argument("--all", action="store_true", help="every GR in the register")
    ap.add_argument("--language", default="auto", choices=["auto", "mr", "en"])
    args = ap.parse_args(argv)

    llm = build_llm_from_config()
    if llm is None:
        print("GEMINI_API_KEY is not set (put it in .env)", file=sys.stderr)
        return 1
    pages = PageStore.from_path(config.PAGES_PATH)
    if args.all:
        ids = [r["gr_id"] for r in json.loads(Path(config.REGISTER_PATH).read_text(encoding="utf-8"))]
    else:
        ids = args.gr_id or []
    if not ids:
        ap.error("give --gr-id or --all")
    for gr_id in ids:
        if load_summary(gr_id, config.SUMMARIES_DIR) is not None:
            print(f"{gr_id}: already summarised, skipped")
            continue
        try:
            res = get_or_create_summary(gr_id, pages, llm, config.SUMMARIES_DIR, language=args.language)
            print(f"{gr_id}: {len(res['points'])} verified point(s)")
        except Exception as exc:
            print(f"{gr_id}: FAILED ({exc})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())