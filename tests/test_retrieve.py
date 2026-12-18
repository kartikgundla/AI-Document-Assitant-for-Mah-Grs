import json
import tempfile

from ingestion.build_index import Index, build
from ingestion.embed import HashEmbedder
from rag.query import is_marathi, make_expander
from rag.retrieve import Retriever

GR_A, GR_B = "201806281144318408", "202210271523266508"   # 18-digit ids, like real GRs
PAGES = [
    {"gr_id": GR_A, "page": 1, "language": "mr", "source": "ocr", "ocr_confidence": 90.0,
     "text": "शैक्षणिक वर्ष २०१८-१९ साठी अभियांत्रिकी अभ्यासक्रमाच्या प्रवेश क्षमतेस मान्यता देण्यात येत आहे."},
    {"gr_id": GR_A, "page": 2, "language": "mr", "source": "ocr", "ocr_confidence": 90.0,
     "text": "या आदेशाची अंमलबजावणी तंत्र शिक्षण संचालक यांनी तातडीने करावी असे आदेश आहेत."},
    {"gr_id": GR_B, "page": 1, "language": "mr", "source": "ocr", "ocr_confidence": 90.0,
     "text": "पाणीपुरवठा योजनेसाठी ग्रामविकास विभागाने पाच कोटी रुपयांचा निधी मंजूर करण्यात येत आहे."},
]


def make_retriever(**kw):
    emb = HashEmbedder()
    d = tempfile.mkdtemp()
    build(PAGES, {}, emb, index_dir=d)
    return Retriever(Index(d), emb, **kw)


def test_hits_have_the_fields_the_answer_step_needs():
    hits = make_retriever().retrieve("पाणीपुरवठा योजनेसाठी निधी", 3)
    top = hits[0]
    assert (top["gr_id"], top["page"], top["rank"]) == (GR_B, 1, 1)
    assert {"text", "chunk_id", "score", "dense_score"} <= set(top)
    assert [h["rank"] for h in hits] == list(range(1, len(hits) + 1))


def test_top_k_is_respected_and_bad_input_rejected():
    r = make_retriever()
    assert len(r.retrieve("प्रवेश क्षमता", 2)) <= 2
    for bad in ("", "   "):
        try:
            r.retrieve(bad)
            assert False
        except ValueError:
            pass
    for bad_k in (0, -1, True, "5"):
        try:
            r.retrieve("प्रवेश", bad_k)
            assert False
        except ValueError:
            pass


def test_gr_filter_and_gr_id_typed_in_question():
    r = make_retriever()
    assert all(h["gr_id"] == GR_A for h in r.retrieve("पाणीपुरवठा", 3, gr_id=GR_A))
    typed = r.retrieve(f"GR {GR_A} मध्ये निधी किती", 3)         # id inside the question limits the search
    assert typed and all(h["gr_id"] == GR_A for h in typed)


def test_translation_adds_a_second_query_and_merges():
    seen = []

    def expander(q):
        seen.append(q)
        return ["पाणीपुरवठा योजनेसाठी निधी"]                       # pretend Gemini translated it

    r = make_retriever(expander=expander)
    hits = r.retrieve("funds for the water supply scheme", 3)
    assert seen == ["funds for the water supply scheme"]
    assert hits[0]["gr_id"] == GR_B
    assert len({h["chunk_id"] for h in hits}) == len(hits)       # merged without duplicates


def test_reranker_can_reorder_and_is_given_more_candidates():
    calls = {}

    class Flip:
        def rerank(self, question, hits, top_k):
            calls["n"] = len(hits)
            return list(reversed(hits))[:top_k]

    r = make_retriever(reranker=Flip(), rerank_candidates=20)
    plain = make_retriever().retrieve("आदेश", 3)
    flipped = r.retrieve("आदेश", 3)
    assert calls["n"] >= len(plain)
    assert [h["rank"] for h in flipped] == list(range(1, len(flipped) + 1))


def test_expander_helper_handles_good_bad_and_failing_llm():
    class Fake:
        def __init__(self, reply): self.reply, self.calls = reply, 0
        def generate(self, system, prompt):
            self.calls += 1
            if isinstance(self.reply, Exception): raise self.reply
            return self.reply

    ok = Fake('```json\n{"query": "पाणीपुरवठा निधी"}\n```')
    expand = make_expander(ok)
    assert expand("water supply funds") == ["पाणीपुरवठा निधी"]
    expand("water supply funds")
    assert ok.calls == 1                                           # second time comes from memory
    assert make_expander(Fake("not json"))("x question") == []
    assert make_expander(Fake(RuntimeError("quota")))("x question") == []
    assert is_marathi("प्रवेश क्षमता") and not is_marathi("admission capacity")