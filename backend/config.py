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
