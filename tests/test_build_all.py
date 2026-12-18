import json
from pathlib import Path

import pytest

pytest.importorskip("faiss")

from ingestion import build_all as ba
from ingestion.build_index import Index
from ingestion.embed import HashEmbedder


class Counting(HashEmbedder):
    def __init__(self, fail=None):
        super().__init__()
        self.sent, self.fail = [], fail

    def encode_passages(self, texts):
        if self.fail:
            raise self.fail
        self.sent += texts
        return super().encode_passages(texts)


def add_gr(raw, gr_id, text):
    raw.mkdir(parents=True, exist_ok=True)
    rec = [{"gr_id": gr_id, "page": 1, "text": text, "language": "mr", "ocr_confidence": 90.0}]
    (raw / f"{gr_id}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def dirs(tmp_path):
    raw, index = tmp_path / "pages" / "raw", tmp_path / "index"
    add_gr(raw, "A", "अभियांत्रिकी अभ्यासक्रमाच्या प्रवेश क्षमतेस मान्यता देण्यात येत आहे.")
    add_gr(raw, "B", "पाणीपुरवठा योजनेसाठी पाच कोटी रुपयांचा निधी मंजूर करण्यात येत आहे.")
    return raw, index


def snapshot(index):
    return {p.name: p.read_bytes() for p in Path(index).iterdir()}


def test_second_run_embeds_nothing(dirs):
    assert ba.build_all(*dirs, embedder=Counting())["n_embedded_new"] == 2
    emb = Counting()
    stats = ba.build_all(*dirs, embedder=emb)
    assert (stats["n_embedded_new"], stats["n_from_cache"], emb.sent) == (0, 2, [])


def test_only_the_new_gr_is_embedded_and_citable(dirs):
    raw, index = dirs
    ba.build_all(raw, index, Counting())
    add_gr(raw, "C", "शिष्यवृत्ती योजनेस प्रशासकीय मान्यता देण्यात येत आहे.")
    emb = Counting()
    assert ba.build_all(raw, index, emb)["n_embedded_new"] == 1
    assert len(emb.sent) == 1 and "शिष्यवृत्ती" in emb.sent[0]
    pages = json.loads((raw.parent / "pages.json").read_text(encoding="utf-8"))
    assert {p["gr_id"] for p in pages} == {"A", "B", "C"}
    assert len(json.loads((index.parent / "summaries.json").read_text(encoding="utf-8"))) == 3


@pytest.mark.parametrize("error", [KeyboardInterrupt(), RuntimeError("out of memory")])
def test_stopping_while_embedding_keeps_live_index(dirs, error):
    raw, index = dirs
    ba.build_all(raw, index, Counting())
    before = snapshot(index)
    add_gr(raw, "C", "शिष्यवृत्ती योजनेस प्रशासकीय मान्यता देण्यात येत आहे.")
    with pytest.raises(type(error)):
        ba.build_all(raw, index, Counting(fail=error))
    assert snapshot(index) == before and len(Index(index).chunks) == 2


def test_failed_validation_keeps_live_index(dirs, monkeypatch):
    ba.build_all(*dirs, embedder=Counting())
    before = snapshot(dirs[1])
    monkeypatch.setattr(ba.config, "CHUNK_MAX_CHARS", 10)
    monkeypatch.setattr(ba, "chunk_pages", lambda pages, **kw: [
        {"chunk_id": "x", "gr_id": "A", "page": 1, "text": pages[0]["text"], "bbox": None}])
    with pytest.raises(ValueError, match="longer than"):
        ba.build_all(*dirs, embedder=Counting())
    assert snapshot(dirs[1]) == before


def test_ctrl_c_during_swap_restores_old_index(dirs, monkeypatch):
    ba.build_all(*dirs, embedder=Counting())
    before = snapshot(dirs[1])
    real = Path.rename

    def rename(self, target):
        if self.name == "index_tmp":
            raise KeyboardInterrupt
        return real(self, target)

    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(KeyboardInterrupt):
        ba.build_all(*dirs, embedder=Counting())
    assert snapshot(dirs[1]) == before


def test_recovers_if_killed_between_renames(dirs):
    raw, index = dirs
    ba.build_all(raw, index, Counting())
    index.rename(index.parent / "index_old")
    assert ba.build_all(raw, index, Counting())["n_embedded_new"] == 0
    assert index.exists() and not (index.parent / "index_old").exists()


def test_new_model_name_re_embeds_everything(dirs):
    ba.build_all(*dirs, embedder=Counting())
    emb = Counting()
    emb.name = "other-model"
    assert ba.build_all(*dirs, embedder=emb)["n_embedded_new"] == 2