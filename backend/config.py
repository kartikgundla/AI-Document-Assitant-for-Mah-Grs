"""Project settings: paths, model names and thresholds (never hard-code these elsewhere).

Everything here can be overridden with an environment variable (or a ``.env`` file in the
repository root, see ``.env.example``). All paths are relative to the repository root,
so nothing is machine-specific.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # repository root

try:  # optional: read GEMINI_API_KEY etc. from <repo>/.env
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # python-dotenv not installed: real environment variables still work
    pass

# --- Paths ---------------------------------------------------------------
DATA_DIR = Path(os.getenv("GR_DATA_DIR", BASE_DIR / "data"))
PDF_DIR = DATA_DIR / "pdfs"
PAGES_PATH = Path(os.getenv("GR_PAGES_PATH", DATA_DIR / "pages" / "pages.json"))
REGISTER_PATH = DATA_DIR / "gr_register.json"
INDEX_DIR = Path(os.getenv("GR_INDEX_DIR", DATA_DIR / "index"))
CACHE_DIR = DATA_DIR / "cache"            # cached Gemini answers (free-tier quota)
SUMMARIES_DIR = DATA_DIR / "summaries"    # page-linked summaries, one file per GR
SAMPLES_DIR = DATA_DIR / "samples"

# --- Ingestion: embeddings and chunking ------------------------------------
EMBEDDING_MODEL_NAME = os.getenv("GR_EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
EMBED_BATCH_SIZE = int(os.getenv("GR_EMBED_BATCH_SIZE", "32"))

# Chunk sizes are in tokens as counted by ingestion.chunk.ChunkConfig.token_counter.
CHUNK_MIN_TOKENS = int(os.getenv("GR_CHUNK_MIN_TOKENS", "250"))
CHUNK_TARGET_TOKENS = int(os.getenv("GR_CHUNK_TARGET_TOKENS", "350"))
CHUNK_MAX_TOKENS = int(os.getenv("GR_CHUNK_MAX_TOKENS", "450"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("GR_CHUNK_OVERLAP_TOKENS", "50"))

# --- Retrieval (rag/retrieve.py, rag/rerank.py) ------------------------------
RETRIEVE_CANDIDATES = int(os.getenv("GR_RETRIEVE_CANDIDATES", "30"))  # per list, before fusion
RRF_K = int(os.getenv("GR_RRF_K", "60"))
RERANK_MODEL = os.getenv("GR_RERANK_MODEL") or None  # e.g. "BAAI/bge-reranker-v2-m3"; unset = off
TOP_K = int(os.getenv("GR_TOP_K", "5"))               # chunks sent to the LLM
# Questions whose best chunk has a cosine score below this skip the LLM and return "not found".
# 0.0 = off. Set it from the numbers printed by:  python evaluation/run_eval.py --calibrate
MIN_DENSE_SCORE = float(os.getenv("GR_MIN_DENSE_SCORE", "0.0"))

# --- Answering (rag/answer.py, verification/) ---------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# Check the current free-tier model names in Google AI Studio and change this if needed.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MIN_QUOTE_CHARS = int(os.getenv("GR_MIN_QUOTE_CHARS", "8"))  # shorter quotes are never "verified"
# Debug only: show answers whose quote could not be found on the page (verified=false).
ALLOW_UNVERIFIED = os.getenv("GR_ALLOW_UNVERIFIED", "").lower() in {"1", "true", "yes"}

# --- API --------------------------------------------------------------------
CORS_ORIGINS = [o.strip() for o in os.getenv("GR_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]