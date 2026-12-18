import json

import pytest

from ingestion.register import add_or_update

GID = "202401011234567890"


def _read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else data["grs"]


def test_new_gr_gets_minimal_fields(tmp_path):
    reg = tmp_path / "gr_register.json"
    add_or_update(GID, {"num_pages": 6, "language": "mr"}, path=reg)
    rec = _read(reg)[0]
    assert rec["gr_id"] == GID
    assert rec["gr_date"] == "2024-01-01"            # worked out from the id
    assert rec["num_pages"] == 6
    assert rec["language"] == "mr"
    assert rec["pdf_path"] == f"data/pdfs/{GID}.pdf"
    assert not (tmp_path / "gr_register.json.tmp").exists()


def test_update_keeps_other_fields_and_set_once_fields(tmp_path):
    reg = tmp_path / "gr_register.json"
    reg.write_text(json.dumps({"grs": [{"gr_id": GID, "department": "Finance", "language": "en"}]}),
                   encoding="utf-8")
    add_or_update(GID, {"num_pages": 3, "language": "mr", "department": None}, path=reg)
    data = json.loads(reg.read_text(encoding="utf-8"))
    assert isinstance(data, dict) and "grs" in data   # layout kept
    rec = data["grs"][0]
    assert rec["department"] == "Finance"              # not wiped by None
    assert rec["language"] == "en"                     # set-once: first value wins
    assert rec["num_pages"] == 3                       # always updated


def test_no_duplicates_and_sorted(tmp_path):
    reg = tmp_path / "gr_register.json"
    add_or_update("202501011234567890", {}, path=reg)
    add_or_update(GID, {}, path=reg)
    add_or_update(GID, {"num_pages": 2}, path=reg)
    ids = [r["gr_id"] for r in _read(reg)]
    assert ids == [GID, "202501011234567890"]


def test_bad_id_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        add_or_update("../../secret", {}, path=tmp_path / "r.json")