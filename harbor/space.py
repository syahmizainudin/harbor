"""Free space on the drives harbor's folders are on. Only asks: nothing is written, made or removed."""

from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path


def drives(folders: list[tuple[str, Path]]) -> tuple[list[dict], list[dict]]:
    """``folders``: (what it is for, folder). Returns the drives they are on, each once with its
    total and free bytes and its folders, and the folders that can't be used, with why."""
    found: dict[int, dict] = {}
    unusable = []
    for label, folder in folders:
        entry = {"label": label, "path": str(folder)}
        try:
            st = os.stat(folder)
            if not stat.S_ISDIR(st.st_mode):
                raise NotADirectoryError
            device = st.st_dev
            if device not in found:
                space = shutil.disk_usage(folder)
                found[device] = {
                    "mount": str(_mount(folder)),
                    "total": space.total,
                    "free": space.free,
                    "folders": [],
                }
        except (FileNotFoundError, NotADirectoryError):
            unusable.append(entry | {"why": "isn't there"})
            continue
        except OSError as e:  # no permission, or a drive that doesn't answer
            unusable.append(entry | {"why": e.strerror or str(e)})
            continue
        found[device]["folders"].append(entry)
    return sorted(found.values(), key=lambda d: d["mount"]), unusable


def _mount(folder: Path) -> Path:
    """Where the drive ``folder`` is on is mounted."""
    at = folder.resolve()
    while not os.path.ismount(at) and at != at.parent:
        at = at.parent
    return at
