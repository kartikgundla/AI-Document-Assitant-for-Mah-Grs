import csv
import os
import time
from io import BytesIO
from pathlib import Path

import requests
from huggingface_hub import CommitOperationAdd


HF_PDF_FOLDER = "pdfs"

# download.py is in backend/, while the manifest is in the project root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = PROJECT_ROOT / "download_manifest.csv"

MANIFEST_FIELDS = [
    "gr_id",
    "department",
    "repository_path",
    "local_path",
    "status",
]


def make_pdf_operation(gr_id, pdf_url, browser_cookies=None):
    """Download a PDF into memory and prepare it for the next batch commit.

    This function DOES NOT upload or commit anything to Hugging Face.
    Returns (success, status, repository_path, CommitOperationAdd-or-None).
    """
    hf_path = f"{HF_PDF_FOLDER}/{gr_id}.pdf"

    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://gr.maharashtra.gov.in/",
    })

    for cookie in browser_cookies or []:
        if cookie.get("name") and cookie.get("value"):
            session.cookies.set(
                cookie["name"],
                cookie["value"],
                domain=cookie.get("domain") or "gr.maharashtra.gov.in",
                path=cookie.get("path") or "/",
            )

    last_error = None
    content = None
    for attempt in range(3):
        try:
            response = session.get(pdf_url, timeout=90)
            response.raise_for_status()
            content = response.content
            if not content.startswith(b"%PDF-"):
                raise ValueError(
                    "The portal response was not a PDF. It may be a CAPTCHA, "
                    "login, or error page."
                )
            break
        except Exception as exc:
            last_error = exc
            content = None
            time.sleep(2 * (attempt + 1))

    if content is None:
        return False, f"failed (download): {last_error}", hf_path, None

    if not content:
        return False, "failed (download): empty PDF response", hf_path, None

    operation = CommitOperationAdd(
        path_in_repo=hf_path,
        path_or_fileobj=BytesIO(content),
    )
    return True, "downloaded and ready for batch commit", hf_path, operation


def append_manifest(gr_id, department, repository_path, status):
    """Append a manifest row without replacing previous history or adding BOMs."""
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    file_exists = MANIFEST_PATH.exists() and MANIFEST_PATH.stat().st_size > 0
    encoding = "utf-8" if file_exists else "utf-8-sig"

    with open(MANIFEST_PATH, "a", newline="", encoding=encoding) as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_FIELDS)
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            "gr_id": gr_id,
            "department": department,
            "repository_path": repository_path,
            "local_path": "",
            "status": status,
        })


if __name__ == "__main__":
    print("This module is called by scrape_gr_metadata.py.")
    print(f"Manifest location: {MANIFEST_PATH}")
    print("PDFs are downloaded into memory and committed in batches.")
