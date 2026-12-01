"""Drive the prototype in Chrome: phone (full screen) and desktop (device frame). Screenshots in shots/."""
import functools
import http.server
import shutil
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
SHOTS = ROOT / "shots"
shutil.rmtree(SHOTS, ignore_errors=True)
SHOTS.mkdir()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "dist"))
handler.log_message = lambda *a: None
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_address[1]}/index.html"
errors = []
only = sys.argv[1:] or ["phone", "desktop", "dark"]


def shot(page, name):
    page.screenshot(path=str(SHOTS / f"{name}.png"))


def scroll(page, y):
    page.evaluate(f"""(() => {{ const pages = [...document.querySelectorAll('.tab-view:not([hidden]) .page')]; const sc = pages[pages.length - 1].querySelector('.scroller'); sc.scrollTo(0, {y}); }})()""")
    page.wait_for_timeout(250)


def drag(page, selector, dx):
    box = page.locator(selector).first.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 11):
        page.mouse.move(x + dx * i / 10, y + 1)
        page.wait_for_timeout(16)
    page.mouse.up()
    page.wait_for_timeout(450)


def new_page(browser, **kw):
    ctx = browser.new_context(**kw)
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    page.goto(BASE)
    page.wait_for_selector(".row")
    tag = f"{kw.get('color_scheme', 'light')}-{kw.get('viewport', {}).get('width')}"
    page.wait_for_timeout(700)
    page.screenshot(path=str(SHOTS / f"launch-{tag}-a.png"))
    page.wait_for_timeout(1300)
    page.screenshot(path=str(SHOTS / f"launch-{tag}-b.png"))
    page.wait_for_selector(".launch", state="detached", timeout=5000)
    page.wait_for_timeout(200)
    return page


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-proxy-server"])
    phone = dict(viewport={"width": 393, "height": 852}, device_scale_factor=3, is_mobile=True, has_touch=True, color_scheme="light")

    if "phone" in only:
        page = new_page(browser, **phone)
        shot(page, "p01-list")
        scroll(page, 320)
        shot(page, "p02-list-scrolled")
        scroll(page, 0)
        page.click(".row[data-id='zola-t3']")
        page.wait_for_timeout(500)
        shot(page, "p03-rent-top")
        scroll(page, 640)
        shot(page, "p04-rent-mid")
        scroll(page, 1500)
        shot(page, "p05-rent-low")
        page.click("[data-act=apply]")
        page.wait_for_timeout(600)
        shot(page, "p06-portal")
        page.click(".sheet [data-act=sheet-close]")
        page.wait_for_timeout(450)
        page.click(".page:last-child .nav [data-act=back]")
        page.wait_for_timeout(450)
        drag(page, ".swipe[data-id='sebastien-house']", 190)
        shot(page, "p07-after-shortlist")
        drag(page, ".swipe[data-id='reze-house']", -190)
        page.wait_for_timeout(400)
        shot(page, "p08-reject-sheet")
        page.click(".sheet [data-reason='Too far']")
        page.click(".sheet [data-act=reject-confirm]")
        page.wait_for_timeout(500)
        page.click(".seg button[data-v=interesting]")
        page.wait_for_timeout(300)
        shot(page, "p09-shortlist")
        page.click(".row[data-id='vertou-house']")
        page.wait_for_timeout(500)
        shot(page, "p10-house-top")
        scroll(page, 520)
        shot(page, "p11-house-req")
        scroll(page, 1150)
        shot(page, "p12-house-space")
        page.click(".page:last-child .nav [data-act=back]")
        page.wait_for_timeout(450)
        page.click(".ask-orb")
        page.wait_for_timeout(300)
        shot(page, "p13-ask")
        page.click("[data-act=suggest]")
        page.wait_for_timeout(1300)
        shot(page, "p14-ask-answer")
        page.click(".tabbar [data-tab=watches]")
        page.wait_for_timeout(300)
        shot(page, "p15-watches")
        page.click("[data-act=edit-watch][data-id='ping-house']")
        page.wait_for_timeout(500)
        shot(page, "p16-editor")
        scroll(page, 560)
        shot(page, "p17-editor-req")
        page.fill("#new-req", "A south-facing garden")
        page.click("[data-form=add-req] button")
        page.wait_for_timeout(400)
        shot(page, "p18-editor-added")
        page.click(".page:last-child .nav [data-act=back]")
        page.wait_for_timeout(450)
        page.click("[data-act=new-watch]")
        page.wait_for_timeout(500)
        page.fill("#nw-text", "A flat to rent in Lyon under 1 200 €, with a bathtub, a room for a piano and a park nearby")
        page.click("[data-act=nw-go]")
        page.wait_for_timeout(500)
        shot(page, "p19-new-watch")
        page.click("[data-act=nw-add]")
        page.wait_for_timeout(700)
        shot(page, "p20-new-watch-editor")
        page.click(".tabbar [data-tab=you]")
        page.wait_for_timeout(300)
        shot(page, "p21-you")
        scroll(page, 1400)
        shot(page, "p22-you-low")
        page.click("[data-act=push]")
        page.wait_for_timeout(1300)
        shot(page, "p23-banner")
        page.click(".banner")
        page.wait_for_timeout(700)
        shot(page, "p24-push-detail")
        page.close()

    if "dark" in only:
        page = new_page(browser, **{**phone, "color_scheme": "dark"})
        shot(page, "k01-dark-list")
        page.click(".row[data-id='sebastien-house']")
        page.wait_for_timeout(500)
        shot(page, "k02-dark-detail")
        scroll(page, 900)
        shot(page, "k03-dark-detail-low")
        page.close()

    if "desktop" in only:
        page = new_page(browser, viewport={"width": 1440, "height": 960}, device_scale_factor=1)
        shot(page, "d01-harness")
        page.click("[data-side=push]")
        page.wait_for_timeout(1400)
        shot(page, "d02-banner")
        page.close()
    browser.close()
server.shutdown()
print("errors:", errors or "none")
