"""Simulate the speech APIs while using real chat, authenticated commerce and a browser."""

import os
import shutil
import sys
from pathlib import Path

from browser_account import create_account
from playwright.sync_api import expect, sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
mock = """
window.rounds=0;window.phrases=[];window.speaking=false;window.overlap=false;
window.SpeechRecognition=class {
  start(){window.activeMic=this;window.rounds++;document.documentElement.dataset.micCycle=window.rounds;if(window.speaking)window.overlap=true;this.onstart()}
  stop(){this.onend()}
  abort(){this.onend()}
  say(phrase,done=true){const r=[{transcript:phrase}];r.isFinal=done;this.onresult({results:[r]})}
}
window.speechSynthesis.speak=u=>{phrases.push(u.text);window.speaking=true;setTimeout(()=>{window.speaking=false;u.onend?.()},100)}
"""
with sync_playwright() as w:
    chromium = w.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1364, 870), (390, 844)]:
        page = chromium.new_page(viewport={"width": width, "height": height})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda ex: errors.append(str(ex)))
        page.add_init_script(mock)
        page.goto(url)
        create_account(page)
        page.wait_for_selector(".empty", state="attached")
        page.click("#city")
        page.select_option("[name=city]", "Hyderabad")
        page.select_option("[name=diet]", "nonveg")
        page.click("#content .primary")
        page.wait_for_selector("dialog", state="hidden")
        page.click("#talk")
        page.select_option("#pauseLength", "1500")
        page.evaluate("activeMic.say('suggest');activeMic.onend()")
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "2", timeout=12000
        )
        page.evaluate("activeMic.onspeechstart();activeMic.say('Hyderabadi',false)")
        page.wait_for_timeout(1800)
        assert not page.locator(".mine").count()
        page.evaluate("activeMic.say('Hyderabadi biryani under 300')")
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "3", timeout=12000
        )
        assert len(page.locator(".mine").all()) == 1
        assert "Hyderabadi Chicken Biryani" in page.inner_text("#messages")
        assert "Lemon Rice" not in page.inner_text("#messages")
        assert page.inner_text("#count") == "0"
        if folder := os.getenv("CAPTURE_DIR"):
            page.screenshot(path=str(Path(folder) / f"talk{width}.png"))
        page.evaluate("activeMic.say('which is quickest')")
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "4", timeout=12000
        )
        assert "quickest" in page.locator(".answer").last.inner_text().lower()
        page.evaluate("activeMic.say('first one')")
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "5", timeout=12000
        )
        assert page.locator(".receipt").count()
        assert "place my order" in page.evaluate("phrases.at(-1)")
        page.evaluate("activeMic.say('yes')")
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "6", timeout=12000
        )
        assert page.locator(".tracking").count() == 0
        page.evaluate("activeMic.say('Yes, place my order.')")
        expect(page.locator("html")).to_have_attribute(
            "data-mic-cycle", "7", timeout=12000
        )
        page.wait_for_selector(".tracking")
        assert page.inner_text("#count") == "0"
        page.evaluate("activeMic.say('stop listening')")
        page.wait_for_selector("#talkBar", state="hidden")
        assert not page.evaluate("overlap")
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.click("#talk")
        page.evaluate("activeMic.say('suggest an idli')")
        page.click("#endTalk")
        page.wait_for_timeout(1700)
        assert page.input_value("#query") == "suggest an idli"
        assert len(page.locator(".mine").all()) == 4
        assert not errors, errors
        print(
            width,
            "automatic turns, interim words, corrections, explicit checkout and stop passed",
            flush=True,
        )
        page.close()
    page = chromium.new_page()
    page.add_init_script(mock)
    page.set_default_timeout(12000)
    page.goto(url)
    create_account(page)
    page.wait_for_selector(".empty", state="attached")
    page.click("#city")
    page.select_option("[name=city]", "Hyderabad")
    page.fill("[name=budget]", "5000")
    page.click("#content .primary")
    page.wait_for_selector("dialog", state="hidden")
    page.click("#talk")
    page.evaluate("activeMic.say('order 10 paneer biryanis send it')")
    expect(page.locator("html")).to_have_attribute("data-mic-cycle", "2", timeout=12000)
    assert "ask twice" in page.evaluate("phrases.at(-1)")
    page.evaluate("activeMic.say('Yes place my order send it')")
    expect(page.locator("html")).to_have_attribute("data-mic-cycle", "3", timeout=12000)
    assert not page.locator(".tracking").count()
    assert "second approval" in page.evaluate("phrases.at(-1)")
    page.evaluate("activeMic.say('Yes confirm again send it')")
    expect(page.locator("html")).to_have_attribute("data-mic-cycle", "4", timeout=12000)
    page.wait_for_selector(".tracking")
    print("Two distinct spoken approvals for a high-value cart passed", flush=True)
    chromium.close()
