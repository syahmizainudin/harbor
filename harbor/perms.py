"""Permissions at the edge of the queue APIs, and who queued each job.

The two tools' APIs know nothing about users. harbor wraps them (``GuardedQueueAPI``) so that:

  * adding needs ``convert`` or ``download`` (and ``delete_original`` to delete originals, and
    ``convert`` for a download that is converted afterwards);
  * each job remembers who queued it (``JobOwners``): through the API, a download's hand-off to the
    converter, a retry, or a restore after restart;
  * without ``jobs.see_all`` a user sees, cancels and retries only their own jobs, and can't use
    the queue-wide actions (pause, cancel all, clear finished).

Without accounts there is no current user, and everything passes straight through. With accounts,
no current user means a signed-out visitor (a guest): they may read the library, watch videos and nothing else
(``guest_may``, ``guest_can``), and see no jobs.
"""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager

from cbzwebp.web import current_user

SEE_ALL = "jobs.see_all"
QUEUE_WIDE = ("cancel-all", "clear", "pause")
LANES = "download.lanes"
SETTINGS = "settings.manage"
DENIED = {"error": "you don't have permission for this"}
SIGN_IN = {"error": "sign in first"}


def json_answer(status: int, obj) -> tuple[int, dict, bytes]:
    """What an API's ``get`` returns for a JSON answer: status, headers, body."""
    return status, {"Content-Type": "application/json"}, json.dumps(obj).encode()


# What a guest (signed out, with accounts on) may do: open the page, read its state (with no jobs
# and no settings), read the library and watch videos (with Video on). Their reading progress,
# reader settings and video progress are accepted but not saved (``GuestSafeLibraryAPI``,
# video-shelf's own guest answer), so turning a page or pausing never sends them to sign in.
# Favourites, watched marks, editing and everything else need an account.
GUEST_PERMS = frozenset({"library.read", "video.watch"})
GUEST_PAGES = frozenset({"/", "/library", "/video", "/api/state", "/api/harbor/manifest", "/api/harbor/icon"})
LIBRARY_PREFIX = "/api/library/"
VIDEO_PREFIX = "/api/video/"
# By name: anything video-shelf adds later stays signed-in only until it is listed here.
GUEST_VIDEO_GETS = frozenset(
    {"series", "show", "episode", "stream", "converted", "thumb", "poster", "subs", "fonts", "font", "asset"}
)
# progress is answered 200 with saved: false; convert stays within HARBOR_VIDEO_GUEST_STREAMS (video-shelf).
GUEST_VIDEO_POSTS = frozenset({"progress", "convert"})
# A signed-out reader app gets a Basic challenge for these instead of the guest view, so it asks
# for its account name and reader token.
READER_APP_ACTIONS = frozenset({"opds", "file"})
BASIC_CHALLENGE = 'Basic realm="harbor library", charset="UTF-8"'
GUEST_LIBRARY_POSTS = frozenset(
    {"progress", "clear-progress", "reader-settings", "prefs", "hide-continue", "clear-continue"}
)


def can(permission: str) -> bool:
    """Whether the request's user has a permission. True without accounts (no user)."""
    user = current_user()
    return user is None or permission in user.get("perms", ())


def guest_can(permission: str) -> bool:
    """``can`` with accounts on: a guest has only ``GUEST_PERMS``."""
    user = current_user()
    return permission in (user.get("perms", ()) if user else GUEST_PERMS)


def guest_may(method: str, path: str) -> bool:
    """Whether a signed-out request may go through (see ``GUEST_PERMS``)."""
    action = path[len(LIBRARY_PREFIX) :] if path.startswith(LIBRARY_PREFIX) else None
    video = path[len(VIDEO_PREFIX) :] if path.startswith(VIDEO_PREFIX) else None
    if method == "GET":
        return path in GUEST_PAGES or (action is not None and "/" not in action) or video in GUEST_VIDEO_GETS
    return method == "POST" and (action in GUEST_LIBRARY_POSTS or video in GUEST_VIDEO_POSTS)


def hidden_libraries(rules: dict, user) -> set[int]:
    """The library ids ``user`` (None: a guest) may not see, from ``Accounts.library_rules()``."""
    if user is None:
        return {lid for lid, r in rules.items() if not r["guests"]}
    if user.get("admin"):
        return set()
    return {
        lid for lid, r in rules.items() if r["roles"] is not None and user.get("role_id") not in r["roles"]
    }


def make_visible(accounts, library):
    """cbz-shelf's ``visible`` hook: the libraries the request's user (or a guest) may see, or None
    when nothing is hidden from them."""

    def visible():
        hidden = hidden_libraries(accounts.library_rules(), current_user())
        if not hidden:
            return None
        return {x["id"] for x in library.libraries(counts=False)} - hidden

    return visible


class GuestSafeLibraryAPI:
    """cbz-shelf's LibraryAPI with accounts on: a guest's reading progress, reader settings and
    Continue-reading changes are answered but not saved (no shared guest data)."""

    def __init__(self, inner):
        self.inner = inner

    def state(self) -> dict:
        return self.inner.state()

    def get(self, action: str, query: dict):
        if current_user() is None and action in READER_APP_ACTIONS:
            # Reader apps sign in with HTTP Basic (a reader token), and only ask after this challenge.
            body = b'{"error": "sign in with your account name and a reader token"}'
            return 401, {"Content-Type": "application/json", "WWW-Authenticate": BASIC_CHALLENGE}, body
        return self.inner.get(action, query)

    def post(self, action: str, body: dict):
        if current_user() is None:
            if action in GUEST_LIBRARY_POSTS:
                return 200, {"ok": True, "saved": False}
            return 401, SIGN_IN
        return self.inner.post(action, body)


DIR_PERMS = frozenset({"convert", "download", "library.manage"})  # harbor's modules' ``dir_perms``


def may_browse_folders(user, dir_perms=None) -> bool:
    """``/api/dirs`` (the folder picker) is for people who convert, download or manage the library:
    any of ``dir_perms``, the loaded modules' ``Module.dir_perms``."""
    perms = set(user.get("perms", ())) if user else set()
    return bool(perms & set(DIR_PERMS if dir_perms is None else dir_perms))


class JobOwners:
    """Job id -> user id, per queue ("convert" or "download"). In memory; ``QueueStore`` saves it.

    ``_lock`` guards only the dict and is held for short moments, so workers, the saved state and
    the hand-off never wait on an add. ``_add_locks`` serialize the adds to each queue (see
    ``adding``), which can take a while: a convert add scans folders."""

    def __init__(self):
        self._owners: dict[tuple[str, int], int] = {}
        self._lock = threading.Lock()
        self._add_locks = {"convert": threading.Lock(), "download": threading.Lock()}

    def get(self, kind: str, job_id: int) -> int | None:
        with self._lock:
            return self._owners.get((kind, int(job_id)))

    def snapshot(self, kind: str) -> dict[int, int]:
        """Job id -> user id for one queue, copied under the lock."""
        with self._lock:
            return {job_id: user_id for (k, job_id), user_id in self._owners.items() if k == kind}

    def get_settled(self, kind: str, job_id: int) -> int | None:
        """``get``, but when the job has no owner yet, first wait for an add to that queue that is
        still going: it may have queued the job and not recorded its owner yet."""
        owner = self.get(kind, job_id)
        if owner is None:
            with self._add_locks[kind]:
                owner = self.get(kind, job_id)
        return owner

    def set(self, kind: str, job_id: int, user_id: int | None) -> None:
        if user_id is not None:
            with self._lock:
                self._owners[(kind, int(job_id))] = int(user_id)

    @contextmanager
    def adding(self, kind: str, queue, user_id: int | None):
        """Give every job that appears in ``queue`` during the block to ``user_id``. Adds to one
        queue are serialized here, so another user's add can't be counted as this one's. A job that
        already has an owner keeps it: the download hand-off may queue a conversion meanwhile."""
        with self._add_locks[kind]:
            before = {j.id for j in queue.jobs()}
            yield
            if user_id is None:
                return
            new = [j.id for j in queue.jobs() if j.id not in before]
            with self._lock:
                for job_id in new:
                    self._owners.setdefault((kind, int(job_id)), int(user_id))


class GuardedQueueAPI:
    """Wraps ConvertAPI (``kind="convert"``) or DownloadAPI (``kind="download"``)."""

    def __init__(
        self,
        inner,
        queue,
        kind: str,
        owners: JobOwners,
        guests: bool = False,
        accounts=None,
        after_checks=None,
    ):
        """``guests``: accounts are on, so no current user means a signed-out visitor.
        ``accounts``: for download lanes limited to some roles. ``after_checks``: the modules'
        checks of a download's ``after`` (``module.after_refusals``; all of harbor's when not given)."""
        self.inner, self.queue, self.kind, self.owners = inner, queue, kind, owners
        self.guests = guests
        self.accounts = accounts
        if after_checks is None and kind == "download":
            from .module import after_refusals

            after_checks = after_refusals()
        self.after_checks = after_checks or []
        self.list_key = "jobs" if kind == "convert" else "downloads"

    def state(self) -> dict:
        st = self.inner.state()
        user = current_user()
        if user is None and self.guests:  # a guest sees no jobs (names, URLs, folders) or lanes
            st[self.list_key] = []
            if "download_lanes" in st:
                st["download_lanes"] = []
            st.pop("download_low_space", None)
            return st
        if user is not None and self.kind == "convert" and "defaults" in st:  # their own quality and effort
            prefs = user.get("prefs", {})
            st["defaults"] = {**st["defaults"], **{k: prefs[k] for k in ("quality", "method") if k in prefs}}
        if user is not None and SEE_ALL not in user.get("perms", ()):
            owners = self.owners.snapshot(self.kind)
            st[self.list_key] = [j for j in st[self.list_key] if owners.get(j["id"]) == user["id"]]
        if user is not None and st.get("download_lanes") and LANES not in user.get("perms", ()):
            hidden = self._lanes_hidden(user)
            st["download_lanes"] = [x for x in st["download_lanes"] if x["name"] not in hidden]
        if user is not None and st.get("download_low_space"):
            st["download_low_space"] = self._low_space(st, user.get("perms", ()))
        return st

    def _low_space(self, st: dict, perms) -> dict:
        """What ``perms`` may know about drives short of space: how many of the downloads they see wait,
        and the drives only with ``settings.manage``. Without ``jobs.see_all`` a drive downloads go to
        isn't named: it doesn't say whose they are, and it may be a folder they don't know of."""
        low = st["download_low_space"]
        drives = low["drives"] if SETTINGS in perms else []
        return {
            "limit": low["limit"],
            "held": sum(bool(j["waiting"]) for j in st["downloads"]),
            "drives": [d | {"mount": None} if d["own"] and SEE_ALL not in perms else d for d in drives],
        }

    def _lanes_hidden(self, user) -> set[str]:
        """The lanes ``user`` may not put downloads in (their role isn't on the lane's list). Lane
        managers see every lane, so they can pause it, but adding still follows the lists."""
        if self.accounts is None or user.get("admin"):
            return set()
        return {x["name"] for x in self.accounts.lanes() if not self.accounts.lane_allowed(x, user)}

    def _add_refusal(self, body: dict, perms: set) -> str | None:
        if self.kind not in perms:
            return f"you don't have permission to {'convert' if self.kind == 'convert' else 'download'}"
        if self.kind == "convert":
            if body.get("delete_original", True) and "delete_original" not in perms:
                return "you may not delete originals: untick “Delete original .zip”"
        else:
            after = body.get("after") or {}
            for check in self.after_checks if isinstance(after, dict) else ():
                refusal = check(after, perms)  # in priority order: Games before Convert
                if refusal:
                    return refusal
                if refusal == "":  # allowed, and the later checks don't apply (Games: no converting)
                    break
            lane = body.get("lane")
            if isinstance(lane, str) and lane.strip() in self._lanes_hidden(current_user()):
                return f"you can't use the download lane {lane.strip()!r}"
        return None

    def post(self, action: str, body: dict):
        user = current_user()
        if user is None:
            return (401, SIGN_IN) if self.guests else self.inner.post(action, body)
        perms = set(user.get("perms", ()))
        if action == "add":
            refusal = self._add_refusal(body, perms)
            if refusal:
                return 403, {"error": refusal}
            with self.owners.adding(self.kind, self.queue, user["id"]):
                return self.inner.post(action, body)
        if action in ("cancel", "retry"):
            job_id = int(body["id"])
            owner = self.owners.get(self.kind, job_id)
            if SEE_ALL not in perms and owner != user["id"]:
                return 403, {"error": "that isn't your job"}
            if action == "retry":  # a retry is a new job: it keeps the original's owner
                with self.owners.adding(self.kind, self.queue, owner if owner is not None else user["id"]):
                    return self.inner.post(action, body)
            return self.inner.post(action, body)
        if action in QUEUE_WIDE and SEE_ALL not in perms:
            return 403, DENIED
        if action == "lane-pause" and LANES not in perms:
            return 403, DENIED
        return self.inner.post(action, body)
