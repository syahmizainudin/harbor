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


def subscribe(events, library) -> None:
    from . import CONVERTED_LIBRARY, KEPT_LIBRARY

    events.on("file.kept", KEPT_LIBRARY, index_file(library), NAME)
    events.on("convert.changed", CONVERTED_LIBRARY, index_conversion(library), NAME)


def _path(setting: str, default: Path) -> Path:
    return Path(setting).expanduser() if setting else default


def _databases(settings) -> dict[str, Path]:
    from ..app import default_library_db

    return {"library": _path(settings.library_db, default_library_db())}


def _schema() -> dict[str, int]:
    from cbzshelf import library as L

    return {"library": len(L.MIGRATIONS)}


def _open(core):
    import sqlite3

    from cbzshelf.library import Library

    from ..app import default_library_cache
    from ..module import StartError

    try:
        library = Library(_databases(core.settings)["library"], default_library_cache())
    except (OSError, sqlite3.Error) as e:
        raise StartError(f"harbor: cannot open the library database: {e}") from e
    admin = core.accounts.first_admin() if core.accounts is not None else None
    if admin is not None and (moved := library.give_user_data(0, admin["id"])):
        # Reading progress and favourites from before accounts belong to the first admin.
        print(f"harbor: gave {moved} reading record(s) from before accounts to {admin['name']}", flush=True)
    subscribe(core.events, library)
    return library


def _apis(core, library) -> dict:
    from cbzshelf.web import LibraryAPI

    from . import ADDED_LIBRARY
    from ..app import AuditedLibraryAPI, _user_id, library_matches
    from ..perms import GuestSafeLibraryAPI, can, guest_can, make_visible

    visible = make_visible(core.accounts, library) if core.accounts is not None else None

    def in_library(urls) -> dict:
        """``download.added``: the URLs whose file the library already has, among the libraries
        the user may see."""
        return {"in_library": library_matches(library, urls, visible() if visible else None)}

    core.events.on("download.added", ADDED_LIBRARY, in_library, NAME)
    api = LibraryAPI(library, user_of=_user_id, can=guest_can if core.guests else can, visible=visible)
    if core.guests:
        api = GuestSafeLibraryAPI(AuditedLibraryAPI(api, core.accounts, library))
    return {"/api/library/": api}


def _pages() -> dict[str, bytes]:
    from cbzshelf.web import UI_HTML

    return {"/library": UI_HTML}


def _start(core, library) -> None:
    if core.settings.library_scan and library.roots():
        library.scan()  # picks up what changed while harbor was stopped; runs in the background


def _stop(core, library) -> None:
    library.close()  # last of the three: a finishing conversion may still add a book


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Library",
        settings=("library_db", "library_scan"),
        databases=_databases,
        schema=_schema,
        dir_perms=("library.manage",),
        part="library",
        pages=_pages,
        open=_open,
        apis=_apis,
        start=_start,
        stops=((80, _stop),),
    )


MODULE = _module()
