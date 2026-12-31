"""Draws the installed app's icons (harbor/ui/icon-*.png) from assets/logo.svg. Run it after a logo change:

    PYTHONPATH=.deps python3 assets/icons.py <path to chrome-headless-shell>

Only for development: harbor serves the committed files. chrome-headless-shell draws the SVG (Playwright
installs one, in ~/.cache/ms-playwright/chromium_headless_shell-*/); Chrome itself may never finish.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SIZE = 1024  # drawn at this size, then made smaller
# Android cuts its own shape out of a maskable icon and keeps only the middle circle, 80% wide: the
# background fills the square, and the drawing is small enough for that circle.
INSIDE = 0.72


def maskable(svg: str) -> str:
    head, rect, drawing = re.fullmatch(r"(.*?)(<rect [^>]*/>)(.*)</svg>\s*", svg, re.DOTALL).groups()
    square = re.sub(r' rx="[^"]*"', "", rect)
    if square == rect:
        raise SystemExit("logo.svg: no rounded background <rect> to make square")
    move = 32 * (1 - INSIDE)
    return f'{head}{square}<g transform="translate({move} {move}) scale({INSIDE})">{drawing}</g></svg>'


def draw(svg: str, browser: str) -> Image.Image:
    with tempfile.TemporaryDirectory() as tmp:
        page, shot = Path(tmp) / "icon.html", Path(tmp) / "icon.png"
        page.write_text(
            f"<style>*{{margin:0}} svg{{display:block;width:{SIZE}px;height:{SIZE}px}}</style>{svg}"
        )
        subprocess.run(
            [
                browser,
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                "--default-background-color=00000000",
                f"--user-data-dir={tmp}/profile",
                f"--window-size={SIZE + 100},{SIZE + 200}",
                f"--screenshot={shot}",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=20,
        )
        with Image.open(shot) as im:
            return im.convert("RGBA").crop((0, 0, SIZE, SIZE))


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    browser = sys.argv[1]
    logo = (ROOT / "assets" / "logo.svg").read_text().strip()
    icon, mask = draw(logo, browser), draw(maskable(logo), browser).convert("RGB")
    for name, image, size in (("192", icon, 192), ("512", icon, 512), ("maskable", mask, 512)):
        out = ROOT / "harbor" / "ui" / f"icon-{name}.png"
        image.resize((size, size), Image.Resampling.LANCZOS).save(out, optimize=True)
        print(out.relative_to(ROOT), out.stat().st_size)


if __name__ == "__main__":
    main()
