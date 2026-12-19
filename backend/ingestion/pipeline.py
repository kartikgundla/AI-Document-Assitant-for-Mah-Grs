"""One command that turns new GR PDFs into searchable GRs.

    python -m ingestion.pipeline run [--limit N] [--retry-failed] [--dry-run]     (run from backend/)
    from ingestion.pipeline import run_once; run_once(...) -> dict                 (POST /ingest uses this)

What one run does
    1. hash every data/pdfs/<gr_id>.pdf and compare with data/state.json
    2. extract what is new or changed (extract_pdf -> a STAGING folder, never straight into raw/)
    3. quality gate: ok / review / failed.  Only "ok" files are moved into data/pages/raw/
       (build_all reads everything in raw/, so raw/ must only ever hold good GRs)
    4. register entry for every "ok" GR, then build_all() ONCE, only if something changed
    5. data/ingest_report.json

Safe to Ctrl+C at any point: state.json is written atomically after every GR, and the live index
is only swapped by build_all() after the new one has been validated.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import inspect
import json
import logging
import logging.handlers
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import config

MAX_ATTEMPTS = 3                    # failed attempts before a GR is quarantined
DEFAULT_MIN_CONFIDENCE = 60.0       # TODO: pick together after looking at the 20 GRs (config.LOW_PAGE_CONF is also 60)
STALE_LOCK_SECONDS = 12 * 3600      # a lock older than this is stale even if its pid looks alive (pid reuse)
GR_ID_RE = re.compile(r"^\d{18}$")

log = logging.getLogger("ingest")


# ====================================================================== paths
class _Paths:
    """Every path the pipeline touches, derived from config.py so a test can swap data_dir."""

    def __init__(self, pdf_dir=None, data_dir=None):
        self.data = Path(data_dir) if data_dir else config.DATA_DIR

        def under(p: Path) -> Path:
            return self.data / p.relative_to(config.DATA_DIR)

        self.pdfs = Path(pdf_dir) if pdf_dir else under(config.PDF_DIR)
        self.raw = under(config.RAW_PAGES_DIR)            # only gate-passed GRs live here
        self.staging = self.raw.parent / "staging"        # extract_pdf writes here first
        self.review = self.raw.parent / "review"          # extracted but not trusted: kept out of the index
        self.index = under(config.INDEX_DIR)
        self.register = under(config.REGISTER_FILE)
        self.state = self.data / "state.json"
        self.lock = self.data / "pipeline.lock"
        self.report = self.data / "ingest_report.json"
        self.logs = config.ROOT / "logs" if self.data == config.DATA_DIR else self.data / "logs"

    def index_exists(self) -> bool:
        return all((self.index / f.name).exists()
                   for f in (config.FAISS_FILE, config.CHUNKS_FILE, config.BM25_FILE, config.INDEX_META_FILE))


# ====================================================================== small helpers
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _replace(src: Path, dst: Path) -> None:
    """os.replace, with a few retries: on Windows an antivirus scan can hold the file for a moment."""
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2 * (attempt + 1))


def _atomic_write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    _replace(tmp, path)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _gr_date(gr_id: str) -> Optional[str]:
    try:
        return datetime.strptime(gr_id[:8], "%Y%m%d").date().isoformat()
    except ValueError:
        return None


# ====================================================================== logging
def _setup_file_logging(logs_dir: Path) -> None:
    """logs/ingest.log, UTF-8. Idempotent: calling run_once() many times adds no duplicate handlers."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    target = str(logs_dir / "ingest.log")
    log.setLevel(logging.INFO)
    log.propagate = False
    for h in list(log.handlers):
        if getattr(h, "_ingest_file", None):
            if h._ingest_file == target:
                return
            log.removeHandler(h)
            h.close()
    fh = logging.handlers.RotatingFileHandler(target, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh._ingest_file = target
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)


def _add_console_logging() -> None:
    """CLI only. errors='replace' so Devanagari never crashes a cp1252 Windows console."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if not any(getattr(h, "_ingest_console", False) for h in log.handlers):
        ch = logging.StreamHandler(sys.stdout)
        ch._ingest_console = True
        ch.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
        log.addHandler(ch)


# ====================================================================== lock
def _pid_alive(pid: int) -> bool:
    if pid == os.getpid():
        return True
    if os.name == "nt":
        # os.kill(pid, 0) would KILL the process on Windows, so ask the OS properly.
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = k32.OpenProcess(0x1000, False, pid)         # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5               # access denied -> it exists
        code = ctypes.c_ulong()
        ok = k32.GetExitCodeProcess(handle, ctypes.byref(code))
        k32.CloseHandle(handle)
        return bool(ok) and code.value == 259                 # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class _Lock:
    def __init__(self, path: Path):
        self.path = path
        self.held = False

    def _is_stale(self) -> bool:
        try:
            age = time.time() - self.path.stat().st_mtime
        except OSError:
            return True                                       # vanished meanwhile: just try again
        try:
            pid = int(json.loads(self.path.read_text(encoding="utf-8"))["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            return age > 60                                   # half-written lock: give its writer a minute
        return age > STALE_LOCK_SECONDS or not _pid_alive(pid)

    def holder(self) -> str:
        try:
            return self.path.read_text(encoding="utf-8")
        except OSError:
            return "?"

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if self._is_stale():
                    log.warning("removing stale lock %s: %s", self.path, self.holder())
                    try:
                        self.path.unlink()
                    except OSError:
                        return False
                    continue
                return False
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "started": _now()}, f)
            self.held = True
            return True
        return False

    def release(self) -> None:
        if not self.held:
            return
        try:
            if json.loads(self.path.read_text(encoding="utf-8")).get("pid") == os.getpid():
                self.path.unlink()
        except (OSError, ValueError):
            pass
        self.held = False


# ====================================================================== state.json
class _State:
    """{"version", "index_dirty", "built_ids", "grs": {gr_id: {...}}}. Saved atomically."""

    def __init__(self, path: Path, readonly: bool = False):
        self.path, self.readonly = path, readonly
        self.data = {"version": 1, "index_dirty": False, "built_ids": None, "grs": {}}
        if not path.exists():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("grs"), dict):
                raise ValueError("unexpected layout")
            self.data.update(data)
        except (OSError, ValueError) as e:
            log.warning("state.json is unreadable (%s); starting fresh. Existing raw files will be adopted, not re-OCRed.", e)
            if not readonly:
                try:
                    _replace(path, path.with_name(f"state.json.corrupt-{datetime.now():%Y%m%d-%H%M%S}"))
                except OSError:
                    pass

    @property
    def grs(self) -> dict:
        return self.data["grs"]

    def save(self) -> None:
        if not self.readonly:
            _atomic_write_json(self.path, self.data)


# ====================================================================== register (fallback until ingestion/register.py exists)
class _LocalRegister:
    """Minimal writer for data/gr_register.json. Keeps the file's layout (list or {"grs": [...]})
    and never overwrites fields it does not own (subject, department, gr_number ...)."""

    def __init__(self, path: Path):
        self.path = path

    def _read(self):
        if not self.path.exists():
            return [], False
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return (data, False) if isinstance(data, list) else (data.get("grs", []), True)

    def ids(self) -> set:
        try:
            return {str(r["gr_id"]) for r in self._read()[0]}
        except (OSError, ValueError, KeyError, TypeError):
            return set()

    def add_or_update(self, gr_id: str, meta: dict) -> None:
        records, wrapped = self._read()
        rec = next((r for r in records if str(r.get("gr_id")) == gr_id), None)
        if rec is None:
            rec = {"gr_id": gr_id}
            records.append(rec)
        for key, value in meta.items():
            if value is None:
                continue
            if key in ("gr_date", "language", "pdf_path") and rec.get(key):
                continue                                   # keep what the register already knows
            rec[key] = value
        records.sort(key=lambda r: str(r.get("gr_id")))
        _atomic_write_json(self.path, {"grs": records} if wrapped else records)


def _register_writer(paths: _Paths):
    """Use ingestion.register.add_or_update when it exists AND can write to this data dir."""
    local = _LocalRegister(paths.register)
    try:
        from ingestion.register import add_or_update
    except ImportError:
        return local.add_or_update
    params = inspect.signature(add_or_update).parameters
    for kw in ("path", "register_file", "register_path"):
        if kw in params:
            return functools.partial(add_or_update, **{kw: paths.register})
    if paths.data == config.DATA_DIR:
        return add_or_update
    log.warning("ingestion.register.add_or_update cannot write to %s; using the built-in writer", paths.register)
    return local.add_or_update


# ====================================================================== quality gate
def _assess(records: list, min_conf: float) -> dict:
    """-> {quality: ok|review, reason, route, pages, mean_confidence, language}"""
    confs = [r["ocr_confidence"] for r in records if r.get("ocr_confidence") is not None]   # None = text page = fine
    mean = round(sum(confs) / len(confs), 1) if confs else None
    empty = [r.get("page") for r in records if not (r.get("text") or "").split()]
    reasons = []
    if not records:
        reasons.append("no pages")
    if empty:
        reasons.append(f"{len(empty)} page(s) with 0 words: {empty[:10]}")
    if mean is not None and mean < min_conf:
        reasons.append(f"mean OCR confidence {mean} is below {min_conf}")
    count = lambda key: Counter(r.get(key) for r in records if r.get(key)).most_common(1)
    return {"quality": "review" if reasons else "ok", "reason": "; ".join(reasons) or None,
            "route": count("source")[0][0] if count("source") else None,
            "pages": len(records), "mean_confidence": mean,
            "language": count("language")[0][0] if count("language") else None}


# ====================================================================== the run
class _Counts(dict):
    def __init__(self):
        super().__init__(done=0, review=0, failed=0, skipped=0)


def _decide(entry: Optional[dict], h: Optional[str], raw_exists: bool, retry_failed: bool) -> Optional[str]:
    """What to do with one PDF: new / adopt / changed / retry / missing_output, or None = leave it."""
    if entry is None:
        return "adopt" if raw_exists else "new"
    if entry.get("hash") != h:
        return "changed"
    status = entry.get("status")
    if status == "quarantined":
        return "retry" if retry_failed else None
    if status == "failed":
        return "retry"
    if status == "done":
        return "missing_output" if entry.get("quality") == "ok" and not raw_exists else None
    return "new"


def _pdf_pages(pdf: Path) -> Optional[int]:
    try:
        import pymupdf
        with pymupdf.open(pdf) as doc:
            return len(doc)
    except Exception:
        return None


def _index_gr_ids(index_dir: Path) -> set:
    """GR ids that are in the live index (read from chunks.jsonl)."""
    ids = set()
    try:
        with open(index_dir / config.CHUNKS_FILE.name, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    ids.add(str(json.loads(line)["gr_id"]))
    except (OSError, ValueError, KeyError):
        pass
    return ids


def _process_one(ctx: dict, pdf: Path, gid: str, h: Optional[str], hash_error: Optional[str],
                 action: str, entry: Optional[dict], tag: str) -> None:
    paths, state, counts, min_conf = ctx["paths"], ctx["state"], ctx["counts"], ctx["min_conf"]
    raw_file = paths.raw / f"{gid}.json"
    staged = paths.staging / f"{gid}.json"
    t0 = time.time()

    def fail(message: str, fatal: bool = False) -> None:
        # a quarantined GR only gets here through --retry-failed, which starts counting again
        base = entry.get("attempts", 0) if action == "retry" and entry.get("status") != "quarantined" else 0
        attempts = base + 1
        status = "quarantined" if fatal or attempts >= MAX_ATTEMPTS else "failed"
        state.grs[gid] = {"hash": h, "status": status, "quality": "failed", "attempts": attempts,
                          "error": message, "reason": None, "time": _now()}
        if action == "changed" and raw_file.exists():       # the old text no longer matches the PDF
            raw_file.unlink()
            state.data["index_dirty"] = True
        state.save()
        counts["failed"] += 1
        log.error("%s %s: %s (attempt %d/%d)%s", tag, gid, message, attempts, MAX_ATTEMPTS,
                  " -> QUARANTINED" if status == "quarantined" else "")

    if not GR_ID_RE.match(gid):
        return fail(f"file name is not an 18-digit gr_id: {pdf.name}", fatal=True)
    if h is None:
        return fail(f"cannot read PDF: {hash_error}")

    # ---- extract (or adopt an existing raw file that has no state yet)
    records, note, source = None, None, None
    if action == "adopt":
        try:
            records = json.loads(raw_file.read_text(encoding="utf-8"))
            note, source = "adopted existing raw JSON (not re-extracted)", raw_file
            log.info("%s %s: adopting existing %s", tag, gid, raw_file.name)
        except (OSError, ValueError) as e:
            log.warning("%s %s: existing raw JSON unreadable (%s); extracting again", tag, gid, e)
            records = None
    if records is None:
        from ingestion.extract import ExtractionError, extract_pdf      # lazy: pulls in pymupdf + tesseract
        n_pages = _pdf_pages(pdf)
        log.info("%s %s: extracting (%s pages) ...", tag, gid, n_pages if n_pages else "?")
        try:
            # force=True is safe: staging is emptied first, and it also covers "hash changed".
            path, note = extract_pdf(pdf, out_dir=paths.staging, force=True)
            records = json.loads(Path(path).read_text(encoding="utf-8"))
            source = Path(path)
        except ExtractionError as e:
            return fail(str(e))
        except Exception as e:                                          # unreadable staging file, MemoryError ...
            return fail(f"{type(e).__name__}: {e}")

    # ---- quality gate
    verdict = _assess(records, min_conf)
    route = verdict["route"] or (note or "").split(":")[0] or None
    entry_new = {"hash": h, "status": "done", "quality": verdict["quality"], "attempts": 0, "error": None,
                 "reason": verdict["reason"], "time": _now(), "route": route, "pages": verdict["pages"],
                 "mean_confidence": verdict["mean_confidence"], "language": verdict["language"],
                 "note": note, "seconds": round(time.time() - t0, 1)}

    if verdict["quality"] == "ok":
        try:
            ctx["register"](gid, {"gr_id": gid, "gr_date": _gr_date(gid), "num_pages": verdict["pages"],
                                  "language": verdict["language"], "pdf_path": f"data/pdfs/{gid}.pdf"})
            if source != raw_file:
                paths.raw.mkdir(parents=True, exist_ok=True)
                _replace(source, raw_file)
                state.data["index_dirty"] = True
        except Exception as e:
            return fail(f"could not register/promote: {type(e).__name__}: {e}")
        counts["done"] += 1
        log.info("%s %s: OK (%s, %s pages, conf %s, %.0fs)", tag, gid, route, verdict["pages"],
                 verdict["mean_confidence"], entry_new["seconds"])
    else:
        paths.review.mkdir(parents=True, exist_ok=True)
        was_in_raw = raw_file.exists()
        _replace(source, paths.review / f"{gid}.json")      # for an adopted file this moves it OUT of raw/
        if source != raw_file:
            raw_file.unlink(missing_ok=True)                # an older good version is now untrusted
        if was_in_raw:
            state.data["index_dirty"] = True                # rebuild so the index drops it
        counts["review"] += 1
        log.warning("%s %s: REVIEW - %s (kept out of the index)", tag, gid, verdict["reason"])

    state.grs[gid] = entry_new
    state.save()


def _build_report(paths: _Paths, state: _State, run: dict, build: Optional[dict]) -> dict:
    built = set(state.data.get("built_ids") or [])
    grs = {}
    for gid, e in sorted(state.grs.items()):
        in_index = e.get("quality") == "ok" and (paths.raw / f"{gid}.json").exists() and gid in built
        status = e.get("status")
        grs[gid] = {"status": "ok" if status == "done" and e.get("quality") == "ok"
                    else "review" if status == "done" else status,       # ok | review | failed | quarantined
                    "route": e.get("route"), "pages": e.get("pages"),
                    "mean_confidence": e.get("mean_confidence"), "attempts": e.get("attempts"),
                    "error": e.get("error"), "reason": e.get("reason"), "in_index": in_index,
                    "pdf_missing": not (paths.pdfs / f"{gid}.pdf").exists(), "time": e.get("time")}
    tally = Counter(g["status"] for g in grs.values())
    return {"run": run,
            "totals": {"grs": len(grs), "ok": tally["ok"], "review": tally["review"], "failed": tally["failed"],
                       "quarantined": tally["quarantined"], "in_index": sum(g["in_index"] for g in grs.values()),
                       "needs_attention": [g for g, v in grs.items() if v["status"] != "ok"]},
            "build": build, "grs": grs}


def _run(paths: _Paths, limit, retry_failed, dry_run, min_conf, embedder, t0, started) -> dict:
    state = _State(paths.state, readonly=dry_run)
    pdfs = sorted(paths.pdfs.glob("*.pdf")) if paths.pdfs.is_dir() else []
    if not pdfs:
        log.warning("no PDFs found in %s", paths.pdfs)

    if not dry_run:
        paths.data.mkdir(parents=True, exist_ok=True)
        paths.staging.mkdir(parents=True, exist_ok=True)
        for leftover in paths.staging.iterdir():            # crash / Ctrl+C leftovers
            leftover.unlink(missing_ok=True)

    # ---- 1. what is pending?
    plan, counts = [], _Counts()
    for pdf in pdfs:
        gid = pdf.stem
        try:
            h, err = _sha256(pdf), None
        except OSError as e:
            h, err = None, str(e)
        entry = state.grs.get(gid)
        action = _decide(entry, h, (paths.raw / f"{gid}.json").exists(), retry_failed)
        if action:
            plan.append((pdf, gid, h, err, action, entry))
        else:
            counts["skipped"] += 1
    pending_total = len(plan)
    if limit is not None:
        plan = plan[:max(0, int(limit))]

    # ---- 2. is a (re)build needed afterwards?
    if state.data.get("built_ids") is None and paths.index_exists():
        state.data["built_ids"] = sorted(_index_gr_ids(paths.index))     # first run on an existing index
    raw_ids = sorted(p.stem for p in paths.raw.glob("*.json")) if paths.raw.is_dir() else []

    def needs_build() -> bool:
        return bool(state.data.get("index_dirty") or not paths.index_exists()
                    or set(raw_ids) != set(state.data.get("built_ids") or []))

    if dry_run:
        pending = [{"gr_id": gid, "action": action} for _, gid, _, _, action, _ in plan]
        log.info("dry run: %d pending (%d shown), %d unchanged", pending_total, len(plan), counts["skipped"])
        for item in pending:
            log.info("  %s  %s", item["gr_id"], item["action"])
        return {"status": "dry_run", "pending": pending, "pending_total": pending_total,
                "would_build": bool(plan) or (bool(raw_ids) and needs_build()),
                "counts": dict(counts), "new_chunks": 0}

    # ---- 3. extract + gate + register, one GR at a time
    ctx = {"paths": paths, "state": state, "counts": counts, "min_conf": min_conf,
           "register": _register_writer(paths)}
    for i, (pdf, gid, h, err, action, entry) in enumerate(plan, start=1):
        _process_one(ctx, pdf, gid, h, err, action, entry, f"[{i}/{len(plan)}]")

    # heal the register: an "ok" GR must have an entry or /grs/<id>/pdf refuses it
    registered = _LocalRegister(paths.register).ids()
    for gid, e in state.grs.items():
        if e.get("status") == "done" and e.get("quality") == "ok" and gid not in registered \
                and (paths.raw / f"{gid}.json").exists():
            try:
                ctx["register"](gid, {"gr_id": gid, "gr_date": _gr_date(gid), "num_pages": e.get("pages"),
                                      "language": e.get("language"), "pdf_path": f"data/pdfs/{gid}.pdf"})
                log.info("%s: register entry restored", gid)
            except Exception as ex:
                log.error("%s: could not restore register entry: %s", gid, ex)

    try:
        from ingestion.fill_metadata import fill
        fill(register=paths.register)
    except Exception as e:                 # missing CSVs must never stop an ingest
        log.warning("metadata fill skipped: %s", e)

    # ---- 4. build_all, once
    raw_ids = sorted(p.stem for p in paths.raw.glob("*.json")) if paths.raw.is_dir() else []
    build = None
    if not raw_ids:
        if needs_build() and paths.index_exists():
            log.warning("raw/ is empty, so the live index was left as it is")
        build = {"status": "skipped", "reason": "no GR passed the quality gate yet"}
    elif needs_build():
        log.info("building the index from %d GR(s) (first use of the e5 model can take minutes) ...", len(raw_ids))
        try:
            from ingestion.build_all import build_all                    # lazy: faiss + transformers
            summary = build_all(raw_dir=paths.raw, index_dir=paths.index, embedder=embedder)
            state.data["index_dirty"], state.data["built_ids"] = False, raw_ids
            state.save()
            build = {"status": "ok", **summary}
            log.info("index built: %s", summary)
        except Exception as e:                                           # the live index is untouched
            log.exception("build_all failed; the live index was not changed. Next run will try again.")
            build = {"status": "failed", "error": f"{type(e).__name__}: {e}"}
    else:
        build = {"status": "skipped", "reason": "nothing new or changed"}

    # ---- 5. report
    finished = _now()
    run = {"started": started, "finished": finished, "seconds": round(time.time() - t0, 1),
           "pending_left": max(0, pending_total - len(plan)), "min_confidence": min_conf,
           "this_run": dict(counts)}
    report = _build_report(paths, state, run, build)
    _atomic_write_json(paths.report, report)
    log.info("done: %s | totals: %s", dict(counts),
             {k: v for k, v in report["totals"].items() if k != "needs_attention"})
    if report["totals"]["needs_attention"]:
        log.warning("needs attention: %s", ", ".join(report["totals"]["needs_attention"]))

    return {"status": "ok" if not (build and build["status"] == "failed") else "build_failed",
            "counts": dict(counts), "totals": report["totals"], "new_chunks": (build or {}).get("n_embedded_new", 0),
            "total_chunks": (build or {}).get("n_chunks"), "build": build, "pending_left": run["pending_left"],
            "started": started, "finished": finished, "seconds": run["seconds"], "report": str(paths.report)}


def run_once(limit: Optional[int] = None, retry_failed: bool = False, pdf_dir=None, data_dir=None,
             dry_run: bool = False, min_confidence: Optional[float] = None, embedder=None) -> dict:
    """Process every new or changed PDF, then rebuild the index if needed. Returns a status dict:

        {"status": "ok" | "build_failed" | "busy" | "dry_run",
         "counts": {"done", "review", "failed", "skipped"},       # THIS run
         "totals": {"grs", "ok", "review", "failed", "quarantined", "in_index", "needs_attention": [...]},
         "new_chunks": int, "total_chunks": int | None, "build": {...}, "pending_left": int, ...}

    pdf_dir / data_dir default to config.py. With only data_dir given, PDFs are read from <data_dir>/pdfs.
    embedder: optional (e.g. get_embedder("hash") in tests); default is the real e5 model.
    Raises only on a real crash. A failed GR is data in the result, not an exception.
    """
    paths = _Paths(pdf_dir, data_dir)
    _setup_file_logging(paths.logs)
    min_conf = DEFAULT_MIN_CONFIDENCE if min_confidence is None else float(min_confidence)
    t0, started = time.time(), _now()

    if dry_run:                                             # read-only: no lock, no writes
        return _run(paths, limit, retry_failed, True, min_conf, embedder, t0, started)

    lock = _Lock(paths.lock)
    if not lock.acquire():
        log.warning("another ingest run is active (%s); nothing done", lock.holder())
        return {"status": "busy", "message": "another ingest run is active", "lock": lock.holder(),
                "counts": dict(_Counts()), "new_chunks": 0}
    try:
        return _run(paths, limit, retry_failed, False, min_conf, embedder, t0, started)
    finally:
        lock.release()


# ====================================================================== command line
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ingestion.pipeline")
    sub = ap.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="process new/changed PDFs and rebuild the index if needed")
    run.add_argument("--limit", type=int, default=None, help="process at most N pending PDFs")
    run.add_argument("--retry-failed", action="store_true", help="also retry quarantined PDFs")
    run.add_argument("--dry-run", action="store_true", help="only list what is pending")
    run.add_argument("--min-confidence", type=float, default=None,
                     help=f"review threshold for mean OCR confidence (default {DEFAULT_MIN_CONFIDENCE})")
    run.add_argument("--pdf-dir", default=None)
    run.add_argument("--data-dir", default=None)
    run.add_argument("--embedder", default="e5", help="e5 (default) or hash (tests only)")
    args = ap.parse_args(argv)

    _add_console_logging()
    try:
        embedder = None
        if args.embedder != "e5":
            from ingestion.embed import get_embedder
            embedder = get_embedder(args.embedder)
        result = run_once(limit=args.limit, retry_failed=args.retry_failed, pdf_dir=args.pdf_dir,
                          data_dir=args.data_dir, dry_run=args.dry_run, min_confidence=args.min_confidence,
                          embedder=embedder)
    except KeyboardInterrupt:
        log.warning("interrupted. state.json is valid and the live index is unchanged; run again to continue.")
        return 130
    except Exception:
        log.exception("ingest crashed")
        return 1
    if result["status"] == "busy":
        print("Another ingest run is active; nothing done.")
    return 0                                                # failed GRs are in the report, not an error


if __name__ == "__main__":
    sys.exit(main())