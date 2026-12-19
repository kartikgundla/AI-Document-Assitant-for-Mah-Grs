"""Pull the latest ingest results onto this server. Run from backend/:  python sync_data.py"""
import os, shutil, tarfile, tempfile
from pathlib import Path
import requests
import config

REPO = os.getenv("GR_REPO", "kartikgundla/AI-Document-Assitant-for-Mah-Grs")
URL = f"https://github.com/{REPO}/releases/download/ingest-latest/ingest-data.tar.gz"
API = os.getenv("GR_API", "http://localhost:8000")
SKIP = ("embed_cache", "state.json", "pages/raw", "pages/staging", "pages/review")

def main():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=config.DATA_DIR))          # same disk: renames are instant
    try:
        archive = work / "ingest-data.tar.gz"
        with requests.get(URL, stream=True, timeout=120) as r:
            r.raise_for_status()
            with open(archive, "wb") as f:
                for block in r.iter_content(1 << 20):
                    f.write(block)
        out = work / "new"
        with tarfile.open(archive) as tf:
            keep = [m for m in tf.getmembers() if not m.name.lstrip("./").startswith(SKIP)]
            tf.extractall(out, members=keep, filter="data")
        if not (out / "index").is_dir():
            raise SystemExit("the release has no index/ folder")
        old = config.INDEX_DIR.with_name("index_old")
        shutil.rmtree(old, ignore_errors=True)
        if config.INDEX_DIR.exists():
            config.INDEX_DIR.rename(old)
        (out / "index").rename(config.INDEX_DIR)
        shutil.rmtree(old, ignore_errors=True)
        for rel in ("pages/pages.json", "pages/words.json", "pages/pages_clean.json",
                    "gr_register.json", "summaries.json"):
            src = out / rel
            if src.exists():
                dst = config.DATA_DIR / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                os.replace(src, dst)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if config.ADMIN_KEY:
        r = requests.post(f"{API}/admin/reload", headers={"X-Admin-Key": config.ADMIN_KEY}, timeout=300)
        print("reload:", r.status_code, r.text)

if __name__ == "__main__":
    main()