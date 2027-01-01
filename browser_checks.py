"""Playwright checks on the generated report. Run after evaluate.py."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent


def check(page):
    page.goto((ROOT / "docs/index.html").as_uri())
    expect(page.get_by_role("heading", name="Appointment assistant evaluation")).to_be_visible()
    expect(page.locator("tbody tr")).to_have_count(32)
    toggle = page.get_by_role("checkbox", name="Show failures only")
    toggle.check()
    expect(page.locator("tbody tr:visible")).to_have_count(1)
    expect(page.locator("tbody tr:visible")).to_contain_text("N07")
    toggle.uncheck()
    expect(page.locator("tbody tr:visible")).to_have_count(32)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_download() as event:
        page.get_by_role("link", name="Download CSV").click()
    assert event.value.path().read_bytes() == (ROOT / "docs/results.csv").read_bytes()


if __name__ == "__main__":
    import os
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN"))
        for width,height in [(1440,900),(390,844)]:
            page = browser.new_page(viewport={"width": width, "height":height},
                                    is_mobile=width<500, has_touch=width<500)
            check(page)
            print(f"PASS {width}x{height}: report, filter, reset, layout, CSV")
            page.close()
        browser.close()
