"""Optional browser regression on fresh V7 benchmark reports."""

import json
import os
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1440, 1000), (390, 844)]:
        page = browser.new_page(viewport=dict(width=width, height=height))
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(base + "/evals")
        page.wait_for_selector("#tiles button")
        page.evaluate("document.fonts.ready")
        if os.getenv("CAPTURE_DIR"):
            page.screenshot(
                path=str(Path(os.environ["CAPTURE_DIR"]) / f"dash{width}.png")
            )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.locator("#rows button").count() == 40
        assert "5 / 5" in page.inner_text("#safeCount")
        page.click("#inspect")
        assert page.locator("#rows button").count() == 5
        assert "0 paneer biryani listings" in page.inner_text("#detail")
        page.select_option("#status", "miss")
        assert page.locator("#rows button").count() == 5
        page.select_option("#group", "Pune")
        assert page.locator("#rows button").count() == 2
        page.fill("#q", "chicken")
        assert page.locator("#rows button").count() == 1
        page.click('#tiles button[data-id="1"]')
        assert "Case 01" in page.inner_text("#detail")
        assert page.locator("#detail li").count() >= 5
        page.click('[data-suite="guardrails"]')
        assert page.locator("#rows button").count() == 30
        page.select_option("#group", "Chat")
        assert page.locator("#rows button").count() == 8
        with page.expect_download() as result:
            page.click("#export")
        doc = json.loads(result.value.path().read_text(encoding="utf-8"))
        assert doc["summary"]["passed"] == 30
        page.click('[data-suite="groq"]')
        assert page.is_visible("#empty") or page.is_visible("#numbers")
        page.click('[data-suite="samples"]')
        with page.expect_response("**/evals/report"):
            page.click("#refresh")
        assert not errors, errors
        page.close()
        print("Dashboard passed", width)
    browser.close()
