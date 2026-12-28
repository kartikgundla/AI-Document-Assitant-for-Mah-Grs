
import os
import re
import csv
import json
import time
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from huggingface_hub import HfApi, hf_hub_download


# ============================================================
# CONFIGURATION
# ============================================================

BASE_URL = "https://gr.maharashtra.gov.in/gr"

DEPARTMENT = "उच्च व तंत्र शिक्षण विभाग"
DEPARTMENT_SLUG = "Higher_and_Technical_Education_Department"

HF_REPO_ID = "Onkar1809/maharashtra-gr-dataset"
HF_REPO_TYPE = "dataset"

START_PAGE = 1
END_PAGE = 10

DATA_DIR = Path("../Data")
PDF_DIR = DATA_DIR / "pdfs"

MANIFEST_FILE = Path("download_manifest.csv")

HF_METADATA_PATH = "metadata.json"
HF_PDF_FOLDER = "pdfs"

MANIFEST_COLUMNS = [
    "gr_id",
    "department",
    "repository_path",
    "local_path",
    "status",
]

REQUEST_TIMEOUT = 60
MAX_RETRIES = 3

PAGE_DELAY = 1
DOWNLOAD_DELAY = 1

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "mr,en-US;q=0.9,en;q=0.8",
}


# ============================================================
# INITIALIZATION
# ============================================================

session = requests.Session()
session.headers.update(HEADERS)


def setup_storage():
    """Create local PDF storage and manifest if necessary."""

    PDF_DIR.mkdir(parents=True, exist_ok=True)

    if not MANIFEST_FILE.exists():

        with open(
            MANIFEST_FILE,
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=MANIFEST_COLUMNS,
            )

            writer.writeheader()


def initialize_huggingface():
    """Initialize Hugging Face API."""

    token = os.getenv("HF_TOKEN")

    if not token:
        raise RuntimeError(
            "HF_TOKEN is missing. Set your Hugging Face token."
        )

    api = HfApi(token=token)

    api.repo_info(
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
    )

    return api, token


# ============================================================
# MANIFEST
# ============================================================

def load_manifest():
    """Load existing processed GR IDs."""

    records = {}

    if not MANIFEST_FILE.exists():
        return records

    with open(
        MANIFEST_FILE,
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        reader = csv.DictReader(file)

        for row in reader:

            gr_id = (row.get("gr_id") or "").strip()

            if gr_id:
                records[gr_id] = row

    return records


def update_manifest(record):
    """Append one successfully processed GR."""

    with open(
        MANIFEST_FILE,
        "a",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=MANIFEST_COLUMNS,
        )

        writer.writerow({
            "gr_id": record["gr_id"],
            "department": record["department"],
            "repository_path": record["repository_path"],
            "local_path": record["local_path"],
            "status": "uploaded",
        })


# ============================================================
# HUGGING FACE METADATA
# ============================================================

def load_metadata_from_huggingface(api, token):
    """
    Read metadata.json directly from Hugging Face.
    No metadata.json is created in the project directory.
    """

    exists = api.file_exists(
        filename=HF_METADATA_PATH,
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
    )

    if not exists:
        print(
            "metadata.json does not exist on Hugging Face yet. "
            "A new metadata collection will be started."
        )
        return []

    cached_file = hf_hub_download(
        repo_id=HF_REPO_ID,
        filename=HF_METADATA_PATH,
        repo_type=HF_REPO_TYPE,
        token=token,
    )

    with open(
        cached_file,
        "r",
        encoding="utf-8",
    ) as file:
        metadata = json.load(file)

    if not isinstance(metadata, list):
        raise ValueError(
            "Hugging Face metadata.json must contain a JSON array."
        )

    print(
        f"Loaded {len(metadata)} existing metadata records "
        "from Hugging Face."
    )

    return metadata

def add_metadata_record(metadata, record):
    """Add exactly the six agreed metadata fields."""

    existing_ids = {
        str(item.get("gr_id", "")).strip()
        for item in metadata
    }

    if record["gr_id"] in existing_ids:

        print(
            f"Metadata already exists for GR: {record['gr_id']}"
        )

        return False

    metadata.append({
        "gr_id": record["gr_id"],
        "title": record["title"],
        "department": record["department"],
        "gr_date": record["gr_date"],
        "language": "Marathi",
        "pdf_path": f"pdfs/{record['gr_id']}.pdf",
    })

    return True


def upload_metadata_to_huggingface(api, metadata):
    """
    Upload metadata.json directly from memory.

    No project-local metadata.json is created.
    """

    json_content = json.dumps(
        metadata,
        ensure_ascii=False,
        indent=4,
    )

    file_buffer = BytesIO(
        json_content.encode("utf-8")
    )

    file_buffer.seek(0)

    api.upload_file(
        path_or_fileobj=file_buffer,
        path_in_repo=HF_METADATA_PATH,
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
        commit_message="Update Maharashtra GR metadata",
    )

    print(
        f"Updated metadata.json on Hugging Face "
        f"({len(metadata)} records)."
    )


# ============================================================
# LISTING PAGE REQUESTS
# ============================================================

def get_listing_table(soup):
    """Find the GR listing table using Marathi headings."""

    required_headings = [
        "विभागाचे नाव",
        "शीर्षक",
        "सांकेतांक क्रमांक",
        "दिनांक",
    ]

    for table in soup.find_all("table"):

        table_text = table.get_text(" ", strip=True)

        if all(
            heading in table_text
            for heading in required_headings
        ):
            return table

    raise RuntimeError(
        "GR listing table not found. Portal structure may have changed."
    )


def open_listing_page(page_number):
    """Open a public GR listing page."""

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            response = session.get(
                BASE_URL,
                params={"page": page_number},
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            soup = BeautifulSoup(
                response.content,
                "html.parser",
            )

            # Verify the actual listing rather than searching
            # for the word CAPTCHA anywhere on the page.
            get_listing_table(soup)

            return soup

        except Exception as error:

            print(
                f"Page {page_number}, attempt "
                f"{attempt}/{MAX_RETRIES} failed: {error}"
            )

            if attempt == MAX_RETRIES:
                raise

            time.sleep(3)


def get_total_pages(soup):
    """Read the portal's total page count."""

    text = soup.get_text(" ", strip=True)

    match = re.search(
        r"पान\s*[\d,]+\s*पैकी\s*([\d,]+)",
        text,
    )

    if match:
        return int(match.group(1).replace(",", ""))

    return None


# ============================================================
# LISTING DATA EXTRACTION
# ============================================================

def normalize_date(date_text):
    """Convert DD-MM-YYYY into YYYY-MM-DD."""

    match = re.search(
        r"(\d{1,2})-(\d{1,2})-(\d{4})",
        date_text.strip(),
    )

    if not match:
        return date_text.strip()

    day, month, year = match.groups()

    return f"{year}-{month.zfill(2)}-{day.zfill(2)}"


def extract_gr_id(row, cells):
    """Extract GR ID from the listing row."""

    if len(cells) >= 4:

        match = re.search(
            r"\b\d{15,20}\b",
            cells[3].get_text(" ", strip=True),
        )

        if match:
            return match.group(0)

    match = re.search(
        r"\b\d{15,20}\b",
        row.get_text(" ", strip=True),
    )

    return match.group(0) if match else None


def extract_pdf_url(row, gr_id):
    """Find the Marathi PDF link."""

    for anchor in row.find_all("a", href=True):

        href = anchor["href"].strip()

        if re.search(
            rf"/gr/{re.escape(gr_id)}/mr(?:$|[?#])",
            href,
        ):

            return urljoin(BASE_URL, href)

    # Fallback to the observed Marathi PDF route.
    return urljoin(
        BASE_URL + "/",
        f"{gr_id}/mr",
    )


def extract_records(soup):
    """Extract matching department GRs from a listing page."""

    table = get_listing_table(soup)

    records = []

    for row in table.find_all("tr"):

        cells = row.find_all(["td", "th"])

        if len(cells) < 7:
            continue

        row_text = row.get_text(" ", strip=True)

        if (
            "विभागाचे नाव" in row_text
            or "सांकेतांक क्रमांक" in row_text
        ):
            continue

        department = cells[1].get_text(
            " ",
            strip=True,
        )

        title = cells[2].get_text(
            " ",
            strip=True,
        )

        gr_id = extract_gr_id(row, cells)

        date_text = cells[4].get_text(
            " ",
            strip=True,
        )

        if not gr_id or not title or not department:
            continue

        if DEPARTMENT not in department:
            continue

        records.append({
            "gr_id": gr_id,
            "title": title,
            "department": department,
            "gr_date": normalize_date(date_text),
            "pdf_url": extract_pdf_url(row, gr_id),
        })

    return records


# ============================================================
# PDF DOWNLOAD
# ============================================================

def is_valid_pdf(file_path):
    """Verify the local PDF file."""

    if not file_path.exists():
        return False

    if file_path.stat().st_size < 5:
        return False

    with open(file_path, "rb") as file:
        return file.read(5) == b"%PDF-"


def download_pdf(record):
    """Download the Marathi PDF or reuse a valid local copy."""

    gr_id = record["gr_id"]

    pdf_path = PDF_DIR / f"{gr_id}.pdf"

    if is_valid_pdf(pdf_path):

        print(
            f"Existing local PDF reused: {gr_id}"
        )

        return pdf_path

    for attempt in range(1, MAX_RETRIES + 1):

        try:

            response = session.get(
                record["pdf_url"],
                timeout=REQUEST_TIMEOUT,
            )

            response.raise_for_status()

            if not response.content.startswith(b"%PDF-"):

                raise ValueError(
                    "Downloaded response is not a valid PDF."
                )

            # Write to a temporary .part file first.
            temporary_path = pdf_path.with_suffix(".pdf.part")

            with open(temporary_path, "wb") as file:
                file.write(response.content)

            temporary_path.replace(pdf_path)

            print(
                f"PDF downloaded successfully: {gr_id}"
            )

            return pdf_path

        except Exception as error:

            print(
                f"Download failed for {gr_id}, "
                f"attempt {attempt}/{MAX_RETRIES}: {error}"
            )

            if attempt == MAX_RETRIES:
                raise

            time.sleep(3)

    raise RuntimeError(
        f"Unable to download PDF: {gr_id}"
    )


# ============================================================
# PDF UPLOAD
# ============================================================

def upload_pdf_to_huggingface(api, record, pdf_path):
    """Upload PDF to the Hugging Face pdfs folder."""

    gr_id = record["gr_id"]

    repository_path = (
        f"{HF_PDF_FOLDER}/{gr_id}.pdf"
    )

    if api.file_exists(
        path_in_repo=repository_path,
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
    ):

        print(
            f"PDF already exists on Hugging Face: {gr_id}"
        )

        return repository_path

    api.upload_file(
        path_or_fileobj=str(pdf_path),
        path_in_repo=repository_path,
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
        commit_message=f"Add GR PDF {gr_id}",
    )

    print(
        f"PDF uploaded to Hugging Face: {gr_id}"
    )

    return repository_path


# ============================================================
# PROCESS ONE GR
# ============================================================

def process_record(
    api,
    record,
    manifest,
    metadata,
):
    """Process a new GR and update both remote and local records."""

    gr_id = record["gr_id"]

    print("\n" + "=" * 65)
    print(f"GR ID: {gr_id}")
    print(f"Title: {record['title']}")
    print(f"Department: {record['department']}")
    print(f"Date: {record['gr_date']}")
    print("=" * 65)

    if gr_id in manifest:

        print(
            f"Already in manifest. Skipping: {gr_id}"
        )

        return "skipped"

    try:

        # 1. Download PDF locally.
        pdf_path = download_pdf(record)

        # 2. Upload PDF to Hugging Face.
        repository_path = upload_pdf_to_huggingface(
            api,
            record,
            pdf_path,
        )

        # 3. Add metadata in memory.
        metadata_added = add_metadata_record(
            metadata,
            record,
        )

        # 4. Upload updated metadata directly to Hugging Face.
        if metadata_added:

            upload_metadata_to_huggingface(
                api,
                metadata,
            )

        # 5. Update local manifest after successful uploads.
        manifest_record = {
            "gr_id": gr_id,
            "department": record["department"],
            "repository_path": repository_path,
            "local_path": pdf_path.as_posix(),
            "status": "uploaded",
        }

        update_manifest(manifest_record)

        manifest[gr_id] = manifest_record

        print(
            f"GR processed successfully: {gr_id}"
        )

        return "success"

    except Exception as error:

        print(
            f"FAILED to process GR {gr_id}: {error}"
        )

        print(
            "This GR can be retried in the next run."
        )

        return "failed"


# ============================================================
# MAIN
# ============================================================

def main():

    print("\nStarting Maharashtra GR monitoring...")
    print(f"Department: {DEPARTMENT}")
    print(f"Pages: {START_PAGE} to {END_PAGE}")
    print(f"Hugging Face repository: {HF_REPO_ID}")

    setup_storage()

    api, token = initialize_huggingface()

    manifest = load_manifest()

    print(
        f"\nExisting manifest records: {len(manifest)}"
    )

    # Load metadata from Hugging Face, not from the project folder.
    metadata = load_metadata_from_huggingface(
        api,
        token,
    )

    total_found = 0
    total_uploaded = 0
    total_skipped = 0
    total_failed = 0

    for page_number in range(
        START_PAGE,
        END_PAGE + 1,
    ):

        print("\n" + "#" * 65)
        print(
            f"Opening listing page {page_number}/{END_PAGE}"
        )
        print("#" * 65)

        try:

            soup = open_listing_page(page_number)

            total_pages = get_total_pages(soup)

            if total_pages:
                print(
                    f"Portal reports {total_pages} total pages."
                )

            records = extract_records(soup)

            print(
                f"Matching department GRs: {len(records)}"
            )

            total_found += len(records)

            for record in records:

                if record["gr_id"] in manifest:

                    print(
                        f"Already processed: {record['gr_id']}"
                    )

                    total_skipped += 1
                    continue

                result = process_record(
                    api,
                    record,
                    manifest,
                    metadata,
                )

                if result == "success":
                    total_uploaded += 1

                elif result == "skipped":
                    total_skipped += 1

                else:
                    total_failed += 1

                time.sleep(DOWNLOAD_DELAY)

        except Exception as error:

            print(
                f"\nERROR on page {page_number}: {error}"
            )

            print(
                "Stopping to avoid silently missing listing pages."
            )

            break

        time.sleep(PAGE_DELAY)

    print("\n" + "=" * 65)
    print("GR MONITORING SUMMARY")
    print("=" * 65)

    print(f"Matching GRs found: {total_found}")
    print(f"Successfully processed: {total_uploaded}")
    print(f"Already processed/skipped: {total_skipped}")
    print(f"Failed: {total_failed}")

    print("\nLocal storage:")
    print(f"PDF folder: {PDF_DIR}")
    print(f"Manifest: {MANIFEST_FILE}")

    print("\nHugging Face storage:")
    print(f"PDF folder: {HF_PDF_FOLDER}/")
    print(f"Metadata: {HF_METADATA_PATH}")

    print("\nMonitoring run completed.")


if __name__ == "__main__":
    main()
