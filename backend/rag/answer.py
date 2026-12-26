"""Call Gemini and parse its JSON reply (``docs/data-format.md`` section 5).

* ``GeminiLLM``       thin wrapper around the ``google-genai`` SDK (imported only when used).
* ``parse_llm_json``  strict parser: anything that is not the agreed JSON raises
                      ``AnswerFormatError``.
* ``generate_answer`` prompt -> LLM -> parse, retrying once on a malformed reply.
* ``AnswerCache``     stores parsed answers on disk so the same question + excerpts never
                      costs a second Gemini call (free-tier quota).

Anything with ``generate(system, prompt) -> str`` can stand in for ``GeminiLLM``
(the tests use a scripted fake).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Protocol, Sequence

from rag.prompts import SYSTEM_PROMPT, build_prompt

__all__ = [
    "LLM", "LLMError", "AnswerFormatError", "LLMAnswer", "GeminiLLM", "RetryingLLM", "AnswerCache",
    "parse_llm_json", "extract_json_object", "generate_answer", "build_llm_from_config",
]


class LLMError(RuntimeError):
    """The model service could not be reached or returned nothing."""


class AnswerFormatError(ValueError):
    """The model replied, but not with the agreed JSON."""


class LLM(Protocol):
    def generate(self, system: str, prompt: str) -> str: ...


@dataclass(frozen=True)
class LLMAnswer:
    found: bool
    answer: Optional[str] = None
    gr_id: Optional[str] = None
    page: Optional[int] = None
    quote: Optional[str] = None


class GeminiLLM:
    """Gemini through the ``google-genai`` package (``pip install google-genai``)."""

    def __init__(self, api_key: str, model: str, *, temperature: float = 0.0) -> None:
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        self.api_key, self.model, self.temperature = api_key, model, temperature
        self._client: Any = None

    def generate(self, system: str, prompt: str) -> str:
        try:
            from google import genai
            from google.genai import types

            if self._client is None:
                self._client = genai.Client(api_key=self.api_key)
            resp = self._client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=self.temperature,
                    response_mime_type="application/json",
                ),
            )
        except ImportError as exc:
            raise LLMError("google-genai is not installed; run: pip install google-genai") from exc
        except Exception as exc:  # network, quota, bad key, safety block ...
            raise LLMError(f"Gemini request failed: {exc}") from exc
        text = getattr(resp, "text", None)
        if not text:
            raise LLMError("Gemini returned an empty reply")
        return text

class RetryingLLM:
    """Wraps an LLM and waits + retries when the free tier says "too many requests" (429) or
    "high demand" (503). Any other error is raised at once."""

    _TRANSIENT = ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE")

    def __init__(self, inner: LLM, *, attempts: int = 4, base_wait: float = 20.0, max_wait: float = 90.0, sleep=time.sleep) -> None:
        self.inner, self.attempts, self.base_wait, self.max_wait, self._sleep = inner, attempts, base_wait, max_wait, sleep

    def generate(self, system: str, prompt: str) -> str:
        for attempt in range(1, self.attempts + 1):
            try:
                return self.inner.generate(system, prompt)
            except LLMError as exc:
                msg = str(exc)
                if attempt == self.attempts or not any(code in msg for code in self._TRANSIENT):
                    raise
                m = re.search(r"retry in ([\d.]+)s", msg)
                wait = float(m.group(1)) + 1.0 if m else self.base_wait * attempt
                self._sleep(min(wait, self.max_wait))
        raise LLMError("unreachable")  # pragma: no cover
        
def build_llm_from_config() -> Optional[LLM]:
    """``GeminiLLM`` if an API key is configured, else ``None`` (the API then reports the problem)."""
    import config

    if not config.GEMINI_API_KEY:
        return None
    return RetryingLLM(GeminiLLM(config.GEMINI_API_KEY, config.GEMINI_MODEL))


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def extract_json_object(text: str) -> Dict[str, Any]:
    """Parse the first JSON object in ``text`` (tolerates a markdown fence around it)."""
    if not isinstance(text, str) or not text.strip():
        raise AnswerFormatError("empty reply")
    body = _FENCE_RE.sub("", text.strip())
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end <= start:
        raise AnswerFormatError("reply contains no JSON object")
    try:
        obj = json.loads(body[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AnswerFormatError(f"reply is not valid JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise AnswerFormatError("reply JSON is not an object")
    return obj


def parse_llm_json(text: str) -> LLMAnswer:
    """Strictly validate the reply against ``{"found": ..., "answer", "gr_id", "page", "quote"}``."""
    obj = extract_json_object(text)
    found = obj.get("found")
    if not isinstance(found, bool):
        raise AnswerFormatError('"found" must be true or false')
    if not found:
        reply = obj.get("reply")        # only set for greetings (prompts.py, rule 9)
        return LLMAnswer(found=False, answer=reply.strip() if isinstance(reply, str) and reply.strip() else None)

    answer, quote = obj.get("answer"), obj.get("quote")
    if not isinstance(answer, str) or not answer.strip():
        raise AnswerFormatError('"answer" must be a non-empty string')
    if not isinstance(quote, str) or not quote.strip():
        raise AnswerFormatError('"quote" must be a non-empty string')
    gr_id = obj.get("gr_id")
    if isinstance(gr_id, int) and not isinstance(gr_id, bool):
        gr_id = str(gr_id)
    if not isinstance(gr_id, str) or not gr_id.strip():
        raise AnswerFormatError('"gr_id" must be a string')
    page = obj.get("page")
    if isinstance(page, str) and page.strip().isdigit():
        page = int(page)
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise AnswerFormatError('"page" must be a positive integer')
    return LLMAnswer(True, answer.strip(), gr_id.strip(), page, quote.strip())


class AnswerCache:
    """One small JSON file per (model, prompt) under ``cache_dir``. Only parsed answers are stored."""

    def __init__(self, cache_dir: Path, model: str = "") -> None:
        self.dir = Path(cache_dir)
        self.model = model

    def _path(self, system: str, prompt: str) -> Path:
        key = hashlib.sha256("\x00".join((self.model, system, prompt)).encode("utf-8")).hexdigest()
        return self.dir / f"{key}.json"

    def get(self, system: str, prompt: str) -> Optional[LLMAnswer]:
        path = self._path(system, prompt)
        try:
            return LLMAnswer(**json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return None

    def put(self, system: str, prompt: str, answer: LLMAnswer) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            path = self._path(system, prompt)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(asdict(answer), ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass  # a cache that cannot be written must never break an answer


def generate_answer(
    question: str,
    chunks: Sequence[Dict[str, Any]],
    llm: LLM,
    *,
    language: str = "auto",
    retries: int = 1,
    cache: Optional[AnswerCache] = None,
) -> LLMAnswer:
    """Ask the model; retry ``retries`` times if the reply is malformed (spec: retry once)."""
    prompt = build_prompt(question, chunks, language)
    if cache is not None:
        hit = cache.get(SYSTEM_PROMPT, prompt)
        if hit is not None:
            return hit
    last: Optional[AnswerFormatError] = None
    for _ in range(retries + 1):
        raw = llm.generate(SYSTEM_PROMPT, prompt)  # LLMError propagates
        try:
            answer = parse_llm_json(raw)
        except AnswerFormatError as exc:
            last = exc
            continue
        if cache is not None:
            cache.put(SYSTEM_PROMPT, prompt, answer)
        return answer
    raise AnswerFormatError(f"model reply was malformed after {retries + 1} attempts: {last}")