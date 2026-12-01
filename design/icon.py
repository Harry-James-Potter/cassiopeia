#!/usr/bin/env python3
"""Draws Cassiopeia's app icon: the W of Cassiopeia on a petrol night (the Verdigris colours), projected from the five
stars' positions, each star sized by its brightness, Navi (the middle star) in the accent with a soft glow.
Writes the 1024 px PNGs (light, dark, tinted) here and into the app's asset catalog.

    python3 design/icon.py

Needs Pillow.
"""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = [ROOT / "design", ROOT / "ios/Cassiopeia/Resources/Assets.xcassets/AppIcon.appiconset"]
SIZE, SS = 1024, 2  # drawn at twice the size, then reduced, for smooth edges
# The W in a 100 x 100 box (CassiopeiaKit Sky.opening): Segin, Ruchbah, Navi, Schedar, Caph; radius from brightness.
W = [(15, 28.68, 1.61), (30.84, 50.5, 2.12), (50.93, 48.57, 2.71), (63.82, 71.32, 2.6), (85, 53.69, 2.55)]
NAVI = 2


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def draw(top, bottom, accent, star=(255, 255, 255), line_alpha=105, field=True):
    n = SIZE * SS
    img = Image.new("RGB", (n, n), top)
    px = ImageDraw.Draw(img)
    t, b = hexrgb(top), hexrgb(bottom)
    for y in range(n):
        k = y / (n - 1)
        px.line([(0, y), (n, y)], fill=tuple(round(t[i] + (b[i] - t[i]) * k) for i in range(3)))
    if field:
        r = random.Random("cassiopeia-icon")
        for _ in range(46):
            x, y, rad = r.random() * n, r.random() * n, (0.8 + r.random() * 1.6) * SS
            a = int(40 + r.random() * 70)
            px.ellipse([x - rad, y - rad, x + rad, y + rad], fill=tuple(round(c + (255 - c) * a / 255) for c in hexrgb(top)))
    s = n / 100
    # Navi's glow
    glow = Image.new("RGB", (n, n), (0, 0, 0))
    gx, gy = W[NAVI][0] * s, W[NAVI][1] * s
    ImageDraw.Draw(glow).ellipse([gx - 12 * s, gy - 12 * s, gx + 12 * s, gy + 12 * s], fill=hexrgb(accent))
    glow = glow.filter(ImageFilter.GaussianBlur(7 * s))
    img = Image.blend(img, Image.composite(glow, img, glow.convert("L").point(lambda v: min(255, v))), 0.55)
    # lines
    over = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    pts = [(x * s, y * s) for x, y, _ in W]
    od.line(pts, fill=star + (line_alpha,), width=round(0.62 * s), joint="curve")
    img = Image.alpha_composite(img.convert("RGBA"), over).convert("RGB")
    d = ImageDraw.Draw(img)
    for i, (x, y, r) in enumerate(W):
        rad = r * 1.32 * s
        d.ellipse([x * s - rad, y * s - rad, x * s + rad, y * s + rad], fill=hexrgb(accent) if i == NAVI else star)
    return img.resize((SIZE, SIZE), Image.LANCZOS)


icons = {
    "AppIcon.png": draw("#12393F", "#0A2226", "#5FC9B5"),
    "AppIcon-dark.png": draw("#0A2427", "#041011", "#5FC9B5"),
    "AppIcon-tinted.png": draw("#000000", "#000000", "#FFFFFF", star=(200, 200, 200), line_alpha=120, field=False),
}
for folder in OUT:
    folder.mkdir(parents=True, exist_ok=True)
    for name, im in icons.items():
        im.save(folder / name, optimize=True)
print("wrote", ", ".join(icons), "into", ", ".join(str(f.relative_to(ROOT)) for f in OUT))
