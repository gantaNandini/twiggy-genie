"""Customer journeys for spoken-style requests, snack refinements and live status."""

import os
import shutil
import sys
from pathlib import Path

from browser_account import create_account
from playwright.sync_api import sync_playwright

server = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"


def shot(page, name):
    if os.getenv("CAPTURE_DIR"):
        page.wait_for_timeout(550)
        page.screenshot(path=str(Path(os.environ["CAPTURE_DIR"]) / (name + ".png")))


def ask(page, msg):
    page.fill("#query", msg)
    page.press("#query", "Enter")
    page.wait_for_selector("#send:enabled")


with sync_playwright() as w:
    chromium = w.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1364, 675), (390, 844)]:
        page = chromium.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(10000)
        page.goto(server)
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        page.click("#city")
        page.select_option("[name=city]", "Hyderabad")
        page.select_option("[name=diet]", "eggetarian")
        page.check("[value=gluten]")
        page.check("[value=tree_nut]")
        page.click("#content .primary")
        page.wait_for_selector("dialog", state="hidden")
        page.fill(
            "#query",
            "Something spicy, actually mild, no chicken or mutton or meat. I want something egg-related under ₹200.",
        )
        page.press("#query", "Shift+Enter")
        page.locator("#query").press_sequentially("Do not use peanuts.")
        page.press("#query", "Enter")
        page.wait_for_selector("#send:enabled")
        assert page.locator(".choose").count() == 2
        assert page.locator(".activity code").first.is_hidden()
        assert "₹228" in page.inner_text("#messages")
        assert "₹184" in page.inner_text("#messages")
        assert page.locator("#query").evaluate("el=>el===document.activeElement")
        shot(page, f"Options-{width}")
        page.click(".activity > summary")
        assert page.locator(".trace-step").count() >= 2
        page.click(".activity > summary")
        page.locator(".choose").first.click()
        page.wait_for_selector("#orderActions .primary")
        assert page.inner_text("#count") == "1"
        page.click("#orderActions .primary")
        page.wait_for_selector('[data-state="PLACED"]')
        assert page.locator(".tracking").count() == 1
        shot(page, f"Placed-{width}")
        if width > 780:
            page.wait_for_selector('[data-state="ACCEPTED"]', timeout=22000)
            page.wait_for_selector('[data-state="PREPARING"]', timeout=22000)
            assert page.locator(".tracking").count() == 1
            assert page.locator(".bubble").count() == 6
            shot(page, "Tracking")
        page.click("#fresh")
        ask(page, "i need something to eat like a evening sncak")
        assert len(page.locator(".choose").all()) >= 2
        shot(page, f"Snack-{width}")
        ask(page, "Find something spicy")
        assert page.locator(".choose").count() > 0
        assert "biryani" not in page.locator(".picks").last.inner_text().lower()
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        assert not errors, errors
        page.close()
        print(
            width,
            "menu alternatives, typing, activity, approvals, tracker and snack context passed",
        )
    chromium.close()
