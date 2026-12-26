"""FastAPI app.  Run from the ``backend/`` folder::

    uvicorn main:app --reload --port 8000

Start-up loads everything once (GR register, cleaned pages, FAISS index, embedding model),
which takes a few seconds; after that every request is fast.

``load_state(app)`` is that loading step. It also runs again on POST /admin/reload, so new GRs
become searchable without restarting the server (see routes/admin.py).
"""

import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import config
from gr_store import GrStore
from rag.answer import AnswerCache, build_llm_from_config
from rag.pipeline import AnswerPipeline
from rag.retrieve import Retriever
from routes import admin, ask, grs, search, summarize
from verification.highlight import PageStore
from ingestion.subject import subject_from_page
def load_summaries() -> dict:
    """``data/summaries.json`` (a list of {gr_id, points}) as {gr_id: entry}; empty if not built yet."""
    path = Path(config.SUMMARIES_FILE)
    if not path.is_file():
        return {}
    return {str(s["gr_id"]): s for s in json.loads(path.read_text(encoding="utf-8"))}


def load_state(app: FastAPI) -> dict:
    """Load everything the API serves from disk and put it on ``app.state``.

    Everything is built into local variables FIRST and only put on ``app.state`` at the very end.
    If any step fails (a half-written file, a corrupt index) an exception is raised and the old
    data keeps serving, so a bad reload can never leave the server broken.
    """
    grs_store = GrStore.from_config()
    pages = PageStore.from_config()
    for rec in grs_store.records:          # no title in the register: read it from page 1
        if not rec.get("subject"):
            first = pages.get(rec["gr_id"], 1)
            rec["subject"] = subject_from_page(first.text) if first else ""
    summaries = load_summaries()
    llm = build_llm_from_config()  # None when GEMINI_API_KEY is not set

    old = getattr(app.state, "retriever", None)
    if old is not None:
        # Re-read the index from disk but keep the embedding model that is already in memory
        # (loading it again takes seconds and about 1 GB of RAM). Keep the translation and
        # rerank settings too, otherwise a reload would silently switch them off.
        from ingestion.build_index import Index
        retriever = Retriever(
            Index(),
            old.embedder,
            expander=old.expander,
            reranker=old.reranker,
            rerank_candidates=old.rerank_candidates,
        )
    else:
        retriever = Retriever.from_config(llm=llm)

    pipeline = AnswerPipeline(
        retriever,
        llm,
        pages,
        grs_store,
        top_k=config.TOP_K,
        min_dense_score=config.MIN_DENSE_SCORE,
        min_quote_chars=config.MIN_QUOTE_CHARS,
        allow_unverified=config.ALLOW_UNVERIFIED,
        cache=AnswerCache(config.CACHE_DIR, config.GEMINI_MODEL),
    )

    # ---- everything loaded: swap it in
    app.state.grs = grs_store
    app.state.pages = pages
    app.state.summaries = summaries
    app.state.llm = llm
    app.state.retriever = retriever
    app.state.pipeline = pipeline
    return {"grs": len(grs_store.records), "pages": len(pages)}


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.load_state = lambda: load_state(app)   # routes/admin.py calls this
    app.state.reload_lock = threading.Lock()
    app.state.ingest_lock = threading.Lock()
    app.state.ingest = admin.new_ingest_state()
    load_state(app)
    yield


app = FastAPI(title="GR Assistant API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],          # includes X-Admin-Key
)
app.include_router(ask.router)
app.include_router(grs.router)
app.include_router(summarize.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "grs": len(app.state.grs.records),
        "pages": len(app.state.pages),
        "llm_configured": app.state.llm is not None,
    }


app.include_router(grs.router)
app.include_router(search.router)                      