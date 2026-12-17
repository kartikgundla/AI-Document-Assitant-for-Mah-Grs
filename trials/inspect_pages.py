
import requests
from bs4 import BeautifulSoup

url = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

response = requests.get(url, timeout=30)
soup = BeautifulSoup(response.text, "html.parser")

print("PAGINATION LINKS:\n")

for link in soup.find_all("a", href=True):
    text = link.get_text(" ", strip=True)
    href = link["href"]

    if text or "__doPostBack" in href:
        print("Text:", repr(text))
        print("Link:", href)
        print("-------------------")

print("\nHIDDEN FORM FIELDS:\n")

for field in soup.select("input[type=hidden]"):
    print(field.get("name"), "=", field.get("value", "")[:100])
