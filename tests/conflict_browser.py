"""Run on a disposable server with Playwright and Chromium."""

import os
import shutil
import sys
from pathlib import Path

from browser_account import create_account
from playwright.sync_api import expect, sync_playwright


def check(page, width):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(sys.argv[1])
    create_account(page)
    page.wait_for_selector(".empty", state="attached")

    def say(text):
        page.fill("#query", text)
        page.click("#send")
        page.wait_for_selector("#send:enabled")

    say("dosa")
    page.wait_for_selector(".receipt")
    page.click("#tune")
    page.fill("#modal [name=max_total]", "200")
    page.click("#modal button[type=submit]")
    page.wait_for_selector("#send:enabled")
    say("Review cart")
    expect(page.locator(".cartBlock")).to_contain_text("₹200")
    say("Review cart")
    expect(page.locator(".cartBlock")).to_have_count(1)
    assert not page.locator("#orderActions button").count()
    page.click(".replacementList summary")
    page.wait_for_selector(".replacement")
    page.wait_for_timeout(350)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    if os.getenv("CAPTURE_DIR"):
        page.screenshot(
            path=str(Path(os.environ["CAPTURE_DIR"]) / f"conflict{width}.png")
        )
    page.locator(".conflictActions").get_by_text("Clear cart").click()
    page.click('button:has-text("Keep cart")')
    assert page.locator("#lines .line").count() == 1
    page.locator(".conflictActions").get_by_text("Edit meal").click()
    page.fill("#modal [name=max_total]", "450")
    page.click("#modal button[type=submit]")
    page.wait_for_selector("#send:enabled")
    say("Review cart")
    expect(page.locator("#messages .bubble").last.locator(".receipt")).to_be_visible()
    assert not errors, errors
    print(
        width,
        "review, compare, deduplication, keep cart, edit and fresh approval passed",
    )


with sync_playwright() as w:
    b = w.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1440, 960), (390, 844)]:
        page = b.new_page(viewport={"width": width, "height": height})
        page.set_default_timeout(6000)
        check(page, width)
        page.close()
    b.close()
