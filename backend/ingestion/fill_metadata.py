"""Fill department / subject / source_url in data/gr_register.json from Onkar's files.

    python -m ingestion.fill_metadata [--dry-run]        (run from backend/)

Reads
    data/download_manifest.csv   gr_id, department, ...          (Onkar's download manifest)
    data/gr_metadata.csv         gr_id, title, pdf_url           (saved by monitor_new_grs.py)
and writes them into the register as department, subject and source_url.
The subject is saved with subject_source, in this order of priority:
    manual   gr_subjects_manual.csv (gr_id,title) in the project root: your own corrections
    website  the title in gr_metadata.csv
    page1    read from page 1, only when the register has no subject yet

It only UPDATES GRs that are already in the register. The manifest lists thousands of GRs
that were never extracted; adding them would make the app list GRs it cannot search.
Safe to run again at any time.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import config
from ingestion.register import _read, add_or_update_many
from ingestion.subject import subject_from_page


def _rows(path: Path):
    """Rows of a CSV as dicts. utf-8-sig drops the invisible BOM that Excel/PowerShell add."""
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def collect(manifest: Path, metadata: Path) -> dict:
    """-> {gr_id: {"department": ..., "subject": ..., "source_url": ...}}"""
    out: dict = {}
    for row in _rows(manifest):
        gid = (row.get("gr_id") or "").strip()
        if gid:
            out.setdefault(gid, {})["department"] = (row.get("department") or "").strip()
    for row in _rows(metadata):
        gid = (row.get("gr_id") or "").strip()
        if gid:
            out.setdefault(gid, {}).update({
                "subject": (row.get("title") or "").strip(),
                "source_url": (row.get("pdf_url") or "").strip(),
            })
    return out


def add_subjects(items: dict, records: list, manual: Path, pages: Path) -> None:
    """Set subject + subject_source in `items` for GRs that are already in the register."""
    fixes = {(r.get("gr_id") or "").strip(): (r.get("title") or "").strip() for r in _rows(manual)}
    first = {}
    if pages.is_file():
        for p in json.loads(pages.read_text(encoding="utf-8")):
            if int(p["page"]) == 1:
                first[str(p["gr_id"])] = p.get("text") or ""
    for rec in records:
        gid = str(rec.get("gr_id"))
        meta = items.get(gid, {})
        if fixes.get(gid):
            meta.update(subject=fixes[gid], subject_source="manual")
        elif meta.get("subject"):
            meta["subject_source"] = "website"
        elif not rec.get("subject"):
            guess = subject_from_page(first.get(gid, ""))
            if guess:
                meta.update(subject=guess, subject_source="page1")
        if meta:
            items[gid] = meta


def fill(manifest=None, metadata=None, register=None, dry_run: bool = False,
         manual=None, pages=None) -> dict:
    if manifest:
        manifest = Path(manifest)
    else:   # download.py writes it inside data/, monitor_new_grs.py in the project root
        manifest = next((p for p in (config.DATA_DIR / "download_manifest.csv",
                                     config.ROOT / "download_manifest.csv") if p.is_file()),
                        config.DATA_DIR / "download_manifest.csv")
    metadata = Path(metadata) if metadata else next(
        (p for p in (config.ROOT / "gr_metadata.csv", config.DATA_DIR / "gr_metadata.csv") if p.is_file()),
        config.DATA_DIR / "gr_metadata.csv")
    register = Path(register) if register else Path(config.REGISTER_FILE)
    manual = Path(manual) if manual else config.ROOT / "gr_subjects_manual.csv"
    pages = Path(pages) if pages else Path(config.CLEAN_PAGES_FILE)
    if not manifest.is_file() and not metadata.is_file():
        raise FileNotFoundError(f"neither {manifest} nor {metadata} exists")

    items = collect(manifest, metadata)
    add_subjects(items, _read(register)[0], manual, pages)
    if dry_run:
        known = {str(r.get("gr_id")) for r in _read(register)[0]}
        hit = [g for g in items if g in known]
        return {"would_update": len(hit), "not_in_register": len(items) - len(hit), "dry_run": True}
    result = add_or_update_many(items.items(), path=register, create=False)
    return {"updated": result["updated"], "not_in_register": len(result["skipped"])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ingestion.fill_metadata")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--metadata", default=None)
    ap.add_argument("--register", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    try:
        result = fill(args.manifest, args.metadata, args.register, args.dry_run)
    except FileNotFoundError as e:
        print(f"Error: {e}")
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())