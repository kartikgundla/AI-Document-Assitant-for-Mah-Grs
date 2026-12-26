"""Cross-language help for search.

The GRs are mostly Marathi, but people also ask in English. The embedding model handles both
languages, but BM25 (keyword search) cannot match English words against Marathi text. This module
asks Gemini for a translation of the question; the retriever then searches with BOTH versions.

Costs one extra Gemini call per new question (results are remembered in memory), so it is off by
default (config.QUERY_TRANSLATE). Turn it on only if evaluation shows it helps.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable, Dict, List

__all__ = ["is_marathi", "make_expander"]

_SYSTEM = (
    "You prepare search keywords for Maharashtra Government Resolutions, written in Marathi and English. "
    'Reply with JSON only: {"english": "...", "marathi": "..."}. In each, give only the important words '
    "of the query in that language, without question words or filler, using the wording a Government "
    "Resolution would use. Keep numbers, dates and GR numbers as written. For a greeting or small talk, "
    "use empty strings. Do not answer the question."
)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def is_marathi(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    return sum("\u0900" <= c <= "\u097f" for c in letters) / len(letters) > 0.3


def make_expander(llm: Any, *, max_cache: int = 500) -> Callable[[str], List[str]]:
    """``expand(question) -> [translated question]`` (``[]`` if translation fails: search still works)."""
    cache: Dict[str, List[str]] = {}

    def expand(question: str) -> List[str]:
        key = question.strip()
        if key in cache:
            return cache[key]
        result: List[str] = []
        try:
            raw = llm.generate(_SYSTEM, f"Query:\n{key}")
            obj = json.loads(_FENCE.sub("", raw.strip()))
            for name in ("marathi", "english", "query"):
                text = obj.get(name)
                if isinstance(text, str) and text.strip() and text.strip() != key:
                    result.append(text.strip())
        except Exception:  # translation is a bonus; never break retrieval because of it
            result = []
        if len(cache) >= max_cache:
            cache.pop(next(iter(cache)))
        cache[key] = result
        return result

    return expand