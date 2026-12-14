import json
import tempfile
from pathlib import Path

from ingestion.build_index import Index, build
from ingestion.embed import HashEmbedder
from ingestion.eval_prep import validate
from ingestion.summarise import summarise_all, split_sentences

PAGES = [
    {"gr_id": "A", "page": 1, "language": "mr", "source": "ocr", "ocr_confidence": 90.0,
     "text": "शैक्षणिक वर्ष २०१८-१९ साठी अभियांत्रिकी अभ्यासक्रमाच्या प्रवेश क्षमतेस मान्यता देण्यात येत आहे."},
    {"gr_id": "A", "page": 2, "language": "mr", "source": "ocr", "ocr_confidence": 90.0,
     "text": "या आदेशाची अंमलबजावणी तंत्र शिक्षण संचालक यांनी तातडीने करावी असे आदेश आहेत."},
    {"gr_id": "B", "page": 1, "language": "mr", "source": "ocr", "ocr_confidence": 90.0,
     "text": "पाणीपुरवठा योजनेसाठी ग्रामविकास विभागाने पाच कोटी रुपयांचा निधी मंजूर करण्यात येत आहे."},
]


def test_build_and_search_roundtrip():
    emb = HashEmbedder()
    with tempfile.TemporaryDirectory() as d:
        meta = build(PAGES, {}, emb, index_dir=d)
        assert meta["n_chunks"] == 3 and meta["dim"] == 256
        idx = Index(d)
        assert len(idx.chunks) == len(idx.vecs) == 3                   # row i <-> line i
        top = idx.search("पाणीपुरवठा योजनेसाठी निधी", emb, k=1)[0]["chunk"]
        assert (top["gr_id"], top["page"]) == ("B", 1)
        only_a = idx.search("पाणीपुरवठा", emb, k=3, gr_id="A")
        assert all(h["chunk"]["gr_id"] == "A" for h in only_a)


def test_summaries_are_page_linked_sentences():
    from ingestion.clean import clean_pages
    out = summarise_all(clean_pages(PAGES))
    a = next(s for s in out if s["gr_id"] == "A")
    assert a["points"] and all(isinstance(p["page"], int) for p in a["points"])


def test_split_sentences_merges_short_fragments():
    s = split_sentences("क्र. 12 दि. 5 जून रोजीचा शासन निर्णय सर्व विभागांना लागू आहे. दुसरे वाक्य येथे संपते आहे आणि पुढे जाते.")
    assert len(s) == 2


def test_eval_question_validation():
    good = {"id": "q1", "question": "प्रवेश क्षमता काय?", "language": "mr", "answerable": True,
            "expected_answer": "वाढ", "gr_id": "A", "page": 1}
    bad_unans = {"id": "q2", "question": "x?", "language": "mr", "answerable": False,
                 "expected_answer": "oops", "gr_id": None, "page": None}
    assert validate([good]) == []
    assert any("null" in p for p in validate([bad_unans]))
