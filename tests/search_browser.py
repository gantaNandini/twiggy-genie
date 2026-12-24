"""Optional Chromium checks. Run against a disposable local server."""

import os
import shutil
import sys

from browser_account import create_account
from playwright.sync_api import expect, sync_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
with sync_playwright() as runner:
    browser = runner.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for w, h in [(1440, 900), (390, 844)]:
        page = browser.new_page(viewport=dict(width=w, height=h))
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(9000)
        page.goto(base)
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        page.click("#browse")
        page.wait_for_selector(".menuList details", state="attached")
        for query, expected in (
            ("golgappa", "Pani Puri"),
            ("ras malai", "Rasmalai"),
            ("gulabjamun", "Gulab Jamun"),
        ):
            page.fill(".menuSearch", query)
            titles = page.locator(".menuList .line strong").all_text_contents()
            assert titles and all(expected in x for x in titles), (query, titles)
        # Brownies contain egg in v1. A vegetarian account must see zero matches.
        page.fill(".menuSearch", "choco brownies")
        expect(page.locator(".menuList details")).to_have_count(0)
        page.fill(".menuSearch", "briyani")
        expect(page.locator(".menuList details")).to_have_count(0)
        page.click("#close")
        page.wait_for_selector("dialog", state="hidden")
        page.fill("#query", "order 5 dosas under 600")
        page.press("#query", "Enter")
        page.wait_for_selector(".adjustOption")
        expect(page.locator("#count")).to_have_text("0")
        page.locator(".adjustOption").first.click()
        page.wait_for_selector(".choose")
        expect(page.locator("#count")).to_have_text("0")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        page.close()
        print(w, "menu aliases, restaurant-name collision and quantity review passed")
    browser.close()
