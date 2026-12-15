"""GR register (data/gr_register.json): lookup, search and safe PDF paths for the API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

__all__ = ["GrStore"]

_ID_RE = re.compile(r"^\d{10,24}$")
_ALL = {"", "all", "all departments", "year"}


class GrStore:
    def __init__(self, records: List[Dict[str, Any]], pdf_dir: Union[str, Path]) -> None:
        self.records = list(records)
        self._by_id = {str(r["gr_id"]): r for r in self.records}
        self.pdf_dir = Path(pdf_dir)

    @classmethod
    def from_config(cls) -> "GrStore":
        import config

        data = json.loads(Path(config.REGISTER_FILE).read_text(encoding="utf-8"))
        records = data if isinstance(data, list) else data.get("grs", [])
        return cls(records, config.PDF_DIR)

    def __contains__(self, gr_id: object) -> bool:
        return str(gr_id) in self._by_id

    def get(self, gr_id: str) -> Optional[Dict[str, Any]]:
        return self._by_id.get(str(gr_id))

    def gr_number(self, gr_id: str) -> Optional[str]:
        rec = self.get(gr_id)
        return rec.get("gr_number") if rec else None

    def search(self, query: str = "", department: str = "", year: str = "", language: str = "") -> List[Dict[str, Any]]:
        """Same filters as the frontend list: free text, department, year of ``gr_date``, language."""
        q = (query or "").strip().lower()
        dep = (department or "").strip()
        out = []
        for r in self.records:
            if dep.lower() not in _ALL and r.get("department") != dep:
                continue
            if (year or "").strip().lower() not in _ALL and not str(r.get("gr_date") or "").startswith(year.strip()):
                continue
            if (language or "").strip().lower() not in _ALL and r.get("language") != language:
                continue
            if q:
                hay = " ".join(str(r.get(k) or "") for k in ("gr_id", "gr_number", "subject", "department", "gr_date")).lower()
                if q not in hay:
                    continue
            out.append(r)
        return out

    def pdf_path(self, gr_id: str) -> Optional[Path]:
        """Path of the PDF, or ``None``. Only ids that look like GR ids AND are in the register
        are accepted, so a crafted id such as ``../../secret`` can never reach the file system."""
        if not isinstance(gr_id, str) or not _ID_RE.match(gr_id) or gr_id not in self._by_id:
            return None
        path = self.pdf_dir / f"{gr_id}.pdf"
        return path if path.is_file() else None