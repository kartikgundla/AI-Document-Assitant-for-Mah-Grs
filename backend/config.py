"""Shared paths and settings. Everything reads paths from here - never hard-code them."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---- data folders -------------------------------------------------------
DATA_DIR = ROOT / "data"
PDF_DIR = DATA_DIR / "pdfs"
PAGES_DIR = DATA_DIR / "pages"
INDEX_DIR = DATA_DIR / "index"

REGISTER_FILE = DATA_DIR / "gr_register.json"       # GR metadata (Onkar)
RAW_PAGES_DIR = PAGES_DIR / "raw"                    # one JSON per GR, as delivered by Onkar
PAGES_FILE = PAGES_DIR / "pages.json"                # one record per page
WORDS_FILE = PAGES_DIR / "words.json"                # word boxes: {gr_id: {page: [words]}}
CLEAN_PAGES_FILE = PAGES_DIR / "pages_clean.json"    # cleaned + normalised text (for debugging)
SUMMARIES_FILE = DATA_DIR / "summaries.json"

# ---- index files (see docs/data-format.md) ------------------------------
FAISS_FILE = INDEX_DIR / "faiss.index"               # the embeddings live here
EMBEDDINGS_FILE = INDEX_DIR / "embeddings.npy"       # backup copy of the same vectors
CHUNKS_FILE = INDEX_DIR / "chunks.jsonl"             # row i here == vector i in faiss.index
BM25_FILE = INDEX_DIR / "bm25.pkl"
INDEX_META_FILE = INDEX_DIR / "index_meta.json"

# ---- embedding ----------------------------------------------------------
EMBED_MODEL = "intfloat/multilingual-e5-base"        # 768 dimensions
EMBED_BATCH_SIZE = 16

# ---- cleaning / chunking ------------------------------------------------
MIN_WORD_CONF = 30           # OCR words below this confidence are dropped
LATIN_JUNK_CONF = 60         # short Latin-only words on Marathi pages below this are dropped
LOW_PAGE_CONF = 60           # pages below this average OCR confidence are flagged
CHUNK_TARGET_CHARS = 500
CHUNK_MAX_CHARS = 700
CHUNK_OVERLAP_WORDS = 8
CHUNK_MAX_TOKENS = 400       # hard cap; e5 reads 512, the rest is for the subject/section prefix




# ---- answering / API (rag/, verification/, routes/) ---------------------
import os

try:                                    # optional: read GEMINI_API_KEY etc. from <repo>/.env
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

CACHE_DIR = DATA_DIR / "cache"          # cached Gemini answers (saves free-tier quota)
TOP_K = int(os.getenv("GR_TOP_K", "8"))
QUERY_TRANSLATE = os.getenv("GR_QUERY_TRANSLATE", "1").lower() in {"1", "true", "yes"}                    # chunks sent to Gemini
# Questions whose best chunk has a cosine score below this skip Gemini and return "not found".
# 0.0 = off. Set it from:  python evaluation/run_eval.py --calibrate
MIN_DENSE_SCORE = float(os.getenv("GR_MIN_DENSE_SCORE", "0.0"))
MIN_QUOTE_CHARS = int(os.getenv("GR_MIN_QUOTE_CHARS", "8"))  # shorter quotes are never "verified"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")  # check current free-tier names in AI Studio
ALLOW_UNVERIFIED = os.getenv("GR_ALLOW_UNVERIFIED", "").lower() in {"1", "true", "yes"}  # debug only
CORS_ORIGINS = [o.strip() for o in os.getenv("GR_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]




# ---- retrieval options (rag/retrieve.py) - both OFF until evaluation shows they help -----------
QUERY_TRANSLATE = os.getenv("GR_QUERY_TRANSLATE", "").lower() in {"1", "true", "yes"}  # extra Gemini call per question
USE_RERANK = os.getenv("GR_USE_RERANK", "").lower() in {"1", "true", "yes"}            # cross-encoder, slower
RERANK_MODEL = os.getenv("GR_RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
RERANK_CANDIDATES = int(os.getenv("GR_RERANK_CANDIDATES", "20"))    
ADMIN_KEY = os.getenv("GR_ADMIN_KEY", "")   # secret for POST /admin/reload and /ingest; empty = those routes are off
CORS_ORIGINS = [o.strip() for o in os.getenv("GR_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]


HF_DATASET = os.getenv("GR_HF_DATASET", "Onkar1809/maharashtra-gr-dataset")
HF_TOKEN = os.getenv("HF_TOKEN", "")      # only needed if the dataset is private