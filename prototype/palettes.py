"""Screenshot each colour signature (light and dark) on a phone, plus the guide on a desktop; build contact sheets in shots-pal/."""
import functools
import http.server
import json
import shutil
import threading
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent
OUT = ROOT / "shots-pal"
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir()
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "dist"))
handler.log_message = lambda *a: None
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_address[1]}/index.html"
PALS = ["verdigris", "sapphire", "amber"]
errors = []


def scroll(page, y):
    page.evaluate(f"""(() => {{ const pages = [...document.querySelectorAll('.tab-view:not([hidden]) .page')]; pages[pages.length - 1].querySelector('.scroller').scrollTo(0, {y}); }})()""")
    page.wait_for_timeout(300)


def open_page(browser, pal, mode, **kw):
    ctx = browser.new_context(**kw)
    state = {"settings": {"appearance": mode, "palette": pal, "strong": True, "rentFirst": True, "drops": True, "quiet": False}, "pushed": True}
    ctx.add_init_script(f"localStorage.setItem('lynx-proto-v1', {json.dumps(json.dumps(state))});")
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(f"{pal}/{mode} {m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"{pal}/{mode} pageerror: {e}"))
    page.route("https://fonts.googleapis.com/**", lambda r: r.abort())
    page.goto(BASE)
    page.wait_for_selector(".row")
    page.wait_for_timeout(1000)
    page.screenshot(path=str(OUT / f"launch-{pal}-{mode}.png"))
    page.locator(".launch").click()          # a tap skips the opening
    page.wait_for_selector(".launch", state="detached", timeout=2000)
    page.wait_for_timeout(200)
    return ctx, page


phone = dict(viewport={"width": 393, "height": 852}, device_scale_factor=2, is_mobile=True, has_touch=True)
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-proxy-server"])
    for pal in PALS:
        for mode in ["light", "dark"]:
            ctx, page = open_page(browser, pal, mode, color_scheme=mode, **phone)
            page.screenshot(path=str(OUT / f"{pal}-{mode}-list.png"))
            page.locator(".row").first.click()
            page.wait_for_timeout(700)
            scroll(page, 520)
            page.screenshot(path=str(OUT / f"{pal}-{mode}-detail.png"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(600)
            page.locator(".tabbar button[data-tab=watches]").click()
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"{pal}-{mode}-watches.png"))
            if mode == "light":
                page.locator(".tabbar button[data-tab=you]").click()
                page.wait_for_timeout(500)
                page.evaluate("""(() => { const sc = [...document.querySelectorAll('.tab-view:not([hidden]) .page')].pop().querySelector('.scroller'); const el = sc.querySelector('.palettes'); sc.scrollTo(0, el.offsetTop - 300); })()""")
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / f"{pal}-you.png"))
            ctx.close()
    ctx, page = open_page(browser, "verdigris", "light", viewport={"width": 1440, "height": 960}, color_scheme="light")
    page.screenshot(path=str(OUT / "desktop-verdigris.png"))
    page.locator("[data-side-palette=sapphire]").click()
    page.wait_for_timeout(400)
    page.screenshot(path=str(OUT / "desktop-sapphire.png"))
    ctx.close()
    browser.close()


def sheet(names, out, w=393):
    ims = [Image.open(OUT / n).resize((w, int(w * 852 / 393))) for n in names]
    pad = 16
    canvas = Image.new("RGB", (len(ims) * (w + pad) + pad, ims[0].height + 2 * pad), (40, 40, 44))
    for i, im in enumerate(ims):
        canvas.paste(im, (pad + i * (w + pad), pad))
    canvas.save(OUT / out)


for mode in ["light", "dark"]:
    sheet([f"{p}-{mode}-list.png" for p in PALS], f"sheet-{mode}-list.png")
    sheet([f"{p}-{mode}-detail.png" for p in PALS], f"sheet-{mode}-detail.png")
    sheet([f"{p}-{mode}-watches.png" for p in PALS], f"sheet-{mode}-watches.png")
sheet([f"{p}-you.png" for p in PALS], "sheet-you.png")
print("errors:", errors or "none")
