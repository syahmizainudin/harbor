"""The Debrid module: magnet and file-host links fetched by the user's own Real-Debrid account,
then downloaded like any other file (``docs/plan-p2p-debrid.md``). Off by default (``HARBOR_DEBRID``).

* A **file-host link** goes straight to the download queue with ``auth_ref="debrid"``. A **magnet**
  waits here (``Waiting``) while the service fetches it: it is added there, its files are shown to
  pick from, and when they are ready each one becomes a download.
* **The real address** of a file is asked for at each attempt (the ``download.url`` event) and never
  kept: a job holds only the link its owner's account can turn into one.
* **Watch** instead of Fetch: when a file is ready it goes to the Video module, which plays it while it
  arrives (the ``video.remote`` event). Only with ``HARBOR_VIDEO_REMOTE``, and for ``video.watch``.
* **One thread** asks the service about every waiting magnet, slowly, so a wait of hours never
  holds a download worker and the service's request limit isn't neared.
* Nothing is ever deleted from the user's Real-Debrid account.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

from ..debrid import CHOOSE, CONVERTING, FAILED, NAME as SERVICE, READY, DebridBusy, DebridError, RealDebrid
from ..perms import DENIED, json_answer
from . import URL_DEBRID

NAME = "debrid"
USE = "debrid.use"
WATCH = "video.watch"
REF = "debrid"  # a download's ``auth_ref``: its address comes from here
ITEMS_MAX = 100  # per account
LINKS_MAX = 50  # per add
LINK_MAX = 20000  # characters: a magnet can carry many trackers
GAP = 0.3  # seconds between two requests: at most 200 a minute (the service allows 250)
NO_KEY = f"save your {SERVICE} key first"

# What a waiting item is doing. "choose" and "failed" wait for the user; the others for the service.
NEW, PREPARING, CHOOSING, PICKED, FETCHING, FAIL = (
    "new",
    "preparing",
    "choose",
    "picked",
    "fetching",
    "failed",
)
WORKING = (NEW, PREPARING, PICKED, FETCHING)


@dataclass
class Item:
    id: int
    user_id: int
    link: str
    dest: str
    lane: str
    after: dict
    created_at: float
    name: str = ""
    state: str = NEW
    remote_id: str = ""
    files: list = field(default_factory=list)
    picked: list = field(default_factory=list)
    message: str = ""
    watch: bool = False  # played while it arrives, not downloaded
    progress: int = 0  # these three are only in memory
    next_at: float = 0.0
    waits: int = 0  # requests in a row that must be asked again

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name or magnet_name(self.link),
            "state": self.state,
            "progress": self.progress,
            "message": self.message,
            "files": len(self.files),
            "picked": len(self.picked),
            "dest_dir": self.dest,
            "watch": self.watch,
            "lane": self.lane,
            "created_at": self.created_at,
        }


def magnet_name(link: str) -> str:
    """What the magnet calls itself, else its hash."""
    q = parse_qs(urlsplit(link).query)
    return (q.get("dn", [""])[0] or q.get("xt", [""])[0].rsplit(":", 1)[-1] or "magnet link")[:300]


def check_link(link: str) -> str:
    """ "magnet" or "host", or ValueError."""
    if len(link) > LINK_MAX or any(ord(c) < 33 for c in link):
        raise ValueError("a link is one line without spaces")
    parts = urlsplit(link)
    if parts.scheme.lower() == "magnet":
        if not any(x.startswith("urn:btih:") for x in parse_qs(parts.query).get("xt", [])):
            raise ValueError("that magnet link names no torrent (xt=urn:btih:…)")
        return "magnet"
    if parts.scheme in ("http", "https") and parts.netloc:
        return "host"
    raise ValueError(f"not a magnet or http(s) link: {link[:80]}")


class Waiting:
    """The magnets the service is fetching, kept in the accounts database (``debrid_items``)."""

    def __init__(self, accounts, site_keys, events, client=None):
        self.accounts, self.site_keys, self.events = accounts, site_keys, events
        self.client = client or RealDebrid()
        self._lock = threading.RLock()  # the items and their rows; never held during a request
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self.gap = GAP
        self._quiet: dict[int, float] = {}  # account -> when it may ask again, after "slow down"
        self._items: dict[int, Item] = {}
        for r in accounts._q("SELECT * FROM debrid_items ORDER BY id"):
            self._items[r["id"]] = Item(
                r["id"], r["user_id"], r["link"], r["dest"], r["lane"], json.loads(r["after_json"]),
                r["created_at"], r["name"], r["state"], r["remote_id"], json.loads(r["files_json"]),
                json.loads(r["picked_json"]), r["message"], bool(r["watch"]),
            )  # fmt: skip

    # ------------------------------------------------------------ the user's side
    def key(self, user_id: int | None):
        return None if user_id is None else self.site_keys.match(user_id, self.client.base)

    def items(self, user_id: int) -> list[dict]:
        with self._lock:
            return [x.to_dict() for x in self._items.values() if x.user_id == user_id]

    def _mine(self, user_id: int, item_id) -> Item:
        if isinstance(item_id, bool) or not isinstance(item_id, int):
            raise ValueError("id must be a number")
        item = self._items.get(item_id)
        if item is None or item.user_id != user_id:
            raise KeyError("that link isn't waiting any more")
        return item

    def add(
        self, user_id: int, links: list[str], dest: str = "", lane: str = "", after=None, watch: bool = False
    ) -> tuple[int, int]:
        """Put magnets on the list; (added, already there). ``watch`` needs no folder."""
        after = after or {}
        added = dupes = 0
        with self._lock:
            mine = [x for x in self._items.values() if x.user_id == user_id]
            there = {(x.link, x.dest) for x in mine}
            new = [x for x in dict.fromkeys(links) if (x, dest) not in there]
            dupes = len(links) - len(new)
            if len(mine) + len(new) > ITEMS_MAX:
                raise ValueError(f"at most {ITEMS_MAX} links can wait at once: remove some first")
            for link in new:
                now = time.time()
                with self.accounts._lock:
                    item_id = self.accounts._db.execute(
                        """INSERT INTO debrid_items(user_id, link, dest, lane, after_json, state, created_at,
                                                    watch) VALUES (?,?,?,?,?,?,?,?)""",
                        (user_id, link, dest, lane, json.dumps(after), NEW, now, watch),
                    ).lastrowid
                self._items[item_id] = Item(item_id, user_id, link, dest, lane, dict(after), now, watch=watch)
                added += 1
        self._wake.set()
        return added, dupes

    def files(self, user_id: int, item_id: int) -> list[dict]:
        with self._lock:
            item = self._mine(user_id, item_id)
            chosen = set(item.picked)
            return [{**f, "picked": f["id"] in chosen} for f in item.files]

    def pick(self, user_id: int, item_id, files) -> None:
        with self._lock:
            item = self._mine(user_id, item_id)
            if item.state != CHOOSING:
                raise ValueError("its files were chosen already")
            known = {f["id"] for f in item.files}
            if not isinstance(files, list) or not files:
                raise ValueError("choose at least one file")
            if any(isinstance(f, bool) or not isinstance(f, int) or f not in known for f in files):
                raise ValueError("choose from the files listed")
            item.picked = sorted(set(files))
            self._to(item, PICKED)
        self._wake.set()

    def retry(self, user_id: int, item_id) -> None:
        """Try a failed one again, from the start: the service may have dropped what it had."""
        with self._lock:
            item = self._mine(user_id, item_id)
            if item.state != FAIL:
                raise ValueError("only a failed link can be tried again")
            item.remote_id, item.files, item.picked, item.progress = "", [], [], 0
            self._to(item, NEW)
        self._wake.set()

    def remove(self, user_id: int, item_id) -> None:
        """Take it off harbor's list. It stays in the user's account at the service."""
        with self._lock:
            self._drop(self._mine(user_id, item_id))

    # ------------------------------------------------------------ rows
    def _drop(self, item: Item) -> None:
        self._items.pop(item.id, None)
        self.accounts._x("DELETE FROM debrid_items WHERE id = ?", (item.id,))

    def _to(self, item: Item, state: str, message: str = "", wait: float = 0) -> None:
        """Move an item to ``state`` and save it. Call with the lock held."""
        item.state, item.message, item.waits = state, message, 0
        item.next_at = time.monotonic() + wait
        self.accounts._x(
            """UPDATE debrid_items SET state = ?, message = ?, name = ?, remote_id = ?, files_json = ?,
               picked_json = ? WHERE id = ?""",
            (
                state, message, item.name, item.remote_id, json.dumps(item.files),
                json.dumps(item.picked), item.id,
            ),
        )  # fmt: skip

    # ------------------------------------------------------------ the thread
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="debrid", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Nothing is handed to the download queue once this returns: a request still under way after
        the wait is dropped when it answers. Short, because unfinished jobs are saved after this."""
        self._stopping.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(5)

    def _run(self) -> None:
        while not self._stopping.is_set():
            self._wake.clear()
            now = time.monotonic()
            with self._lock:
                waiting = [x for x in self._items.values() if x.state in WORKING]
            for item in sorted((x for x in waiting if x.next_at <= now), key=lambda x: x.next_at):
                if self._quiet_for(item.user_id):
                    continue
                self.step(item)
                if self._stopping.wait(self.gap):
                    return
            with self._lock:
                later = [
                    max(x.next_at, self._quiet.get(x.user_id, 0))
                    for x in self._items.values()
                    if x.state in WORKING
                ]
            self._wake.wait(max(0.05, min(later) - time.monotonic()) if later else None)

    def _quiet_for(self, user_id: int | None) -> float:
        """Seconds until this account may ask again; 0 when it may now."""
        return max(0.0, self._quiet.get(user_id, 0) - time.monotonic())

    def _slow_down(self, user_id: int, e: DebridBusy) -> None:
        if e.slow_down:
            wait = 60 if e.retry_after is None else e.retry_after
            self._quiet[user_id] = time.monotonic() + min(max(wait, 5), 300)

    def step(self, item: Item) -> None:
        """One request about one item, and what follows from its answer."""
        try:
            user = self.accounts._q("SELECT disabled FROM users WHERE id = ?", (item.user_id,))
            if not user:  # the account is gone, and its rows with it
                with self._lock:
                    self._items.pop(item.id, None)
                return
            auth = None if user[0]["disabled"] else self.key(item.user_id)
            if auth is None:
                return self._later(item, NO_KEY, 10)
            state, picked = item.state, list(item.picked)
            if state == NEW:
                remote_id = self.client.add(auth, item.link)
                with self._lock:
                    if self._is(item, state):
                        item.remote_id = remote_id
                        self._to(item, PREPARING, wait=1)
            elif state == PICKED:
                self.client.pick(auth, item.remote_id, picked)
                with self._lock:
                    if self._is(item, state):
                        self._to(item, FETCHING, wait=2)
            else:
                self._heard(item, state, self.client.info(auth, item.remote_id))
        except DebridBusy as e:
            self._slow_down(item.user_id, e)
            self._later(item, f"{e.reason}; trying again", e.retry_after)
        except DebridError as e:
            self._fail(item, str(e))
        except Exception as e:  # noqa: BLE001 - one item never stops the others; its text may hold a link
            print(f"harbor: debrid: unexpected {type(e).__name__}", flush=True)
            self._fail(item, f"something went wrong ({type(e).__name__})")

    def _is(self, item: Item, state: str) -> bool:
        """Whether the item is still on the list, as it was before the request."""
        return self._items.get(item.id) is item and item.state == state

    def _later(self, item: Item, message: str, wait: float | None = None) -> None:
        with self._lock:
            item.waits += 1
            item.message = message
            if wait is None:
                wait = 5 * 2 ** min(item.waits, 6)
            item.next_at = time.monotonic() + min(max(wait, 1), 300)

    def _fail(self, item: Item, message: str) -> None:
        with self._lock:
            if self._items.get(item.id) is item:
                self._to(item, FAIL, message)

    def _heard(self, item: Item, state: str, info: dict) -> None:
        """What the service says about an item: it failed, its files wait to be chosen, it needs
        more time, or it is ready and its files are handed on."""
        status = info["status"]
        if status in FAILED:
            return self._fail(item, FAILED[status])
        with self._lock:
            if not self._is(item, state):
                return
            item.waits, item.message = 0, ""
            item.progress = info["progress"]
            if info["name"] and info["name"] != item.name:
                item.name = info["name"][:300]
            if status == CHOOSE:
                return self._offer(item, info["files"])
            if status != READY:
                old = time.time() - item.created_at > 600
                new = PREPARING if status == CONVERTING else FETCHING
                return self._to(item, new, wait=20 if old else 5)
        self._hand_on(item, state, info["links"])

    def _offer(self, item: Item, files: list) -> None:
        """The files of a magnet are known: a single one is picked by itself, and so is what the
        user picked before; otherwise the user chooses. Call with the lock held."""
        item.files = files
        ids = {f["id"] for f in item.files}
        if not ids:
            return self._to(item, FAIL, "there are no files in it")
        if len(ids) == 1:
            item.picked = list(ids)
        item.picked = [f for f in item.picked if f in ids]
        self._to(item, PICKED if item.picked else CHOOSING)

    def _hand_on(self, item: Item, state: str, links: list[str]) -> None:
        """A ready item's files go to the download queue, or to Video for one to watch."""
        if self._stopping.is_set():
            return
        if not links:
            return self._fail(item, f"{SERVICE} gave no files for this")
        # Off the list first, so it can't be queued twice; back on it if the queue refuses.
        with self._lock:
            if not self._is(item, state):
                return
            self._items.pop(item.id)
        try:
            if item.watch:
                self.show(item.user_id, links)
            else:
                self.events.collect(
                    "download.queue",
                    {"urls": links, "dest": item.dest, "lane": item.lane, "after": item.after,
                     "auth_ref": REF, "owner": item.user_id},
                )  # fmt: skip
        except Exception as e:  # noqa: BLE001 - whatever it was, the item goes back on the list
            lost = "not handed to Video" if item.watch else "not added to the queue"
            known = isinstance(e, (ValueError, OSError))  # harbor's own words: the folder is gone, say
            with self._lock:
                self._items[item.id] = item
                self._to(item, FAIL, str(e) if known else f"{lost} ({type(e).__name__})")
            return
        with self._lock:
            self._drop(item)

    # ------------------------------------------------------------ watched while it arrives
    def videos(self, user_id: int) -> dict:
        """``{on, videos}`` from the Video module, or {} without it."""
        return self.events.collect("video.remotes", user_id)

    def show(self, user_id: int, links: list[str]) -> None:
        """Hand files to the Video module: all of them, or none."""
        row = "SELECT created_at, disabled FROM users WHERE id = ?"
        was = self.accounts._q(row, (user_id,))[0]["created_at"]

        def still() -> bool:  # a removed account's id can go to a new one
            now = self.accounts._q(row, (user_id,))
            return bool(now) and now[0]["created_at"] == was and not now[0]["disabled"]

        added = []
        try:
            for link in links:
                want = {"owner": user_id, "address": self.address(user_id, link, still), "still": still}
                got = self.events.collect("video.remote", want)
                if not got:
                    raise ValueError("watching needs Video, which is off")
                added.append(got["id"])
        except Exception:
            for i in added:
                self.events.collect("video.remote_remove", user_id, i)
            raise

    def address(self, user_id: int, link: str, still):
        """What the Video module asks for a file's real address and name, at each connection."""

        def ask() -> tuple[str, str]:
            from videoshelf.remote import RemoteBusy, RemoteError

            auth = self.key(user_id) if still() else None
            if auth is None:
                raise RemoteError(NO_KEY)
            if quiet := self._quiet_for(user_id):
                raise RemoteBusy(f"{SERVICE} asks us to slow down", quiet)
            try:
                return self.client.file(auth, link)
            except DebridBusy as e:
                self._slow_down(user_id, e)
                raise RemoteBusy(e.reason, e.retry_after) from None
            except DebridError as e:
                raise RemoteError(str(e)) from None

        return ask

    # ------------------------------------------------------------ a download's address
    def url(self, owners):
        """The ``download.url`` handler: the real address of a download added with ``REF``."""
        from dlqueue.download import TryLater

        def url(job) -> dict:
            if job.auth_ref != REF:
                return {}
            owner = owners.get_settled("download", job.id)
            auth = self.key(owner)
            if auth is None:
                raise ValueError(NO_KEY)
            if quiet := self._quiet_for(owner):
                raise TryLater(f"{SERVICE} asks us to slow down", quiet)
            try:
                return {"url": self.client.link(auth, job.url)}
            except DebridBusy as e:
                self._slow_down(owner, e)
                raise TryLater(e.reason, e.retry_after) from None

        return url


class DebridAPI:
    """``/api/debrid/``: your own waiting links. Browser sessions only (never the Chrome extension's
    token) and only with ``debrid.use`` and ``download``. The folder, lane and what happens afterwards
    are checked by the Download module (``download.check``)."""

    def __init__(self, waiting: Waiting, events):
        self.waiting, self.events = waiting, events

    @staticmethod
    def _me() -> dict | None:
        from cbzwebp.web import current_user

        from ..accounts import in_browser

        me = current_user()
        return me if in_browser(me) and {USE, "download"} <= set(me.get("perms", ())) else None

    def state(self) -> dict:
        me = self._me()
        if me is None:
            return {}
        may = WATCH in me["perms"]
        remote = self.waiting.videos(me["id"]) if may else {}
        return {
            "debrid": {
                "watch": bool(remote.get("on")),
                "videos": remote.get("videos", []),
                "site": urlsplit(self.waiting.client.base).hostname,  # where its saved key belongs
                "key": self.waiting.key(me["id"]) is not None,
                "items": self.waiting.items(me["id"]),
            }
        }

    def get(self, action: str, query: dict):
        out = json_answer
        me = self._me()
        if me is None:
            return out(403, DENIED)
        if action != "files":
            return out(404, {"error": "not found"})
        try:
            return out(200, {"files": self.waiting.files(me["id"], int(query.get("id", "")))})
        except KeyError as e:
            return out(404, {"error": e.args[0]})

    def post(self, action: str, body: dict) -> tuple[int, dict]:
        me = self._me()
        if me is None:
            return 403, DENIED
        try:
            if action == "add":
                return self._add(me, body)
            if action == "pick":
                self.waiting.pick(me["id"], body.get("id"), body.get("files"))
            elif action == "retry":
                self.waiting.retry(me["id"], body.get("id"))
            elif action == "unwatch":
                self._unwatch(me, body.get("id"))
            elif action == "remove":
                self.waiting.remove(me["id"], body.get("id"))
            else:
                return 404, {"error": "not found"}
        except PermissionError as e:
            return 403, {"error": str(e)}
        except KeyError as e:
            return 404, {"error": e.args[0]}
        return 200, {"ok": True}

    def _unwatch(self, me: dict, item_id) -> None:
        if isinstance(item_id, bool) or not isinstance(item_id, int):
            raise ValueError("id must be a number")
        got = self.waiting.events.collect("video.remote_remove", me["id"], item_id)
        if not got.get("removed"):
            raise KeyError("that video isn't there any more")

    def _add(self, me: dict, body: dict) -> tuple[int, dict]:
        links = body.get("links")
        if not isinstance(links, list) or not all(isinstance(x, str) for x in links):
            raise ValueError("links must be a list of links")
        links = [x.strip() for x in links if x.strip()]
        if not links:
            raise ValueError("give at least one link")
        if len(links) > LINKS_MAX:
            raise ValueError(f"at most {LINKS_MAX} links at a time")
        kinds = [check_link(x) for x in links]
        if self.waiting.key(me["id"]) is None:
            raise ValueError(NO_KEY)
        watch = body.get("watch", False)
        if not isinstance(watch, bool):
            raise ValueError("watch must be true or false")
        if watch:
            if WATCH not in me["perms"]:
                raise PermissionError("you don't have permission to watch videos")
            if not self.waiting.videos(me["id"]).get("on"):
                raise ValueError("watching while a file arrives is turned off (HARBOR_VIDEO_REMOTE)")
            checked = {"watch": True}
        else:
            checked = self.events.collect("download.check", body)  # dest, lane, after
        magnets = [x for x, kind in zip(links, kinds, strict=True) if kind == "magnet"]
        hosts = [x for x, kind in zip(links, kinds, strict=True) if kind == "host"]
        waiting, dupes = self.waiting.add(me["id"], magnets, **checked) if magnets else (0, 0)
        queued = 0
        if hosts and watch:
            self.waiting.show(me["id"], list(dict.fromkeys(hosts)))
            queued = len(set(hosts))
        elif hosts:
            r = self.events.collect(
                "download.queue", {**checked, "urls": hosts, "auth_ref": REF, "owner": me["id"]}
            )
            queued, dupes = r["added"], dupes + r["duplicates"]
        return 200, {"waiting": waiting, "queued": queued, "duplicates": dupes}


def _open(core) -> Waiting:
    from ..module import StartError

    if core.accounts is None:
        raise StartError(
            "harbor: HARBOR_DEBRID needs accounts (HARBOR_ACCOUNTS=true): each account uses its own key."
        )
    if not core.settings.download:
        raise StartError("harbor: HARBOR_DEBRID needs Download (HARBOR_DOWNLOAD=true).")
    waiting = Waiting(core.accounts, core.site_keys, core.events)
    core.events.on("download.url", URL_DEBRID, waiting.url(core.owners), NAME)
    return waiting


def _apis(core, waiting: Waiting) -> dict:
    return {"/api/debrid/": DebridAPI(waiting, core.events)}


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Debrid",
        setting="debrid",
        settings=("debrid",),
        permissions=((USE, f"Fetch links through your own {SERVICE} account"),),
        open=_open,
        apis=_apis,
        start=lambda core, waiting: waiting.start(),
        stops=((15, lambda core, waiting: waiting.stop()),),  # before the unfinished jobs are saved
    )


MODULE = _module()
