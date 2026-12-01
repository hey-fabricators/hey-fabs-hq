"""Generate the PWA icons in site/assets/icons/.

If you drop your square logo at site/assets/brand/logo-square.png it is centred on the brand
navy. Without it, a simple placeholder (orange + purple speech bubbles) is drawn so the app is
installable straight away. Re-run after replacing the logo:  python scripts/make_icons.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site" / "assets" / "icons"
LOGO = ROOT / "site" / "assets" / "brand" / "logo-square.png"
NAVY, ORANGE, TEAL, PURPLE = "#060F20", "#DE7636", "#4DABAB", "#7948AC"


def placeholder(size: int) -> Image.Image:
    s = size * 4  # draw large, downsample for smooth edges
    im = Image.new("RGBA", (s, s), NAVY)
    d = ImageDraw.Draw(im)
    u = s / 100
    d.rounded_rectangle([14 * u, 18 * u, 62 * u, 56 * u], radius=9 * u, fill=ORANGE)
    d.polygon([(24 * u, 54 * u), (24 * u, 70 * u), (40 * u, 54 * u)], fill=ORANGE)
    for i, h in enumerate((10, 17, 25)):  # rising chart
        x = 24 * u + i * 11 * u
        d.rounded_rectangle([x, (48 - h) * u, x + 7 * u, 48 * u], radius=1.5 * u, fill=NAVY)
    d.rounded_rectangle([46 * u, 40 * u, 88 * u, 74 * u], radius=9 * u, fill=PURPLE)
    d.polygon([(78 * u, 72 * u), (78 * u, 86 * u), (64 * u, 72 * u)], fill=PURPLE)
    d.ellipse([60 * u, 48 * u, 74 * u, 62 * u], fill=TEAL)
    return im.resize((size, size), Image.LANCZOS)


def from_logo(size: int, pad: float) -> Image.Image:
    logo = Image.open(LOGO).convert("RGBA")
    box = int(size * (1 - 2 * pad))
    logo.thumbnail((box, box), Image.LANCZOS)
    im = Image.new("RGBA", (size, size), NAVY)
    im.alpha_composite(logo, ((size - logo.width) // 2, (size - logo.height) // 2))
    return im


def make(size: int, pad: float) -> Image.Image:
    if LOGO.exists():
        return from_logo(size, pad)
    base = placeholder(size)
    if pad <= 0.15:
        return base
    inner = base.resize((int(size * 0.76), int(size * 0.76)), Image.LANCZOS)  # keep inside the maskable safe zone
    im = Image.new("RGBA", (size, size), NAVY)
    im.alpha_composite(inner, ((size - inner.width) // 2, (size - inner.height) // 2))
    return im


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    make(192, 0.1).save(OUT / "icon-192.png")
    make(512, 0.1).save(OUT / "icon-512.png")
    make(512, 0.22).save(OUT / "icon-maskable-512.png")  # extra padding = safe zone for masking
    make(180, 0.08).convert("RGB").save(OUT / "apple-touch-icon.png")
    make(32, 0.04).save(OUT / "favicon-32.png")
    print("icons written", "(from logo)" if LOGO.exists() else "(placeholder)")


if __name__ == "__main__":
    main()
