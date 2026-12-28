
import json
import os
import re
import time
from datetime import datetime
from io import BytesIO
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit, urlunsplit

from huggingface_hub import CommitOperationAdd, HfApi, hf_hub_download
from playwright.sync_api import sync_playwright

from download import append_manifest, make_pdf_operation


# ============================================================
# CONFIGURATION
# ============================================================

HF_REPO_ID = "Onkar1809/maharashtra-gr-dataset"
HF_REPO_TYPE = "dataset"
METADATA_FILENAME = "metadata.json"

# One Hugging Face commit after every five portal pages.
PAGES_PER_COMMIT = 5

# Inclusive portal-page range to scan. Set END_PAGE to None to scan through
# the final filtered result page. Example for recovery: 31 through 60.
START_PAGE = 512
END_PAGE = 538

PORTAL_URL = "https://gr.maharashtra.gov.in/gr"
DEPARTMENT_MARATHI = "उच्च व तंत्र शिक्षण विभाग"

FROM_DATE = "01/01/2017"
TO_DATE = datetime.now().strftime("%d/%m/%Y")

GR_ID_SELECTOR = 'td[data-l="सांकेतांक क्रमांक"]'

HF_TOKEN = os.getenv("HF_TOKEN")

if not HF_TOKEN:
    raise RuntimeError(
        "HF_TOKEN is missing. Set it in PowerShell first."
    )

api = HfApi(token=HF_TOKEN)


# ============================================================
# HUGGING FACE INVENTORY
# ============================================================

def get_pdf_ids():
    print("\nReading existing PDF filenames from Hugging Face...")

    files = api.list_repo_files(
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
    )

    result = set()

    for path in files:
        match = re.search(
            r"(?:^|/)pdfs/(\d{18})\.pdf$",
            path,
            re.I,
        )

        if match:
            result.add(match.group(1))

    print(f"PDFs already in Hugging Face: {len(result)}")

    return result


def load_metadata():
    print("\nReading metadata.json from Hugging Face...")

    path = hf_hub_download(
        repo_id=HF_REPO_ID,
        filename=METADATA_FILENAME,
        repo_type=HF_REPO_TYPE,
        token=HF_TOKEN,
    )

    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("metadata.json must contain a JSON list.")

    print(f"Existing metadata records: {len(data)}")

    return data


def clean_metadata(metadata):
    """Keep exactly the six agreed metadata fields."""

    fields = (
        "gr_id",
        "title",
        "department",
        "gr_date",
        "language",
        "pdf_path",
    )

    cleaned = []
    seen = set()
    for record in metadata:
        if not isinstance(record, dict):
            continue
        gr_id = record.get("gr_id")
        if not gr_id or gr_id in seen:
            continue
        seen.add(gr_id)
        cleaned.append({key: record.get(key) for key in fields})
    return cleaned


# ============================================================
# HUGGING FACE BATCH COMMIT
# ============================================================

def commit_batch(
    pending_operations,
    metadata,
    pending_manifest_rows,
    batch_label,
):
    """
    Upload all staged PDFs and updated metadata.json
    in one Hugging Face commit.
    """

    operations = list(pending_operations)

    clean = clean_metadata(metadata)

    if batch_label["metadata_changed"]:
        payload = json.dumps(
            clean,
            ensure_ascii=False,
            indent=4,
        ).encode("utf-8")

        operations.append(
            CommitOperationAdd(
                path_in_repo=METADATA_FILENAME,
                path_or_fileobj=BytesIO(payload),
            )
        )

    if not operations:
        print(
            "\nNo Hugging Face changes in this batch. "
            "No commit needed."
        )
        return

    print(
        f"\nCommitting batch: {batch_label['pages']} page(s), "
        f"{len(pending_operations)} PDF(s), "
        f"metadata changed={batch_label['metadata_changed']}..."
    )

    # The only Hugging Face write operation.
    api.create_commit(
        repo_id=HF_REPO_ID,
        repo_type=HF_REPO_TYPE,
        operations=operations,
        commit_message=(
            f"Add GR PDFs and metadata after portal pages "
            f"{batch_label['start_page']}-"
            f"{batch_label['end_page']}"
        ),
    )

    # Update manifest only after successful HF commit.
    for row in pending_manifest_rows:
        try:
            append_manifest(
                row["gr_id"],
                row["department"],
                row["repository_path"],
                "success (uploaded to Hugging Face)",
            )
        except Exception as exc:
            print(
                f"Manifest update failed for {row['gr_id']}: {exc}"
            )

    print("Batch committed successfully.")


# ============================================================
# PORTAL SEARCH FORM
# ============================================================

def configure_search_form(page):
    """
    Fill the portal search form.
    User manually verifies remaining selections,
    solves CAPTCHA and clicks Search.
    """

    page.goto(
        PORTAL_URL,
        wait_until="domcontentloaded",
        timeout=60000,
    )

    department_select = None

    for select in page.locator("select").all():
        try:
            options = select.locator("option").all_inner_texts()

            if any(
                DEPARTMENT_MARATHI in option
                for option in options
            ):
                department_select = select
                break

        except Exception:
            continue

    if department_select is None:
        raise RuntimeError(
            "Could not find the department dropdown containing "
            f"'{DEPARTMENT_MARATHI}'."
        )

    option_values = department_select.locator(
        "option"
    ).evaluate_all(
        """
        opts => opts.map(o => ({
            text: o.textContent.trim(),
            value: o.value
        }))
        """
    )

    selected_value = next(
        (
            item["value"]
            for item in option_values
            if DEPARTMENT_MARATHI in item["text"]
        ),
        None,
    )

    if not selected_value:
        raise RuntimeError(
            "Could not identify the department option value."
        )

    department_select.select_option(selected_value)

    date_inputs = page.locator("input").evaluate_all(
        """
        inputs => inputs.map((el, index) => {
            const parentText =
                (el.parentElement?.innerText || '').trim();

            const grandText =
                (el.parentElement?.parentElement?.innerText || '').trim();

            return {
                index,
                type: el.type,
                context: (parentText + ' ' + grandText).slice(0, 250)
            };
        })
        """
    )

    from_index = None
    to_index = None

    for item in date_inputs:
        context = item["context"]

        if "दिनांकापासून" in context:
            from_index = item["index"]

        elif "दिनांकापर्यंत" in context:
            to_index = item["index"]

    if from_index is None or to_index is None:
        raise RuntimeError(
            "Could not identify the From/To date fields. "
            f"Portal input details: {date_inputs}"
        )

    inputs = page.locator("input")

    for locator, date_value in (
        (inputs.nth(from_index), FROM_DATE),
        (inputs.nth(to_index), TO_DATE),
    ):
        input_type = locator.get_attribute("type") or "text"

        if input_type == "date":
            parsed = datetime.strptime(
                date_value,
                "%d/%m/%Y",
            )

            locator.fill(parsed.strftime("%Y-%m-%d"))

        else:
            locator.fill(date_value)

    print("\nSearch form values entered:")
    print("Department:", DEPARTMENT_MARATHI)
    print("From:", FROM_DATE)
    print("To:", TO_DATE)
    print("Date type: शासन निर्णय दिनांक")
    print("Type: All types")
    print("Keywords/title/GR number: blank")

    print(
        "\nVerify the date type and All types selection in the browser."
    )

    print(
        "Solve CAPTCHA and click Search."
    )

    input(
        "\nPress ENTER after the filtered results table is visible..."
    )


# ============================================================
# PAGINATION
# ============================================================

def get_current_page_number(page):
    """
    The first results page may have no page parameter.
    Subsequent pages use the portal's page URL parameter.
    """

    query = parse_qs(urlsplit(page.url).query)

    value = query.get("page", [None])[0]

    if value and str(value).isdigit():
        return int(value)

    return 1


def get_total_pages(page):
    """
    Read total pages from portal text.
    If unavailable, inspect pagination link URLs.
    """

    body_text = page.locator("body").inner_text()

    match = re.search(
        r"पान\s*[\d,]+\s*पैकी\s*([\d,]+)",
        body_text,
    )

    if match:
        return int(match.group(1).replace(",", ""))

    # Fallback: inspect page-number links.
    maximum_page = 1

    for link in page.locator("a").all():
        href = link.get_attribute("href")

        if not href:
            continue

        query = parse_qs(
            urlsplit(urljoin(page.url, href)).query
        )

        value = query.get("page", [None])[0]

        if value and value.isdigit():
            maximum_page = max(maximum_page, int(value))

    if maximum_page > 1:
        return maximum_page

    raise RuntimeError(
        "Could not determine the total number of result pages."
    )


def navigate_to_page(page, page_number):
    """
    Open each target page using the portal's own pagination href.
    Clicking the Next link can redirect back to page 1 on later pages.
    """

    try:
        current_page = get_current_page_number(page)

        if current_page == page_number:
            return True

        if current_page > page_number:
            print(
                f"Unexpected current page: {current_page}"
            )
            return False

        # Jump directly to the requested page while preserving the complete
        # filtered-search query. This avoids replaying pages 1..30 when a
        # recovery run starts at page 31 or later.
        current_url = urlsplit(page.url)
        query = parse_qs(current_url.query)
        query["page"] = [str(page_number)]
        target_url = urlunsplit(
            (
                current_url.scheme,
                current_url.netloc,
                current_url.path,
                urlencode(query, doseq=True),
                current_url.fragment,
            )
        )

        print(f"Opening page {page_number} directly...")
        page.goto(
            target_url,
            wait_until="domcontentloaded",
            timeout=70000,
        )
        page.wait_for_url(
            lambda url: (
                parse_qs(urlsplit(url).query).get("page", ["1"])[0]
                == str(page_number)
            ),
            timeout=30000,
        )
        page.locator(GR_ID_SELECTOR).first.wait_for(
            state="attached",
            timeout=30000,
        )

        if get_current_page_number(page) != page_number:
            print(
                f"Page verification failed. Expected {page_number}, "
                f"got {get_current_page_number(page)}."
            )
            return False

        print(f"Successfully opened page {page_number}.")
        return True

        while current_page < page_number:

            expected_page = current_page + 1

            # Preserve every active search parameter and change only page.
            # Pagination hrefs may omit the date range and reset the search.
            current_url = urlsplit(page.url)
            query = parse_qs(current_url.query)
            query["page"] = [str(expected_page)]
            target_url = urlunsplit(
                (
                    current_url.scheme,
                    current_url.netloc,
                    current_url.path,
                    urlencode(query, doseq=True),
                    current_url.fragment,
                )
            )

            print(
                f"Navigating from page {current_page} "
                f"to page {expected_page}..."
            )
            page.goto(
                target_url,
                wait_until="domcontentloaded",
                timeout=70000,
            )
            page.wait_for_url(
                lambda url: (
                    parse_qs(urlsplit(url).query)
                    .get("page", ["1"])[0]
                    == str(expected_page)
                ),
                timeout=30000,
            )
            page.locator(GR_ID_SELECTOR).first.wait_for(
                state="attached",
                timeout=30000,
            )
            current_page = get_current_page_number(page)
            if current_page != expected_page:
                return False
            continue

            next_links = page.locator("a").filter(
                has_text=re.compile(r"पुढील")
            )

            next_link = None

            for index in range(next_links.count() - 1, -1, -1):
                candidate = next_links.nth(index)

                if not candidate.is_visible():
                    continue

                href = candidate.get_attribute("href")

                if not href:
                    continue

                target_url = urljoin(page.url, href)

                target_query = parse_qs(
                    urlsplit(target_url).query
                )

                target_page = target_query.get(
                    "page", [None]
                )[0]

                if target_page and target_page.isdigit():
                    if int(target_page) == expected_page:
                        next_link = candidate
                        break

            if next_link is None:
                print(
                    f"Could not find the Next link for page "
                    f"{expected_page}."
                )
                return False

            print(
                f"Navigating from page {current_page} "
                f"to page {expected_page}..."
            )

            # Use the exact href exposed by the portal instead of clicking.
            # The portal's click handler can reset the browser to page 1
            # after page 30, while the href remains the correct target.
            target_url = urljoin(
                page.url,
                next_link.get_attribute("href"),
            )
            page.goto(
                target_url,
                wait_until="domcontentloaded",
                timeout=70000,
            )

            # Wait for the portal's actual page URL to change.
            page.wait_for_url(
                lambda url: (
                    parse_qs(urlsplit(url).query)
                    .get("page", ["1"])[0]
                    == str(expected_page)
                ),
                timeout=30000,
            )

            page.wait_for_load_state(
                "domcontentloaded",
                timeout=30000,
            )

            page.locator(
                GR_ID_SELECTOR
            ).first.wait_for(
                state="attached",
                timeout=30000,
            )

            time.sleep(1)

            current_page = get_current_page_number(page)

            if current_page != expected_page:
                print(
                    f"Page verification failed. "
                    f"Expected {expected_page}, "
                    f"got {current_page}."
                )
                return False

        print(
            f"Successfully opened page {page_number}."
        )

        return True

    except Exception as exc:
        print(
            f"Navigation failed for page {page_number}: {exc}"
        )
        return False


# ============================================================
# EXTRACT PORTAL RECORDS
# ============================================================

def extract_page_records(page):

    return page.locator("tr").evaluate_all(
        """
        rows => rows.map(row => {
            const getText = selector => {
                const el = row.querySelector(selector);
                return el ? el.innerText.trim() : '';
            };

            const links = [
                ...row.querySelectorAll('td.dl a')
            ].map(a => ({
                text: a.innerText.trim(),
                href: a.href
            }));

            return {
                gr_id: getText(
                    'td[data-l="सांकेतांक क्रमांक"]'
                ),
                title: getText(
                    'td[data-l="शीर्षक"]'
                ),
                department: getText(
                    'td[data-l="विभागाचे नाव"]'
                ),
                date: getText(
                    'td[data-l="दिनांक"]'
                ),
                links
            };
        }).filter(record => record.gr_id)
        """
    )


def convert_date(value):

    value = (value or "").strip()

    for fmt in (
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(
                value,
                fmt,
            ).strftime("%Y-%m-%d")

        except ValueError:
            pass

    return None


def select_pdf_link(links):

    for link in links:
        if "मराठी" in link["text"]:
            return link, "Marathi"

    for link in links:
        if "इंग्रजी" in link["text"]:
            return link, "English"

    if links:
        return links[0], None

    return None, None


# ============================================================
# PROCESS ONE RECORD
# ============================================================

def process_record(
    record,
    pdf_ids,
    metadata,
    metadata_by_id,
    browser_cookies,
    pending_operations,
    pending_manifest_rows,
):

    gr_id = (record.get("gr_id") or "").strip()

    if not re.fullmatch(r"\d{18}", gr_id):
        return False

    title = (record.get("title") or "").strip()

    department = (
        record.get("department") or ""
    ).strip()

    gr_date = convert_date(record.get("date"))

    pdf_link, language = select_pdf_link(
        record.get("links") or []
    )

    if not title or not department or not gr_date:
        print(
            f"Skipping incomplete portal record: {gr_id}"
        )
        return False

    # Download only when the PDF does not already exist in HF.
    if gr_id not in pdf_ids:

        if not pdf_link:
            print(
                f"PDF link missing for {gr_id}. "
                "Metadata will not be saved."
            )

            append_manifest(
                gr_id,
                "Higher_and_Technical_Education_Department",
                f"pdfs/{gr_id}.pdf",
                "failed (PDF link missing)",
            )

            return False

        print(
            f"\nPDF missing in Hugging Face: {gr_id}"
        )

        ok, status, hf_path, operation = make_pdf_operation(
            gr_id=gr_id,
            pdf_url=pdf_link["href"],
            browser_cookies=browser_cookies,
        )

        print("Download result:", status)

        if not ok:
            append_manifest(
                gr_id,
                "Higher_and_Technical_Education_Department",
                hf_path,
                status,
            )

            print(
                f"PDF download failed; metadata not added: {gr_id}"
            )

            return False

        pending_operations.append(operation)

        pending_manifest_rows.append({
            "gr_id": gr_id,
            "department": (
                "Higher_and_Technical_Education_Department"
            ),
            "repository_path": hf_path,
        })

        # Prevent duplicate operations in this run.
        pdf_ids.add(gr_id)

    official = {
        "gr_id": gr_id,
        "title": title,
        "department": department,
        "gr_date": gr_date,
        "language": language,
        "pdf_path": f"pdfs/{gr_id}.pdf",
    }

    existing = metadata_by_id.get(gr_id)

    if existing:

        changed = False

        for key, value in official.items():

            # Never erase a known language with None.
            if (
                value is not None
                and value != ""
                and existing.get(key) != value
            ):
                existing[key] = value
                changed = True

        if not changed:
            return False

        updated = existing

    else:

        updated = official

        metadata.append(updated)
        metadata_by_id[gr_id] = updated

        changed = True

    print("\n" + "-" * 55)
    print("METADATA STAGED:", gr_id)
    print("Title:", title)
    print("Department:", department)
    print("Date:", gr_date)
    print("Language:", updated.get("language"))
    print("PDF:", updated["pdf_path"])
    print("Waiting for the five-page batch commit.")

    return changed


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 65)
    print("MAHARASHTRA GR PORTAL - PDF AND METADATA COLLECTION")
    print("=" * 65)

    print("Department:", DEPARTMENT_MARATHI)
    print("Date range:", FROM_DATE, "to", TO_DATE)
    print(
        "Hugging Face commit frequency:",
        PAGES_PER_COMMIT,
        "pages",
    )

    pdf_ids = get_pdf_ids()

    metadata = clean_metadata(load_metadata())
    original_metadata_count = len(metadata)
    metadata = [
        item for item in metadata
        if item.get("gr_id") in pdf_ids
    ]

    metadata_by_id = {
        item["gr_id"]: item
        for item in metadata
        if item.get("gr_id")
    }

    scanned_pages = 0
    scanned_records = 0
    metadata_updates = 0
    errors = 0

    pending_operations = []
    pending_manifest_rows = []

    batch = {
        "metadata_changed": len(metadata) != original_metadata_count,
        "pages": 0,
        "start_page": None,
        "end_page": None,
    }

    # Prevent a failed five-page commit from being retried
    # immediately in the cleanup section.
    batch_commit_attempted = False

    browser = None

    try:

        with sync_playwright() as playwright:

            browser = playwright.chromium.launch(
                headless=False
            )

            context = browser.new_context(
                viewport={
                    "width": 1440,
                    "height": 1000,
                }
            )

            page = context.new_page()

            configure_search_form(page)

            page.wait_for_selector(
                GR_ID_SELECTOR,
                state="attached",
                timeout=30000,
            )

            total_pages = get_total_pages(page)

            print(
                f"\nTotal filtered result pages: {total_pages}"
            )

            if START_PAGE < 1:
                raise ValueError("START_PAGE must be at least 1.")

            effective_end_page = (
                total_pages
                if END_PAGE is None
                else min(END_PAGE, total_pages)
            )

            if START_PAGE > effective_end_page:
                raise ValueError(
                    f"Invalid page range: {START_PAGE}-{effective_end_page}."
                )

            print(
                f"Scanning filtered pages {START_PAGE}-"
                f"{effective_end_page}."
            )

            if START_PAGE > 1:
                success = navigate_to_page(page, START_PAGE)
                if not success:
                    raise RuntimeError(
                        f"Could not reach configured start page {START_PAGE}."
                    )

            for page_number in range(
                START_PAGE,
                effective_end_page + 1,
            ):

                if page_number > START_PAGE:

                    success = navigate_to_page(
                        page,
                        page_number,
                    )

                    if not success:
                        print(
                            f"\nStopping safely. "
                            f"Could not reach page {page_number}."
                        )
                        break

                scanned_pages += 1

                records = extract_page_records(page)

                cookies = context.cookies()

                print(
                    f"\nPage {page_number}/{total_pages} "
                    f"| Results: {len(records)}"
                )

                if batch["start_page"] is None:
                    batch["start_page"] = page_number

                batch["end_page"] = page_number
                batch["pages"] += 1

                for record in records:

                    scanned_records += 1

                    try:

                        changed = process_record(
                            record,
                            pdf_ids,
                            metadata,
                            metadata_by_id,
                            cookies,
                            pending_operations,
                            pending_manifest_rows,
                        )

                        if changed:
                            metadata_updates += 1
                            batch["metadata_changed"] = True

                    except KeyboardInterrupt:
                        raise

                    except Exception as exc:
                        errors += 1

                        print(
                            f"Error processing GR "
                            f"{record.get('gr_id')}: {exc}"
                        )

                # Commit after each group of five pages.
                if batch["pages"] == PAGES_PER_COMMIT:

                    batch_commit_attempted = True

                    commit_batch(
                        pending_operations,
                        metadata,
                        pending_manifest_rows,
                        batch,
                    )

                    pending_operations.clear()
                    pending_manifest_rows.clear()

                    batch = {
                        "metadata_changed": False,
                        "pages": 0,
                        "start_page": None,
                        "end_page": None,
                    }

                    batch_commit_attempted = False

            if scanned_pages == effective_end_page - START_PAGE + 1:
                print(
                    "\nAll configured filtered result pages have been scanned."
                )
            else:
                print(
                    f"\nScan stopped after {scanned_pages} configured pages "
                    f"({START_PAGE}-{effective_end_page})."
                )

    except KeyboardInterrupt:

        print(
            "\nCtrl+C detected. Saving the current partial batch..."
        )

    except Exception as exc:

        print(
            f"\nSCAN STOPPED: {exc}"
        )

        print(
            "The next run starts at page 1 and skips "
            "already committed PDFs and unchanged metadata."
        )

    finally:

        # Commit any remaining partial batch, unless a full batch
        # commit was already attempted and failed.
        if (
            batch["pages"] > 0
            and not batch_commit_attempted
        ):

            try:

                commit_batch(
                    pending_operations,
                    metadata,
                    pending_manifest_rows,
                    batch,
                )

            except Exception as exc:

                print(
                    "\nFINAL BATCH COMMIT FAILED:",
                    exc,
                )

                print(
                    "The current batch was not confirmed on "
                    "Hugging Face. It can be collected again "
                    "on the next run."
                )

        if browser is not None:

            try:
                browser.close()

            except Exception:
                pass

    print("\n" + "=" * 65)
    print("RUN SUMMARY")
    print("=" * 65)

    print("Pages scanned:", scanned_pages)
    print("Portal records scanned:", scanned_records)
    print(
        "Metadata records added/updated:",
        metadata_updates,
    )
    print("Record errors:", errors)
    print(
        "PDF IDs known in Hugging Face or staged:",
        len(pdf_ids),
    )


if __name__ == "__main__":
    main()
