
import requests
from bs4 import BeautifulSoup

url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

session = requests.Session()

response = session.get(url, timeout=30)
response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")
form = soup.find("form", id="frmMOLSite")

data = {}

# Collect current form values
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

    elif field.name == "textarea":
        data[name] = field.get_text()

# Select Higher and Technical Education
data["ctl00$SitePH$ddlDepartmentType"] = "08"

# Submit the search button
data["ctl00$SitePH$btnSearch"] = "शोधा"

post_url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

result = session.post(
    post_url,
    data=data,
    headers={"Referer": url},
    timeout=40
)

print("Response status:", result.status_code)
print("Response URL:", result.url)

with open("search_response.html", "w", encoding="utf-8") as file:
    file.write(result.text)

print("Response saved to search_response.html")
result_soup = BeautifulSoup(result.text, "html.parser")

table = result_soup.find(
    "table",
    id="SitePH_dgvDocuments"
)

if table:
    rows = table.find_all("tr")

    print("Search response received!")
    print("Records on page:", len(rows) - 1)

    for row in rows[1:]:
        columns = row.find_all("td")

        if len(columns) >= 4:
            print(
                "Department:", columns[1].get_text(" ", strip=True),
                "| Code:", columns[3].get_text(strip=True)
            )
else:
    print("GR table not found.")

print("\nResponse status:", result.status_code)
