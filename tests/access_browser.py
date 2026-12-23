"""Run manually with Playwright against a disposable local app."""

import os
import shutil
import sys
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


def check(page, url):
    requests, errors = [], []
    page.set_default_timeout(7000)
    page.on("request", lambda req: requests.append(req.url))
    page.on("pageerror", lambda error: errors.append(str(error)))
    email = uuid4().hex + "@example.org"
    page.goto(url)
    expect(page.locator("#action")).to_have_text("Log in")
    assert not page.locator("#query").count()
    page.click("#mode")
    page.fill("#email", email)
    page.fill("#password", "test-pass-72")
    page.fill("#confirm", "test-pass-71")
    page.click("#submit")
    expect(page.locator("#error")).to_contain_text("match")
    page.fill("#confirm", "test-pass-72")
    page.click("#submit")
    page.wait_for_selector("#next:enabled")
    page.click("#next")
    expect(page.locator("#error")).to_contain_text("city")
    page.select_option("#city", "Hyderabad")
    page.fill("#address", "HITEC City")
    page.click("#next")
    page.click("#next")
    expect(page.locator("#error")).to_contain_text("diet")
    page.click("input[value=eggetarian]")
    page.click("#next")
    page.click("#next")
    expect(page.locator("#error")).to_contain_text("allergens")
    page.click("input[value=peanut]")
    page.click("input[value=none]")
    expect(page.locator("input[value=peanut]")).not_to_be_checked()
    page.click("input[value=peanut]")
    expect(page.locator("input[value=none]")).not_to_be_checked()
    page.click("#next")
    page.click("#back")
    expect(page.locator("input[value=peanut]")).to_be_checked()
    page.click("#next")
    page.fill("#limit", "-1")
    page.click("#next")
    expect(page.locator("#error")).to_contain_text("whole")
    page.fill("#limit", "375")
    assert all(
        not any(
            k in req
            for k in (
                "/api/eval/token",
                "/api/cart",
                "/api/chat",
                "/static/ui.js",
                "/static/voice.js",
                "/api/restaurants",
            )
        )
        for req in requests
    )
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.click("#next")
    expect(page.locator("#tags")).to_contain_text("375")
    assert page.evaluate("sessionStorage.getItem('twiggy')") is None
    assert any(
        c["name"] == "twiggy_session" and c["httpOnly"] for c in page.context.cookies()
    )
    other = page.context.new_page()
    other.goto(url)
    expect(other.locator("#tags")).to_contain_text("No peanut")
    page.click("#account")
    page.get_by_role("button", name="Sign out").click()
    page.wait_for_selector("#submit")
    other.wait_for_selector("#submit")
    other.close()
    page.fill("#email", email)
    page.fill("#password", "wrong-pass")
    page.click("#submit")
    expect(page.locator("#error")).to_contain_text("Invalid")
    page.fill("#password", "test-pass-72")
    page.click("#submit")
    expect(page.locator("#tags")).to_contain_text("No peanut")
    expect(page.locator("#tags")).to_contain_text("375")
    expect(page.locator("#city")).to_contain_text("Hyderabad")
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as w:
        browser = w.chromium.launch(
            executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
        )
        for width, height in [(1440, 900), (390, 844)]:
            context = browser.new_context(viewport={"width": width, "height": height})
            page = context.new_page()
            check(page, sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000")
            context.close()
            print(
                width,
                "signup, validation, setup, cross-tab logout and returning login passed",
            )
        browser.close()
