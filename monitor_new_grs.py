
import requests
import csv
import re
import time
import unicodedata

from pathlib import Path
from bs4 import BeautifulSoup
from urllib.parse import urljoin


# ==================================================
# CONFIGURATION
# ==================================================

URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

DEPARTMENT = "उच्च व तंत्र शिक्षण विभाग"

# Change these whenever required
START_PAGE = 8
END_PAGE = 9

DATA_DIR = Path("data")
PDF_DIR = DATA_DIR / "pdfs"
CSV_FILE = DATA_DIR / "download_manifest.csv"

CSV_FIELDS = [
    "unique_code",
    "title",
    "gr_date",
    "pdf_url"
]

# ==================================================
# SESSION
# ==================================================

session = requests.Session()

session.headers.update({
    "User-Agent": "Mozilla/5.0"
})


# ==================================================
# TEXT NORMALIZATION
# ==================================================

def normalize_text(text):

    text = unicodedata.normalize("NFC", text)
    text = text.replace("\xa0", " ")

    return " ".join(text.split())


# ==================================================
# CREATE REQUIRED FOLDERS AND CSV
# ==================================================

def setup_storage():

    PDF_DIR.mkdir(parents=True, exist_ok=True)

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not CSV_FILE.exists():

        with open(
            CSV_FILE,
            "w",
            newline="",
            encoding="utf-8-sig"
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=CSV_FIELDS
            )

            writer.writeheader()

    print("Storage folders ready.")


# ==================================================
# LOAD EXISTING GR RECORDS
# ==================================================

def load_existing_records():

    existing_records = {}

    with open(
        CSV_FILE,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)

        if not reader.fieldnames or "unique_code" not in reader.fieldnames:
            raise ValueError(
                "CSV must contain a unique_code column."
            )

        for row in reader:

            code = normalize_text(
                row.get("unique_code", "")
            )

            if code:
                existing_records[code] = row

    print(
        "Existing GR records loaded:",
        len(existing_records)
    )

    return existing_records


# ==================================================
# ASP.NET FORM DATA
# ==================================================

def get_form_data(soup):

    form = soup.find("form", id="frmMOLSite")

    if not form:
        raise Exception("ASP.NET form not found.")

    data = {}

    for field in form.find_all("input"):

        name = field.get("name")

        if not name:
            continue

        field_type = field.get("type", "text").lower()

        if field_type in [
            "submit", "button", "image", "reset"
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

        selected = field.find("option", selected=True)

        if selected:
            data[name] = selected.get("value", "")

    return data


# ==================================================
# FIND NEXT PAGE
# ==================================================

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

            return match.group(1), match.group(2)

    return None


# ==================================================
# PAGE SIGNATURE
# ==================================================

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


# ==================================================
# NAVIGATE BETWEEN PAGES
# ==================================================

def navigate_to_page(soup, current_page, target_page):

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
            headers={"Referer": URL},
            timeout=40
        )

        response.raise_for_status()

        new_soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        new_signature = get_page_signature(new_soup)

        if new_signature is None:
            raise Exception("GR table missing after navigation.")

        if new_signature == old_signature:
            raise Exception(
                f"Pagination did not change at page {current_page}."
            )

        soup = new_soup

        current_page += 1

        print(f"Navigated to page {current_page}")

        time.sleep(1)

    return soup


# ==================================================
# EXTRACT DEPARTMENT RECORDS
# ==================================================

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

        link = cols[6].find("a", href=True)

        if not link:
            continue

        unique_code = normalize_text(
            cols[3].get_text(strip=True)
        )

        if not unique_code:
            continue

        records.append({

            "unique_code": unique_code,

            "title": normalize_text(
                cols[2].get_text(" ", strip=True)
            ),

            "gr_date": normalize_text(
                cols[4].get_text(strip=True)
            ),

            "pdf_url": urljoin(URL, link["href"])

        })

    return records


# ==================================================
# DOWNLOAD PDF
# ==================================================

def download_pdf(record):

    code = record["unique_code"]
    pdf_url = record["pdf_url"]
    pdf_path = PDF_DIR / f"{code}.pdf"

    if pdf_path.exists():
        with open(pdf_path, "rb") as file:
            if file.read(5) == b"%PDF-":
                print(f"PDF already exists: {code}")
                return True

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

            first_chunk = next(chunks, b"")

            if not first_chunk.startswith(b"%PDF-"):
                raise ValueError(
                    f"Invalid PDF response: {code}"
                )

            with open(pdf_path, "wb") as file:

                file.write(first_chunk)

                for chunk in chunks:
                    if chunk:
                        file.write(chunk)

        print(f"Downloaded: {code}")
        return True

    except Exception as error:

        if pdf_path.exists():
            pdf_path.unlink()

        print(f"Download failed: {code} | {error}")
        return False

# ==================================================
# SAVE NEW RECORDS TO CSV
# ==================================================

def save_record(record, existing_records):

    with open(
        CSV_FILE,
        "a",
        newline="",
        encoding="utf-8git add ."
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=CSV_FIELDS
        )

        writer.writerow({
            field: record.get(field, "")
            for field in CSV_FIELDS
        })

    existing_records[record["unique_code"]] = record


# ==================================================
# MAIN
# ==================================================

def main():

    if START_PAGE < 1 or END_PAGE < START_PAGE:
        raise ValueError("Invalid page range.")

    print("\n===================================")
    print("MAHARASHTRA GR COLLECTION SYSTEM")
    print("===================================\n")

    print(f"Pages to scan: {START_PAGE} to {END_PAGE}")

    setup_storage()

    existing_records = load_existing_records()

    response = session.get(
        URL,
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    # Navigate to starting page
    if START_PAGE > 1:

        print(f"\nNavigating to page {START_PAGE}...\n")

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

    # Process requested pages
    for page_number in range(
        START_PAGE,
        END_PAGE + 1
    ):

        signature = get_page_signature(soup)

        if signature is None:
            print("GR table missing. Stopping.")
            break

        records = extract_records(soup)

        total_found += len(records)

        print(
            f"\nPage {page_number}: "
            f"{len(records)} matching GRs"
        )

        for record in records:

            code = record["unique_code"]

            print(f"\nChecking GR: {code}")

            # Compare with existing CSV
            if code in existing_records:

                print("Already exists. Skipping.")

                skipped += 1
                continue

            # Download new PDF
            success = download_pdf(record)

            if success:

                save_record(
                    record,
                    existing_records
                )

                downloaded += 1

            else:

                failed += 1

        # Stop after requested final page
        if page_number == END_PAGE:
            break

        # Navigate to next page
        next_target = get_next_page_target(soup)

        if not next_target:

            print("\nLast page reached.")
            break

        event_target, event_argument = next_target

        data = get_form_data(soup)

        data["__EVENTTARGET"] = event_target
        data["__EVENTARGUMENT"] = event_argument

        response = session.post(
            URL,
            data=data,
            headers={"Referer": URL},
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

            print("Next page did not load correctly.")
            break

        soup = new_soup

        time.sleep(1)

    # Final summary
    print("\n===================================")
    print("COLLECTION SUMMARY")
    print("===================================")

    print("Pages requested:", START_PAGE, "to", END_PAGE)
    print("Total matching records:", total_found)
    print("New PDFs downloaded:", downloaded)
    print("Existing records skipped:", skipped)
    print("Failed downloads:", failed)

    print("\nPDF folder:", PDF_DIR)
    print("Metadata file:", CSV_FILE)

    print("\nCollection completed.")


if __name__ == "__main__":
    main()
