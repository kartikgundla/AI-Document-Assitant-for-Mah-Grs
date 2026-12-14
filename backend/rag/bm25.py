"""Small dependency-free BM25 over the chunk records, for exact-term matching.

Dense embeddings are weak on exact strings such as GR numbers, section numbers, names and
amounts; BM25 covers those. The index is built in memory from ``chunks.json`` when the
service starts (a few thousand chunks take well under a second), so there is no extra
file to keep in sync with the FAISS index.

Tokenising notes
    * Python's ``\\w`` does NOT match Devanagari vowel signs and the virama, so a plain
      ``\\w+`` would cut Marathi words into pieces. The class below adds the whole
      Devanagari block explicitly.
    * Devanagari digits are mapped to ASCII so "२०१८" and "2018" match.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

__all__ = ["tokenize", "BM25Index", "STOPWORDS"]

_TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Very frequent function words only. Kept short on purpose: BM25's idf already
# down-weights common words, this just trims postings.
STOPWORDS = frozenset(
    """आहे आहेत होते होता होती व या हे हा ही तो ती ते च ही तसेच किंवा आणि अथवा तर की म्हणून
    यांना यांचे यांची यांच्या त्यांना त्याच्या त्यांच्या करण्यात करण्यास येत येईल
    the of and to in for is are was be by on at an a as or with from that this it""".split()
)


def tokenize(text: Optional[str]) -> List[str]:
    """Lower-case tokens, Devanagari digits mapped to ASCII, stop-words removed."""
    if not text:
        return []
    text = text.translate(_DIGITS).lower()
    return [t for t in _TOKEN_RE.findall(text) if t not in STOPWORDS]


class BM25Index:
    """Okapi BM25 over ``records[i]["text"]``; position ``i`` is the link to the record."""

    def __init__(self, records: Sequence[Dict[str, Any]], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.records = records
        self.k1, self.b = k1, b
        self._gr_ids = [r.get("gr_id") for r in records]
        self._postings: Dict[str, List[Tuple[int, int]]] = {}
        self._doc_len: List[int] = []
        for i, rec in enumerate(records):
            toks = tokenize(rec.get("text"))
            self._doc_len.append(len(toks))
            for term, tf in Counter(toks).items():
                self._postings.setdefault(term, []).append((i, tf))
        n = len(records)
        self._avgdl = (sum(self._doc_len) / n) if n else 0.0
        self._idf = {t: math.log(1.0 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self._postings.items()}

    @property
    def size(self) -> int:
        return len(self.records)

    def search(self, query: str, top_k: int = 20, *, gr_id: Optional[str] = None) -> List[Tuple[int, float]]:
        """Return ``[(record_position, score), ...]`` best first; only chunks sharing a term appear."""
        terms = tokenize(query)
        if not terms or not self.size:
            return []
        scores: Dict[int, float] = {}
        for term in set(terms):
            idf = self._idf.get(term)
            if idf is None:
                continue
            for i, tf in self._postings[term]:
                if gr_id is not None and self._gr_ids[i] != gr_id:
                    continue
                norm = 1.0 - self.b + self.b * (self._doc_len[i] / self._avgdl if self._avgdl else 1.0)
                scores[i] = scores.get(i, 0.0) + idf * (tf * (self.k1 + 1.0)) / (tf + self.k1 * norm)
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        return ranked[:top_k]