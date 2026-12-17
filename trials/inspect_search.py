
import requests
from bs4 import BeautifulSoup

url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

session = requests.Session()
response = session.get(url, timeout=30)
response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")

form = soup.find("form", id="frmMOLSite")

if not form:
    print("Search form not found!")
    exit()

print("\n========== SEARCH CONTROLS ==========\n")

for field in form.find_all(["input", "select", "textarea", "button"]):

    name = field.get("name")
    field_id = field.get("id")
    field_type = field.get("type", field.name)

    print("\nName:", name)
    print("ID:", field_id)
    print("Type:", field_type)

    if field.name == "select":
        print("OPTIONS:")

        for option in field.find_all("option"):
            print(
                "  Text:", option.get_text(strip=True),
                "| Value:", option.get("value")
            )

    elif field.name == "input":
        print("Value:", field.get("value", ""))

print("\n========== END ==========")
