"""Run against V7.1 on loopback. Speech and Groq are not required."""

import os
import shutil
import sys
from pathlib import Path

from browser_account import create_account
from playwright.sync_api import expect, sync_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for w, h in [(1440, 960), (390, 844)]:
        page = browser.new_page(viewport=dict(width=w, height=h))
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(8000)
        page.goto(base)
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        page.click("#city")
        page.select_option("[name=city]", "Delhi")
        page.select_option("[name=diet]", "nonveg")
        page.click("#content .primary")
        page.wait_for_selector("dialog", state="hidden")
        page.fill("#query", "Chicken biryani for two")
        page.press("#query", "Enter")
        page.wait_for_selector("#send:enabled")
        expect(page.locator(".modelBadge").last).to_have_text("Local planner")
        expect(page.locator("#count")).to_have_text("0")
        page.get_by_role("button", name="Show alternatives", exact=True).click()
        page.wait_for_selector(".choose")
        expect(page.locator("#count")).to_have_text("0")
        if folder := os.getenv("CAPTURE_DIR"):
            page.wait_for_timeout(600)
            page.screenshot(path=str(Path(folder) / f"alternatives{w}.png"))
        page.locator(".choose").first.click()
        page.wait_for_selector(".receipt")
        expect(page.locator("#count")).to_have_text("2")
        assert not page.locator(".tracking").count()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        page.close()
        print(w, "consent, alternative selection and cart preview passed")
    browser.close()
