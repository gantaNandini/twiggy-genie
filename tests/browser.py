"""Optional UI acceptance test against a running server."""

import os
import shutil
import sys

from browser_account import create_account
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as w:
    browser = w.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1440, 900), (390, 844)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000")
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.locator(".prompts button").first.click()
        page.wait_for_selector("#send:enabled")
        assert "₹272" in page.locator("#messages").inner_text()
        page.fill("#query", "make it two")
        page.click("#send")
        page.wait_for_selector("#send:enabled")
        assert "exceeds" in page.locator("#messages .bubble").last.inner_text()
        page.fill("#query", "review cart")
        page.click("#send")
        page.click("#orderActions .primary")
        page.wait_for_selector("#send:enabled")
        assert "placed" in page.locator("#messages .bubble").last.inner_text()
        if width < 780:
            page.click("#mobileCart")
        page.click("#history")
        page.click("#content .line button")
        page.wait_for_selector("#send:enabled")
        assert "cancelled" in page.locator("#messages .bubble").last.inner_text()
        page.click("#city")
        page.select_option("[name=city]", "Pune")
        page.select_option("[name=diet]", "jain")
        page.check("[value=peanut]")
        page.click("#content .primary")
        page.wait_for_selector("dialog", state="hidden")
        assert "Pune" in page.locator("#city").inner_text()
        assert "No peanut" in page.locator("#tags").text_content()
        assert not errors, errors
        print(width, "checkout, rejection, cancel and preferences passed")
        page.close()
    # Use separate browser contexts so the guest cannot inherit the host session.
    host = browser.new_page(viewport={"width": 1280, "height": 820})
    guest = browser.new_page(viewport={"width": 390, "height": 844})
    for p in (host, guest):
        p.set_default_timeout(10000)
        p.on("pageerror", lambda e: errors.append(str(e)))
    host.goto(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000")
    create_account(host)
    host.wait_for_selector(".empty", state="attached")
    host.click("#city")
    host.fill("[name=budget]", "1500")
    host.click("#content .primary")
    host.wait_for_selector("dialog", state="hidden")
    host.fill("#query", "dosa")
    host.click("#send")
    host.wait_for_selector("#orderActions .primary")
    host.click("#invite")
    host.click("#content .primary")
    url = host.locator('[aria-label="Group invitation"]').input_value()
    host.keyboard.press("Escape")
    guest.goto(url)
    create_account(guest)
    guest.locator("#content .line button").first.click()
    guest.get_by_text("Done", exact=True).click()
    expect(host.locator("#count")).to_have_text("2", timeout=15000)
    host.wait_for_selector("#orderActions .primary", state="detached")
    assert not errors, errors
    print("Group invitation, guest addition and stale approval removal passed")
    browser.close()
