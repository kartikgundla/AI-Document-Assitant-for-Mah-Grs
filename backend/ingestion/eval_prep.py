"""Help prepare evaluation questions (format: docs/data-format.md section 7).

  python -m ingestion.eval_prep draft 40      -> evaluation/questions_draft.json
  python -m ingestion.eval_prep check         -> validates evaluation/questions.json

'draft' picks spread-out passages and writes a skeleton. YOU read each '_passage' and write the
real question + expected_answer (and delete '_passage' when done). Questions must be written
by a human so they test the system instead of copying its own wording.
"""
import json
import random
import sys
from pathlib import Path

import config
from ingestion.build_index import Index

OUT_DIR = config.ROOT / "evaluation"
REQUIRED = ("id", "question", "language", "answerable", "expected_answer", "gr_id", "page")


def draft(n=40, n_unanswerable=8, seed=7):
    chunks = [c for c in Index().chunks if len(c["text"]) > 200 and not c["low_confidence"]]
    random.Random(seed).shuffle(chunks)
    picked, seen = [], set()
    for c in chunks:                                  # at most 2 per GR, so GRs are spread out
        if sum(1 for x in picked if x["gr_id"] == c["gr_id"]) < 2:
            picked.append(c)
        if len(picked) == n:
            break
    items = [{"id": f"q{i + 1:03d}", "question": "TODO", "language": "mr", "answerable": True,
              "expected_answer": "TODO", "gr_id": c["gr_id"], "page": c["page"],
              "_passage": c["text"]} for i, c in enumerate(picked)]
    for j in range(n_unanswerable):
        items.append({"id": f"q{len(picked) + j + 1:03d}", "question": "TODO (not in any GR)",
                      "language": "mr", "answerable": False, "expected_answer": None,
                      "gr_id": None, "page": None})
    path = OUT_DIR / "questions_draft.json"
    OUT_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(items)} draft items -> {path}")


def validate(items: list) -> list:
    """Return a list of problems (empty list = file is OK)."""
    problems, ids = [], set()
    for it in items:
        qid = it.get("id", "?")
        missing = [k for k in REQUIRED if k not in it]
        if missing:
            problems.append(f"{qid}: missing {missing}")
            continue
        if qid in ids:
            problems.append(f"{qid}: duplicate id")
        ids.add(qid)
        if not it["question"] or "TODO" in str(it["question"]):
            problems.append(f"{qid}: question not written")
        if it["language"] not in ("mr", "en"):
            problems.append(f"{qid}: language must be mr or en")
        if it["answerable"]:
            if not it["expected_answer"] or "TODO" in str(it["expected_answer"]):
                problems.append(f"{qid}: expected_answer not written")
            if not it["gr_id"] or not isinstance(it["page"], int):
                problems.append(f"{qid}: answerable needs gr_id and integer page")
        elif any(it[k] is not None for k in ("expected_answer", "gr_id", "page")):
            problems.append(f"{qid}: unanswerable question must have null answer fields")
        if "_passage" in it:
            problems.append(f"{qid}: remove '_passage' before committing")
    return problems


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "draft":
        draft(int(sys.argv[2]) if len(sys.argv) > 2 else 40)
    else:
        items = json.loads(Path(OUT_DIR / "questions.json").read_text(encoding="utf-8"))
        probs = validate(items)
        print("\n".join(probs) if probs else f"OK - {len(items)} questions")
