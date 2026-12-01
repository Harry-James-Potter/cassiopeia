"""Inline the styles and scripts into one HTML page: dist/index.html."""
from pathlib import Path

SRC = Path(__file__).parent / "src"
shell = (SRC / "shell.html").read_text()
style = (SRC / "style.css").read_text()
tail = """
/* tab icons, tips and the field behind the phone */
$$(".tabbar button", APP).forEach((b) => { $("svg", b).outerHTML = I[b.dataset.tab]; });
$(".ask-orb", APP).innerHTML = I.sparkle;
$("#tips").innerHTML = [
  "Swipe a listing right to shortlist it, left to reject it.",
  "Open the flat in Zola and tap Copy message &amp; open.",
  "Tap the sparkle and ask which one to visit first.",
  "Paste a real listing with + and let Claude check it.",
  "Edit a watch's requirements and watch the scores move.",
].map((t) => `<li>${starIcon("met", 18)}<span>${t}</span></li>`).join("");
$("#harness-field").setAttribute("viewBox", "0 0 1440 900");
$("#harness-field").innerHTML = (() => { const r = rng("harness"); let d = ""; for (let i = 0; i < 60; i++) d += `<circle cx="${f1(r() * 1440)}" cy="${f1(r() * 900)}" r="${f1(0.4 + r() * 0.7)}" fill="#fff" opacity="${f1(0.08 + r() * 0.25)}"/>`; return d; })();
"""
script = "\n".join((SRC / f).read_text() for f in ("art.js", "data.js", "app.js")) + tail
html = shell.replace("/*STYLE*/", style).replace("/*SCRIPT*/", script)
out = Path(__file__).parent / "dist" / "index.html"
out.write_text(html)
print(f"{out} {len(html) // 1024} KB")
