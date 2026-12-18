"""Rebuild the whole index from ALL raw pages, embedding only chunks not embedded before.

Run from backend/:  python -m ingestion.build_all [--embedder hash]
Or from code:       build_all() -> stats dict (raises on failure)

Nothing live is touched until the new index has been written to data/index_tmp/ and validated.
Embeddings are cached in data/embed_cache/ and saved batch by batch, so an interrupted run
does not lose the work already done.
"""
import argparse
import hashlib
import json
import os
import pickle
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import config
from ingestion.bm25 import BM25
from ingestion.build_index import Index, load_register, passage_text
from ingestion.chunk import chunk_pages
from ingestion.clean import clean_pages
from ingestion.embed import E5Embedder, get_embedder
from ingestion.load_pages import merge_raw_pages, write_page_store
from ingestion.summarise import summarise_all


class LazyE5:
    """Same as E5Embedder, but loads the model only if something has to be embedded.
    Chunking needs just the tokenizer, so a fully cached run stays fast and light on RAM."""

    def __init__(self, model_name=config.EMBED_MODEL):
        self.name = model_name
        self._tokenizer = self._model = None

    def count_tokens(self, text):
        if self._tokenizer is None:
            from transformers import AutoTokenizer
            self._tokenizer = AutoTokenizer.from_pretrained(self.name)
        return len(self._tokenizer.tokenize(text))

    def encode_passages(self, texts):
        if self._model is None:
            self._model = E5Embedder(self.name)
        return self._model.encode_passages(texts)


# ---------------------------------------------------------------- embedding cache
def _cache_key(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\0{text}".encode("utf-8")).hexdigest()


def _read_vector(path: Path):
    try:
        vec = np.load(path)
    except (OSError, ValueError, EOFError):          # missing or damaged: embed it again
        return None
    return vec if vec.ndim == 1 and vec.size else None


def _write_vector(path: Path, vec) -> None:
    tmp = path.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        np.save(f, vec)
    os.replace(tmp, path)


def _embed_with_cache(texts: list, embedder, cache_dir: Path):
    """-> (vectors in the order of texts, number of texts sent to the model)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    keys = [_cache_key(embedder.name, t) for t in texts]
    vectors, missing = {}, {}
    for key, text in zip(keys, texts):
        vec = _read_vector(cache_dir / f"{key}.npy")
        if vec is None:
            missing[key] = text                      # identical texts are embedded once
        else:
            vectors[key] = vec

    todo = list(missing.items())
    size = config.EMBED_BATCH_SIZE
    for start in range(0, len(todo), size):
        batch = todo[start:start + size]
        out = np.asarray(embedder.encode_passages([t for _, t in batch]), dtype="float32")
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        out = out / np.where(norms == 0, 1, norms)
        for (key, _), vec in zip(batch, out):
            _write_vector(cache_dir / f"{key}.npy", vec)
            vectors[key] = vec
        print(f"  embedded {start + len(batch)}/{len(todo)}")

    return np.stack([vectors[k] for k in keys]).astype("float32"), len(todo)


# ---------------------------------------------------------------- write and check
def _write_index(out_dir: Path, chunks: list, vecs, meta: dict) -> None:
    import faiss
    out_dir.mkdir(parents=True)
    with open(out_dir / config.CHUNKS_FILE.name, "w", encoding="utf-8") as f:
        for c in chunks:                             # line i  <->  vector row i
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    np.save(out_dir / config.EMBEDDINGS_FILE.name, vecs)
    index = faiss.IndexFlatIP(vecs.shape[1])
    index.add(vecs)
    faiss.write_index(index, str(out_dir / config.FAISS_FILE.name))
    with open(out_dir / config.BM25_FILE.name, "wb") as f:
        pickle.dump(BM25([c["text"] for c in chunks]), f)
    (out_dir / config.INDEX_META_FILE.name).write_text(json.dumps(meta, indent=1), encoding="utf-8")


def _validate(index_dir: Path, pages: list, count_tokens) -> None:
    """Read the new index back from disk and check it. Raises ValueError."""
    def check(ok, message):
        if not ok:
            raise ValueError(f"New index failed validation: {message}")

    idx = Index(index_dir)
    n = len(idx.chunks)
    check(n > 0, "no chunks")
    check(idx.faiss is not None, "faiss.index is missing")
    check(n == len(idx.vecs) == idx.faiss.ntotal == len(idx.bm25.tf) == idx.meta["n_chunks"],
          f"counts differ: chunks={n} vectors={len(idx.vecs)} faiss={idx.faiss.ntotal}")
    check(idx.vecs.shape[1] == idx.faiss.d == idx.meta["dim"], "vector dimension differs from meta")
    check(bool(np.isfinite(idx.vecs).all()), "vectors contain NaN or infinity")
    check(len({c["chunk_id"] for c in idx.chunks}) == n, "duplicate chunk_id")

    page_text = {(p["gr_id"], p["page"]): p["text"] for p in pages}
    for c in idx.chunks:
        cid, text = c["chunk_id"], c["text"]
        check(bool(text.strip()), f"{cid} has empty text")
        check(text in page_text.get((c["gr_id"], c["page"]), ""), f"{cid} is not inside its one page")
        check(not c["bbox"] or c["bbox"]["page"] == c["page"], f"{cid} has a box on another page")
        if len(text.split()) > 1:                    # a single huge word is the chunker's one exception
            check(len(text) <= config.CHUNK_MAX_CHARS, f"{cid} is longer than {config.CHUNK_MAX_CHARS} chars")
            check(count_tokens is None or count_tokens(text) <= config.CHUNK_MAX_TOKENS,
                  f"{cid} is over {config.CHUNK_MAX_TOKENS} tokens")


# ---------------------------------------------------------------- swapping
def _recover(live: Path, tmp: Path, old: Path) -> None:
    """Clean up after an earlier run that was killed."""
    if old.exists() and not live.exists():           # killed between the two renames
        old.rename(live)
    for leftover in (tmp, old):
        if leftover.exists():
            shutil.rmtree(leftover)


def _swap(live: Path, tmp: Path, old: Path) -> None:
    try:
        if live.exists():
            live.rename(old)
        tmp.rename(live)
    except BaseException:                            # includes Ctrl+C: put the old index back
        if old.exists() and not live.exists():
            old.rename(live)
        raise
    shutil.rmtree(old, ignore_errors=True)


# ---------------------------------------------------------------- the one function
def build_all(raw_dir=config.RAW_PAGES_DIR, index_dir=config.INDEX_DIR, embedder=None) -> dict:
    started = time.perf_counter()
    import faiss  # noqa: F401  (fail now, not after a long embedding run)

    raw_dir, live = Path(raw_dir), Path(index_dir)
    data_dir, pages_dir = live.parent, raw_dir.parent
    tmp, old = data_dir / f"{live.name}_tmp", data_dir / f"{live.name}_old"
    embedder = embedder or LazyE5()
    count_tokens = getattr(embedder, "count_tokens", None)
    data_dir.mkdir(parents=True, exist_ok=True)
    _recover(live, tmp, old)

    pages, words = merge_raw_pages(raw_dir)
    if not pages:
        raise ValueError(f"No raw pages found in {raw_dir}")
    if len({(p["gr_id"], p["page"]) for p in pages}) != len(pages):
        raise ValueError(f"The same GR page appears twice in {raw_dir}")
    register = load_register(data_dir / config.REGISTER_FILE.name)
    clean = clean_pages(pages, words)
    chunks = chunk_pages(clean, count_tokens=count_tokens)
    if not chunks:
        raise ValueError("No chunks produced - are the pages empty?")

    vecs, n_new = _embed_with_cache([passage_text(c, register) for c in chunks],
                                    embedder, data_dir / "embed_cache")
    n_grs = len({c["gr_id"] for c in chunks})
    meta = {"embedder": embedder.name, "dim": int(vecs.shape[1]), "n_chunks": len(chunks),
            "n_grs": n_grs, "faiss": True,
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "chunker": {"target_chars": config.CHUNK_TARGET_CHARS, "max_chars": config.CHUNK_MAX_CHARS,
                        "overlap_words": config.CHUNK_OVERLAP_WORDS, "max_tokens": config.CHUNK_MAX_TOKENS,
                        "min_word_conf": config.MIN_WORD_CONF, "latin_junk_conf": config.LATIN_JUNK_CONF}}
    _write_index(tmp, chunks, vecs, meta)
    _validate(tmp, clean, count_tokens)

    # Files the server reads besides the index. Write them all as .tmp first, rename after the swap.
    outputs = {name: (data_dir if name == config.SUMMARIES_FILE.name else pages_dir) / name
               for name in (config.PAGES_FILE.name, config.WORDS_FILE.name,
                            config.CLEAN_PAGES_FILE.name, config.SUMMARIES_FILE.name)}
    staged = {name: path.with_name(name + ".tmp") for name, path in outputs.items()}
    write_page_store(pages, words, staged[config.PAGES_FILE.name], staged[config.WORDS_FILE.name])
    for name, data in ((config.CLEAN_PAGES_FILE.name,
                        [{k: v for k, v in p.items() if k != "words"} for p in clean]),
                       (config.SUMMARIES_FILE.name, summarise_all(clean))):
        staged[name].write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    _swap(live, tmp, old)
    for name, path in outputs.items():
        os.replace(staged[name], path)

    return {"n_grs": n_grs, "n_chunks": len(chunks), "n_embedded_new": n_new,
            "n_from_cache": len(chunks) - n_new,
            "seconds": round(time.perf_counter() - started, 2), "model": embedder.name}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="e5", help="e5 (default) or hash")
    a = ap.parse_args()
    print(build_all(embedder=None if a.embedder == "e5" else get_embedder(a.embedder)))


if __name__ == "__main__":
    main()