"""Question -> verified answer (the query pipeline in docs/architecture.md).

    retrieve -> evidence gate -> Gemini -> check the quote on the page -> highlight boxes

Rules enforced here (docs/architecture.md, "Key rules"):
    1. the LLM sees only retrieved text;
    2. every chunk keeps its gr_id and page;
    3. a citation is returned as verified only if its quote is found on the cited page;
    4. weak or missing evidence gives "not_found".

``AnswerPipeline.ask`` returns exactly the ``POST /ask`` response of docs/data-format.md.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from rag.answer import AnswerCache, AnswerFormatError, LLM, LLMAnswer, LLMError, generate_answer
from verification.cite import find_quote
from verification.confidence import enough_evidence
from verification.highlight import PageStore, line_boxes

__all__ = ["AnswerPipeline", "detect_language", "MAX_QUESTION_CHARS"]

log = logging.getLogger(__name__)
MAX_QUESTION_CHARS = 1000
_LANGS = {"auto", "mr", "en"}


def detect_language(text: str) -> str:
    """``"mr"`` if more than 30% of the letters are Devanagari, else ``"en"``."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    deva = sum(1 for c in letters if "\u0900" <= c <= "\u097f")
    return "mr" if deva / len(letters) > 0.3 else "en"


def _error(message: str) -> Dict[str, Any]:
    return {"status": "error", "message": message}


def _not_found() -> Dict[str, Any]:
    return {"status": "not_found", "answer": None, "citations": []}


class AnswerPipeline:
    def __init__(
        self,
        retriever: Any,
        llm: Optional[LLM],
        pages: PageStore,
        grs: Any = None,
        *,
        top_k: int = 5,
        min_dense_score: float = 0.0,
        min_quote_chars: int = 8,
        allow_unverified: bool = False,
        cache: Optional[AnswerCache] = None,
    ) -> None:
        self.retriever, self.llm, self.pages, self.grs = retriever, llm, pages, grs
        self.top_k = top_k
        self.min_dense_score = min_dense_score
        self.min_quote_chars = min_quote_chars
        self.allow_unverified = allow_unverified
        self.cache = cache

    # ------------------------------------------------------------------ public
    def ask(self, question: str, gr_id: Optional[str] = None, language: str = "auto") -> Dict[str, Any]:
        return self.ask_with_reason(question, gr_id, language)[0]

    def ask_with_reason(self, question: str, gr_id: Optional[str] = None, language: str = "auto") -> Tuple[Dict[str, Any], str]:
        """Like ``ask`` but also returns a short machine-readable reason (used by evaluation/logs):
        ``ok``, ``no_hits``, ``weak_evidence``, ``llm_not_found``, ``quote_not_on_page``,
        or an ``error_*`` code."""
        if not isinstance(question, str) or not question.strip():
            return _error("Please enter a question."), "error_empty_question"
        if len(question) > MAX_QUESTION_CHARS:
            return _error(f"The question is too long (maximum {MAX_QUESTION_CHARS} characters)."), "error_long_question"
        if language not in _LANGS:
            language = "auto"
        if language == "auto":        # reply in the language of the question, not of the GR text
            language = detect_language(question)
        if gr_id and self.grs is not None and gr_id not in self.grs:
            return _error("Selected GR could not be found."), "error_unknown_gr"
        if self.llm is None:
            return _error("The answer service is not configured (GEMINI_API_KEY is missing)."), "error_no_llm"

        try:
            hits = self.retriever.retrieve(question, self.top_k, gr_id=gr_id or None)
        except Exception:  # model/index problems must not leak a stack trace to the user
            log.exception("retrieval failed")
            return _error("Search failed. Please try again."), "error_retrieval"
        if not hits:
            return {**_not_found(), "language": language}, "no_hits"
        if not enough_evidence(hits, self.min_dense_score):
            return {**_not_found(), "language": language}, "weak_evidence"

        try:
            answer = generate_answer(question, hits, self.llm, language=language, cache=self.cache)
        except LLMError:
            log.exception("LLM call failed")
            return _error("The answer service is unavailable right now. Please try again."), "error_llm"
        except AnswerFormatError:
            log.exception("LLM reply was malformed")
            return _error("The answer could not be produced in a valid form. Please try again."), "error_format"
        if not answer.found and answer.answer:     # greeting or thanks: nothing to cite
            return {"status": "ok", "answer": answer.answer, "language": detect_language(answer.answer),
                    "citations": []}, "small_talk"
        if not answer.found:
            return {**_not_found(), "language": language}, "llm_not_found"

        citation = self._cite(answer, hits)
        if citation is None:
            if not self.allow_unverified:
                return {**_not_found(), "language": language}, "quote_not_on_page"
            citation = {
                "gr_id": answer.gr_id, "gr_number": self._gr_number(answer.gr_id), "page": answer.page,
                "quote": answer.quote, "verified": False, "highlight": [],
            }
        return {
            "status": "ok",
            "answer": answer.answer,
            "language": detect_language(answer.answer or ""),
            "citations": [citation],
        }, "ok"

    # ----------------------------------------------------------------- helpers
    def _gr_number(self, gr_id: Optional[str]) -> Optional[str]:
        return self.grs.gr_number(gr_id) if (self.grs is not None and gr_id) else None

    def _cite(self, answer: LLMAnswer, hits: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Find the quote on the cited page (or, failing that, on another retrieved page).

        Only pages that were shown to the model are considered, so a made-up page number can
        never produce a citation. If the quote is found on a different retrieved page than the
        one the model named, the citation points to the page where it really is."""
        keys: List[Tuple[str, int]] = []
        for h in hits:
            key = (str(h["gr_id"]), int(h["page"]))
            if key not in keys:
                keys.append(key)
        cited = (str(answer.gr_id), int(answer.page or 0))
        if cited in keys:
            keys.remove(cited)
            keys.insert(0, cited)

        for gr_id, page_no in keys:
            page = self.pages.get(gr_id, page_no)
            if page is None:
                continue
            span = find_quote(answer.quote or "", page.text, min_chars=self.min_quote_chars)
            if span is None:
                continue
            start, end = span
            return {
                "gr_id": gr_id,
                "gr_number": self._gr_number(gr_id),
                "page": page_no,
                "quote": " ".join(page.text[start:end].split()),
                "verified": True,
                "highlight": line_boxes(page.spans, start, end),
            }
        return None