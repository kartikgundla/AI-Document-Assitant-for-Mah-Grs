
import requests
from bs4 import BeautifulSoup

url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

session = requests.Session()
response = session.get(url, timeout=30)

soup = BeautifulSoup(response.text, "html.parser")

# Inspect forms
for form in soup.find_all("form"):
    print("\nFORM DETAILS")
    print("Name:", form.get("name"))
    print("ID:", form.get("id"))
    print("Method:", form.get("method"))
    print("Action:", form.get("action"))

# Inspect all input fields
print("\nINPUT FIELDS")

for field in soup.find_all("input"):
    print(
        "Name:", field.get("name"),
        "| Type:", field.get("type"),
        "| Value:", field.get("value", "")[:80]
    )

# Inspect pagination controls
print("\nPAGINATION CONTROLS")

for link in soup.find_all("a", href=True):
    if "__doPostBack" in link["href"]:
        print(link.get_text(" ", strip=True), "=>", link["href"])

# Count records on current page
table = soup.find("table", id="SitePH_dgvDocuments")

if table:
    rows = table.find_all("tr")
    print("\nRecords on current page:", len(rows) - 1)
