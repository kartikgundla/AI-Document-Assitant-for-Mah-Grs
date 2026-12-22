# """GET /search : find GRs by what is written INSIDE them (Gemini is used only to translate, when asked)."""

# from fastapi import APIRouter, Query, Request

# from rag.query import make_expander

# router = APIRouter()


# def _expander(state):
#     """One translator per LLM, so repeated queries come from its cache."""
#     llm = getattr(state, "llm", None)
#     if llm is None:  # no GEMINI_API_KEY: search without translation
#         return None
#     if getattr(state, "search_llm", None) is not llm:
#         state.search_llm, state.search_expander = llm, make_expander(llm)
#     return state.search_expander


# @router.get("/search")
# def search_content(
#     request: Request,
#     query: str = Query("", max_length=1000),
#     department: str = "",
#     year: str = "",
#     language: str = "",
#     limit: int = Query(100, ge=1, le=500),
#     translate: bool = False,
# ):
#     q = query.strip()
#     if not q:
#         return []
#     store = request.app.state.grs
#     retriever = request.app.state.retriever
#     index = retriever.index

#     # GRs that pass the dropdown filters
#     allowed = {str(r["gr_id"]) for r in store.search(department=department, year=year, language=language)}
#     # look at every chunk, so "Show more" can reach GRs further down the list
#     pool = len(index.chunks)
#     queries = [q]
#     expand = _expander(request.app.state) if translate else None
#     if expand:
#         queries += expand(q)  # Marathi -> English or English -> Marathi; [] if it fails

#     # merge the ranked lists, so a chunk found by both languages moves up
#     merged = {}
#     for text in queries:
#         for rank, hit in enumerate(index.search(text, retriever.embedder, k=pool * 2, pool=pool)):
#             entry = merged.setdefault(hit["chunk"]["chunk_id"], {"chunk": hit["chunk"], "score": 0.0})
#             entry["score"] += 1.0 / (60 + rank)
#     hits = sorted(merged.values(), key=lambda h: -h["score"])

#     results, seen = [], set()
#     for hit in hits:  # best first, so the first chunk of a GR is its best one
#         chunk = hit["chunk"]
#         gr_id = str(chunk["gr_id"])
#         if gr_id in seen or gr_id not in allowed:
#             continue
#         seen.add(gr_id)
#         results.append({**store.get(gr_id), "match_page": chunk["page"], "snippet": chunk["text"][:220]})
#         if len(results) == limit:
#             break
#     return results
###########################################
# """GET /search : find GRs by what is written INSIDE them (Gemini is used only to translate, when asked)."""

# from fastapi import APIRouter, Query, Request

# from rag.query import make_expander

# router = APIRouter()


# def _expander(state):
#     """One translator per LLM, so repeated queries come from its cache."""
#     llm = getattr(state, "llm", None)
#     if llm is None:  # no GEMINI_API_KEY: search without translation
#         return None
#     if getattr(state, "search_llm", None) is not llm:
#         state.search_llm, state.search_expander = llm, make_expander(llm)
#     return state.search_expander


# @router.get("/search")
# def search_content(
#     request: Request,
#     query: str = Query("", max_length=1000),
#     department: str = "",
#     year: str = "",
#     language: str = "",
#     translate: bool = False,
# ):
#     q = query.strip()
#     if not q:
#         return []
#     store = request.app.state.grs
#     retriever = request.app.state.retriever
#     index = retriever.index

#     # GRs that pass the dropdown filters
#     allowed = {str(r["gr_id"]) for r in store.search(department=department, year=year, language=language)}
#     # look at every chunk, so "Show more" can reach GRs further down the list
#     pool = len(index.chunks)
#     queries = [q]
#     expand = _expander(request.app.state) if translate else None
#     if expand:
#         queries += expand(q)  # Marathi -> English or English -> Marathi; [] if it fails

#     # merge the ranked lists, so a chunk found by both languages moves up
#     merged = {}
#     for text in queries:
#         for rank, hit in enumerate(index.search(text, retriever.embedder, k=pool * 2, pool=pool)):
#             entry = merged.setdefault(hit["chunk"]["chunk_id"], {"chunk": hit["chunk"], "score": 0.0})
#             entry["score"] += 1.0 / (60 + rank)
#     hits = sorted(merged.values(), key=lambda h: -h["score"])

#     results, seen = [], set()
#     for hit in hits:  # best first, so the first chunk of a GR is its best one
#         chunk = hit["chunk"]
#         gr_id = str(chunk["gr_id"])
#         if gr_id in seen or gr_id not in allowed:
#             continue
#         seen.add(gr_id)
#         results.append({**store.get(gr_id), "match_page": chunk["page"], "snippet": chunk["text"][:220]})
#     return results


"""GET /search : find GRs by what is written INSIDE them (Gemini is used only to translate, when asked)."""

import os

from fastapi import APIRouter, Query, Request

from ingestion.normalise import fold_for_match
from rag.query import make_expander

router = APIRouter()

# lowest cosine score for "Related by meaning". A starting guess: tune it on real queries.
MIN_SCORE = float(os.getenv("GR_SEARCH_MIN_SCORE", "0.83"))
MAX_RELATED = 5

_STOPWORDS = {"a", "an", "and", "for", "in", "of", "on", "the", "to", "about"}


def _words(text):
    words = fold_for_match(text).split()
    return [w for w in words if w not in _STOPWORDS] or words


def _has(text, word):
    """True if a word in ``text`` starts with ``word`` (so महाराष्ट्र also finds महाराष्ट्राचे)."""
    return f" {word}" in text


def _gr_texts(state):
    """{gr_id: all its text, ready for matching}; rebuilt only when the index changes."""
    index = state.retriever.index
    if getattr(state, "search_index", None) is not index:
        texts = {}
        for c in index.chunks:
            texts.setdefault(str(c["gr_id"]), []).append(fold_for_match(c["text"]))
        state.search_index = index
        state.search_texts = {g: " " + " ".join(t) for g, t in texts.items()}
    return state.search_texts


def _expander(state):
    """One translator per LLM, so repeated queries come from its cache."""
    llm = getattr(state, "llm", None)
    if llm is None:  # no GEMINI_API_KEY: search without translation
        return None
    if getattr(state, "search_llm", None) is not llm:
        state.search_llm, state.search_expander = llm, make_expander(llm)
    return state.search_expander


@router.get("/search")
def search_content(
    request: Request,
    query: str = Query("", max_length=1000),
    department: str = "",
    year: str = "",
    language: str = "",
    translate: bool = False,
    min_score: float = MIN_SCORE,
):
    q = query.strip()
    if not q:
        return []
    store = request.app.state.grs
    retriever = request.app.state.retriever
    index = retriever.index

    # GRs that pass the dropdown filters
    allowed = {str(r["gr_id"]) for r in store.search(department=department, year=year, language=language)}
    # look at every chunk, so "Show more" can reach GRs further down the list
    pool = len(index.chunks)
    queries = [q]
    expand = _expander(request.app.state) if translate else None
    if expand:
        queries += expand(q)  # Marathi -> English or English -> Marathi; [] if it fails

    # keep only GRs that contain every word of the query (or of its translation)
    wanted = [w for w in (_words(text) for text in queries) if w]
    word_ids = allowed & {
        gr_id for gr_id, text in _gr_texts(request.app.state).items()
        if any(all(_has(text, w) for w in words) for words in wanted)
    }
    # merge the ranked lists, so a chunk found by both languages moves up
    merged, cosine = {}, {}  # cosine: best semantic score of each GR
    for text in queries:
        for rank, hit in enumerate(index.search(text, retriever.embedder, k=pool * 2, pool=pool)):
            entry = merged.setdefault(hit["chunk"]["chunk_id"], {"chunk": hit["chunk"], "score": 0.0})
            entry["score"] += 1.0 / (60 + rank)
            gr_id = str(hit["chunk"]["gr_id"])
            cosine[gr_id] = max(cosine.get(gr_id, 0.0), hit["cosine"])
    hits = sorted(merged.values(), key=lambda h: -h["score"])

    # for the snippet, remember the best chunk of each GR that shows one of the words
    shown = {}
    for hit in hits:
        chunk = hit["chunk"]
        text = " " + fold_for_match(chunk["text"])
        if any(_has(text, w) for words in wanted for w in words):
            shown.setdefault(str(chunk["gr_id"]), chunk)

    best = {}  # GR -> its best chunk, in hybrid ranking order
    for hit in hits:
        best.setdefault(str(hit["chunk"]["gr_id"]), hit["chunk"])

    def result(gr_id, match_type):
        chunk = shown.get(gr_id, best[gr_id])
        # start the snippet shortly before the first matching word
        tokens = chunk["text"].split()
        first = next((i for i, t in enumerate(tokens)
                      if any(_has(" " + fold_for_match(t), w) for words in wanted for w in words)), 0)
        return {**store.get(gr_id), "match_page": chunk["page"], "match_type": match_type,
                "score": cosine.get(gr_id), "snippet": " ".join(tokens[max(first - 5, 0):])[:220]}

    by_words = [g for g in best if g in word_ids]
    related = sorted((g for g in best if g in allowed and g not in word_ids and cosine[g] >= min_score),
                     key=lambda g: -cosine[g])[:MAX_RELATED]
    return [result(g, "words") for g in by_words] + [result(g, "meaning") for g in related]