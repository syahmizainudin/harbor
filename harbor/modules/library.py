"""The Library module: cbz-shelf, and new files indexed as soon as they land in a library folder."""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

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


class LibraryAccessAdmin:
    """Library access (``roles.manage``): who may see each library. A non-admin changes it only for
    libraries they can see, and only for roles within their own permissions."""

    actions: ClassVar[dict[str, str]] = {"library-access": "roles.manage"}

    def __init__(self, accounts, library):
        self.accounts, self.library = accounts, library

    def libraries(self, me) -> list[dict]:
        """The libraries ``me`` can see, each with its access rule."""
        from ..perms import hidden_libraries

        rules, libs = self.accounts.library_rules(), self.library.libraries(counts=False)
        hidden = hidden_libraries(rules, me)
        open_rule = {"roles": None, "guests": True}
        return [{**x, **rules.get(x["id"], open_rule)} for x in libs if x["id"] not in hidden]

    def state(self, me: dict, perms: set) -> dict:
        return {"admin_libraries": self.libraries(me)} if "roles.manage" in perms else {}

    def post(self, action: str, body: dict, me: dict, within) -> tuple[int, dict]:
        from ..accounts import ADMIN_ROLE

        acc = self.accounts
        lid, roles, guests = int(body["id"]), body.get("roles"), body.get("guests", True)
        current = next((x for x in self.libraries(me) if x["id"] == lid), None)
        if current is None:
            raise KeyError(f"no library {lid}")
        if not me["admin"]:
            every = {r["id"] for r in acc.roles()} - {ADMIN_ROLE}  # Admin always sees all

            def seen(x):
                return every if x is None else set(x) - {ADMIN_ROLE}

            for rid in seen(current["roles"]) ^ seen(roles if isinstance(roles, list) else None):
                if rid in every and not within(acc.role(rid)["perms"]):
                    raise PermissionError("that changes a role with permissions you don't have")
        result = acc.set_library_access(lid, roles, guests)
        acc.forget_libraries({x["id"] for x in self.library.libraries(counts=False)})
        names = {r["id"]: r["name"] for r in acc.roles()}
        who = "every role" if result["roles"] is None else ", ".join(names[r] for r in result["roles"])
        acc.audit(
            "library access",
            current["name"],
            f"{who or 'Admin only'}; guests {'yes' if guests else 'no'}",
            actor=me,
        )
        return 200, result


def _admin(core, library):
    return LibraryAccessAdmin(core.accounts, library)


EDITABLE = {
    "library_scan": ("Accounts and records", "Rescan the library at start-up (true/false)", "restart")
}


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Library",
        setting="library",
        settings=("library", "library_db", "library_scan"),
        databases=_databases,
        schema=_schema,
        permissions=(
            ("library.read", "Read the library"),
            ("library.edit", "Edit book and series details"),
            ("library.manage", "Manage library folders and scans"),
        ),
        dir_perms=("library.manage",),
        editable=EDITABLE,
        admin=_admin,
        part="library",
        pages=_pages,
        open=_open,
        apis=_apis,
        start=_start,
        stops=((80, _stop),),
    )


MODULE = _module()
