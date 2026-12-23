"""Exercise V6 searches and the edit dialog on a running local demo."""

import os
import shutil
import sys
from pathlib import Path

from browser_account import create_account
from playwright.sync_api import sync_playwright

server = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"


def snap(label):
    page.wait_for_timeout(550)
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    if folder := os.getenv("CAPTURE_DIR"):
        page.screenshot(path=str(Path(folder) / f"{label}{width}.png"))


with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1370, 960), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(7500)
        page.goto(server)
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        page.click("#city")
        page.select_option("[name=city]", "Hyderabad")
        page.select_option("[name=diet]", "eggetarian")
        page.select_option("#speechLanguage", "te-IN")
        page.fill("[name=budget]", "500")
        page.click("#content .primary")
        page.wait_for_selector("dialog", state="hidden")
        assert page.evaluate("localStorage.getItem('twiggy-speech')==='te-IN'")
        page.fill("#query", "Suggest a mild egg dish under ₹200. No meat, no peanuts.")
        page.press("#query", "Enter")
        page.wait_for_selector("#send:enabled")
        page.wait_for_selector(".adjustOption")
        assert "₹28 above" in page.inner_text(".adjustOption")
        assert "₹200" in page.inner_text("#mealTags")
        snap("options")
        page.locator(".adjustOption").first.click()
        page.wait_for_selector("#send:enabled")
        assert "₹228" in page.inner_text("#mealTags")
        assert page.inner_text("#count") == "0"
        page.locator(".why summary").last.click()
        assert "Exactly ₹228" in page.locator(".why").last.inner_text()
        snap("why")
        page.click("#tune")
        page.fill("#mealForm [name=max_total]", "300")
        page.fill("#mealForm [name=max_eta]", "30")
        assert page.is_disabled("#mealForm [value=peanut]")
        snap("edit")
        page.click("#mealForm .primary")
        page.wait_for_selector("#send:enabled")
        assert "₹300" in page.inner_text("#mealTags")
        page.reload()
        page.wait_for_selector("#mealTags .mealTag")
        assert "₹300" in page.inner_text("#mealTags")
        assert "30 min" in page.inner_text("#mealTags")
        assert page.inner_text("#count") == "0"
        if width > 800:
            page.click("#memory")
            page.click(".memorySwitch input")
            page.wait_for_selector("#content :text('Personal suggestions are paused')")
        assert not errors, errors
        page.close()
        print(
            width,
            "V6 editing, why, switching language and chat restore passed",
            flush=True,
        )
    browser.close()
