"""The console page put together from harbor/ui/ (harbor/page.py)."""

import re
import tempfile
import unittest
from pathlib import Path

import cbzshelf
import cbzwebp
import dlqueue
import rpgmshelf
import videoshelf
from PIL import Image

from harbor import page

GOOD_PART = """<!-- a note -->
<!-- @style -->
<style>
  .x { color: red; }
</style>
<!-- @tab -->
    <button class="tab" data-tab="x">X</button>
<!-- @pane -->
  <div id="pane-x"></div>
<!-- @dialog -->
<dialog id="x-dlg"></dialog>
"""

SHELL = """<style>
  /* @parts:style */
</style>
<div class="tabs">
    <!-- @parts:tab -->
</div>
<main>
  <!-- @parts:pane -->
</main>
<!-- @parts:dialog -->
<!-- @parts:app -->
"""

APP = "var harborApp=(function(e){return e})({});\n"


ROOT = Path(page.__file__).parent.parent
ORIGINAL = ROOT / "harbor/ui/shell.html"
COPIES = [ROOT / "harbor/login.html", ROOT / "extension/popup.html"] + [
    Path(tool.__file__).parent / "ui.html" for tool in (cbzwebp, dlqueue, cbzshelf, rpgmshelf, videoshelf)
]


def shared_block(path, name):
    text = path.read_text(encoding="utf-8")
    start, end = f"/* harbor {name}: start", f"/* harbor {name}: end */"
    if text.count(start) != 1 or text.count(end) != 1:
        raise AssertionError(f"{path} needs one block of harbor's {name}, between its two comments")
    return text[text.index(start) : text.index(end)]


def colour_block(path):
    return shared_block(path, "colours")


def contrast(a, b):
    def light(colour):
        parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    low, high = sorted((light(a), light(b)))
    return (high + 0.05) / (low + 0.05)


class SharedColoursTests(unittest.TestCase):
    """Every page carries the same colours by copy (docs/design.md); a drift fails here."""

    def test_every_page_has_the_same_block(self):
        original = colour_block(ORIGINAL)
        for path in COPIES:
            with self.subTest(page=str(path)):
                self.assertEqual(colour_block(path), original)

    def test_text_can_be_read_in_both_themes(self):
        light, dark = colour_block(ORIGINAL).split("@media (prefers-color-scheme: dark)")
        light = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", light))
        dark = {**light, **dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", dark))}
        pairs = [
            (text, back)
            for text in ("text", "muted", "accent", "ok", "warn", "bad", "run")
            for back in ("bg", "panel", "field", "chip", "hover")
        ]
        pairs += [
            ("accent-text", "accent"),
            ("signal-text", "signal"),
            ("signal", "hull"),
            ("signal", "hull-on"),
        ]
        pairs += [
            ("hull-text", "hull"),
            ("hull-text", "hull-on"),
            ("hull-bright", "hull"),
            ("hull-bright", "hull-on"),
        ]
        for name, theme in (("light", light), ("dark", dark)):
            for text, back in pairs:
                with self.subTest(theme=name, text=text, back=back):
                    self.assertGreaterEqual(contrast(theme[text], theme[back]), 4.5)

    def test_the_extensions_badge_is_the_accent(self):
        accent = re.search(r"--accent: (#[0-9a-f]{6});", colour_block(ORIGINAL))[1]
        self.assertIn(f'color: "{accent}"', (ROOT / "extension/background.js").read_text(encoding="utf-8"))


class SharedHeaderTests(unittest.TestCase):
    """Library, Video and Games start alike (docs/design.md); a drift between the three fails here."""

    def test_the_framed_pages_have_the_same_header_css(self):
        library, video, games = (
            shared_block(Path(tool.__file__).parent / "ui.html", "header")
            for tool in (cbzshelf, videoshelf, rpgmshelf)
        )
        self.assertEqual(video, library)
        self.assertEqual(games, library)


class BuiltPageTests(unittest.TestCase):
    def setUp(self):
        self.page = page.build().decode()

    def test_no_markers_left_one_style_and_one_built_script_last(self):
        self.assertNotIn("@parts:", self.page)
        for name in page.SECTIONS:
            self.assertNotIn(f"<!-- @{name} -->", self.page)
        self.assertEqual(self.page.count("<style>"), 1)
        # Everything that runs is the built script (web/ -> ui/app.js), after every pane and mount point.
        self.assertEqual(self.page.count("<script>"), 1)
        app = (page.UI / page.APP).read_text().rstrip("\n")
        self.assertTrue(self.page.endswith(f"<script>\n{app}\n</script>\n</body>\n</html>\n"))
        static = self.page[: self.page.index("<script>")]
        handler = re.search(r"<[^>]*\son[a-z]+=", static)
        self.assertIsNone(handler, "handlers belong in web/, not in the static page")
        tabs = ("homeApp", "convertApp", "downloadApp", "adminApp")
        for mount in ("sideAcctApp", "activityApp", "phoneBarApp", *tabs, "dialogsApp"):
            self.assertEqual(self.page.count(f'id="{mount}"'), 1, mount)
        self.assertTrue(self.page.startswith("<!doctype html>"))
        self.assertTrue(self.page.rstrip().endswith("</html>"))

    def test_every_part_has_its_tab_and_pane_in_order(self):
        tabs = re.findall(r'<button class="tab"[^>]* data-tab="(\w+)"', self.page)
        self.assertEqual(tabs, list(page.PARTS))
        for name in page.PARTS:
            self.assertEqual(self.page.count(f'id="pane-{name}"'), 1, name)
            self.assertEqual(self.page.count(f'id="tab-{name}"'), 1, name)

    def test_ids_are_unique(self):
        ids = re.findall(r'\sid="([^"$]+)"', self.page)
        dupes = {i for i in ids if ids.count(i) > 1}
        self.assertEqual(dupes, set())

    def test_every_ui_file_is_a_part_or_the_shell(self):
        files = {p.stem for p in page.UI.glob("*.html")}
        self.assertEqual(files, {"shell", *page.PARTS})

    def test_the_built_part_is_packaged(self):
        toml = (page.UI.parent.parent / "pyproject.toml").read_text()
        self.assertIn(f'"ui/{page.APP}"', toml)
        self.assertIn('"ui/*.png"', toml)


class InstallTests(unittest.TestCase):
    """What a browser needs to install harbor as an app (docs/plan-app-search.md)."""

    def test_the_icons_are_there_in_their_sizes(self):
        for icon in page.manifest("1.2.3")["icons"]:
            name = re.fullmatch(r"/api/harbor/icon\?name=(\w+)&v=1\.2\.3", icon["src"])[1]
            with self.subTest(name), Image.open(page.UI / f"icon-{name}.png") as im:
                self.assertEqual((im.format, f"{im.width}x{im.height}"), ("PNG", icon["sizes"]))
                corner = im.convert("RGBA").getpixel((0, 0))[3]
                # Android cuts the shape out of a maskable icon itself, so that one fills its square.
                self.assertEqual(corner, 255 if icon["purpose"] == "maskable" else 0)
        self.assertEqual({p.stem for p in page.UI.glob("*.png")}, {f"icon-{n}" for n in page.ICONS})

    def test_the_maskable_drawing_is_in_the_middle_circle(self):
        with Image.open(page.UI / "icon-maskable.png") as im:
            im, half = im.convert("RGB"), im.width / 2
            for y in range(0, im.height, 4):
                row = im.getpixel((0, y))  # the background: one colour across
                for x in range(0, im.width, 4):
                    if (x - half) ** 2 + (y - half) ** 2 > (0.4 * im.width) ** 2:
                        far = max(abs(a - b) for a, b in zip(im.getpixel((x, y)), row, strict=True))
                        self.assertLess(far, 12, (x, y))

    def test_the_colours_are_the_hull(self):
        light, dark = re.findall(r"--hull: (#[0-9a-f]{6});", colour_block(ORIGINAL))
        built = page.build().decode()
        for colour, theme in ((light, "light"), (dark, "dark")):
            tag = f'<meta name="theme-color" content="{colour}" media="(prefers-color-scheme: {theme})">'
            self.assertIn(tag, built)
        got = page.manifest("1")
        self.assertEqual({got["theme_color"], got["background_color"]}, {light})

    def test_the_head_asks_only_harbor(self):
        head = page.build().decode().split("<style>")[0]
        links = re.findall(r'(?:href|src)="([^"]{0,30})', head)
        self.assertEqual([x for x in links if not x.startswith("data:")], ["/api/harbor/manifest"])


class ReadPartTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write(self, name, text):
        (self.dir / name).write_text(text)
        return self.dir / name

    def test_sections_unwrapped(self):
        got = page.read_part(self.write("x.html", GOOD_PART))
        self.assertEqual(got["style"], "  .x { color: red; }\n")
        self.assertEqual(got["pane"], '  <div id="pane-x"></div>\n')
        self.assertEqual(got["dialog"], '<dialog id="x-dlg"></dialog>\n')

    def test_build_from_a_shell(self):
        self.write("x.html", GOOD_PART)
        self.write("shell.html", SHELL)
        self.write("app.js", APP)
        out = page.build(self.dir, ("x",)).decode()
        self.assertIn("<style>\n  .x { color: red; }\n</style>", out)
        self.assertIn('<main>\n  <div id="pane-x"></div>\n</main>', out)
        self.assertIn('<dialog id="x-dlg"></dialog>\n<script>\n' + APP + "</script>\n", out)
        self.assertNotIn("@parts:", out)

    def test_a_built_part_that_would_end_the_script_is_refused(self):
        self.write("x.html", GOOD_PART)
        self.write("shell.html", SHELL)
        self.write("app.js", 'var s = "</SCRIPT><img src=x>";\n')
        with self.assertRaisesRegex(ValueError, "app.js"):
            page.build(self.dir, ("x",))

    def test_malformed_parts_name_the_file(self):
        cases = {
            "unknown": GOOD_PART.replace("@style", "@styles"),
            "twice": GOOD_PART + "<!-- @tab -->\n<button></button>\n",
            "no pane": GOOD_PART.replace("<!-- @pane -->\n", ""),
            "unwrapped": GOOD_PART.replace("<style>\n", ""),
            "a script": GOOD_PART + "<!-- @script -->\n<script>\nlet x;\n</script>\n",  # JS is in web/
        }
        for why, text in cases.items():
            with self.subTest(why), self.assertRaisesRegex(ValueError, r"^bad\.html: "):
                page.read_part(self.write("bad.html", text))

    def test_shell_missing_a_slot(self):
        self.write("x.html", GOOD_PART)
        self.write("app.js", APP)
        for slot in ("dialog", "app"):
            self.write("shell.html", SHELL.replace(f"<!-- @parts:{slot} -->\n", ""))
            with self.subTest(slot), self.assertRaisesRegex(ValueError, "shell.html"):
                page.build(self.dir, ("x",))


if __name__ == "__main__":
    unittest.main()
