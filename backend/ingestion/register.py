"""Writes data/gr_register.json, the list of every GR the app knows about.

    from ingestion.register import add_or_update, add_or_update_many
    add_or_update("202401011234567890", {"num_pages": 6, "language": "mr"})
    add_or_update_many([(gr_id, {"department": "..."}), ...], create=False)

Why this file exists
    The pipeline (pipeline.py) calls add_or_update() for every GR that passes the quality
    gate. The API (gr_store.py) reads the register to answer /grs and /grs/<id>/pdf.
    A GR that is not in the register cannot be listed and its PDF will not open.

Rules this file follows
    * The write is ATOMIC: we write a temp file first, then swap it in with os.replace(),
      so a crash half-way never leaves a broken, half-written register.
    * It keeps the layout the file already has (a plain list, or {"grs": [...]}).
    * It never wipes a field that something else filled in (department, subject, ...).
      An empty value (None or "") in `meta` is ignored.
    * Fields that describe the GR itself (gr_date, language, pdf_path) are only set the
      first time; after that the register keeps what it already knows.
      num_pages and the extra metadata fields are updated every time.
"""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional, Tuple

import config

__all__ = ["add_or_update", "add_or_update_many"]

_ID_RE = re.compile(r"^\d{10,24}$")          # same rule as gr_store.py
_SET_ONCE = ("gr_date", "language", "pdf_path")
# fields the register may hold, in the order we want them written (docs/data-format.md)
_FIELDS = ("gr_id", "gr_number", "gr_date", "department", "subject",
           "language", "num_pages", "pdf_path", "source_url")


def _gr_date(gr_id: str) -> Optional[str]:
    """The first 8 digits of a GR id are its date: 20240101... -> 2024-01-01."""
    try:
        return datetime.strptime(gr_id[:8], "%Y%m%d").date().isoformat()
    except ValueError:
        return None


def _replace(src: Path, dst: Path) -> None:
    """os.replace with a few retries: on Windows an antivirus scan can hold a file briefly."""
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2 * (attempt + 1))


def _write_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    _replace(tmp, path)


def _read(path: Path):
    """-> (list of records, wrapped?). wrapped=True means the file looks like {"grs": [...]}."""
    if not path.exists():
        return [], False
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data, False
    return data.get("grs", []), True


def _merge(rec: dict, gr_id: str, meta: dict) -> None:
    """Copy `meta` into one record following the rules in the module docstring."""
    for key, value in meta.items():
        if key == "gr_id" or value is None or value == "":
            continue
        if key in _SET_ONCE and rec.get(key):
            continue
        rec[key] = value

    # the minimal version: fill in what we can work out from the id alone
    if not rec.get("gr_date") and _gr_date(gr_id):
        rec["gr_date"] = _gr_date(gr_id)
    if not rec.get("pdf_path"):
        rec["pdf_path"] = f"data/pdfs/{gr_id}.pdf"

    # tidy field order for the ones we know; unknown extra fields stay at the end
    ordered = {k: rec[k] for k in _FIELDS if k in rec}
    ordered.update({k: v for k, v in rec.items() if k not in ordered})
    rec.clear()
    rec.update(ordered)


def add_or_update(gr_id: str, meta: Optional[dict] = None, path=None) -> dict:
    """Add this GR to the register, or update it if it is already there. Returns its record.

    gr_id : the id (also the PDF's file name without .pdf)
    meta  : any of gr_number, gr_date, department, subject, language, num_pages,
            pdf_path, source_url. Missing or empty values are ignored.
    path  : which register file to use. Default is config.REGISTER_FILE;
            tests pass a temp file here.
    """
    gr_id = str(gr_id)
    if not _ID_RE.match(gr_id):
        raise ValueError(f"not a GR id: {gr_id!r}")
    path = Path(path) if path else Path(config.REGISTER_FILE)

    records, wrapped = _read(path)
    rec = next((r for r in records if str(r.get("gr_id")) == gr_id), None)
    if rec is None:
        rec = {"gr_id": gr_id}
        records.append(rec)
    _merge(rec, gr_id, meta or {})

    records.sort(key=lambda r: str(r.get("gr_id")))
    _write_atomic(path, {"grs": records} if wrapped else records)
    return rec


def add_or_update_many(items: Iterable[Tuple[str, dict]], path=None, create: bool = True) -> dict:
    """Same as add_or_update, for many GRs with ONE read and ONE write.

    Calling add_or_update 5000 times would rewrite the whole file 5000 times.

    items  : (gr_id, meta) pairs
    create : False = only update GRs that are already in the register, never add new ones
             (use this when filling in metadata, so GRs that were never extracted do not
             appear in the app)
    Returns {"added": n, "updated": n, "skipped": [ids that are bad, or not in the register]}.
    """
    path = Path(path) if path else Path(config.REGISTER_FILE)
    records, wrapped = _read(path)
    by_id = {str(r.get("gr_id")): r for r in records}
    added = updated = 0
    skipped = []

    for gr_id, meta in items:
        gr_id = str(gr_id)
        if not _ID_RE.match(gr_id):
            skipped.append(gr_id)
            continue
        rec = by_id.get(gr_id)
        if rec is None:
            if not create:
                skipped.append(gr_id)
                continue
            rec = {"gr_id": gr_id}
            records.append(rec)
            by_id[gr_id] = rec
            added += 1
        else:
            updated += 1
        _merge(rec, gr_id, meta or {})

    if added or updated:
        records.sort(key=lambda r: str(r.get("gr_id")))
        _write_atomic(path, {"grs": records} if wrapped else records)
    return {"added": added, "updated": updated, "skipped": skipped}