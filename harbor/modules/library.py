"""The Library module: cbz-shelf, and new files indexed as soon as they land in a library folder."""

from __future__ import annotations

from pathlib import Path

from cbzwebp.jobqueue import DONE

NAME = "library"


def index_file(library):
    """``file.kept``: a file kept inside a library folder (a download kept as it is, an .epub say)
    is added now."""

    def add(path: Path) -> None:
        try:
            library.scan_file(path)  # no-op outside the library's folders or for other file types
        except Exception as e:  # noqa: BLE001 - the next full scan picks it up anyway
            print(f"harbor: couldn't add {path} to the library: {e}", flush=True)

    return add


def index_conversion(library):
    """``convert.changed``: a conversion that finished inside a library folder is added now."""
    add = index_file(library)

    def changed(job) -> None:
        if job.state == DONE and job.output:
            add(job.output)

    return changed
