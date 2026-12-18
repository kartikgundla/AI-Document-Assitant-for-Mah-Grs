"""Measure retrieval and answering on evaluation/questions.json (docs/data-format.md section 7).

Run from the repository root (needs the index from ``python -m ingestion.build_index``)::

    python evaluation/run_eval.py --retrieval-only     # no Gemini needed: hit@k per question
    python evaluation/run_eval.py --calibrate          # suggest GR_MIN_DENSE_SCORE
    python evaluation/run_eval.py                      # full system (needs GEMINI_API_KEY)
    python evaluation/run_eval.py --baseline no_verify       # retrieval + Gemini, quote NOT checked
    python evaluation/run_eval.py --baseline no_retrieval    # Gemini alone, no excerpts

Full runs also write ``evaluation/results.csv`` (answers next to the expected ones) so the
answer text can be judged by a person; this script only checks what can be checked
automatically: right GR, right page, verified quote, and "not found" for unanswerable questions.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import config  # noqa: E402
from rag.retrieve import Retriever  # noqa: E402

KS = (1, 3, 5)


def load_questions(path: Path) -> List[Dict[str, Any]]:
    """Questions that are fully written. Drafts from ``ingestion.eval_prep`` still containing
    "TODO" (or an unanswerable item with answer fields) are skipped and counted."""
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        raise SystemExit(f"{path} must contain a JSON list of questions")
    ready, skipped = [], 0
    for q in items:
        text = str(q.get("question") or "")
        answer = str(q.get("expected_answer") or "")
        if not text or "TODO" in text or (q.get("answerable") and (not answer or "TODO" in answer)):
            skipped += 1
            continue
        ready.append({k: v for k, v in q.items() if not k.startswith("_")})
    if skipped:
        print(f"Skipped {skipped} question(s) not written yet (still TODO).")
    if not ready:
        raise SystemExit("No usable questions. Write some in evaluation/questions.json first "
                         "(python -m ingestion.eval_prep draft shows passages to write them from).")
    return ready


def retrieval_report(questions: List[Dict[str, Any]], retriever: Retriever) -> Dict[str, Any]:
    ans_scores, unans_scores, rows = [], [], []
    hit_gr = {k: 0 for k in KS}
    hit_page = {k: 0 for k in KS}
    n_ans = 0
    for q in questions:
        hits = retriever.retrieve(q["question"], max(KS))
        top = hits[0]["dense_score"] if hits else 0.0
        if q["answerable"]:
            n_ans += 1
            ans_scores.append(top)
            for k in KS:
                top_k = hits[:k]
                hit_gr[k] += any(h["gr_id"] == q["gr_id"] for h in top_k)
                hit_page[k] += any(h["gr_id"] == q["gr_id"] and h["page"] == q["page"] for h in top_k)
        else:
            unans_scores.append(top)
        rows.append((q["id"], q["answerable"], top, [(h["gr_id"][-6:], h["page"]) for h in hits[:3]]))
    return {"n_answerable": n_ans, "hit_gr": hit_gr, "hit_page": hit_page,
            "ans_scores": ans_scores, "unans_scores": unans_scores, "rows": rows}


def suggest_threshold(ans: List[float], unans: List[float]) -> Optional[float]:
    """A cutoff that keeps every answerable question and drops every unanswerable one, or None."""
    if not ans or not unans:
        return None
    lo, hi = min(ans), max(unans)
    return round((lo + hi) / 2, 3) if lo > hi else None


def print_retrieval(rep: Dict[str, Any]) -> None:
    n = rep["n_answerable"]
    print(f"\nRetrieval on {n} answerable question(s)")
    for k in KS:
        print(f"  top-{k}: right GR {rep['hit_gr'][k]}/{n}   right GR+page {rep['hit_page'][k]}/{n}")
    print("\nPer question (best cosine score, top-3 as GR-suffix/page):")
    for qid, answerable, top, hits in rep["rows"]:
        print(f"  {qid} {'answerable  ' if answerable else 'unanswerable'} cos={top:.3f}  {hits}")


def print_calibration(rep: Dict[str, Any]) -> None:
    a, u = rep["ans_scores"], rep["unans_scores"]
    print("\nBest cosine score per question")
    for name, s in (("answerable", a), ("unanswerable", u)):
        if s:
            print(f"  {name:13} n={len(s):2}  min={min(s):.3f}  median={statistics.median(s):.3f}  max={max(s):.3f}")
    t = suggest_threshold(a, u)
    if t is None:
        print("\nThe two groups overlap (or one is empty), so no single cutoff separates them.")
        print("Keep GR_MIN_DENSE_SCORE=0 and rely on Gemini's \"not found\" plus the quote check;")
        print("add more questions to evaluation/questions.json before trusting any number.")
    else:
        print(f"\nA cutoff of about {t} separates them on these questions.")
        print(f"Put GR_MIN_DENSE_SCORE={t} in .env, but only after adding more questions (a handful is not proof).")


def run_full(questions: List[Dict[str, Any]], pipeline: Any, baseline: Optional[str]) -> None:
    rows, stats = [], {"ans": 0, "ok": 0, "verified": 0, "gr": 0, "page": 0, "unans": 0, "unans_ok": 0, "errors": 0}
    for q in questions:
        if baseline == "no_retrieval":
            res, reason = pipeline_no_retrieval(pipeline, q["question"]), "no_retrieval"
        else:
            res, reason = pipeline.ask_with_reason(q["question"])
        cit = (res.get("citations") or [{}])[0]
        if res["status"] == "error":
            stats["errors"] += 1
        if q["answerable"]:
            stats["ans"] += 1
            if res["status"] == "ok":
                stats["ok"] += 1
                stats["verified"] += bool(cit.get("verified"))
                stats["gr"] += cit.get("gr_id") == q["gr_id"]
                stats["page"] += cit.get("gr_id") == q["gr_id"] and cit.get("page") == q["page"]
        else:
            stats["unans"] += 1
            stats["unans_ok"] += res["status"] == "not_found"
        rows.append([q["id"], q["answerable"], q["question"], res["status"], reason, res.get("answer") or res.get("message") or "",
                     q.get("expected_answer") or "", cit.get("gr_id", ""), cit.get("page", ""), q.get("gr_id") or "", q.get("page") or "",
                     cit.get("verified", ""), cit.get("quote", "")])

    out = ROOT / "evaluation" / ("results.csv" if not baseline else f"results_{baseline}.csv")
    with out.open("w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig so Excel shows Marathi correctly
        w = csv.writer(f)
        w.writerow(["id", "answerable", "question", "status", "reason", "answer", "expected_answer", "cited_gr", "cited_page",
                    "expected_gr", "expected_page", "verified", "quote"])
        w.writerows(rows)

    print(f"\nSystem: {baseline or 'full (retrieval + Gemini + quote check)'}")
    print(f"  answerable   : answered {stats['ok']}/{stats['ans']}, verified quote {stats['verified']}, "
          f"right GR {stats['gr']}, right GR+page {stats['page']}")
    print(f"  unanswerable : correctly 'not found' {stats['unans_ok']}/{stats['unans']}"
          f"  (answered anyway = hallucination: {stats['unans'] - stats['unans_ok']})")
    if stats["errors"]:
        print(f"  errors: {stats['errors']} (see the 'status'/'answer' columns)")
    print(f"  details for manual checking of the answer text: {out}")


# def pipeline_no_retrieval(pipeline: Any, question: str) -> Dict[str, Any]:
#     """Baseline: ask Gemini with NO excerpts. Whatever it answers is unsupported by the GRs."""
#     from rag.answer import generate_answer

#     try:
#         ans = generate_answer(question, [], pipeline.llm, cache=None)
#     except Exception as exc:
#         return {"status": "error", "message": str(exc)}
#     if not ans.found:
#         return {"status": "not_found", "answer": None, "citations": []}
#     return {"status": "ok", "answer": ans.answer, "citations": [{"gr_id": ans.gr_id, "page": ans.page, "verified": False, "quote": ans.quote}]}

_OWN_KNOWLEDGE_SYSTEM = (
    "You answer questions about Maharashtra Government Resolutions (GRs) from your own general knowledge. "
    'Reply with JSON only: {"answer": "..."}. If you do not know, reply {"answer": null}.'
)


def pipeline_no_retrieval(pipeline: Any, question: str) -> Dict[str, Any]:
    """Baseline: Gemini answers from its own knowledge, with NO GR text and no citation.
    (The normal prompt forbids outside knowledge, so with no excerpts it would always say "not found",
    which would make this baseline meaningless.) Any answer given here is unsupported by the GRs."""
    from rag.answer import extract_json_object

    try:
        obj = extract_json_object(pipeline.llm.generate(_OWN_KNOWLEDGE_SYSTEM, f"Question: {question.strip()}"))
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
    ans = obj.get("answer")
    if not isinstance(ans, str) or not ans.strip():
        return {"status": "not_found", "answer": None, "citations": []}
    return {"status": "ok", "answer": ans.strip(), "citations": []}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", default=str(ROOT / "evaluation" / "questions.json"))
    ap.add_argument("--retrieval-only", action="store_true", help="skip Gemini; report hit@k only")
    ap.add_argument("--calibrate", action="store_true", help="print score ranges and a suggested GR_MIN_DENSE_SCORE")
    ap.add_argument("--baseline", choices=["no_verify", "no_retrieval"], help="run a baseline instead of the full system")
    args = ap.parse_args(argv)

    questions = load_questions(Path(args.questions))
    from rag.answer import build_llm_from_config as _build_llm   # lets GR_QUERY_TRANSLATE=1 work in evaluation
    retriever = Retriever.from_config(llm=_build_llm())

    if args.retrieval_only or args.calibrate:
        rep = retrieval_report(questions, retriever)
        print_retrieval(rep)
        print_calibration(rep)
        return 0

    from gr_store import GrStore
    from rag.answer import AnswerCache, build_llm_from_config
    from rag.pipeline import AnswerPipeline
    from verification.highlight import PageStore

    llm = build_llm_from_config()
    if llm is None:
        print("GEMINI_API_KEY is not set (put it in .env), or use --retrieval-only", file=sys.stderr)
        return 1
    pipeline = AnswerPipeline(
        retriever, llm, PageStore.from_config(), GrStore.from_config(),
        top_k=config.TOP_K, min_dense_score=0.0 if args.baseline else config.MIN_DENSE_SCORE,
        min_quote_chars=config.MIN_QUOTE_CHARS,
        allow_unverified=(args.baseline == "no_verify") or config.ALLOW_UNVERIFIED,
        cache=AnswerCache(config.CACHE_DIR, config.GEMINI_MODEL),
    )
    run_full(questions, pipeline, args.baseline)
    return 0


if __name__ == "__main__":
    sys.exit(main())