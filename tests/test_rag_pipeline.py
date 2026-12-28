import json

import pytest
from rag.pipeline import AnswerPipeline
from verification.highlight import PageStore

GR = "201806281144318408"
PAGE_TEXT = "शैक्षणिक वर्ष २०१८-१९ साठी अभियांत्रिकी अभ्यासक्रमाच्या प्रवेश क्षमतेस मान्यता देण्यात येत आहे."
QUOTE = "अभियांत्रिकी अभ्यासक्रमाच्या प्रवेश क्षमतेस मान्यता"


class FakeRetriever:
    def __init__(self, hits): self.hits = hits
    def retrieve(self, question, top_k, gr_id=None): return self.hits


class FakeLLM:
    def __init__(self, reply): self.reply = reply
    def generate(self, system, prompt): return self.reply


def hit(page=1, text=PAGE_TEXT, dense=0.8):
    return {"gr_id": GR, "page": page, "text": text, "chunk_id": f"{GR}_p{page}_c1", "dense_score": dense, "rank": 1}


def pipeline(hits, reply, **kw):
    pages = PageStore([{"gr_id": GR, "page": 1, "text": PAGE_TEXT, "words": []}])
    return AnswerPipeline(FakeRetriever(hits), FakeLLM(reply), pages, **kw)


def found(quote=QUOTE, page=1):
    return json.dumps({"found": True, "answer": "प्रवेश क्षमतेस मान्यता दिली.", "gr_id": GR, "page": page, "quote": quote},
                      ensure_ascii=False)


def test_good_answer_is_verified_and_cites_the_page():
    out = pipeline([hit()], found()).ask("प्रवेश क्षमतेचे काय?")
    assert out["status"] == "ok"
    c = out["citations"][0]
    assert (c["gr_id"], c["page"], c["verified"]) == (GR, 1, True)


def test_made_up_quote_becomes_not_found():
    out = pipeline([hit()], found(quote="हा मजकूर पानावर कुठेही नाही")).ask("प्रश्न?")
    assert out == {"status": "not_found", "answer": None, "citations": [], "language": "mr"}


def test_wrong_page_from_model_is_corrected_to_where_the_quote_really_is():
    out = pipeline([hit()], found(page=7)).ask("प्रश्न?")
    assert out["status"] == "ok" and out["citations"][0]["page"] == 1


def test_model_says_not_found():
    assert pipeline([hit()], '{"found": false}').ask("प्रश्न?")["status"] == "not_found"


def test_no_hits_and_weak_evidence_skip_the_llm():
    assert pipeline([], found()).ask_with_reason("प्रश्न?")[1] == "no_hits"
    weak = pipeline([hit(dense=0.2)], found(), min_dense_score=0.5)
    assert weak.ask_with_reason("प्रश्न?")[1] == "weak_evidence"


def test_bad_input_and_missing_llm_give_readable_errors():
    p = pipeline([hit()], found())
    assert p.ask("   ")["status"] == "error"
    assert p.ask("x" * 1001)["status"] == "error"
    no_llm = AnswerPipeline(FakeRetriever([hit()]), None, PageStore([]))
    assert no_llm.ask("प्रश्न?")["status"] == "error"


def test_malformed_model_reply_is_an_error_not_a_crash():
    assert pipeline([hit()], "sorry, I cannot").ask("प्रश्न?")["status"] == "error"

@pytest.mark.parametrize("question,lang", [("शेवटची तारीख काय आहे?", "mr"), ("What is the last date?", "en")])
def test_auto_language_follows_question(question, lang):
    out = pipeline([hit()], found(quote="हा मजकूर पानावर कुठेही नाही")).ask(question)
    assert out["language"] == lang
