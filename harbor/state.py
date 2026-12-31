"""Keep unfinished jobs across restarts.

When a job changes, the queued and running jobs of both queues are written to a small JSON file
(``HARBOR_STATE_FILE``, default ``$XDG_STATE_HOME/harbor/queue.json``). Changes are batched: the
first one schedules a save ``SAVE_DELAY`` seconds later, which writes everything changed by then.
At start-up the jobs are added again through the queues' public ``add`` methods.

  * The API key is never written. A restored download that needs a key uses the ``.env`` key;
    without one it is skipped with a note.
  * A running job comes back as queued. A conversion starts over. A download carries on from its last
    safe point (dl-queue's ``Download.resume``), however harbor stopped; without one it starts over,
    and its leftover ``.part`` is removed first, so it isn't mistaken for another file.
  * Finished and cancelled jobs are not kept, and a download's link to its convert job is not kept.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from cbzwebp.jobqueue import ACTIVE, JobQueue
from dlqueue.download import Auth, DownloadQueue, check_resume
from dlqueue.paths import PART_SUFFIX

from .config import xdg_path

FORMAT = 1


def default_state_file() -> Path:
    return xdg_path("XDG_STATE_HOME", "harbor", "queue.json")


SAVE_DELAY = 0.5  # seconds from the first unsaved change to the save that writes it
SAVE_RETRY = 5  # seconds until a save that failed (a full disk, say) is tried again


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
        # Saved downloads with a safe point whose folder isn't there (a drive not connected yet): kept,
        # and written back on every save, or their ``.part`` would be left behind for good.
        self._away: list[dict] = []
        self._resumable: set[int] = set()  # downloads whose safe point is in the file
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
    def on_change(self, job=None) -> None:
        """Queue ``on_change`` hook: mark the state changed and schedule one save for the batch. A
        download that gave up its safe point is saved at once: it is about to overwrite its
        ``.part``, which the file must no longer describe."""
        if not (self._enabled and self._queues):
            return
        # A conversion has no ``resume``; its id could be a download's.
        now = hasattr(job, "resume") and job.resume is None and job.id in self._resumable
        with self._sched:
            self._dirty = True
            if not now:
                self._start_timer(self.delay)
        if now and self._flush_or_retry():
            self._resumable.discard(job.id)

    def _start_timer(self, delay: float) -> None:
        """Schedule a save, unless one is. Call with ``_sched`` held."""
        if self._timer is None:
            self._timer = threading.Timer(delay, self._scheduled_save)
            self._timer.daemon = True
            self._timer.start()

    def _scheduled_save(self) -> None:
        with self._sched:
            self._timer = None
        self._flush_or_retry()

    def _flush_or_retry(self) -> bool:
        """``flush``; a failure is printed and tried again later, never raised: harbor tells the
        history of a change after telling this."""
        try:
            self.flush()
            return True
        except OSError as e:
            print(f"harbor: couldn't save the unfinished jobs: {e}", flush=True)
        with self._sched:
            self._dirty = True
            if self._enabled:
                self._start_timer(max(self.delay, SAVE_RETRY))
        return False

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
        full = self._snapshot(cq, dq)
        for key, queue in (("convert", cq), ("downloads", dq)):
            if queue is None:
                full[key] = list(self._parked[key])
        full["downloads"] += self._away
        return full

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
                    "resume": self._safe_point(j),  # its safe point, also while it waits after a restart
                    "lane": getattr(j, "lane", ""),
                    "auth_ref": getattr(j, "auth_ref", ""),  # "auto": the key is picked again at each try
                    "owner": self._owner("download", j.id),
                }
                for j in (dq.jobs() if dq is not None else ())
                if j.state in ACTIVE
            ],
        }

    def _safe_point(self, job) -> dict | None:
        if job.resume:
            self._resumable.add(job.id)
        return job.resume  # read after that: given up since, it's None here or ``on_change`` saves again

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
            f.flush()
            os.fsync(f.fileno())  # a power cut leaves the old file or this one, never half of it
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
        dq = self._queues[1]
        was_paused = dq is not None and dq.paused
        if dq is not None:
            dq.set_paused(True)  # none starts, and changes its ``.part``, before that save
        try:
            restored = self._restore_jobs(data, api_key, notes)
        finally:
            self.enabled = was_enabled
        if was_enabled:
            self.save()
        if dq is not None:
            dq.set_paused(was_paused)
        if restored:
            notes.insert(0, f"restored {restored} unfinished job(s) from the last run")
        return notes

    def discard(self) -> list[str]:
        """Instead of ``restore`` when saved jobs aren't added back (``HARBOR_RESTORE``): remove the
        partial files the last run kept for them. No notes."""
        for d in (self.load() or {}).get("downloads", []):
            self._remove_part(d)
        return []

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
                added = self._restore_download(dq, d, api_key, lanes, notes)
            except (KeyError, TypeError, ValueError, OSError) as e:
                notes.append(f"not restored: {d.get('url', '?')}: {e}")
                added = 0
            folder = d.get("dest_dir")
            if not added and d.get("resume") and folder and not os.path.isdir(str(folder)):  # never raises
                self._away.append(d)
                notes.append(f"{d.get('url', '?')}: kept until its folder is back; then restart harbor")
            elif not added:
                self._remove_part(d)
            restored += added
        return restored

    def _remove_part(self, d: dict) -> None:
        """Remove the ``.part`` of a saved download that isn't carried on, unless it is now the file of
        another one in the queue (the same link, added again while its folder was away)."""
        dq = self._queues[1]
        held = {(j.dest_dir, j.filename) for j in dq.jobs()} if dq is not None else ()
        try:
            if d.get("filename") and (d["dest_dir"], d["filename"]) not in held:
                (Path(d["dest_dir"]) / (d["filename"] + PART_SUFFIX)).unlink(missing_ok=True)
        except (KeyError, TypeError, OSError):
            pass  # a damaged entry, or a folder that can't be reached: there is nothing to do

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
        try:
            resume = check_resume(d["resume"]) if d.get("resume") else None
        except ValueError:
            resume = None
        if resume is None:
            self._remove_part(d)
        auth = Auth(mode, api_key if mode != "none" else "", d.get("auth_name", ""))
        lane = d.get("lane") or ""
        if lane and lane not in lanes:  # removed since: the default lane, as dl-queue does
            notes.append(f"{d['url']}: download lane {lane!r} is gone; queued without a lane")
            lane = ""
        kept = {"lane": lane, "auth_ref": d.get("auth_ref") or "", "resume": resume}
        after = d.get("after") or {}
        for key, why in self.off.items():  # a module that is off since: only save the file
            if after.get(key):
                after = {k: v for k, v in after.items() if k != key}
                notes.append(f"{d['url']}: {why}; the file will only be saved")
        # Owner recorded during the add: a saved site key is picked for the owner at once.
        with self._adding("download", dq, d.get("owner")):
            try:
                added, _ = dq.add([d["url"]], d["dest_dir"], auth, after=after, **kept)
            except ValueError:
                if not after.get("games"):
                    raise
                # Its games folder was removed (or Games turned off): download it, keep the file.
                after = {k: v for k, v in after.items() if k != "games"} | {"convert": False}
                added, _ = dq.add([d["url"]], d["dest_dir"], auth, after=after, **kept)
                notes.append(f"{d['url']}: its games folder is gone; the file will only be saved")
        return len(added)
