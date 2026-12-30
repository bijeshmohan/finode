"""Draws finode's app icon, A · Ledger F (the owner's pick, 2026-12-13): three bars in the Add page's kind colours, Income
green, Transfer yellow and Expense red, their left edges lined up into the spine of an F, the last a short bar at its foot.
There is a light icon (a white tile) and a dark one (dark ink); mock-ups in the project files, app-icon/.

Writes every icon file into the repository (needs Pillow), run from the root:

    uv run --with pillow python scripts/app-icon.py

- frontend/public/: favicon.svg (light, dark under prefers-color-scheme), apple-touch-icon.png, icon-192.png and
  icon-512.png (light; maskable: the mark sits inside the safe circle).
- ios/Finode/Assets.xcassets/AppIcon.appiconset/: icon.png (light), icon-dark.png (the bars on transparent, which iOS
  lays on its own dark), icon-tinted.png (grey levels on black, which iOS colours).
- android/app/src/main/res/: the adaptive icon's background and foreground in drawable/ (light) and drawable-night/
  (dark: launchers that follow night mode use it; others keep the light one), and the monochrome layer that themed
  icons (Android 13 and later) tint, which also go dark with the system.
- the development app's own icon, white bars on blue in every mode, so it is never taken for the real one beside it:
  AppIcon-Dev.appiconset/ for iOS, android/app/src/debug/res/ for Android.
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent

# The kinds' colours (frontend/src/styles/tokens.css): deep tones on the light tile, bright ones on the dark tile.
LIGHT = {"income": "#0c8446", "transfer": "#f2b400", "expense": "#d6342a"}
DARK = {"income": "#47d98f", "transfer": "#ffc928", "expense": "#ff7a6b"}
LIGHT_TILE = ("#ffffff", "#eceef1")
DARK_TILE = ("#2a2e35", "#0d0e10")
DEV_TILE = ("#4a86ff", "#1d47b8")
DEV = dict.fromkeys(LIGHT, "#ffffff")
# On a 100-unit tile: (kind, x, y, width); every bar is 13 high with round ends.
BARS = [("income", 25, 25, 50), ("transfer", 25, 43.5, 36), ("expense", 25, 62, 22)]
HEIGHT = 13
# Themed and tinted icons have one colour: the bars keep their place by strength.
LEVELS = {"income": 1.0, "transfer": 0.7, "expense": 0.45}


def rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def gradient(size: int, top: str, bottom: str) -> Image.Image:
    """CSS linear-gradient(160deg, top, bottom)."""
    a, b = rgb(top), rgb(bottom)
    angle = math.radians(160)
    dx, dy = math.sin(angle), -math.cos(angle)
    im = Image.new("RGB", (size, size))
    px = im.load()
    half = size / 2
    length = abs(size * dx) / 2 + abs(size * dy) / 2
    for y in range(size):
        for x in range(size):
            t = min(max(((x - half) * dx + (y - half) * dy) / (2 * length) + 0.5, 0), 1)
            px[x, y] = tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))
    return im


def png(size: int, tile: tuple[str, str] | str | None, colours: dict[str, tuple[int, int, int, int]]) -> Image.Image:
    """The icon at size: tile is a gradient pair, a flat colour, or None for transparent."""
    ss = 4
    big = size * ss
    if isinstance(tile, tuple):
        base = gradient(big // 8, *tile).resize((big, big), Image.BICUBIC).convert("RGBA")
    elif isinstance(tile, str):
        base = Image.new("RGBA", (big, big), (*rgb(tile), 255))
    else:
        base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    u = big / 100
    for kind, x, y, w in BARS:
        draw.rounded_rectangle([x * u, y * u, (x + w) * u, (y + HEIGHT) * u], radius=HEIGHT / 2 * u, fill=colours[kind])
    base.alpha_composite(layer)
    return base.resize((size, size), Image.LANCZOS)


def solid(palette: dict[str, str]) -> dict[str, tuple[int, int, int, int]]:
    return {kind: (*rgb(colour), 255) for kind, colour in palette.items()}


def favicon() -> str:
    """The SVG favicon: the mark a little larger, since it is mostly seen at 16 and 32 pixels."""
    scale = 1.22
    rects = []
    for kind, x, y, w in BARS:
        sx, sy = 50 + (x - 50) * scale, 50 + (y - 50) * scale
        sw, sh = w * scale, HEIGHT * scale
        rects.append(f'<rect class="{kind[0]}" x="{sx:g}" y="{sy:g}" width="{sw:g}" height="{sh:g}" rx="{sh / 2:g}"/>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><style>'
        f".a{{stop-color:{LIGHT_TILE[0]}}}.z{{stop-color:{LIGHT_TILE[1]}}}.l{{stroke:#000;stroke-opacity:.1}}"
        f".i{{fill:{LIGHT['income']}}}.t{{fill:{LIGHT['transfer']}}}.e{{fill:{LIGHT['expense']}}}"
        "@media (prefers-color-scheme:dark){"
        f".a{{stop-color:{DARK_TILE[0]}}}.z{{stop-color:{DARK_TILE[1]}}}.l{{stroke-opacity:0}}"
        f".i{{fill:{DARK['income']}}}.t{{fill:{DARK['transfer']}}}.e{{fill:{DARK['expense']}}}}}"
        '</style><defs><linearGradient id="g" x1=".33" y1="0" x2=".67" y2="1"><stop class="a" offset="0"/>'
        '<stop class="z" offset="1"/></linearGradient></defs>'
        '<rect class="l" x=".5" y=".5" width="99" height="99" rx="24.5" fill="url(#g)"/>' + "".join(rects) + "</svg>\n"
    )


def android_bar(x: float, y: float, w: float) -> str:
    """A bar's path on the adaptive icon's 108dp canvas: the 100-unit tile is scaled into the 72dp a launcher shows."""
    k = 0.72
    left, top, width, height = 18 + x * k, 18 + y * k, w * k, HEIGHT * k
    r = height / 2
    straight = width - height
    across, back = (f"h{straight:g}", f"h{-straight:g}") if straight else ("", "")
    return f"M{left + r:g},{top:g}{across}a{r:g},{r:g} 0,0 1,0 {height:g}{back}a{r:g},{r:g} 0,0 1,0 {-height:g}z"


def android_foreground(palette: dict[str, str], note: str) -> str:
    paths = "".join(
        f'\n    <path\n        android:fillColor="{palette[kind].upper()}"\n        android:pathData="{android_bar(x, y, w)}" />'
        for kind, x, y, w in BARS
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f"<!-- {note} Drawn by scripts/app-icon.py. -->\n"
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    android:width="108dp"\n    android:height="108dp"\n'
        '    android:viewportWidth="108"\n    android:viewportHeight="108">' + paths + "\n</vector>\n"
    )


def android_monochrome() -> str:
    paths = ""
    for kind, x, y, w in BARS:
        alpha = f"{round(LEVELS[kind] * 255):02X}"
        colour = "#000000" if alpha == "FF" else f"#{alpha}000000"
        paths += (
            f'\n    <path\n        android:fillColor="{colour}"\n        android:pathData="{android_bar(x, y, w)}" />'
        )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<!-- The bars alone, for themed icons (Android 13 and later tint them, dark in dark mode) and the notification\n"
        "     icon; the bars keep their place by strength. Drawn by scripts/app-icon.py. -->\n"
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    android:width="108dp"\n    android:height="108dp"\n'
        '    android:viewportWidth="108"\n    android:viewportHeight="108">' + paths + "\n</vector>\n"
    )


def android_background(tile: tuple[str, str], note: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f"<!-- {note} Drawn by scripts/app-icon.py. -->\n"
        '<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
        '    xmlns:aapt="http://schemas.android.com/aapt"\n'
        '    android:width="108dp"\n    android:height="108dp"\n'
        '    android:viewportWidth="108"\n    android:viewportHeight="108">\n'
        '    <path android:pathData="M0,0h108v108h-108z">\n'
        '        <aapt:attr name="android:fillColor">\n'
        "            <gradient\n"
        '                android:type="linear"\n'
        '                android:startX="36"\n                android:startY="0"\n'
        '                android:endX="72"\n                android:endY="108"\n'
        f'                android:startColor="{tile[0].upper()}"\n'
        f'                android:endColor="{tile[1].upper()}" />\n'
        "        </aapt:attr>\n    </path>\n</vector>\n"
    )


def main() -> None:
    public = ROOT / "frontend" / "public"
    (public / "favicon.svg").write_text(favicon())
    for name, size in (("apple-touch-icon.png", 180), ("icon-192.png", 192), ("icon-512.png", 512)):
        png(size, LIGHT_TILE, solid(LIGHT)).convert("RGB").save(public / name, optimize=True)

    ios = ROOT / "ios" / "Finode" / "Assets.xcassets" / "AppIcon.appiconset"
    png(1024, LIGHT_TILE, solid(LIGHT)).convert("RGB").save(ios / "icon.png", optimize=True)
    png(1024, None, solid(DARK)).save(ios / "icon-dark.png", optimize=True)
    grey = {kind: (*(round(255 * level),) * 3, 255) for kind, level in LEVELS.items()}
    png(1024, "#000000", grey).convert("RGB").save(ios / "icon-tinted.png", optimize=True)

    res = ROOT / "android" / "app" / "src" / "main" / "res"
    (res / "drawable-night").mkdir(exist_ok=True)
    (res / "drawable" / "ic_launcher_background.xml").write_text(
        android_background(LIGHT_TILE, "The icon's light tile, a little greyer at the foot (the web's light favicon).")
    )
    (res / "drawable-night" / "ic_launcher_background.xml").write_text(
        android_background(DARK_TILE, "The icon's dark ink, for launchers that follow night mode.")
    )
    (res / "drawable" / "ic_launcher_foreground.xml").write_text(
        android_foreground(
            LIGHT, "finode's icon, A · Ledger F (the owner's pick, 2026-12-13): green, yellow, red bars."
        )
    )
    (res / "drawable-night" / "ic_launcher_foreground.xml").write_text(
        android_foreground(DARK, "finode's icon in dark: the kinds' bright colours on dark ink.")
    )
    (res / "drawable" / "ic_launcher_monochrome.xml").write_text(android_monochrome())

    dev = ios.parent / "AppIcon-Dev.appiconset"
    dev.mkdir(exist_ok=True)
    png(1024, DEV_TILE, solid(DEV)).convert("RGB").save(dev / "icon.png", optimize=True)
    debug = ROOT / "android" / "app" / "src" / "debug" / "res"
    # Night too, or the real app's dark layers would win there.
    for folder in ("drawable", "drawable-night"):
        (debug / folder).mkdir(exist_ok=True)
        (debug / folder / "ic_launcher_background.xml").write_text(
            android_background(DEV_TILE, "The development app's blue tile.")
        )
        (debug / folder / "ic_launcher_foreground.xml").write_text(
            android_foreground(DEV, "The development app's bars, white.")
        )


if __name__ == "__main__":
    main()
