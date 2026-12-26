"""Word-start matching, so प्रवेश also finds प्रवेशाच्या. Rare words count for more than common ones."""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Any, Dict, List, Sequence

from ingestion.normalise import fold_for_match

def concepts(text: str) -> List[List[str]]:
    """The distinct words of a query. No word lists: meaning and translation come from the models."""
    return [[w] for w in dict.fromkeys(fold_for_match(text).split())]


def has(folded_text: str, alternatives: Sequence[str]) -> bool:
    """``folded_text`` must start with a space. Matches the start of words only."""
    return any(f" {a}" in folded_text for a in alternatives)


@lru_cache(maxsize=200_000)
def _folded(text: str) -> str:
    """Each chunk is prepared once, then reused by later queries."""
    return " " + fold_for_match(text)


def keyword_ranking(chunks: Sequence[Dict[str, Any]], ideas: List[List[str]], k: int) -> List[Dict[str, Any]]:
    """Chunks holding the most (and rarest) ideas, best first."""
    if not ideas:
        return []
    texts = [_folded(c["text"]) for c in chunks]
    found = [[has(t, alts) for alts in ideas] for t in texts]
    weight = [math.log(1 + len(chunks) / (1 + sum(f[j] for f in found))) for j in range(len(ideas))]
    scores = [sum(w for w, hit in zip(weight, f) if hit) for f in found]
    order = sorted((i for i, s in enumerate(scores) if s > 0), key=lambda i: -scores[i])
    return [chunks[i] for i in order[:k]]