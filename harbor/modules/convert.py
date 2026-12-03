"""The Convert module: cbz-webp's convert queue, and what a download asks of it afterwards."""

from __future__ import annotations

import sys
from pathlib import Path

from cbzwebp.core import ARCHIVE_EXTS

from . import AFTER_CONVERT

NAME = "convert"


def check_after(after: dict, *_) -> dict:
    """``download.check_after``: the convert options of ``after``, filled in (raises ValueError)."""
    quality = int(after.get("quality", 80))
    if not 1 <= quality <= 100:
        raise ValueError("quality must be 1-100")
    method = int(after.get("method", 4))
    if not 0 <= method <= 6:
        raise ValueError("method must be 0-6")
    return {
        "convert": bool(after.get("convert", True)),
        "quality": quality,
        "delete_original": bool(after.get("delete_original", True)),
        "method": method,
    }


def hand_off(convert_queue, owners=None):
    """``download.saved``: queue a downloaded archive for conversion when ``after.convert`` asks.
    The conversion belongs to whoever queued the download. A duplicate already in the convert
    queue is claimed too, and the row keeps saying "saved"."""

    def saved(job, path: Path) -> bool:
        after = job.after
        if not after.get("convert") or path.suffix.lower() not in ARCHIVE_EXTS:
            return False
        added, _ = convert_queue.add(
            [path],
            after["quality"],
            delete_original=after["delete_original"],
            recursive=False,
            method=after.get("method", 4),
        )
        if added:
            job.linked_id = added[0].id
            job.message = "saved; queued for conversion"
            if owners is not None:
                owners.set("convert", added[0].id, owners.get_settled("download", job.id))
        return True

    return saved


def make_queue(events, jobs: int, image_threads: int | None, on_change=None):
    """The convert queue: ``on_change`` (the core's saved jobs and history) first, then
    ``convert.changed`` for the modules."""
    from cbzwebp.jobqueue import JobQueue

    def changed(job) -> None:
        if on_change:
            on_change(job)
        events.notify("convert.changed", job)

    return JobQueue(workers=jobs, image_threads=image_threads, on_change=changed).start()


def subscribe(events, queue, owners=None) -> None:
    from . import AFTER_CONVERT, SAVED_CONVERT

    events.on("download.check_after", AFTER_CONVERT, check_after, NAME)
    events.on("download.saved", SAVED_CONVERT, hand_off(queue, owners), NAME)


class State:
    def __init__(self, queue, defaults: dict):
        self.queue = queue
        self.defaults = defaults  # quality and effort; the Settings tab changes them live
        self.watcher = None


def _open(core) -> State:
    s = core.settings
    queue = make_queue(core.events, s.jobs, s.threads, core.on_change)
    subscribe(core.events, queue, core.owners)
    return State(queue, {"quality": s.quality, "method": s.method})


def _apis(core, st: State) -> dict:
    from cbzwebp.web import ConvertAPI

    from ..perms import GuardedQueueAPI

    return {
        "/api/": GuardedQueueAPI(ConvertAPI(st.queue, st.defaults), st.queue, NAME, core.owners, core.guests)
    }


def _start(core, st: State) -> None:
    """Watch folders, after the saved jobs are restored."""
    from ..config import watch_list

    s = core.settings
    if not watch_list(s):
        return
    from cbzwebp.watch import Watcher

    try:
        st.watcher = Watcher(
            st.queue,
            watch_list(s),
            s.quality,
            method=s.method,
            delete_original=s.watch_delete_original,
            poll=s.watch_poll,
        ).start()
        kept = "deleted" if s.watch_delete_original else "kept"
        print(f"harbor: watching {', '.join(map(str, st.watcher.folders))} (originals {kept})", flush=True)
    except ValueError as e:
        core.notes.append(f"Not watching folders: {e}")
        print(f"harbor: {e}; not watching folders", file=sys.stderr, flush=True)


def _stop_watcher(core, st: State) -> None:
    if st.watcher:
        st.watcher.stop()


def _stop_queue(core, st: State) -> None:
    st.queue.shutdown()


def after_refusal(after: dict, perms: set) -> str | None:
    """Who may have a download converted afterwards (``GuardedQueueAPI``)."""
    if not after.get("convert", True):
        return None
    if "convert" not in perms:
        return "you may not convert: untick “Convert .zip / .cbz downloads”"
    if after.get("delete_original", True) and "delete_original" not in perms:
        return "you may not delete originals: untick “Delete original .zip” on the Convert tab"
    return None


def _apply(core, st: State, name: str, value) -> None:
    if name in ("quality", "method"):  # new conversions; the watcher keeps its start-up values
        st.defaults[name] = value


EDITABLE = {
    "quality": ("Convert", "Quality (1-100)", "now"),
    "method": ("Convert", "Effort (0-6)", "now"),
    "delete_original": ("Convert", "Delete the original .zip after converting (true/false)", "now"),
    "jobs": ("Convert", "Conversions at once", "restart"),
    "threads": ("Convert", "Image threads per conversion", "restart"),
    "watch_dirs": ("Watch folders", "Folders, separated by ;", "restart"),
    "watch_poll": ("Watch folders", "Seconds between checks", "restart"),
}
# Deletes files with nobody reviewing them: never changed on the page, never tied to delete_original.
READ_ONLY = {
    "watch_delete_original": ("Watch folders", "Delete originals of watched archives (only in .env)")
}


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Convert",
        setting="convert",
        settings=(
            "convert",
            "quality",
            "method",
            "delete_original",
            "jobs",
            "threads",
            "watch_dirs",
            "watch_poll",
            "watch_delete_original",
        ),
        after_keys=("convert",),  # only "convert" asks for it: quality and the rest are always sent
        permissions=(
            ("convert", "Convert archives"),
            ("delete_original", "Delete the original .zip after converting"),
        ),
        dir_perms=("convert",),
        after_refusal=(AFTER_CONVERT, after_refusal),
        editable=EDITABLE,
        read_only=READ_ONLY,
        apply=_apply,
        part="convert",
        open=_open,
        apis=_apis,
        start=_start,
        # The watcher first, so nothing new is queued while stopping; the queue after downloads'.
        stops=((10, _stop_watcher), (50, _stop_queue)),
    )


MODULE = _module()
