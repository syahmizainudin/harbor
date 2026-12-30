"""The Video module: video-shelf, your own series played in the browser (``docs/plan-video.md``).

The page (``/video``), its API (``/api/video/``) and the streams are all on harbor's own origin, so
they use harbor's sign-in and need no tokens. Downloads that land in a video folder are indexed at
once (``file.kept``). Signed-out visitors may watch, except in folders an admin hides from them.
"""

from __future__ import annotations

import shutil
import threading
from pathlib import Path
from typing import ClassVar

NAME = "video"
GB = 1024**3


def index_file(library):
    """``file.kept``: a download kept inside a video folder is added now. In its own thread:
    ffprobe, and a full scan holding the library's scan lock, must never hold up a download worker."""

    def run(path: Path) -> None:
        try:
            library.scan_file(path)  # no-op outside the video folders or for other file types
        except Exception as e:  # noqa: BLE001 - the next full scan picks it up anyway
            print(f"harbor: couldn't add {path} to Video: {e}", flush=True)

    def add(path: Path) -> None:
        threading.Thread(target=run, args=(path,), name="video-index", daemon=True).start()

    return add


def subscribe(events, library) -> None:
    from . import KEPT_VIDEO, REMOTE_VIDEO

    events.on("file.kept", KEPT_VIDEO, index_file(library), NAME)
    remotes = library.remotes
    # Videos watched while they arrive, for the module that knows where they are (Debrid).
    events.on("video.remote", REMOTE_VIDEO, lambda want: {"id": remotes.add(**want)}, NAME)
    events.on(
        "video.remotes",
        REMOTE_VIDEO,
        lambda owner: {"on": remotes.space > 0, "videos": remotes.list(owner)},
        NAME,
    )
    events.on(
        "video.remote_remove",
        REMOTE_VIDEO,
        lambda owner, item_id: {"removed": remotes.remove(item_id, owner)},
        NAME,
    )


def default_video_db() -> Path:
    from ..app import xdg_path

    return xdg_path("XDG_DATA_HOME", "harbor", "video.db")


def default_video_data() -> Path:
    """Thumbnails, subtitles and their fonts, converted copies, posters looked up: made or fetched
    again when lost."""
    from ..app import xdg_path

    return xdg_path("XDG_CACHE_HOME", "harbor", "video")


def _databases(settings) -> dict[str, Path]:
    return {"video": Path(settings.video_db).expanduser() if settings.video_db else default_video_db()}


def _schema() -> dict[str, int]:
    from videoshelf import library as V

    return {"video": len(V.MIGRATIONS)}


def missing_programs(settings) -> list[str]:
    """ffprobe is required (it decides what a browser can play); ffmpeg makes thumbnails,
    subtitles and converted copies. Returns the problems, worst first."""
    out = []
    if not shutil.which(settings.video_ffprobe):
        out.append(
            f"ffprobe not found ({settings.video_ffprobe}): install ffmpeg, or set HARBOR_VIDEO_FFPROBE"
        )
    if not shutil.which(settings.video_ffmpeg):
        out.append(
            f"ffmpeg not found ({settings.video_ffmpeg}): no thumbnails, subtitles or "
            "converted files until it is installed"
        )
    return out


def _open(core):
    import sqlite3

    from videoshelf.library import Library

    from ..module import StartError

    s = core.settings
    missing = missing_programs(s)
    if missing and missing[0].startswith("ffprobe"):
        # Without ffprobe nothing can be judged playable: HEVC and AC3 fail silently in a browser
        # that can't decode them, so Video never guesses.
        raise StartError(f"harbor: Video needs ffprobe: {missing[0]}", "harbor: or set HARBOR_VIDEO=false")
    core.notes.extend(missing)
    if s.video_lookup in ("tmdb", "both") and not s.video_tmdb_key:  # the Settings tab can turn it on
        core.notes.append("Video: TMDB isn't asked without HARBOR_VIDEO_TMDB_KEY in .env")
    try:
        library = Library(
            _databases(s)["video"],
            data_dir=default_video_data(),
            ffmpeg=s.video_ffmpeg,
            ffprobe=s.video_ffprobe,
            streams=s.video_streams,
            guest_streams=s.video_guest_streams,
            cache_bytes=s.video_cache * GB,
            picture_height=s.video_picture,
            remote_bytes=s.video_remote * GB,
            lookup=s.video_lookup,
            tmdb_key=s.video_tmdb_key,
        )
    except (OSError, sqlite3.Error) as e:
        raise StartError(f"harbor: cannot open the video database: {e}") from e
    subscribe(core.events, library)
    return library


def make_visible(accounts, library):
    """video-shelf's ``VideoAPI(visible=)``: the folders a guest may see, or None (all of them)
    for a signed-in user and whenever no folder is hidden from guests."""
    from cbzwebp.web import current_user

    def visible():
        hidden = accounts.video_guest_hidden()
        if not hidden or current_user() is not None:
            return None
        return library.root_ids() - hidden

    return visible


def video_user():
    """The harbor user progress belongs to: the user id, None for a guest, 0 without accounts."""
    from cbzwebp.web import current_user

    user = current_user()
    return int(user["id"]) if user else None


class AuditedVideoAPI:
    """video-shelf's VideoAPI, recording folder changes and online matches in the audit log."""

    EVENTS: ClassVar[dict[str, str]] = {
        "add-root": "video folder added",
        "remove-root": "video folder removed",
    }

    def __init__(self, inner, accounts, library):
        self.inner, self.accounts, self.library = inner, accounts, library

    def state(self) -> dict:
        return self.inner.state()

    def get(self, action: str, query: dict):
        return self.inner.get(action, query)

    def post(self, action: str, body: dict):
        from cbzwebp.web import current_user

        if action in ("lookup-set", "lookup-clear"):
            status, result = self.inner.post(action, body)
            if status == 200:
                title = next(
                    (s["title"] for s in self.library.series_list() if s["id"] == int(body["id"])), ""
                )
                if action == "lookup-set":
                    detail = f"{body['provider']} {body['ref']}: {result['title']}"
                    self.accounts.audit("video match set", title, detail, actor=current_user())
                else:
                    self.accounts.audit("video match cleared", title, "", actor=current_user())
            return status, result
        event = self.EVENTS.get(action)
        if event is None:
            return self.inner.post(action, body)
        roots = {r["id"]: r["path"] for r in self.library.roots()}
        status, result = self.inner.post(action, body)
        if status == 200:
            if action == "add-root":
                target, detail = result.get("path", ""), ""
            else:
                rid = body.get("id")
                target, detail = roots.get(rid if isinstance(rid, int) else -1, ""), "progress kept"
                self.accounts.forget_video_roots(self.library.root_ids())
            self.accounts.audit(event, target, detail, actor=current_user())
        return status, result


def apis_for(library, accounts=None) -> dict:
    from videoshelf.web import VideoAPI

    from ..perms import can, guest_can

    if accounts is None:  # no accounts: one user, 0, sees everything
        return {"/api/video/": VideoAPI(library, user_of=lambda: 0, can=can)}
    api = VideoAPI(library, user_of=video_user, can=guest_can, visible=make_visible(accounts, library))
    return {"/api/video/": AuditedVideoAPI(api, accounts, library)}


def _apis(core, library) -> dict:
    return apis_for(library, core.accounts)


def _pages() -> dict[str, bytes]:
    from videoshelf.web import page

    return {"/video": page()}


def _start(core, library) -> None:
    if core.settings.video_scan and library.root_ids():
        threading.Thread(target=library.scan, name="video-scan", daemon=True).start()
    else:
        library.lookup.kick()  # the online lookup; after a scan it starts by itself


def _stop(core, library) -> None:
    library.close()  # stops conversions, and a scan still running at its next file


def _apply(core, library, name: str, value) -> None:
    """The converter reads its limits each time it starts a job, so a change counts from the next one."""
    if name == "video_streams":
        library.converter.streams = value
    elif name == "video_guest_streams":
        library.converter.guest_streams = value
    elif name == "video_cache":
        library.converter.cache_bytes = value * GB
    elif name == "video_picture":
        library.converter.picture_height = value
    elif name == "video_remote":
        library.remotes.space = value * GB


class VideoGuestsAdmin:
    """Which video folders signed-out visitors may see (``roles.manage``), audited. Only for someone
    who may watch themselves (no-escalation: otherwise they could open a folder to guests and watch
    it signed out), and server paths only for ``video.manage``, as video-shelf shows them. The state
    is polled, so it reads the folders without counts."""

    actions: ClassVar[dict[str, str]] = {"video-guests": "roles.manage"}

    def __init__(self, accounts, library):
        self.accounts, self.library = accounts, library

    def state(self, me: dict, perms: set) -> dict:
        if "roles.manage" not in perms or "video.watch" not in perms:
            return {}
        hidden, paths = self.accounts.video_guest_hidden(), "video.manage" in perms
        folders = []
        for r in self.library.roots(counts=False):
            f = {"id": r["id"], "name": Path(r["path"]).name or r["path"], "guests": r["id"] not in hidden}
            if paths:
                f["path"] = r["path"]
            folders.append(f)
        return {"admin_video_folders": folders}

    def post(self, action: str, body: dict, me: dict, within) -> tuple[int, dict]:
        rid, guests = body.get("id"), body.get("guests")
        if isinstance(rid, bool) or not isinstance(rid, int):
            raise ValueError("id must be a video folder id")
        if not isinstance(guests, bool):
            raise ValueError("guests must be true or false")
        if not within(["video.watch"]):
            raise PermissionError("you need Watch videos yourself to change who may watch")
        roots = {r["id"]: r["path"] for r in self.library.roots(counts=False)}
        if rid not in roots:
            raise KeyError(f"no video folder {rid}")
        self.accounts.set_video_guests(rid, guests)
        self.accounts.audit(
            "video guests changed", roots[rid], "guests yes" if guests else "guests no", actor=me
        )
        return 200, {"id": rid, "guests": guests}


def _admin(core, library):
    return VideoGuestsAdmin(core.accounts, library)


EDITABLE = {
    "video_scan": ("Video", "Rescan the video folders at start-up (true/false)", "restart"),
    "video_streams": (
        "Video",
        "Files converted at once, for browsers that can't play them (0: never)",
        "now",
    ),
    "video_guest_streams": ("Video", "Of those, the most for signed-out visitors (0: none)", "now"),
    "video_cache": ("Video", "Space for converted files, in GB", "now"),
    "video_picture": (
        "Video",
        "Tallest picture made for devices that can't play a video's own: 480, 720, 1080 (0: never)",
        "now",
    ),
    "video_remote": (
        "Video",
        "Space for videos watched while they arrive from Real-Debrid, in GB (0: off)",
        "now",
    ),
    "video_lookup": (
        "Video",
        "Look series up online: off, anilist, tmdb or both (sends their titles)",
        "restart",
    ),
}


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Video",
        setting="video",
        settings=(
            "video",
            "video_db",
            "video_scan",
            "video_streams",
            "video_guest_streams",
            "video_cache",
            "video_picture",
            "video_remote",
            "video_lookup",
            "video_tmdb_key",
            "video_ffmpeg",
            "video_ffprobe",
        ),
        databases=_databases,
        schema=_schema,
        permissions=(
            ("video.watch", "Watch videos (own progress)"),
            ("video.manage", "Manage video folders, scans and online matches"),
        ),
        # By role name, the first time Video loads: the two default roles that read the library.
        grants={"Member": ("video.watch",), "Reader": ("video.watch",)},
        editable=EDITABLE,
        apply=_apply,
        admin=_admin,
        part="video",
        pages=_pages,
        open=_open,
        apis=_apis,
        start=_start,
        stops=((85, _stop),),  # after both queues (a download may still be indexed), before Games
    )


MODULE = _module()
