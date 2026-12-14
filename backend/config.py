"""Project settings: paths, model names and thresholds (never hard-code these elsewhere).

Everything here can be overridden with an environment variable, and all paths are
relative to the repository root, so nothing is machine-specific.
"""

import os
from pathlib import Path

# --- Paths ---------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent  # repository root
DATA_DIR = Path(os.getenv("GR_DATA_DIR", BASE_DIR / "data"))
PAGES_PATH = Path(os.getenv("GR_PAGES_PATH", DATA_DIR / "pages" / "pages.json"))
INDEX_DIR = Path(os.getenv("GR_INDEX_DIR", DATA_DIR / "index"))
SAMPLES_DIR = DATA_DIR / "samples"

# --- Ingestion: embeddings and chunking (Person 2) ----------------------
# Candidate model, still to be confirmed in docs/architecture.md ("Embedding model: TBD").
EMBEDDING_MODEL_NAME = os.getenv("GR_EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
EMBED_BATCH_SIZE = int(os.getenv("GR_EMBED_BATCH_SIZE", "32"))

# Chunk sizes are in tokens as counted by ingestion.chunk.ChunkConfig.token_counter.
CHUNK_MIN_TOKENS = int(os.getenv("GR_CHUNK_MIN_TOKENS", "250"))
CHUNK_TARGET_TOKENS = int(os.getenv("GR_CHUNK_TARGET_TOKENS", "350"))
CHUNK_MAX_TOKENS = int(os.getenv("GR_CHUNK_MAX_TOKENS", "450"))
CHUNK_OVERLAP_TOKENS = int(os.getenv("GR_CHUNK_OVERLAP_TOKENS", "50"))


# --- Add to the end of backend/config.py ------------------------------------------------
# Retrieval (rag/retrieve.py, rag/rerank.py)
RETRIEVE_CANDIDATES = int(os.getenv("GR_RETRIEVE_CANDIDATES", "30"))  # per list (dense and BM25) before fusion
RRF_K = int(os.getenv("GR_RRF_K", "60"))
# Optional multilingual cross-encoder, e.g. "BAAI/bge-reranker-v2-m3". Unset = no reranking.
RERANK_MODEL = os.getenv("GR_RERANK_MODEL") or None

# --- Add to backend/requirements.txt ----------------------------------------------------
# pymupdf
# pytesseract
# Pillow
# (faiss-cpu, numpy, sentence-transformers, pytest are already in Mahi's list)