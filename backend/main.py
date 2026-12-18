"""FastAPI app.  Run from the ``backend/`` folder::

    uvicorn main:app --reload --port 8000

Start-up loads everything once (GR register, cleaned pages, FAISS index, embedding model),
which takes a few seconds; after that every request is fast.
"""

import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import config
from gr_store import GrStore
from rag.answer import AnswerCache, build_llm_from_config
from rag.pipeline import AnswerPipeline
from rag.retrieve import Retriever
from routes import ask, grs, summarize
from verification.highlight import PageStore


def load_summaries() -> dict:
    """``data/summaries.json`` (a list of {gr_id, points}) as {gr_id: entry}; empty if not built yet."""
    path = Path(config.SUMMARIES_FILE)
    if not path.is_file():
        return {}
    return {str(s["gr_id"]): s for s in json.loads(path.read_text(encoding="utf-8"))}


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.grs = GrStore.from_config()
    app.state.pages = PageStore.from_config()
    app.state.summaries = load_summaries()
    app.state.llm = build_llm_from_config()  # None when GEMINI_API_KEY is not set
    app.state.pipeline = AnswerPipeline(
        Retriever.from_config(llm=app.state.llm),   
        app.state.llm,
        app.state.pages,
        app.state.grs,
        top_k=config.TOP_K,
        min_dense_score=config.MIN_DENSE_SCORE,
        min_quote_chars=config.MIN_QUOTE_CHARS,
        allow_unverified=config.ALLOW_UNVERIFIED,
        cache=AnswerCache(config.CACHE_DIR, config.GEMINI_MODEL),
    )
    yield


app = FastAPI(title="GR Assistant API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(ask.router)
app.include_router(grs.router)
app.include_router(summarize.router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "grs": len(app.state.grs.records),
        "pages": len(app.state.pages),
        "llm_configured": app.state.llm is not None,
    }