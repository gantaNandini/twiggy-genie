"""Real browser and server with simulated Chrome speech events. No microphone required."""

import os
import shutil
import sys
from pathlib import Path

from browser_account import create_account
from playwright.sync_api import expect, sync_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
mock = """
window.cycles = 0; window.spokenText=[];
window.SpeechRecognition = class {
  start(){ window.cycle=this; window.cycles++;document.documentElement.dataset.micCycle=window.cycles; this.onstart(); }
  stop(){ this.onend(); }
  abort(){ this.onend(); }
  words(...phrases){ this.onresult({results:phrases.map(transcript=>[{transcript}])}); }
};
window.speechSynthesis.speak=(utterance)=>window.spokenText.push(utterance.text);
"""
with sync_playwright() as w:
    browser = w.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1364, 630), (390, 800)]:
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_default_timeout(10000)
        page.add_init_script(mock)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(base)
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        page.click("#mic")
        assert page.evaluate("cycle.continuous && cycle.interimResults")
        page.evaluate(
            "cycle.words('Something spic');cycle.words('Something spicy');cycle.onend()"
        )
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "2", timeout=12000
        )
        page.evaluate(
            "cycle.words('and no meat');cycle.words('and no meat','under one hundred')"
        )
        assert (
            page.input_value("#query")
            == "Something spicy and no meat under one hundred"
        )
        assert not page.locator(".mine").count()
        if os.getenv("CAPTURE_DIR"):
            page.screenshot(
                path=str(Path(os.environ["CAPTURE_DIR"]) / f"mic{width}.png")
            )
        page.click("#send")
        page.wait_for_selector("#send:enabled")
        assert page.locator(".mine").count() == 1
        assert page.evaluate("spokenText.length===1 && spokenText[0].includes('₹92')")
        assert "₹114" in page.locator("#messages").inner_text()
        if os.getenv("CAPTURE_DIR"):
            page.screenshot(
                path=str(Path(os.environ["CAPTURE_DIR"]) / f"chat{width}.png")
            )
        page.click(".suggestions button")
        page.wait_for_selector("#send:enabled")
        assert page.locator("#count").text_content() == "0"
        page.locator("#orderActions .primary, .choose").first.click()
        page.wait_for_selector("#send:enabled")
        assert page.locator("#count").text_content() == "1"
        if os.getenv("CAPTURE_DIR"):
            page.screenshot(
                path=str(Path(os.environ["CAPTURE_DIR"]) / f"preview{width}.png")
            )
        page.fill("#query", "keep me")
        page.click("#mic")
        page.evaluate("cycle.words('yes')")
        page.click("#discard")
        assert page.input_value("#query") == "keep me"
        page.click("#mic")
        page.evaluate("cycle.words('hello')")
        page.click("#mic")
        assert (
            page.input_value("#query") == "keep me hello"
            and page.locator("#query").is_editable()
        )
        page.click("#mic")
        page.evaluate("cycle.onerror({error:'not-allowed'})")
        assert "blocked" in page.inner_text("#toast")
        assert page.locator("#voiceBar").is_hidden()
        assert page.locator(".mine").count() == 3
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.click("#fresh")
        page.click("#browse")
        page.get_by_text("Clear the cart", exact=True).click()
        page.wait_for_selector("#send:enabled")
        page.click("#browseAgain")
        page.wait_for_selector(".menuList details", state="attached")
        page.fill(".menuSearch", "pav")
        page.locator(".menuList .line button").first.click()
        page.wait_for_selector("#orderActions .primary")
        page.wait_for_selector("#send:enabled")
        assert page.locator("#count").text_content() == "1"
        assert not errors, errors
        print(
            width,
            "pause, correction, explicit send, spoken reply, alternate, cancel, stop, permission failure and menu selection passed",
        )
        page.close()
    browser.close()
