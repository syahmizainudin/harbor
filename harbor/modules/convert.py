"""The Convert module: cbz-webp's convert queue, and what a download asks of it afterwards."""

from __future__ import annotations

from pathlib import Path

from cbzwebp.core import ARCHIVE_EXTS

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
