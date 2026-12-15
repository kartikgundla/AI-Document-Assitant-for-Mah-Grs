import csv
import os
import random
import time
from pathlib import Path

import requests

OWNER, REPO, BRANCH = "orgpedia", "mahGRs", "main"
DEPARTMENT = "Higher_and_Technical_Education_Department"
FOLDER = f"GRs/{DEPARTMENT}"

LIMIT = 50      # start with 3 to test the PDF URL
SEED = 42       # same sample every run
DELAY = 1.0     # seconds between downloads

ROOT = Path(__file__).resolve().parents[2]   # repo root
OUTPUT_DIR = ROOT / "data" / "pdfs"
MANIFEST = ROOT / "data" / "download_manifest.csv"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

API = f"https://api.github.com/repos/{OWNER}/{REPO}/git/trees"
gh = requests.Session()
gh.headers.update({"Accept": "application/vnd.github+json",
                   "User-Agent": "GR-Assistant"})
if os.getenv("GITHUB_TOKEN"):               # optional, raises the API limit
    gh.headers["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"

web = requests.Session()
web.headers.update({"User-Agent": "GR-Assistant (college project)"})


def get_tree(ref, recursive=False):
    url = f"{API}/{ref}" + ("?recursive=1" if recursive else "")
    r = gh.get(url, timeout=60)
    r.raise_for_status()
    return r.json()


def find_dir(tree, name):
    for item in tree["tree"]:
        if item["path"] == name and item["type"] == "tree":
            return item
    available = sorted(i["path"] for i in tree["tree"] if i["type"] == "tree")
    raise SystemExit(f"Folder '{name}' not found. Available: {available[:40]}")


def get_department_files():
    root = get_tree(BRANCH)
    grs = find_dir(root, "GRs")
    dept = find_dir(get_tree(grs["sha"]), DEPARTMENT)
    data = get_tree(dept["sha"], recursive=True)
    if data.get("truncated"):
        raise RuntimeError("GitHub returned an incomplete file listing")
    return [i["path"] for i in data["tree"]
            if i["type"] == "blob" and i["path"].endswith(".pdf.mr.txt")]


def download_pdf(gr_id):
    out = OUTPUT_DIR / f"{gr_id}.pdf"
    if out.exists() and out.stat().st_size > 0:
        return out, "success (already downloaded)"

    url = ("https://gr.maharashtra.gov.in/Site/Upload/"
           f"Government%20Resolutions/Marathi/{gr_id}.pdf")
    tmp = out.with_suffix(".part")
    last_error = None

    for attempt in range(3):
        try:
            r = web.get(url, stream=True, timeout=60)
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(8192):
                    if chunk:
                        f.write(chunk)
            with open(tmp, "rb") as f:
                if f.read(5) != b"%PDF-":
                    raise ValueError("Downloaded file is not a valid PDF")
            tmp.replace(out)
            return out, "success"
        except Exception as e:
            last_error = e
            tmp.unlink(missing_ok=True)
            time.sleep(2 * (attempt + 1))
    raise last_error


def main():
    print(f"Fetching file list for {DEPARTMENT}...")
    files = get_department_files()
    print("Marathi GR records found:", len(files))

    files = sorted(files)
    selected = (random.Random(SEED).sample(files, LIMIT)
                if len(files) > LIMIT else files)
    selected.sort()

    results = []
    for i, path in enumerate(selected, start=1):
        gr_id = Path(path).name.removesuffix(".pdf.mr.txt")
        print(f"\n[{i}/{len(selected)}] {gr_id}")
        try:
            local, status = download_pdf(gr_id)
            local = str(local.relative_to(ROOT))
        except Exception as e:
            print("Failed:", e)
            local, status = "", f"failed: {e}"
        results.append({"gr_id": gr_id, "department": DEPARTMENT,
                        "repository_path": f"{FOLDER}/{path}",
                        "local_path": local, "status": status})
        time.sleep(DELAY)

    with open(MANIFEST, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    ok = sum(r["status"].startswith("success") for r in results)
    print("\n========== SUMMARY ==========")
    print("Selected:", len(selected))
    print("Successful:", ok)
    print("Failed:", len(selected) - ok)
    print("Manifest:", MANIFEST)


if __name__ == "__main__":
    main()