"""The Admin page's Status section (``GET /api/admin/status``, ``settings.manage``): ``harbor
doctor``'s checks, the drives, the backups and the versions, of the harbor that is running.

It only reads, and is asked for when the section opens, never on a poll: doctor opens every database
and runs ffprobe. What it says is about the running harbor, so it uses the settings, pins and
third-party modules harbor started with. In particular it never calls ``load_extra`` again: that
would put the modules' settings back to their defaults.
"""

from __future__ import annotations

import importlib
import os
import re
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from .config import ConfigError, Settings, find_env_file, watch_list
from .maint import (
    BACKUP_NAME,
    PINNED,
    _pins,
    data_files,
    default_backup_dir,
    doctor,
    library_roots,
)
from .space import drives

# Whose folders are named only to those who manage them: the libraries' own pages show paths to nobody else.
MANAGERS = {"Library": "library.manage", "Video": "video.manage", "Games": "games.manage"}
VERSION = re.compile(r'^__version__ = "([^"]+)"', re.M)


class Status:
    def __init__(self, running: Callable[[], Settings], extras: tuple = ()):
        """``running``: the settings harbor runs with. ``extras``: the third-party modules loaded.
        Made at start-up, so it can tell what changed on disk since."""
        self.running = running
        self.extras = extras
        self.pins = _pins()
        self.env_seen = _env_file(running())

    def report(self, perms) -> dict:
        """``perms``: the permissions of the person asking."""
        settings = self.running()
        usable, unusable = drives(folders(settings, self.extras))
        private = set()
        for entry in [*(f for d in usable for f in d["folders"]), *unusable]:
            if MANAGERS.get(entry["label"], "") not in {"", *perms}:
                private.add(os.path.realpath(entry["path"]))
                entry["path"] = None
        for d in usable:
            if d["mount"] in private:  # the drive is that folder
                d["mount"] = None
        return {
            "at": time.time(),
            "checks": [
                {"level": level.lower(), "text": text}
                for level, text in doctor(
                    settings,
                    loaded=self.extras,
                    pins=self.pins,
                    folders=MANAGERS["Library"] in perms,
                )
            ],
            "env_changed": _env_file(settings) != self.env_seen,
            "drives": usable,
            "unusable": unusable,
            "backups": backups(default_backup_dir()),
            "versions": self._versions(),
        }

    def _versions(self) -> list[dict]:
        """Harbor and each tool: the version running, the one harbor pins, and the one on disk, which
        is newer after an update until harbor restarts."""
        out = []
        for name, module in {"harbor": "harbor", **PINNED}.items():
            try:
                loaded = importlib.import_module(module)
            except ImportError:  # doctor's checks say so too
                out.append({"name": name, "running": None, "pinned": self.pins.get(name), "disk": None})
                continue
            out.append(
                {
                    "name": name,
                    "running": loaded.__version__,
                    "pinned": self.pins.get(name),
                    "disk": _version_on_disk(loaded),
                }
            )
        return out


def folders(settings: Settings, extras: tuple = ()) -> list[tuple[str, Path]]:
    """(what it is for, folder): every folder harbor reads from or writes to. Yours are listed even
    when they are gone; harbor's own only once they are made."""
    from .app import default_library_cache
    from .modules.video import default_video_data

    files = data_files(settings, extras)
    out: list[tuple[str, Path]] = []
    if settings.download and settings.download_dir:
        out.append(("Downloads", _given(settings.download_dir)))
    for label, name, on in (
        ("Library", "library", settings.library),
        ("Video", "video", settings.video),
        ("Games", "games", settings.games),
    ):
        if on and files[name].is_file():
            try:
                out += [(label, Path(r)) for r in library_roots(files[name])]
            except sqlite3.Error:  # doctor's check of that database says why
                pass
    if settings.convert:
        out += [("Watch folder", _given(d)) for d in watch_list(settings)]
    own = [("Harbor's data", p) for p in dict.fromkeys(f.parent for f in files.values() if f.is_file())]
    if settings.library:
        own.append(("Library covers", default_library_cache()))
    if settings.video:
        own.append(("Video cache", default_video_data()))
    own.append(("Backups", default_backup_dir()))
    return out + [(label, p) for label, p in own if p.is_dir()]


def _given(raw: str) -> Path:
    """A folder from a setting, as the queues and the watcher read it."""
    from cbzwebp.core import normalize_path

    try:
        return normalize_path(raw)
    except (OSError, RuntimeError):  # a link that leads back to itself: ``drives`` says so
        return Path(os.path.expanduser(raw))


def backups(folder: Path) -> dict:
    """The default backup folder: how many backups it has, and when the newest was made (None
    without one). Backups made with ``--to`` somewhere else aren't known here."""
    try:
        names = sorted(p.name for p in folder.iterdir() if BACKUP_NAME.match(p.name) and p.is_dir())
    except OSError:
        names = []
    last = None
    if names:
        try:
            last = time.mktime(time.strptime(names[-1], "%Y%m%d-%H%M%S"))
        except ValueError:  # eight and six digits that aren't a time
            pass
    return {"folder": str(folder), "count": len(names), "last": last}


def _env_file(settings: Settings) -> tuple[str, int] | None:
    """The .env file harbor started with, or without one the file its next start would find, and when
    it last changed. None when there is none."""
    try:
        path = settings.source or find_env_file(None)
        return (str(path), os.stat(path).st_mtime_ns) if path else None
    except (OSError, ConfigError):
        return None


def _version_on_disk(module) -> str | None:
    try:
        found = VERSION.search(Path(module.__file__).read_text(encoding="utf-8"))
    except OSError:
        return None
    return found.group(1) if found else None
