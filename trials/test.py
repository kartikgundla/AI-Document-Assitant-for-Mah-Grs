
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

session = requests.Session()

# Step 1: Open first page
response = session.get(url, timeout=30)
response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")

form = soup.find("form", id="frmMOLSite")

if not form:
    print("Form not found!")
    exit()

# Step 2: Collect form values
data = {}

for field in form.find_all(["input", "select", "textarea"]):
    name = field.get("name")

    if not name:
        continue

    if field.name == "input":
        field_type = field.get("type", "text").lower()

        if field_type in ["submit", "button", "image", "reset"]:
            continue

        if field_type in ["radio", "checkbox"]:
            if not field.has_attr("checked"):
                continue

        data[name] = field.get("value", "")

    elif field.name == "select":
        selected = field.find("option", selected=True)
        if selected:
            data[name] = selected.get("value", "")
        else:
            option = field.find("option")
            if option:
                data[name] = option.get("value", "")

    elif field.name == "textarea":
        data[name] = field.get_text()

# Step 3: Request page 2
data["__EVENTTARGET"] = "ctl00$SitePH$ucPaging$p4"
data["__EVENTARGUMENT"] = ""

post_url = urljoin(url, form.get("action", ""))

headers = {
    "Referer": url,
    "Origin": "https://gr.maharashtra.gov.in"
}

page2_response = session.post(
    post_url,
    data=data,
    headers=headers,
    timeout=30
)

page2_response.raise_for_status()

# Step 4: Inspect page 2
soup2 = BeautifulSoup(page2_response.text, "html.parser")

table = soup2.find("table", id="SitePH_dgvDocuments")

if table:
    rows = table.find_all("tr")

    print("Page 2 response received!")
    print("Records found:", len(rows) - 1)

    for row in rows[1:]:
        columns = row.find_all("td")

        if len(columns) >= 4:
            print(
                "Department:", columns[1].get_text(" ", strip=True),
                "| Unique Code:", columns[3].get_text(strip=True)
            )
else:
    print("GR table not found in page 2 response.")
    print("Response length:", len(page2_response.text))
