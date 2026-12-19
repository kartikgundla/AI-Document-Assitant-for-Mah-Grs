
import requests
import csv
import re
import time
import unicodedata

from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin

import os
from huggingface_hub import HfApi

# ==========================================================
# CONFIGURATION
# ==========================================================

URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

DEPARTMENT = "उच्च व तंत्र शिक्षण विभाग"

DEPARTMENT_SLUG = "Higher_and_Technical_Education_Department"

# Hugging Face Dataset
HF_REPO_ID = "Onkar1809/maharashtra-gr-dataset"

# Select the pages you want to scan
START_PAGE = 1
END_PAGE = 10

# Storage locations
DATA_DIR = Path("../Data")
PDF_DIR = DATA_DIR / "pdfs"

MANIFEST_FILE = Path("download_manifest.csv")

# Existing manifest columns - DO NOT CHANGE
CSV_FIELDS = [
    "gr_id",
    "department",
    "repository_path",
    "local_path",
    "status"
]
# Title and PDF link of every GR the website shows (the manifest does not keep them)
METADATA_FILE = Path("gr_metadata.csv")      # was DATA_DIR / "gr_metadata.csv"
METADATA_FIELDS = ["gr_id", "title", "pdf_url"]

# Repository path convention
REPOSITORY_FOLDER = (
    f"GRs/{DEPARTMENT_SLUG}"
)

# ==========================================================
# HTTP SESSION
# ==========================================================

session = requests.Session()

session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
})


# ==========================================================
# TEXT NORMALIZATION
# ==========================================================

def normalize_text(text):

    text = unicodedata.normalize("NFC", text)

    text = text.replace("\xa0", " ")

    return " ".join(text.split())


# ==========================================================
# STORAGE SETUP
# ==========================================================

def setup_storage():

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    PDF_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    if not MANIFEST_FILE.exists():

        with open(
            MANIFEST_FILE,
            "w",
            newline="",
            encoding="utf-8"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=CSV_FIELDS
            )

            writer.writeheader()

    print("Storage directories ready.")
    print("PDF folder:", PDF_DIR)
    print("Manifest:", MANIFEST_FILE)


# ==========================================================
# LOAD EXISTING MANIFEST
# ==========================================================

def load_manifest():

    existing_records = {}

    with open(
        MANIFEST_FILE,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError("Manifest CSV is empty.")

        missing_columns = [
            column
            for column in CSV_FIELDS
            if column not in reader.fieldnames
        ]

        if missing_columns:
            raise ValueError(
                f"Missing manifest columns: {missing_columns}"
            )

        for row in reader:

            gr_id = normalize_text(
                row.get("gr_id", "")
            )

            if gr_id:
                existing_records[gr_id] = row

    print(
        "Existing manifest records:",
        len(existing_records)
    )

    return existing_records


# ==========================================================
# ASP.NET FORM DATA
# ==========================================================

def get_form_data(soup):

    form = soup.find(
        "form",
        id="frmMOLSite"
    )

    if not form:
        raise Exception("ASP.NET form not found.")

    data = {}

    for field in form.find_all("input"):

        name = field.get("name")

        if not name:
            continue

        field_type = field.get(
            "type",
            "text"
        ).lower()

        if field_type in [
            "submit",
            "button",
            "image",
            "reset"
        ]:
            continue

        if field_type in ["checkbox", "radio"]:

            if not field.has_attr("checked"):
                continue

        data[name] = field.get("value", "")

    for field in form.find_all("select"):

        name = field.get("name")

        if not name:
            continue

        selected = field.find(
            "option",
            selected=True
        )

        if selected:

            data[name] = selected.get("value", "")

    return data


# ==========================================================
# FIND NEXT PAGE TARGET
# ==========================================================

def get_next_page_target(soup):

    for link in soup.find_all("a", href=True):

        href = link["href"]

        if "lnkNext" not in href:
            continue

        match = re.search(
            r"__doPostBack\('([^']+)'\s*,\s*'([^']*)'\)",
            href
        )

        if match:

            return (
                match.group(1),
                match.group(2)
            )

    return None


# ==========================================================
# PAGE SIGNATURE
# ==========================================================

def get_page_signature(soup):

    table = soup.find(
        "table",
        id="SitePH_dgvDocuments"
    )

    if not table:
        return None

    codes = []

    for row in table.find_all("tr"):

        cols = row.find_all("td")

        if len(cols) >= 4:

            code = normalize_text(
                cols[3].get_text(strip=True)
            )

            if code:
                codes.append(code)

    return tuple(codes)


# ==========================================================
# NAVIGATE TO STARTING PAGE
# ==========================================================

def navigate_to_page(
    soup,
    current_page,
    target_page
):

    while current_page < target_page:

        next_target = get_next_page_target(soup)

        if not next_target:

            raise Exception(
                f"Cannot navigate to page {current_page + 1}"
            )

        event_target, event_argument = next_target

        data = get_form_data(soup)

        data["__EVENTTARGET"] = event_target
        data["__EVENTARGUMENT"] = event_argument

        old_signature = get_page_signature(soup)

        response = session.post(
            URL,
            data=data,
            headers={
                "Referer": URL
            },
            timeout=40
        )

        response.raise_for_status()

        new_soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        new_signature = get_page_signature(new_soup)

        if new_signature is None:

            raise Exception(
                "GR table missing after pagination."
            )

        if new_signature == old_signature:

            raise Exception(
                f"Pagination did not change at page {current_page}."
            )

        soup = new_soup

        current_page += 1

        print(
            f"Navigated to page {current_page}"
        )

        time.sleep(1)

    return soup

# ==========================================================
# EXTRACT DEPARTMENT RECORDS
# ==========================================================

def extract_records(soup):

    table = soup.find(
        "table",
        id="SitePH_dgvDocuments"
    )

    if not table:
        raise Exception("GR records table not found.")

    records = []

    for row in table.find_all("tr"):

        cols = row.find_all("td")

        if len(cols) < 7:
            continue

        department = normalize_text(
            cols[1].get_text(" ", strip=True)
        )

        if department != normalize_text(DEPARTMENT):
            continue

        unique_code = normalize_text(
            cols[3].get_text(strip=True)
        )

        if not unique_code:
            continue

        link = cols[6].find(
            "a",
            href=True
        )

        if not link:
            print(
                f"PDF link missing for GR: {unique_code}"
            )
            continue

        records.append({

            "gr_id": unique_code,

            "department": DEPARTMENT_SLUG,

            "title": normalize_text(
                cols[2].get_text(" ", strip=True)
            ),

            "gr_date": normalize_text(
                cols[4].get_text(strip=True)
            ),

            "pdf_url": urljoin(
                URL,
                link["href"]
            )

        })

    return records


# ==========================================================
# CHECK EXISTING PDF
# ==========================================================

def is_valid_pdf(pdf_path):

    if not pdf_path.exists():
        return False

    if pdf_path.stat().st_size < 5:
        return False

    try:

        with open(pdf_path, "rb") as file:

            return file.read(5) == b"%PDF-"

    except OSError:

        return False


# ==========================================================
# DOWNLOAD PDF
# ==========================================================

def download_pdf(record):

    gr_id = record["gr_id"]

    pdf_url = record["pdf_url"]

    pdf_path = PDF_DIR / f"{gr_id}.pdf"

    # If PDF already exists and is valid
    if is_valid_pdf(pdf_path):

        print(
            f"PDF already downloaded: {gr_id}"
        )

        return True, "success (already downloaded)"

    # Remove an invalid or incomplete existing file
    if pdf_path.exists():

        pdf_path.unlink()

    temporary_path = pdf_path.with_name(
        pdf_path.name + ".part"
    )

    try:

        with session.get(
            pdf_url,
            timeout=60,
            stream=True
        ) as response:

            response.raise_for_status()

            chunks = response.iter_content(
                chunk_size=8192
            )

            first_chunk = next(
                chunks,
                b""
            )

            if not first_chunk.startswith(b"%PDF-"):

                raise ValueError(
                    f"Invalid PDF response for GR {gr_id}"
                )

            with open(
                temporary_path,
                "wb"
            ) as file:

                file.write(first_chunk)

                for chunk in chunks:

                    if chunk:
                        file.write(chunk)

        if not is_valid_pdf(temporary_path):

            raise ValueError(
                f"Downloaded PDF is invalid: {gr_id}"
            )

        temporary_path.replace(pdf_path)

        print(
            f"Downloaded successfully: {gr_id}"
        )

        return True, "success (downloaded)"

    except Exception as error:

        if temporary_path.exists():
            temporary_path.unlink()

        print(
            f"Download failed: {gr_id} | {error}"
        )

        return False, "failed"

# ==========================================================
# UPLOAD PDF TO HUGGING FACE
# ==========================================================

def upload_pdf_to_huggingface(record):

    token = os.environ.get("HF_TOKEN")

    if not token:
        raise RuntimeError("HF_TOKEN is not configured.")

    gr_id = record["gr_id"]

    pdf_path = PDF_DIR / f"{gr_id}.pdf"

    api = HfApi(token=token)

    remote_path = f"pdfs/{gr_id}.pdf"

    # Avoid uploading a PDF that already exists
    if api.file_exists(
        repo_id=HF_REPO_ID,
        filename=remote_path,
        repo_type="dataset"
    ):

        print(f"PDF already exists on Hugging Face: {gr_id}")
        return True

    api.upload_file(
        path_or_fileobj=str(pdf_path),
        path_in_repo=remote_path,
        repo_id=HF_REPO_ID,
        repo_type="dataset",
        commit_message=f"Add new GR PDF: {gr_id}"
    )

    print(f"Uploaded to Hugging Face: {gr_id}")

    return True

# ==========================================================
# UPDATE DOWNLOAD MANIFEST
# ==========================================================

def update_manifest(
    record,
    status,
    existing_records
):

    gr_id = record["gr_id"]

    local_path = (
        f"data\\pdfs\\{gr_id}.pdf"
    )

    repository_path = (
        f"{REPOSITORY_FOLDER}/{gr_id}.pdf.mr.txt"
    )

    manifest_record = {

        "gr_id": gr_id,

        "department": DEPARTMENT_SLUG,

        "repository_path": repository_path,

        "local_path": local_path,

        "status": status

    }

    # Append without replacing existing manifest records
    with open(
        MANIFEST_FILE,
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=CSV_FIELDS
        )

        writer.writerow(manifest_record)

    existing_records[gr_id] = manifest_record

    print(
        f"Manifest updated: {gr_id}"
    )

# ==========================================================
# SAVE METADATA
# ==========================================================

def save_metadata(record):
    """Remember the title and PDF link of a GR, once."""
    METADATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    known = set()
    if METADATA_FILE.exists():
        with open(METADATA_FILE, newline="", encoding="utf-8-sig") as f:
            known = {row["gr_id"] for row in csv.DictReader(f)}
    if record["gr_id"] in known:
        return
    is_new = not METADATA_FILE.exists() or METADATA_FILE.stat().st_size == 0
    with open(METADATA_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=METADATA_FIELDS, extrasaction="ignore")
        if is_new:
            writer.writeheader()
        writer.writerow(record)

# ==========================================================
# PROCESS A SINGLE GR
# ==========================================================

def process_record(
    record,
    existing_records
):

    gr_id = record["gr_id"]
    save_metadata(record)

    print(
        f"\nChecking GR: {gr_id}"
    )

    # Compare against manifest
    if gr_id in existing_records:

        print(
            "Already present in manifest. Skipping."
        )

        return "skipped"

    # Download the new PDF  
    # success, status = download_pdf(record)

    # if success:

    #     try:
    #         upload_pdf_to_huggingface(record)

    #     except Exception as error:

    #         print(f"Hugging Face upload failed: {gr_id} | {error}")

    #         return "failed"
        
    success, status = download_pdf(record)
    if not success:
        return "failed"          # not written to the manifest, so tomorrow's run tries again

    try:
        upload_pdf_to_huggingface(record)
    except Exception as error:
        print(f"Hugging Face upload failed: {gr_id} | {error}")
        return "failed"

    # Update manifest only after successful Hugging Face upload
    update_manifest(
        record,
        status,
        existing_records
    )

    return "downloaded"


# ==========================================================
# MAIN COLLECTION FUNCTION
# ==========================================================

def main():

    if START_PAGE < 1 or END_PAGE < START_PAGE:

        raise ValueError(
            "Invalid page range."
        )

    print("\n" + "=" * 55)
    print("MAHARASHTRA GR - PDF COLLECTION SYSTEM")
    print("=" * 55)

    print(
        f"Department: {DEPARTMENT}"
    )

    print(
        f"Pages to scan: {START_PAGE} to {END_PAGE}"
    )

    print("=" * 55)

    # Setup storage
    setup_storage()

    # Load existing manifest
    existing_records = load_manifest()

    # Open portal
    print("\nConnecting to Maharashtra GR portal...")

    response = session.get(
        URL,
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    if get_page_signature(soup) is None:

        raise Exception(
            "GR table not found on the first page."
        )

    # Navigate to requested starting page
    if START_PAGE > 1:

        print(
            f"\nNavigating to page {START_PAGE}..."
        )

        soup = navigate_to_page(
            soup,
            current_page=1,
            target_page=START_PAGE
        )

    # Counters
    total_found = 0

    downloaded = 0

    skipped = 0

    failed = 0

    pages_checked = 0

    visited_pages = set()

    # Process requested pages
    for page_number in range(
        START_PAGE,
        END_PAGE + 1
    ):

        print("\n" + "-" * 45)

        signature = get_page_signature(soup)

        if signature is None:

            print(
                "GR table missing. Stopping."
            )

            break

        if signature in visited_pages:

            print(
                "Repeated page detected. Stopping."
            )

            break

        visited_pages.add(signature)

        pages_checked += 1

        records = extract_records(soup)

        total_found += len(records)

        print(
            f"Page {page_number}: "
            f"{len(records)} matching records"
        )

        # Compare and download
        for record in records:

            result = process_record(
                record,
                existing_records
            )

            if result == "downloaded":
                downloaded += 1

            elif result == "skipped":
                skipped += 1

            elif result == "failed":
                failed += 1

        # Stop after final requested page
        if page_number == END_PAGE:

            print(
                "\nRequested page range completed."
            )

            break

        # Find next page
        next_target = get_next_page_target(soup)

        if not next_target:

            print(
                "\nLast page reached."
            )

            break

        event_target, event_argument = next_target

        data = get_form_data(soup)

        data["__EVENTTARGET"] = event_target

        data["__EVENTARGUMENT"] = event_argument

        response = session.post(
            URL,
            data=data,
            headers={
                "Referer": URL
            },
            timeout=40
        )

        response.raise_for_status()

        new_soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        new_signature = get_page_signature(new_soup)

        if (
            new_signature is None
            or new_signature == signature
        ):

            print(
                "Next page did not load correctly."
            )

            break

        soup = new_soup

        time.sleep(1)

    # Final summary
    print("\n" + "=" * 55)
    print("GR COLLECTION SUMMARY")
    print("=" * 55)

    print(
        f"Requested pages: {START_PAGE} to {END_PAGE}"
    )

    print(
        f"Pages checked: {pages_checked}"
    )

    print(
        f"Matching GR records found: {total_found}"
    )

    print(
        f"New PDFs downloaded: {downloaded}"
    )

    print(
        f"Existing records skipped: {skipped}"
    )

    print(
        f"Failed downloads: {failed}"
    )

    print("-" * 55)

    print(
        f"PDF location: {PDF_DIR}"
    )

    print(
        f"Manifest location: {MANIFEST_FILE}"
    )

    print("=" * 55)

    print(
        "\nGR collection completed."
    )


# ==========================================================
# EXECUTION
# ==========================================================

if __name__ == "__main__":

    try:

        main()

    except KeyboardInterrupt:

        print(
            "\nProcess interrupted by user."
        )

    except Exception as error:

        print(
            f"\nFATAL ERROR: {error}"
        )

        raise

    finally:

        session.close()
