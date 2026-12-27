import json

from ingestion.fill_metadata import fill
from ingestion.register import add_or_update, add_or_update_many

A, B, C = "201801011619226708", "201806191749401408", "201811201509009608"


def _read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data["grs"]


def test_many_updates_existing_without_adding(tmp_path):
    reg = tmp_path / "r.json"
    add_or_update(A, {"num_pages": 2}, path=reg)
    out = add_or_update_many([(A, {"department": "D"}), (B, {"department": "D"}), ("bad", {})],
                             path=reg, create=False)
    assert out == {"added": 0, "updated": 1, "skipped": [B, "bad"]}
    recs = _read(reg)
    assert [r["gr_id"] for r in recs] == [A]
    assert recs[0]["department"] == "D" and recs[0]["num_pages"] == 2


def test_many_can_create(tmp_path):
    reg = tmp_path / "r.json"
    out = add_or_update_many([(B, {}), (A, {})], path=reg)
    assert out["added"] == 2
    assert [r["gr_id"] for r in _read(reg)] == [A, B]


def test_fill_from_csv_files(tmp_path):
    reg = tmp_path / "r.json"
    add_or_update(A, {"num_pages": 2}, path=reg)
    add_or_update(B, {"department": "Keep me"}, path=reg)
    manifest = tmp_path / "download_manifest.csv"
    manifest.write_text("\ufeffgr_id,department,repository_path,local_path,status\n"
                        f"{A},Dept_X,r,l,ok\n{B},Dept_X,r,l,ok\n{C},Dept_X,r,l,ok\n",
                        encoding="utf-8")
    meta = tmp_path / "gr_metadata.csv"
    meta.write_text(f"gr_id,title,pdf_url\n{A},शीर्षक,https://x/{A}.pdf\n", encoding="utf-8")

    dry = fill(manifest, meta, reg, dry_run=True)
    assert dry["would_update"] == 2 and dry["not_in_register"] == 1
    assert "department" not in _read(reg)[0]           # dry run wrote nothing

    out = fill(manifest, meta, reg)
    assert out == {"updated": 2, "not_in_register": 1}
    by = {r["gr_id"]: r for r in _read(reg)}
    assert by[A]["department"] == "Dept_X"
    assert by[A]["subject"] == "शीर्षक"
    assert by[A]["source_url"] == f"https://x/{A}.pdf"
    assert by[B]["department"] == "Dept_X"             # filled from the manifest
    assert C not in by                                  # never added