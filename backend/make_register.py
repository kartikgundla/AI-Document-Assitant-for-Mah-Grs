import json
from pathlib import Path

src = Path("../data/pages/pages.json")
pages = json.loads(src.read_text(encoding="utf-8"))
if isinstance(pages, dict):
    pages = pages.get("pages", [])

ids = sorted({str(p["gr_id"]) for p in pages})
register = [{"gr_id": i, "title": f"GR {i}"} for i in ids]

out = Path("../data/gr_register.json")
out.write_text(json.dumps(register, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"wrote {len(register)} GRs to {out}")