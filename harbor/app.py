"""Harbor: the cbz-webp convert queue and the dl-queue download queue on one page.

All the queue, file and server logic lives in the tools. Harbor's features are modules
(``module.py``, ``modules/``) connected by events (``events.py``). This file keeps:
  * ``serve_modules``: the opened modules' APIs and pages with the core's (account, admin, history);
  * ``build`` / ``serve_harbor`` / ``check_after`` / ``make_on_saved``: the same wiring from objects
    a caller already has (tests use them);
  * the API key and page defaults from its settings (``config.py``; the key stays here).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import ClassVar
from http.server import ThreadingHTTPServer
from pathlib import Path

from cbzshelf.library import Library
from cbzshelf.web import LibraryAPI
from cbzwebp.core import ARCHIVE_EXTS
from cbzwebp.jobqueue import JobQueue
from cbzwebp.web import current_user, serve
from dlqueue.download import Download, DownloadQueue, Lane, parse_hours
from dlqueue.web import DownloadAPI

from . import __version__, page
from .events import Events
from .config import Settings, host_list, watch_list, xdg_path

UI_HTML = page.build()
LOGIN_HTML = (Path(__file__).parent / "login.html").read_bytes()


def missing_dependencies() -> list[str]:
    """What the installed cbz-webp and cbz-shelf lack of the API harbor needs (empty when all is
    there). Harbor never runs with less: no sign-in or no library permissions would open it up."""
    import inspect

    missing = []
    for param in ("auth", "ssl_context", "trust_proxy"):
        if param not in inspect.signature(serve).parameters:
            missing.append(f"cbz-webp serve({param}=...)")
    for param in ("can", "visible"):
        if param not in inspect.signature(LibraryAPI).parameters:
            missing.append(f"cbz-shelf LibraryAPI({param}=...)")
    for param in ("rate", "auth_for", "url_for", "min_free"):
        if param not in inspect.signature(DownloadQueue).parameters:
            missing.append(f"dl-queue DownloadQueue({param}=...)")
    try:
        import cryptography.fernet  # noqa: F401  (saved site keys)
    except ImportError:
        missing.append("cryptography (for saved site keys)")
    try:
        import cbzwebp.watch  # noqa: F401
    except ImportError:
        missing.append("cbz-webp watch folders")
    try:
        from rpgmshelf.gameserver import GameServer

        for param in ("frame_ancestors", "public_url"):
            if param not in inspect.signature(GameServer).parameters:
                missing.append(f"rpgm-shelf GameServer({param}=...)")
    except ImportError:
        missing.append("rpgm-shelf (the Games tab)")
    try:
        from videoshelf.library import Library as VideoLibrary

        if "picture_height" not in inspect.signature(VideoLibrary).parameters:
            missing.append("video-shelf Library(picture_height=...)")
    except ImportError:
        missing.append("video-shelf (the Video tab)")
    for name in ("give_user_data", "scan_file", "libraries", "book_file"):
        if not hasattr(Library, name):
            missing.append(f"cbz-shelf Library.{name}")
    return missing


def wire_after(events: Events, games_of: Callable[[], object] | None = None) -> None:
    """Subscribe the modules' checks of a download's ``after`` (Games, then Convert)."""
    from .modules import AFTER_CONVERT, AFTER_GAMES
    from .modules import convert as convert_mod
    from .modules import games as games_mod

    events.on("download.check_after", AFTER_GAMES, games_mod.check_after(games_of), games_mod.NAME)
    events.on("download.check_after", AFTER_CONVERT, convert_mod.check_after, convert_mod.NAME)


def wire_saved(
    events: Events,
    convert_queue: JobQueue | None,
    owners=None,
    games_of: Callable[[], object] | None = None,
) -> None:
    """Subscribe the hand-offs of a saved download: unpacked into Games, or queued for conversion."""
    from .modules import SAVED_CONVERT, SAVED_GAMES
    from .modules import convert as convert_mod
    from .modules import games as games_mod

    events.on("download.saved", SAVED_GAMES, games_mod.unpack_download(games_of, events), games_mod.NAME)
    if convert_queue is not None:
        hand_off = convert_mod.hand_off(convert_queue, owners)
        events.on("download.saved", SAVED_CONVERT, hand_off, convert_mod.NAME)


def after_checker(events: Events, off: dict[str, str] | None = None):
    """dl-queue's ``check_after``: what a download does after it's saved, from every module that
    answers ``download.check_after`` (raises ValueError). ``off`` maps the ``after`` keys of
    modules that are off to the reason they can't be used."""

    def check(after: dict) -> dict:
        for key, why in (off or {}).items():
            if after.get(key):
                raise ValueError(why)
        return events.collect("download.check_after", after)

    return check


def saved_emitter(events: Events):
    """dl-queue's ``on_saved``: ``download.saved`` (one module takes the file), else ``file.kept``."""

    def on_saved(job: Download, path: Path) -> None:
        claimed = events.claim("download.saved", job, path)
        if claimed is False:
            events.notify("file.kept", path)
        elif claimed is not True:  # a module failed after taking it: the file stays where it is
            job.message = f"saved; not handed on: {claimed}"

    return on_saved


def check_after(after: dict, games_of: Callable[[], object] | None = None) -> dict:
    """Validate and fill in what a download does after it's saved (raises ValueError): convert it
    (``convert``, ``quality``, ``delete_original``, ``method``), or unpack it into the Games library
    (``games: {root}``, a games folder id; ``games_of()`` gives rpgm-shelf's Library, None when
    Games is off). A download for Games is never converted. Kept for callers outside the queues;
    the queues use ``after_checker``."""
    events = Events()
    wire_after(events, games_of)
    return after_checker(events)(after)


def make_on_saved(
    convert_queue: JobQueue,
    on_kept: Callable[[Path], None] | None = None,
    owners=None,
    games_of: Callable[[], object] | None = None,
    on_unpacked: Callable[[Download, Path, dict], None] | None = None,
):
    """After a download is saved: unpack it into Games if asked (``after.games``), else queue it
    for conversion if it is an archive and asked for (``saved_emitter`` over the modules' handlers).

    ``on_kept(path)`` is called for a file that isn't converted (an .epub, or with conversion off),
    so harbor can add it to the library at once. ``on_unpacked(job, zip_path, game)`` after a
    game is unpacked (harbor audits it). The zip is always kept; a failed unpack says why on the
    download's row."""
    events = Events()
    wire_saved(events, convert_queue, owners, games_of)
    if on_kept:
        events.on("file.kept", 0, on_kept, "harbor")
    if on_unpacked:
        events.on("games.unpacked", 0, on_unpacked, "harbor")
    return saved_emitter(events)


def build(
    *,
    jobs: int = 1,
    image_threads: int | None = None,
    downloads: int = 2,
    timeout: float = 60,
    retries: int = 3,
    on_change: Callable | None = None,
    on_convert_change: Callable | None = None,
    on_download_kept: Callable[[Path], None] | None = None,
    owners=None,
    rate: int = 0,
    hours: str = "",
    fair: bool = False,
    keep_parts: bool = False,
    min_free: int = 0,
    space_also=(),
    games_of: Callable[[], object] | None = None,
    on_unpacked: Callable[[Download, Path, dict], None] | None = None,
    events: Events | None = None,
) -> tuple[JobQueue, DownloadQueue]:
    """Start both queues, with downloads handing archives to the convert queue.

    ``on_change`` is called after any job in either queue changes (harbor saves its state there);
    ``on_convert_change`` only for conversions (harbor adds finished ones to the library);
    ``on_download_kept`` with the path of a download that isn't converted. ``games_of()`` gives
    rpgm-shelf's Library (None while Games is off), for downloads sent to Games; ``on_unpacked``
    runs after one is unpacked. Those hooks are subscribed to ``events`` (a new ``Events`` when not
    given), where modules may subscribe more.
    """
    from .modules import convert as convert_mod
    from .modules import download as download_mod

    events = events if events is not None else Events()
    if on_convert_change:
        events.on("convert.changed", 0, on_convert_change, "harbor")
    if on_download_kept:
        events.on("file.kept", 0, on_download_kept, "harbor")
    if on_unpacked:
        events.on("games.unpacked", 0, on_unpacked, "harbor")
    convert_queue = convert_mod.make_queue(events, jobs, image_threads, on_change)
    wire_after(events, games_of)
    wire_saved(events, convert_queue, owners, games_of)
    download_queue = download_mod.make_queue(
        events,
        workers=downloads,
        timeout=timeout,
        retries=retries,
        on_change=on_change,
        rate=rate,
        hours=hours,
        fair=fair,
        keep_parts=keep_parts,
        min_free=min_free,
        space_also=space_also,
    )
    return convert_queue, download_queue


def default_library_db() -> Path:
    return xdg_path("XDG_DATA_HOME", "harbor", "library.db")


def default_library_cache() -> Path:
    return xdg_path("XDG_CACHE_HOME", "harbor", "thumbs")


def make_library_file_hook(library: Library):
    """When a file lands inside a library folder (a download kept as it is, an .epub say), add it now."""
    from .modules.library import index_file

    return index_file(library)


def make_library_hook(library: Library):
    """When a conversion finishes inside a library folder, add the new .cbz to the library now."""
    from .modules.library import index_conversion

    return index_conversion(library)


class EnvKeyDownloadAPI(DownloadAPI):
    """DownloadAPI that uses the key from harbor's settings when the page sends none, and turns key
    mode "auto" into ``auth_ref="auto"``: the key is picked at each attempt (``make_auth_for``)."""

    def __init__(self, queue: DownloadQueue, api_key: str = "", site_keys=None):
        super().__init__(queue)
        self._api_key = api_key
        self.site_keys = site_keys

    def post(self, action: str, body: dict) -> tuple[int, dict]:
        if action != "add":
            return super().post(action, body)
        auth = body.get("auth")
        body = {**body, "auth_ref": ""}  # only harbor chooses a reference
        if isinstance(auth, dict) and auth.get("mode") == "auto":
            body["auth"], body["auth_ref"] = {"mode": "none"}, "auto"
        elif self._api_key and isinstance(auth, dict):
            if auth.get("mode", "none") != "none" and not auth.get("key"):
                body["auth"] = {**auth, "key": self._api_key}
        status, out = super().post(action, body)
        if status == 200 and body["auth_ref"] and self.site_keys is not None:
            out = {**out, **self._insecure_note(body.get("urls"))}
        return status, out

    def _insecure_note(self, urls) -> dict:
        """A note when a saved key matches a plain-HTTP URL: it isn't sent there."""
        me = current_user()
        if not me or not isinstance(urls, list):
            return {}
        if any(self.site_keys.matches_insecure(me["id"], str(u)) for u in urls):
            instead = "with the .env key instead" if self._api_key else "without it"
            note = f"a saved site key matches, but it's only sent over https: these download {instead}"
            return {"key_note": note}
        return {}


def make_auth_for(settings: Settings, owners, site_keys=None):
    """dl-queue's ``auth_for``: for a download added with key mode "auto", the owner's best
    matching saved site key (https only), else the .env key, else no key."""
    from dlqueue.download import Auth

    def auth_for(job: Download):
        if job.auth_ref != "auto":
            return None
        owner = owners.get_settled("download", job.id) if owners is not None else None
        if site_keys is not None and owner is not None:
            found = site_keys.match(owner, job.url)
            if found is not None:
                return found
        if settings.api_key and settings.auth_mode != "none":
            return Auth(settings.auth_mode, settings.api_key, settings.auth_name)
        return None

    return auth_for


def queue_lanes(accounts) -> list[Lane]:
    """The download lanes saved on the Admin page, as dl-queue lanes (checked when saved)."""
    out = []
    for x in accounts.lanes():
        try:
            out.append(
                Lane(x["name"], x["workers"], x["rate"], parse_hours(x["hours"]) if x["hours"] else None)
            )
        except ValueError as e:  # only a hand-edited database gets here
            print(f"harbor: skipping download lane {x['name']!r}: {e}", flush=True)
    return out


# Settings a user's own defaults replace in the "harbor" state (quality and method go in "defaults").
USER_PAGE_PREFS = (
    "download_dir",
    "auth_mode",
    "auth_name",
    "delete_original",
    "method",
    "convert_downloads",
    "download_presets",
)


class HarborAPI:
    """Page defaults from settings, at /api/harbor/, and what installs harbor as an app: the manifest
    and its icons, for guests too (browsers ask for a manifest without cookies). No actions."""

    def __init__(
        self,
        settings: Settings,
        notes: list[str] | None = None,
        guests: bool = False,
        modules=None,
        tabs=(),
    ):
        """``modules``: the names of the modules that are on (``harbor.modules``; the Chrome
        extension reads it). Not for guests: the page tells them apart by their state keys.
        ``tabs``: third-party modules' tabs (``harbor.tabs``), each framing one of its pages."""
        self.modules = list(modules) if modules is not None else None
        self.tabs = list(tabs)
        self.settings = settings
        self.notes = notes if notes is not None else []  # the same list: the CLI fills it after start
        self.guests = guests  # accounts are on: no current user is a signed-out visitor

    def state(self) -> dict:
        user = current_user()
        if self.guests and user is None:  # no folders, key names or notes for guests
            return {"harbor": {"version": __version__}}
        defaults = {
            **self.settings.page_defaults(),
            "convert_downloads": True,
            "download_presets": [],  # a user's own; none without accounts (the page keeps them)
            "watching": len(watch_list(self.settings)),
        }
        if user:  # the signed-in user's own defaults win over the .env ones
            prefs = user.get("prefs", {})
            defaults.update({k: prefs[k] for k in USER_PAGE_PREFS if k in prefs})
        out = {"version": __version__, **defaults, "notes": self.notes}
        if self.modules is not None:
            out["modules"] = self.modules
        if self.tabs:
            out["tabs"] = self.tabs
        return {"harbor": out}

    def get(self, action: str, query: dict) -> tuple[int, dict, bytes]:
        if action == "manifest":
            body = json.dumps(page.manifest(__version__)).encode()
            return 200, {"Content-Type": "application/manifest+json"}, body
        if action == "icon" and query.get("name") in page.ICONS:
            body = (page.UI / f"icon-{query['name']}.png").read_bytes()
            return 200, {"Content-Type": "image/png", "Cache-Control": "public, max-age=604800"}, body
        return 404, {"Content-Type": "application/json"}, b'{"error": "not found"}'

    def post(self, action: str, body: dict) -> tuple[int, dict]:
        return 404, {"error": "not found"}


BOOK_SUFFIXES = (".zip", ".cbz", ".epub")


def library_matches(library: Library, urls: list, libraries=None) -> list[dict]:
    """Books already in the library (in ``libraries``, None for all) whose file name, ignoring
    .zip/.cbz/.epub, is the one a URL would be saved as. Only a warning: the download still runs."""
    from urllib.parse import urlsplit

    from dlqueue.download import safe_name

    found = []
    for url in urls:
        name = Path(safe_name(urlsplit(str(url)).path))
        if name.suffix.lower() not in BOOK_SUFFIXES or not name.stem.strip():
            continue  # a name the server will choose, such as /download?id=3: can't tell yet
        try:
            items = library.search(q=name.stem, limit=50, libraries=libraries)["items"]
        except ValueError:  # no letters or digits to search for
            continue
        for b in items:
            if Path(b["file"]).stem.lower() == name.stem.lower():
                found.append({"url": str(url), "book": b["title"], "file": b["file"], "id": b["id"]})
                break
    return found


class AuditedLibraryAPI:
    """cbz-shelf's LibraryAPI, recording folder and library changes in the audit log."""

    EVENTS: ClassVar[dict[str, str]] = {
        "add-root": "library folder added",
        "remove-root": "library folder removed",
        "move-root": "library folder moved",
        "remove-missing": "missing books forgotten",
        "add-library": "library added",
        "rename-library": "library renamed",
        "remove-library": "library removed",
        "set-compilation": "library folder grouping changed",
    }

    def __init__(self, inner, accounts, library: Library):
        self.inner, self.accounts, self.library = inner, accounts, library

    def state(self) -> dict:
        return self.inner.state()

    def get(self, action: str, query: dict):
        return self.inner.get(action, query)

    def post(self, action: str, body: dict):
        event = self.EVENTS.get(action)
        if event is None:
            return self.inner.post(action, body)
        roots = {r["id"]: r["path"] for r in self.library.roots()}
        libs = {x["id"]: x["name"] for x in self.library.libraries(counts=False)}
        status, result, *extra = self.inner.post(action, body)
        if status == 200:
            if action == "add-root":
                target, detail = result.get("path", ""), libs.get(result.get("library_id"), "")
            elif action in ("remove-root", "move-root"):
                target = roots.get(_int_or(body.get("id")), "")
                detail = libs.get(_int_or(body.get("library_id")), "") if action == "move-root" else ""
            elif action == "remove-missing":
                target, detail = (
                    roots.get(_int_or(body.get("root_id")), "all folders"),
                    f"{result.get('removed')} book(s)",
                )
            elif action == "set-compilation":
                target = result.get("folder", "")
                detail = "compilation" if result.get("compilation") else "one series"
            elif action == "add-library":
                target, detail = result.get("name", ""), ""
            elif action == "rename-library":
                target, detail = libs.get(_int_or(body.get("id")), ""), f"now {result.get('name', '')}"
            else:
                target, detail = libs.get(_int_or(body.get("id")), ""), ""
            self.accounts.audit(event, target, detail, actor=current_user())
        return (status, result, *extra)


class AuditedGamesAPI:
    """rpgm-shelf's GamesAPI, recording game folder and tag changes in the audit log."""

    EVENTS: ClassVar[dict[str, str]] = {
        "add-root": "games folder added",
        "remove-root": "games folder removed",
        "tags": "games tags changed",
        "unpack": "games unpacked",
    }

    def __init__(self, inner, accounts, games_lib):
        self.inner, self.accounts, self.games_lib = inner, accounts, games_lib

    def state(self) -> dict:
        return self.inner.state()

    def get(self, action: str, query: dict):
        return self.inner.get(action, query)

    def post(self, action: str, body: dict):
        event = self.EVENTS.get(action)
        if event is None:
            return self.inner.post(action, body)
        roots = {r["id"]: r["path"] for r in self.games_lib.roots()}
        status, result = self.inner.post(action, body)
        if status == 200:
            if action == "add-root":
                target, detail = result.get("path", ""), f"{result.get('games', 0)} game(s)"
            elif action == "unpack":
                target, detail = result.get("folder", ""), f"from {body.get('path', '')}"
            elif action == "tags":
                target, detail = self._title(body.get("id")), ", ".join(result.get("tags", [])) or "none"
            else:
                target, detail = roots.get(_int_or(body.get("id")), ""), "saves kept"
            self.accounts.audit(event, target, detail, actor=current_user())
        return status, result

    def _title(self, game_id) -> str:
        try:
            return self.games_lib.game(_int_or(game_id))["title"]
        except (KeyError, TypeError, ValueError):
            return f"game {game_id}"


def default_games_db() -> Path:
    return xdg_path("XDG_DATA_HOME", "harbor", "games.db")


def _int_or(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _user_id() -> int:
    """The signed-in user's id for the library (0 without accounts)."""
    user = current_user()
    return int(user["id"]) if user else 0


def serve_harbor(
    port: int,
    convert_queue: JobQueue,
    download_queue: DownloadQueue,
    settings: Settings | None = None,
    notes: list[str] | None = None,
    library: Library | None = None,
    accounts=None,
    owners=None,
    history=None,
    site_keys=None,
    games=None,
    video=None,
) -> ThreadingHTTPServer:
    """The page: convert at /api/, downloads at /api/download/, page defaults at /api/harbor/, and
    with a library, cbz-shelf's API at /api/library/ and its page at /library (the Library tab).
    With ``accounts``, converting, downloading, favourites and the rest need a signed-in user
    (``/api/account/``); signed out, the page and the library can be read (``perms.guest_may``).

    The objects are already open; this puts them in modules and calls ``serve_modules``."""
    from .module import Core
    from .modules import convert, download
    from .modules import games as games_mod
    from .modules import library as library_mod
    from .perms import JobOwners

    settings = settings or Settings()
    core = Core(
        settings,
        Events(),
        owners if owners is not None else JobOwners(),
        accounts=accounts,
        history=history,
        site_keys=site_keys,
        notes=notes if notes is not None else [],
    )
    opened = [
        (
            convert.MODULE,
            convert.State(convert_queue, {"quality": settings.quality, "method": settings.method}),
        ),
        (download.MODULE, download.State(download_queue)),
    ]
    if library is not None:
        opened.append((library_mod.MODULE, library))
    if games is not None:  # (rpgm-shelf Library, GameServer): the Games tab
        opened.append((games_mod.MODULE, games_mod.State(*games)))
    if video is not None:  # video-shelf's Library: the Video tab
        from .modules import video as video_mod

        opened.append((video_mod.MODULE, video))
    for m, state in opened:
        core.states[m.name] = state
    core.modules = tuple(m for m, _ in opened)
    return serve_modules(port, core, opened)


def serve_modules(port: int, core, opened: list) -> ThreadingHTTPServer:
    """Serve the opened modules' APIs and pages with the core's: page defaults at /api/harbor/,
    history, and with accounts the sign-in, account and admin APIs."""
    from .history import HistoryAPI

    settings = core.settings
    apis, pages, tabs = _served_by_modules(core, opened)
    apis["/api/harbor/"] = HarborAPI(settings, core.notes, core.guests, [m.name for m, _ in opened], tabs)
    if core.history is not None:
        apis["/api/history/"] = HistoryAPI(core.history, core.guests)
    auth = None
    if core.accounts is not None:
        apis.update(_account_apis(core, opened))
        pages["/login"] = LOGIN_HTML
        auth = _sign_in(core, opened)
    server = serve(
        port,
        UI_HTML,
        apis,
        ARCHIVE_EXTS,
        settings.allowed_origins(),
        pages,
        auth=auth,
        host=settings.host,
        allowed_hosts=host_list(settings),
        ssl_context=tls_context(settings),
        trust_proxy=settings.trust_proxy,
    )
    # With harbor's own HTTPS, the Chrome extension (http://localhost only) and this computer's
    # browser use a second, plain-HTTP listener on 127.0.0.1 with the same APIs and checks.
    server.local_server = None
    if settings.local_port and settings.tls_cert:
        try:
            server.local_server = serve(
                settings.local_port, UI_HTML, apis, ARCHIVE_EXTS, settings.allowed_origins(), pages, auth=auth
            )
        except OSError:
            server.server_close()
            raise
    return server


def _served_by_modules(core, opened: list) -> tuple[dict, dict, list]:
    """The opened modules' APIs (by prefix) and pages (by path), and the third-party modules' tabs.
    A third-party module serves only under its own name, and nothing to guests."""
    from .module import GuestHiddenAPI, builtin, check_served

    apis: dict = {}
    pages: dict = {}
    tabs = []
    ours = builtin()
    for m, state in opened:
        m_apis = m.apis(core, state) if m.apis else {}
        m_pages = m.pages() if m.pages else {}
        if m not in ours:
            check_served(m, m_apis, m_pages)
            if core.guests:
                m_apis = {prefix: GuestHiddenAPI(api) for prefix, api in m_apis.items()}
            if m.tab:
                tabs.append({"name": m.name, "label": m.label, "page": m.tab, "perm": m.tab_perm})
        apis.update(m_apis)
        pages.update(m_pages)
    return apis, pages, tabs


def _account_apis(core, opened: list) -> dict:
    """With accounts: your own account at /api/account/, and the Admin page's API at /api/admin/
    with the modules' parts and the settings they let it change."""
    from .accounts import AccountAPI, permissions
    from .admin import AdminAPI
    from .livesettings import LiveSettings
    from .module import builtin
    from .status import Status

    settings, accounts = core.settings, core.accounts
    appliers = {
        name: (lambda n, v, m=m, st=st: m.apply(core, st, n, v))
        for m, st in opened
        if m.apply
        for name in m.editable
    }
    live = LiveSettings(settings, accounts, core.history, [m for m, _ in opened], appliers)
    parts = [m.admin(core, st) for m, st in opened if m.admin]
    ours = builtin()
    status = Status(live.in_use, tuple(m for m in core.modules if m not in ours))
    return {
        "/api/account/": AccountAPI(accounts, core.site_keys),
        "/api/admin/": AdminAPI(
            accounts,
            live,
            parts,
            permissions(core.modules),
            tailscale=settings.tailscale_signin,
            status=status,
        ),
    }


def _sign_in(core, opened: list):
    """The server's ``auth``: harbor's own sign-in, then Tailscale's when it is on."""
    from .accounts import HarborSignIn

    providers = []
    if core.settings.tailscale_signin:
        from .tailscale import TailscaleSignIn

        providers.append(TailscaleSignIn(core.accounts))
    return HarborSignIn(core.accounts, {p for m, _ in opened for p in m.dir_perms}, providers)


def tls_context(settings: Settings):
    """The HTTPS context from HARBOR_TLS_CERT/KEY, or None."""
    if not settings.tls_cert:
        return None
    import ssl

    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(Path(settings.tls_cert).expanduser(), Path(settings.tls_key).expanduser())
    return ctx
