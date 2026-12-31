"""Keep unfinished jobs across restarts.

When a job changes, the queued and running jobs of both queues are written to a small JSON file
(``HARBOR_STATE_FILE``, default ``$XDG_STATE_HOME/harbor/queue.json``). Changes are batched: the
first one schedules a save ``SAVE_DELAY`` seconds later, which writes everything changed by then.
At start-up the jobs are added again through the queues' public ``add`` methods.

  * The API key is never written. A restored download that needs a key uses the ``.env`` key;
    without one it is skipped with a note.
  * A running job comes back as queued and starts over. A download's leftover ``.part`` (from
    a hard stop) is removed first, so it isn't mistaken for another file.
  * Finished and cancelled jobs are not kept, and a download's link to its convert job is not kept.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from cbzwebp.jobqueue import ACTIVE, JobQueue
from dlqueue.download import Auth, DownloadQueue
from dlqueue.paths import PART_SUFFIX

from .config import xdg_path

FORMAT = 1


def default_state_file() -> Path:
    return xdg_path("XDG_STATE_HOME", "harbor", "queue.json")


SAVE_DELAY = 0.5  # seconds from the first unsaved change to the save that writes it


class QueueStore:
    def __init__(self, path: Path, delay: float = SAVE_DELAY):
        self.path = Path(path)
        self.delay = delay
        self._enabled = True
        self._lock = threading.Lock()  # one snapshot-and-write at a time, and ``enabled`` changes
        self._sched = threading.Lock()  # ``_dirty`` and ``_timer``; never held while saving
        self._dirty = False
        self._timer: threading.Timer | None = None
        self._queues: tuple[JobQueue | None, DownloadQueue | None] | None = None
        self.owners = None  # perms.JobOwners: who queued each job, kept across restarts
        # Saved jobs of a queue whose module is off: kept as they were and written back on every
        # save, so turning the module off for a while never loses them.
        self._parked: dict[str, list] = {"convert": [], "downloads": []}
        self.off: dict[str, str] = {}  # ``after`` key -> why it can't be used (``module.off_after_keys``)

    def attach(
        self, convert_queue: JobQueue | None, download_queue: DownloadQueue | None, owners=None
    ) -> None:
        """``None`` for a queue whose module is off."""
        self._queues = (convert_queue, download_queue)
        self.owners = owners

    def _owner(self, kind: str, job_id: int) -> int | None:
        return self.owners.get(kind, job_id) if self.owners is not None else None

    def _set_owner(self, kind: str, jobs, user_id: int | None) -> None:
        if self.owners is not None:
            for j in jobs:
                self.owners.set(kind, j.id, user_id)

    def _adding(self, kind: str, queue, user_id):
        from contextlib import nullcontext

        return self.owners.adding(kind, queue, user_id) if self.owners is not None else nullcontext()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        """Off: changes are no longer saved, and a scheduled save won't write. Once this returns,
        no save from a change is writing either (shutdown relies on that: it marks running jobs
        cancelled, and a save after that would drop them)."""
        with self._lock:
            self._enabled = bool(value)
        if not value:
            with self._sched:
                if self._timer is not None:
                    self._timer.cancel()
                    self._timer = None

    # ------------------------------------------------------------ saving
    def on_change(self, _job=None) -> None:
        """Queue ``on_change`` hook: mark the state changed and schedule one save for the batch."""
        if not (self._enabled and self._queues):
            return
        with self._sched:
            self._dirty = True
            if self._timer is None:
                self._timer = threading.Timer(self.delay, self._scheduled_save)
                self._timer.daemon = True
                self._timer.start()

    def _scheduled_save(self) -> None:
        with self._sched:
            self._timer = None
        self.flush()

    def flush(self) -> None:
        """Save now if a change hasn't been saved yet (and saving is on)."""
        with self._lock:
            if self._dirty and self._enabled:
                self._write()

    def save(self) -> None:
        """Save now, whatever has changed (shutdown and restore)."""
        with self._lock:
            self._write()

    def snapshot(self) -> dict:
        cq, dq = self._queues
        if cq is None or dq is None:
            full = self._snapshot(cq, dq)
            for key, queue in (("convert", cq), ("downloads", dq)):
                if queue is None:
                    full[key] = list(self._parked[key])
            return full
        return self._snapshot(cq, dq)

    def _snapshot(self, cq, dq) -> dict:
        return {
            "format": FORMAT,
            "convert": [
                {
                    "path": j.path,
                    "quality": j.quality,
                    "delete_original": j.delete_original,
                    "overwrite": j.overwrite,
                    "method": j.method,
                    "owner": self._owner("convert", j.id),
                }
                for j in (cq.jobs() if cq is not None else ())
                if j.state in ACTIVE
            ],
            "downloads": [
                {
                    "url": j.url,  # never contains the key (dl-queue strips it in query mode)
                    "dest_dir": j.dest_dir,
                    "after": j.after,
                    "auth_mode": j.auth.mode,
                    "auth_name": j.auth.name,
                    "filename": j.filename,
                    "lane": getattr(j, "lane", ""),
                    "auth_ref": getattr(j, "auth_ref", ""),  # "auto": the key is picked again at each try
                    "owner": self._owner("download", j.id),
                }
                for j in (dq.jobs() if dq is not None else ())
                if j.state in ACTIVE
            ],
        }

    def _write(self) -> None:
        """Snapshot and write, under ``_lock`` so snapshots reach the file in the order taken. A
        change from here on marks the state changed again and schedules another save."""
        with self._sched:
            self._dirty = False
        data = json.dumps(self.snapshot())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, self.path)

    # ------------------------------------------------------------ restoring
    def load(self) -> dict | None:
        """The saved state, or None. An unreadable file is moved aside, not deleted."""
        if not self.path.is_file():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("format") != FORMAT:
                raise ValueError("unknown format")
            return data
        except (OSError, ValueError):
            self.path.replace(self.path.with_name(self.path.name + ".bad"))
            return None

    def restore(self, api_key: str = "") -> list[str]:
        """Add saved jobs back. Returns notes for anything that couldn't be restored."""
        data = self.load()
        if not data:
            return []
        notes: list[str] = []
        restored = 0
        was_enabled, self.enabled = self.enabled, False  # save once at the end, not per job
        try:
            restored = self._restore_jobs(data, api_key, notes)
        finally:
            self.enabled = was_enabled
        if was_enabled:
            self.save()
        if restored:
            notes.insert(0, f"restored {restored} unfinished job(s) from the last run")
        return notes

    def _restore_jobs(self, data: dict, api_key: str, notes: list[str]) -> int:
        cq, dq = self._queues
        self._park(data, notes)
        restored = 0
        for c in data.get("convert", []) if cq is not None else ():
            try:
                added, _ = cq.add(
                    [c["path"]],
                    int(c["quality"]),
                    delete_original=bool(c["delete_original"]),
                    overwrite=bool(c.get("overwrite", False)),
                    recursive=False,
                    method=int(c.get("method", 4)),
                )
                restored += len(added)
                self._set_owner("convert", added, c.get("owner"))
            except (KeyError, TypeError, ValueError, OSError) as e:
                notes.append(f"not restored: conversion of {c.get('path', '?')}: {e}")
        if dq is None:
            return restored
        lanes = {x.name for x in dq.lanes()}
        for d in data.get("downloads", []):
            try:
                restored += self._restore_download(dq, d, api_key, lanes, notes)
            except (KeyError, TypeError, ValueError, OSError) as e:
                notes.append(f"not restored: {d.get('url', '?')}: {e}")
        return restored

    def _park(self, data: dict, notes: list[str]) -> None:
        """Keep the saved jobs of a queue whose module is off, as they are, for when it is back on."""
        cq, dq = self._queues
        for key, queue, what, setting in (
            ("convert", cq, "conversion", "HARBOR_CONVERT"),
            ("downloads", dq, "download", "HARBOR_DOWNLOAD"),
        ):
            if queue is None and data.get(key):
                self._parked[key] = list(data[key])
                n = len(data[key])
                notes.append(f"{n} saved {what}(s) wait until {setting} is on again")

    def _restore_download(self, dq, d: dict, api_key: str, lanes: set[str], notes: list[str]) -> int:
        """Queue one saved download again; how many were added (0 for one that can't come back).
        What changed since it was saved (its lane, a module, its games folder) is a note."""
        mode = d.get("auth_mode", "none")
        if mode != "none" and not api_key:
            notes.append(f"not restored: {d['url']}: its API key isn't kept across restarts; add it again")
            return 0
        if d.get("filename"):
            (Path(d["dest_dir"]) / (d["filename"] + PART_SUFFIX)).unlink(missing_ok=True)
        auth = Auth(mode, api_key if mode != "none" else "", d.get("auth_name", ""))
        lane = d.get("lane") or ""
        if lane and lane not in lanes:  # removed since: the default lane, as dl-queue does
            notes.append(f"{d['url']}: download lane {lane!r} is gone; queued without a lane")
            lane = ""
        ref = d.get("auth_ref") or ""
        after = d.get("after") or {}
        for key, why in self.off.items():  # a module that is off since: only save the file
            if after.get(key):
                after = {k: v for k, v in after.items() if k != key}
                notes.append(f"{d['url']}: {why}; the file will only be saved")
        # Owner recorded during the add: a saved site key is picked for the owner at once.
        with self._adding("download", dq, d.get("owner")):
            try:
                added, _ = dq.add([d["url"]], d["dest_dir"], auth, after=after, lane=lane, auth_ref=ref)
            except ValueError:
                if not after.get("games"):
                    raise
                # Its games folder was removed (or Games turned off): download it, keep the file.
                after = {k: v for k, v in after.items() if k != "games"} | {"convert": False}
                added, _ = dq.add([d["url"]], d["dest_dir"], auth, after=after, lane=lane, auth_ref=ref)
                notes.append(f"{d['url']}: its games folder is gone; the file will only be saved")
        return len(added)
