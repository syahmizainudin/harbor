"""The console page, put together from ``harbor/ui/``.

The page is static HTML plus one built script. ``ui/shell.html`` is the page around the tabs: the head
and every shared style, the sidebar with the logo, ``<main>``, and the mount points the script fills
(the sidebar's account button, the phone's bottom bar, the dialogs). Each tab has its own
file, ``ui/<name>.html``, with up to four sections, each starting on a marker line of its own:

    <!-- @style -->   <style> … </style>    CSS only this tab uses
    <!-- @tab -->     the sidebar button
    <!-- @pane -->    the tab's pane, inside <main> (a mount point for its component, or a frame)
    <!-- @dialog -->  dialogs only this tab opens

``@tab`` and ``@pane`` are required. Anything before the first marker is a comment for the reader and is
dropped. ``build`` puts each section, in ``PARTS`` order, where the shell's matching ``@parts:`` line is.

``ui/app.js`` is everything that runs: the Svelte components and modules in ``web/``, compiled by
``npm run build`` and committed, so running harbor never needs Node (``docs/plan-frontend.md``). ``build``
puts it in the page's only ``<script>``, at the shell's ``@parts:app`` line after every pane and dialog,
so all it mounts into is there when it runs.

``build`` runs once, when ``harbor.app`` is imported.
"""

from __future__ import annotations

import re
from pathlib import Path

UI = Path(__file__).parent / "ui"
APP = "app.js"  # written by ``npm run build`` in web/
ICONS = ("192", "512", "maskable")  # ui/icon-<name>.png, the installed app's, drawn by assets/icons.py
HULL = "#12305a"  # --hull in shell.html: the installed app's title bar and start screen

# Sidebar order; ``web/src/nav.js`` has the groups. Every part is always in the page;
# ``applyAccess`` hides the tabs a user can't use.
PARTS = ("home", "library", "video", "games", "download", "convert", "admin")

SECTIONS = ("style", "tab", "pane", "dialog")
REQUIRED = ("tab", "pane")
WRAPPED = {"style": "style"}  # sections written inside <style> tags

_MARKER = re.compile(r"^<!-- @(\w+) -->\n", re.MULTILINE)
_SLOT = re.compile(r"^[ \t]*(?:<!--|/\*) @parts:(\w+) (?:-->|\*/)\n", re.MULTILINE)


def read_part(path: Path) -> dict[str, str]:
    """A tab's file as {section: text}. Raises ValueError, naming the file, if it's malformed."""
    pieces = _MARKER.split(path.read_text())
    found: dict[str, str] = {}
    for name, body in zip(pieces[1::2], pieces[2::2], strict=True):
        if name not in SECTIONS:
            raise ValueError(f"{path.name}: unknown section @{name} (expected one of {', '.join(SECTIONS)})")
        if name in found:
            raise ValueError(f"{path.name}: @{name} appears twice")
        tag = WRAPPED.get(name)
        if tag:
            m = re.fullmatch(rf"<{tag}>\n(.*)</{tag}>\n", body, re.DOTALL)
            if not m:
                raise ValueError(f"{path.name}: @{name} must be one <{tag}> block, tags on own lines")
            body = m.group(1)
        found[name] = body
    for name in REQUIRED:
        if name not in found:
            raise ValueError(f"{path.name}: no @{name} section")
    return found


def build(ui: Path = UI, parts: tuple[str, ...] = PARTS) -> bytes:
    """The whole page: the shell with every part's sections in place of its ``@parts:`` lines."""
    loaded = [read_part(ui / f"{name}.html") for name in parts]
    shell = (ui / "shell.html").read_text()
    slots = _SLOT.findall(shell)
    if sorted(slots) != sorted((*SECTIONS, "app")):
        want = ", ".join((*SECTIONS, "app"))
        raise ValueError(f"shell.html: needs one @parts: line for each of {want}; has {slots}")
    app = (ui / APP).read_text().rstrip("\n")
    if "</script" in app.lower():
        raise ValueError(f"{APP}: contains </script, which would end the page's script early")

    def fill(m: re.Match) -> str:
        if m.group(1) == "app":
            return f"<script>\n{app}\n</script>\n"
        return "".join(p.get(m.group(1), "") for p in loaded)

    return _SLOT.sub(fill, shell).encode()


def manifest(version: str) -> dict:
    """What a browser needs to install harbor as an app. ``version`` is in the icons' addresses, so an
    installed app takes a new logo after an update."""
    icons = [
        {
            "src": f"/api/harbor/icon?name={name}&v={version}",
            "sizes": "192x192" if name == "192" else "512x512",
            "type": "image/png",
            "purpose": "maskable" if name == "maskable" else "any",
        }
        for name in ICONS
    ]
    return {
        "id": "/",
        "name": "Harbor",
        "short_name": "Harbor",
        "description": "Your library, videos, games, downloads and conversions.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": HULL,
        "theme_color": HULL,
        "icons": icons,
    }
