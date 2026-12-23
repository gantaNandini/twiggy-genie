"""Sign up an isolated browser customer against a disposable test server."""

from uuid import uuid4


def create_account(page):
    page.click("#mode")
    page.fill("#email", uuid4().hex + "@example.org")
    page.fill("#password", "demo-test-72")
    page.fill("#confirm", "demo-test-72")
    page.click("#submit")
    page.wait_for_selector("#next:enabled")
    page.select_option("#city", "Bengaluru")
    page.fill("#address", "City centre")
    page.click("#next")
    page.click("input[value=veg]")
    page.click("#next")
    page.click("input[value=none]")
    page.click("#next")
    page.click("#next")
    page.wait_for_selector("#query", state="attached")
