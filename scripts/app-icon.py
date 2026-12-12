"""Draws finode's app icon (A · Ledger lines, the owner's pick 2026-12-12): three stacked bars on dark ink, the last green.

Writes the PNGs into the folder given (needs Pillow): copy apple-touch-icon.png and icon-192/512.png to
frontend/public/, ios-icon*.png to ios/Finode/Assets.xcassets/AppIcon.appiconset/ (as icon.png, icon-dark.png,
icon-tinted.png). frontend/public/favicon.svg and Android's res/drawable/ic_launcher_*.xml draw the same bars by hand.

    uv run --with pillow python scripts/app-icon.py /tmp/icons
"""
import math, sys
from PIL import Image, ImageDraw

TOP, BOTTOM = (0x2A, 0x2E, 0x35), (0x0D, 0x0E, 0x10)
GREEN = (0x5C, 0xC2, 0x8F)
BARS = [(7, 8, 18, (255, 255, 255, 255)), (7, 14, 13, (255, 255, 255, 178)), (7, 20, 8, GREEN + (255,))]

def gradient(size):
    # CSS linear-gradient(160deg, TOP, BOTTOM)
    a = math.radians(160)
    dx, dy = math.sin(a), -math.cos(a)
    im = Image.new("RGB", (size, size))
    px = im.load()
    half = size / 2
    length = abs(size * dx) / 2 + abs(size * dy) / 2
    for y in range(size):
        for x in range(size):
            t = ((x - half) * dx + (y - half) * dy) / (2 * length) + 0.5
            t = min(max(t, 0), 1)
            px[x, y] = tuple(round(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3))
    return im

def icon(size, background="gradient", bars=BARS, ss=4):
    big = size * ss
    if background == "gradient":
        base = gradient(big // 8).resize((big, big), Image.BICUBIC).convert("RGBA")
    else:
        base = Image.new("RGBA", (big, big), background)
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    u = big / 32
    for x, y, w, colour in bars:
        d.rounded_rectangle([x * u, y * u, (x + w) * u, (y + 4) * u], radius=2 * u, fill=colour)
    base.alpha_composite(layer)
    return base.resize((size, size), Image.LANCZOS)

if __name__ == "__main__":
    out = sys.argv[1]
    icon(180).convert("RGB").save(f"{out}/apple-touch-icon.png", optimize=True)
    icon(192).convert("RGB").save(f"{out}/icon-192.png", optimize=True)
    icon(512).convert("RGB").save(f"{out}/icon-512.png", optimize=True)
    icon(1024).convert("RGB").save(f"{out}/ios-icon.png", optimize=True)
    # iOS dark: the same art on a transparent background, which iOS lays on its own dark.
    icon(1024, background=(0, 0, 0, 0)).save(f"{out}/ios-icon-dark.png", optimize=True)
    # iOS tinted: grey levels on black; iOS colours them.
    grey = [(7, 8, 18, (255, 255, 255, 255)), (7, 14, 13, (200, 200, 200, 255)), (7, 20, 8, (150, 150, 150, 255))]
    icon(1024, background=(0, 0, 0, 255), bars=grey).convert("RGB").save(f"{out}/ios-icon-tinted.png", optimize=True)
