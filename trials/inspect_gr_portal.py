
from playwright.sync_api import sync_playwright
from pathlib import Path
import json

URL = "https://gr.maharashtra.gov.in/1145/Government-Resolutions"

OUTPUT_DIR = Path("data/portal_inspection")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def inspect_portal(page):

    print("\n" + "=" * 55)
    print("MAHARASHTRA GR PORTAL INSPECTION")
    print("=" * 55)

    print("\nPAGE TITLE:", page.title())
    print("CURRENT URL:", page.url)

    # Inspect input fields
    print("\n--- INPUT FIELDS ---")

    inputs = page.locator("input").all()

    for item in inputs:
        print({
            "type": item.get_attribute("type"),
            "name": item.get_attribute("name"),
            "id": item.get_attribute("id"),
            "placeholder": item.get_attribute("placeholder"),
            "value": item.get_attribute("value")
        })

    # Inspect dropdowns
    print("\n--- DROPDOWNS ---")

    dropdowns = page.locator("select").all()

    for item in dropdowns:
        print({
            "name": item.get_attribute("name"),
            "id": item.get_attribute("id"),
            "options": item.locator("option").all_text_contents()
        })

    # Inspect buttons
    print("\n--- BUTTONS ---")

    buttons = page.locator(
        "button, input[type='submit'], input[type='button']"
    ).all()

    for item in buttons:
        print({
            "text": item.get_attribute("value") or item.inner_text(),
            "id": item.get_attribute("id"),
            "name": item.get_attribute("name")
        })

    # Inspect CAPTCHA indicators
    print("\n--- CAPTCHA INDICATORS ---")

    captcha_elements = page.locator(
        """
        iframe[src*="captcha"],
        iframe[title*="captcha" i],
        [id*="captcha" i],
        [class*="captcha" i],
        [name*="captcha" i]
        """
    ).count()

    print("Possible CAPTCHA elements:", captcha_elements)

    # Save page HTML
    html = page.content()

    html_path = OUTPUT_DIR / "portal.html"
    html_path.write_text(html, encoding="utf-8")

    print("\nHTML saved:", html_path)

    # Save screenshot
    screenshot_path = OUTPUT_DIR / "portal.png"

    page.screenshot(
        path=str(screenshot_path),
        full_page=True
    )

    print("Screenshot saved:", screenshot_path)


def main():

    with sync_playwright() as p:

        browser = p.chromium.launch(
            headless=False,
            slow_mo=300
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

        page.wait_for_timeout(5000)

        inspect_portal(page)

        print("\n" + "=" * 55)
        print("MANUAL BROWSER INSPECTION")
        print("=" * 55)

        print(
            "\nYou can now interact with the browser manually."
        )

        print(
            "Try selecting Higher and Technical Education "
            "Department and inspecting its search options."
        )

        input(
            "\nPress ENTER here in PowerShell "
            "to close the browser..."
        )

        browser.close()


if __name__ == "__main__":
    main()
