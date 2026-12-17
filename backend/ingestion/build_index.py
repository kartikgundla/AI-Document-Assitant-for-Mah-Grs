"""Build the searchable knowledge base: pages -> clean -> chunk -> embed -> FAISS + BM25.

Run from backend/:
    python -m ingestion.build_index                      # real model (multilingual-e5)
    python -m ingestion.build_index --embedder hash      # offline test run
    python -m ingestion.build_index --query "प्रवेश क्षमता"  # try a search afterwards
"""
import argparse
import json
import pickle
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import config
from ingestion.bm25 import BM25
from ingestion.chunk import chunk_pages
from ingestion.clean import clean_pages
from ingestion.embed import get_embedder
from ingestion.load_pages import load_page_store


def passage_text(chunk: dict, register: dict) -> str:
    """Text that gets embedded: the chunk, prefixed with its GR subject and section heading when known."""
    meta = register.get(chunk["gr_id"], {})
    subject = (meta.get("subject") or "").strip()
    context = [c for c in (subject, chunk.get("section")) if c]
    return ". ".join(context + [chunk["text"]])


def load_register(path=config.REGISTER_FILE) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    data = json.loads(p.read_text(encoding="utf-8"))
    data = data if isinstance(data, list) else data.get("grs", [])
    return {str(r["gr_id"]): r for r in data}


def build(pages, words_by_gr, embedder, index_dir=config.INDEX_DIR, register=None, save_clean=None):
    index_dir = Path(index_dir)
    index_dir.mkdir(parents=True, exist_ok=True)
    register = register or {}

    clean = clean_pages(pages, words_by_gr)
    if save_clean:
        slim = [{k: v for k, v in p.items() if k != "words"} for p in clean]
        Path(save_clean).write_text(json.dumps(slim, ensure_ascii=False, indent=1), encoding="utf-8")
    chunks = chunk_pages(clean, count_tokens=getattr(embedder, "count_tokens", None))
    if not chunks:
        raise ValueError("No chunks produced - are the pages empty?")

    vecs = embedder.encode_passages([passage_text(c, register) for c in chunks]).astype("float32")
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    vecs = vecs / np.where(norms == 0, 1, norms)

    with open(index_dir / config.CHUNKS_FILE.name, "w", encoding="utf-8") as f:
        for c in chunks:                              # line i  <->  vector row i
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    np.save(index_dir / config.EMBEDDINGS_FILE.name, vecs)

    try:
        import faiss
        index = faiss.IndexFlatIP(vecs.shape[1])
        index.add(vecs)
        faiss.write_index(index, str(index_dir / config.FAISS_FILE.name))
        used_faiss = True
    except ImportError:
        print("WARNING: faiss not installed - wrote embeddings.npy only (pip install faiss-cpu)")
        used_faiss = False

    with open(index_dir / config.BM25_FILE.name, "wb") as f:
        pickle.dump(BM25([c["text"] for c in chunks]), f)

    meta = {"embedder": embedder.name, "dim": int(vecs.shape[1]), "n_chunks": len(chunks),
            "n_grs": len({c["gr_id"] for c in chunks}), "faiss": used_faiss,
            "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (index_dir / config.INDEX_META_FILE.name).write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


# ---------------------------------------------------------------- searching
class Index:
    def __init__(self, index_dir=config.INDEX_DIR):
        d = Path(index_dir)
        self.meta = json.loads((d / config.INDEX_META_FILE.name).read_text(encoding="utf-8"))
        self.chunks = [json.loads(line) for line in
                       (d / config.CHUNKS_FILE.name).read_text(encoding="utf-8").splitlines()]
        self.vecs = np.load(d / config.EMBEDDINGS_FILE.name)
        with open(d / config.BM25_FILE.name, "rb") as f:
            self.bm25 = pickle.load(f)
        self.faiss = None
        fp = d / config.FAISS_FILE.name
        if fp.exists():
            try:
                import faiss
                self.faiss = faiss.read_index(str(fp))
            except ImportError:
                pass

    def dense(self, qvec, n):
        q = qvec.reshape(1, -1).astype("float32")
        if self.faiss is not None:
            scores, ids = self.faiss.search(q, n)
            return list(zip(ids[0].tolist(), scores[0].tolist()))
        s = (self.vecs @ q[0])
        top = np.argsort(-s)[:n]
        return [(int(i), float(s[i])) for i in top]

    def search(self, query, embedder, k=5, gr_id=None, pool=30):
        """Hybrid search: dense + BM25 merged with reciprocal-rank fusion."""
        qv = embedder.encode_queries([query])[0]
        dense = [i for i, _ in self.dense(qv, min(pool, len(self.chunks))) if i >= 0]
        bm = self.bm25.scores(query)
        keyword = [i for i in np.argsort(bm)[::-1][:pool] if bm[i] > 0]
        fused = {}
        for ranking in (dense, keyword):
            for rank, i in enumerate(ranking):
                fused[int(i)] = fused.get(int(i), 0.0) + 1.0 / (60 + rank)
        dense_score = dict(self.dense(qv, len(self.chunks)))
        hits = []
        for i, s in sorted(fused.items(), key=lambda x: -x[1]):
            if gr_id and self.chunks[i]["gr_id"] != gr_id:
                continue
            hits.append({"chunk": self.chunks[i], "score": round(s, 5),
                         "cosine": round(float(dense_score.get(i, 0.0)), 4)})
            if len(hits) == k:
                break
        return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default="e5", help="e5 (default) or hash")
    ap.add_argument("--query", help="run a test search after building")
    ap.add_argument("--skip-build", action="store_true", help="only search the existing index")
    a = ap.parse_args()

    emb = get_embedder(a.embedder)
    if not a.skip_build:
        pages, words = load_page_store()
        meta = build(pages, words, emb, register=load_register(), save_clean=config.CLEAN_PAGES_FILE)
        print("built:", meta)
    if a.query:
        for h in Index().search(a.query, emb):
            c = h["chunk"]
            print(f"{h['score']:.4f}  GR {c['gr_id']} p{c['page']}  {c['text'][:90]}...")


if __name__ == "__main__":
    main()
