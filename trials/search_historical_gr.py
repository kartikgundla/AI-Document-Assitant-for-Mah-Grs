
import csv
import re
import time
from pathlib import Path
from datetime import date

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


# ============================================================
# CONFIGURATION
# ============================================================

URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

DEPARTMENT = "उच्च व तंत्र शिक्षण विभाग"
DEPARTMENT_SLUG = "Higher_and_Technical_Education_Department"

MANIFEST = Path("download_manifest.csv")
PDF_FOLDER = Path("data/pdfs")

# Search historical records year by year.
START_YEAR = 2000
END_YEAR = date.today().year

# Existing manifest columns. Do not change these.
COLUMNS = [
    "gr_id",
    "department",
    "repository_path",
    "local_path",
    "status"
]


# ============================================================
# INITIALIZATION
# ============================================================

PDF_FOLDER.mkdir(parents=True, exist_ok=True)

if not MANIFEST.exists():
    with MANIFEST.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()


def load_manifest():
    records = {}

    with MANIFEST.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)

        for row in reader:
            row = {
                str(k).strip(): str(v or "").strip()
                for k, v in row.items()
                if k is not None
            }

            gr_id = row.get("gr_id")

            if gr_id:
                records[gr_id] = row

    return records


manifest_records = load_manifest()


def save_manifest():
    with MANIFEST.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()

        for record in manifest_records.values():
            writer.writerow({
                column: record.get(column, "")
                for column in COLUMNS
            })


def record_success(gr_id):
    local_path = PDF_FOLDER / f"{gr_id}.pdf"

    manifest_records[gr_id] = {
        "gr_id": gr_id,
        "department": DEPARTMENT_SLUG,
        "repository_path": (
            f"GRs/{DEPARTMENT_SLUG}/{gr_id}.pdf.mr.txt"
        ),
        "local_path": str(local_path).replace("/", "\\"),
        "status": "success"
    }

    save_manifest()


# ============================================================
# FORM HELPERS
# ============================================================

def find_department_dropdown(page):
    selects = page.locator("select")

    for i in range(selects.count()):
        select = selects.nth(i)

        options = select.locator("option").all_text_contents()

        if any(DEPARTMENT in option for option in options):
            return select

    raise RuntimeError(
        "Could not find the department dropdown."
    )

def find_date_inputs(page):

    print("Selecting date filter...")

    # Select निर्मिती दिनांक
    radio = page.locator("#SitePH_rblDateFilter_1")

    radio.evaluate("(el) => el.click()")

    page.wait_for_timeout(1000)

    from_date = page.locator("#SitePH_txtFromDate")
    to_date = page.locator("#SitePH_txtToDate")

    print("From date visible:", from_date.is_visible())
    print("To date visible:", to_date.is_visible())

    if not from_date.is_visible() or not to_date.is_visible():
        raise RuntimeError(
            "Date fields are still hidden after selecting the date filter."
        )

    return [from_date, to_date]

def set_date(locator, value):

    year, month, day = value.split("-")

    formatted_date = f"{day}/{month}/{year}"

    locator.fill(formatted_date)

    # Trigger events expected by the date-picker.
    locator.dispatch_event("change")
    locator.dispatch_event("blur")


def find_search_button(page):
    for text in ["शोधा", "Search", "शोध"]:
        button = page.get_by_text(text, exact=True)

        if button.count():
            return button.first

    raise RuntimeError("Could not find the Search button.")


# ============================================================
# RESULT EXTRACTION
# ============================================================

def extract_rows(page):
    results = []

    tables = page.locator("table")

    for table_index in range(tables.count()):
        rows = tables.nth(table_index).locator("tr")

        for row_index in range(rows.count()):
            row = rows.nth(row_index)

            text = row.inner_text()

            # GR unique codes are 18-digit numbers.
            match = re.search(r"\b\d{18}\b", text)

            if not match:
                continue

            gr_id = match.group(0)

            links = row.locator("a")

            pdf_link = None

            for link_index in range(links.count()):
                link = links.nth(link_index)
                href = link.get_attribute("href") or ""

                if (
                    ".pdf" in href.lower()
                    or "pdf" in href.lower()
                    or "download" in href.lower()
                ):
                    pdf_link = link
                    break

            if pdf_link:
                results.append({
                    "gr_id": gr_id,
                    "link": pdf_link
                })

    return results


def download_pdf(context, result):
    gr_id = result["gr_id"]
    destination = PDF_FOLDER / f"{gr_id}.pdf"

    if destination.exists() and destination.stat().st_size > 0:
        record_success(gr_id)
        return True

    link = result["link"]
    href = link.get_attribute("href") or ""

    try:
        if href and not href.lower().startswith("javascript:"):
            full_url = link.evaluate(
                "(el) => el.href"
            )

            response = context.request.get(
                full_url,
                timeout=60000
            )

            if response.ok:
                content = response.body()

                if content[:4] == b"%PDF":
                    destination.write_bytes(content)
                    record_success(gr_id)
                    return True

        # Some portals use JavaScript postbacks for PDF downloads.
        with link.page.expect_download(timeout=30000) as download_info:
            link.click()

        download = download_info.value
        download.save_as(str(destination))

        if destination.exists() and destination.stat().st_size > 0:
            record_success(gr_id)
            return True

    except Exception as error:
        print(f"Download failed for {gr_id}: {error}")

    return False


# ============================================================
# PAGINATION
# ============================================================

def find_next_button(page):
    patterns = [
        re.compile(r"next", re.I),
        re.compile(r"पुढील"),
        re.compile(r"अग्रिम"),
        re.compile(r"»"),
        re.compile(r">")
    ]

    for pattern in patterns:
        locator = page.get_by_text(pattern)

        for i in range(locator.count()):
            element = locator.nth(i)

            try:
                if element.is_visible() and element.is_enabled():
                    return element
            except Exception:
                pass

    return None


def process_results(context, page, downloaded_ids):
    page_number = 1

    while True:
        print(f"\nProcessing results page {page_number}...")

        results = extract_rows(page)

        print(f"Records found on page: {len(results)}")

        for result in results:
            gr_id = result["gr_id"]

            if gr_id in downloaded_ids:
                continue

            if gr_id in manifest_records:
                continue

            print(f"Downloading GR: {gr_id}")

            if download_pdf(context, result):
                downloaded_ids.add(gr_id)
                print("Downloaded successfully.")
            else:
                print("Download unsuccessful.")

        next_button = find_next_button(page)

        if next_button is None:
            break

        try:
            next_button.click(timeout=5000)
            page.wait_for_timeout(2500)
            page_number += 1
        except Exception:
            break


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 60)
    print("MAHARASHTRA GR HISTORICAL COLLECTION")
    print("=" * 60)

    print("Existing manifest records:", len(manifest_records))
    print("PDF directory:", PDF_FOLDER)

    downloaded_ids = set()

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=False,
            slow_mo=150
        )

        context = browser.new_context(
            accept_downloads=True
        )

        page = context.new_page()

        print("\nOpening Maharashtra GR portal...")

        page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        page.wait_for_timeout(4000)

        department_dropdown = find_department_dropdown(page)

        options = department_dropdown.locator("option").all()

        department_value = None

        for option in options:
            label = (option.inner_text() or "").strip()

            if DEPARTMENT in label:
                department_value = option.get_attribute("value")
                break

        if department_value is None:
            raise RuntimeError(
                f"Department not found: {DEPARTMENT}"
            )

        department_dropdown.select_option(value=department_value)

        print("\nDepartment selected.")

        date_inputs = find_date_inputs(page)

        search_button = find_search_button(page)

        print("\nThe search form has been identified.")
        print("Historical searches will run one year at a time.")

        for year in range(START_YEAR, END_YEAR + 1):

            print("\n" + "=" * 60)
            print(f"SEARCHING YEAR: {year}")
            print("=" * 60)

            # Reload the portal for a fresh search form.
            if year != START_YEAR:
                page.goto(
                    URL,
                    wait_until="domcontentloaded",
                    timeout=60000
                )

                page.wait_for_timeout(2500)

                department_dropdown = find_department_dropdown(page)
                options = department_dropdown.locator("option").all()

                department_value = None

                for option in options:
                    label = (option.inner_text() or "").strip()

                    if DEPARTMENT in label:
                        department_value = option.get_attribute("value")
                        break

                if department_value is None:
                    raise RuntimeError(
                        f"Department not found: {DEPARTMENT}"
                    )

                department_dropdown.select_option(value=department_value)
                date_inputs = find_date_inputs(page)
                search_button = find_search_button(page)

            set_date(date_inputs[0], f"{year}-01-01")
            set_date(date_inputs[1], f"{year}-12-31")

            print("\nPlease check the browser.")
            print("If CAPTCHA is displayed, solve it manually.")
            input("Press ENTER in PowerShell when ready to search...")

            search_button.click()

            try:
                page.wait_for_load_state(
                    "domcontentloaded",
                    timeout=30000
                )
            except PlaywrightTimeoutError:
                pass

            page.wait_for_timeout(3000)

            process_results(
                context,
                page,
                downloaded_ids
            )

            print(f"\nYear {year} processing finished.")

            save_manifest()

        browser.close()

    print("\n" + "=" * 60)
    print("COLLECTION FINISHED")
    print("=" * 60)

    print("New PDFs downloaded:", len(downloaded_ids))
    print("Total manifest records:", len(manifest_records))
    print("PDF folder:", PDF_FOLDER)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nFATAL ERROR:", error)
        print("Your existing manifest has not been intentionally deleted.")
        raise
