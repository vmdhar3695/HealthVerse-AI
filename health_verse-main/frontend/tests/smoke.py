"""Run with a local frontend and Playwright Chromium installed."""

import os

from playwright.sync_api import sync_playwright


def main():
    origin = os.getenv("HEALTHVERSE_TEST_ORIGIN", "http://127.0.0.1:5173")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_PATH"))
        for width, height in [(1440, 900), (768, 1024), (390, 844)]:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            for path, heading in [
                ("/", "Your health."),
                ("/find-care", "Find healthcare near you"),
                ("/login", "Welcome back"),
                ("/register", "Create your account"),
            ]:
                page.goto(origin + path)
                page.get_by_role("heading", name=heading, exact=False).wait_for()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, path)
                assert not page.get_by_text("Swagger", exact=False).count(), (width, path)
            assert not errors, errors
            print(f"Public pages passed at {width}x{height}")
            page.close()


if __name__ == "__main__":
    main()
