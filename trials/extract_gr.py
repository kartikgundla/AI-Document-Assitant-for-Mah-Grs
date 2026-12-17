
import requests
from bs4 import BeautifulSoup
from pathlib import Path

url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

# Create PDF storage folder
download_folder = Path("GR_Documents")
download_folder.mkdir(exist_ok=True)

response = requests.get(url, timeout=30)
response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")
table = soup.find("table", id="SitePH_dgvDocuments")

department_required = "उच्च व तंत्र शिक्षण विभाग"

for row in table.find_all("tr"):
    columns = row.find_all("td")

    if len(columns) < 7:
        continue

    department = columns[1].get_text(" ", strip=True)

    if department == department_required:

        title = columns[2].get_text(" ", strip=True)
        unique_code = columns[3].get_text(strip=True)
        gr_date = columns[4].get_text(strip=True)

        link = columns[6].find("a", href=True)

        if not link:
            continue

        pdf_url = requests.compat.urljoin(url, link["href"])

        pdf_path = download_folder / f"{unique_code}.pdf"

        if pdf_path.exists():
            print("Already downloaded:", unique_code)
            continue

        pdf_response = requests.get(pdf_url, timeout=60)
        pdf_response.raise_for_status()

        if not pdf_response.content.startswith(b"%PDF"):
            print("Invalid PDF:", unique_code)
            continue

        pdf_path.write_bytes(pdf_response.content)

        print("\nNew GR downloaded!")
        print("Unique Code:", unique_code)
        print("Date:", gr_date)
        print("Title:", title)
        print("Saved:", pdf_path)
