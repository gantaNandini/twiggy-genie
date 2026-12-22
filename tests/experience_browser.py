"""Hands-free voice and history acceptance checks. Speech events are simulated. Orders, maps and chats use the local server."""

import os
import shutil
import sys

from playwright.sync_api import sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000"
mock = """
window.rounds=0;window.phrases=[];
window.SpeechRecognition = class {
 start(){window.activeMic=this;window.rounds++;this.onstart()}
 stop(){this.onend()}
 abort(){this.onend()}
 say(phrase){const r=[{transcript:phrase}]; r.isFinal=true;this.onresult({results:[r]})}
}
window.speechSynthesis.speak = u=>{phrases.push(u.text);setTimeout(()=>u.onend?.(),25)}
"""
with sync_playwright() as w:
    chromium = w.chromium.launch(
        executable_path=os.getenv("CHROMIUM") or shutil.which("chromium")
    )
    for width, height in [(1364, 774), (390, 844)]:
        page = chromium.new_page(
            viewport={"width": width, "height": height},
            permissions=["geolocation"],
            geolocation={"latitude": 12.99, "longitude": 77.6},
        )
        page.add_init_script(mock)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(9500)
        page.goto(url)
        page.wait_for_selector(".empty", state="attached")
        page.click("#city")
        page.click(".geo")
        page.wait_for_function(
            "document.querySelector('[name=lat]').value==='12.99000'"
        )
        page.click("#content .primary")
        page.wait_for_selector("dialog", state="hidden")
        page.click("#talk")
        page.evaluate("activeMic.say('Suggest an evening');activeMic.onend()")
        page.wait_for_function("rounds===2")
        assert not page.locator(".mine").count()
        page.evaluate("activeMic.say('snack under 300 send it')")
        page.wait_for_function("rounds===3")
        assert page.evaluate(
            "phrases[0].includes('kilometres') && phrases[0].includes('minutes') && phrases[0].includes('rated')"
        )
        page.evaluate("activeMic.say('Where is this coming from send it')")
        page.wait_for_function("rounds===4")
        assert "km" in page.locator(".answer").last.inner_text()
        page.evaluate("activeMic.say('first send it')")
        page.wait_for_selector(".receipt")
        page.wait_for_function("rounds===5")
        page.click("#endTalk")
        page.locator(".expandMap").last.click()
        page.wait_for_selector("#routeDialog canvas")
        assert "delivery pin" in page.inner_text("#routeContent")
        page.click("#mapClose")
        page.click("#talk")
        page.evaluate("activeMic.say('yes send it')")
        assert page.input_value("#query") == "yes"
        assert not page.locator(".tracking").count()
        page.fill("#query", "")
        page.click("#orderActions .primary")
        page.wait_for_selector(".tracking")
        page.click("#fresh")
        page.fill("#query", "No I would like to change the value of my card")
        page.press("#query", "Enter")
        page.fill(".budgetField input", "400")
        page.click(".budgetField button")
        page.wait_for_selector("text=Your cart limit is now")
        page.reload()
        page.wait_for_selector(".past")
        page.click("#chats")
        page.wait_for_selector(".threadOpen")
        assert page.locator(".threadOpen").count() == 2
        page.locator(".threadOpen").last.click()
        page.wait_for_selector(".savedOrder")
        assert not page.locator("#orderActions button,.choose").count()
        page.click(".savedOrder")
        page.wait_for_selector("#content canvas")
        page.click("#close")
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        assert not errors, errors
        print(
            width,
            "Talk, address, multi-turn, budget, map, order history and transcript checks passed",
            flush=True,
        )
        page.close()
