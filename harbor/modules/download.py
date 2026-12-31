"""The Download module: dl-queue's download queue. What happens to a saved file is up to the
modules that answer ``download.saved``; what an add's answer carries besides, to ``download.added``."""

from __future__ import annotations

import sys
from typing import ClassVar

NAME = "download"


def make_queue(
    events,
    *,
    workers: int,
    timeout: float = 60,
    retries: int = 3,
    on_change=None,
    rate: int = 0,
    hours: str = "",
    fair: bool = False,
    keep_parts: bool = False,
    min_free: int = 0,
    space_also=(),
    off: dict[str, str] | None = None,
):
    from dlqueue.download import DownloadQueue, parse_hours

    from ..app import after_checker, saved_emitter

    return DownloadQueue(
        workers=workers,
        on_saved=saved_emitter(events),
        check_after=after_checker(events, off),
        timeout=timeout,
        retries=retries,
        on_change=on_change,
        rate=rate,
        hours=parse_hours(hours) if hours else None,
        fair=fair,
        keep_parts=keep_parts,
        min_free=min_free,
        space_also=space_also,
    ).start()


class AddAnswerAPI:
    """The download API, adding what other modules answer to ``download.added(urls)`` to an add's
    answer (the Library's ``in_library``). It only ever adds: a failure there is printed, and the
    add still succeeds."""

    def __init__(self, inner, events):
        self.inner, self.events = inner, events

    def state(self) -> dict:
        return self.inner.state()

    def post(self, action: str, body: dict):
        status, result, *extra = self.inner.post(action, body)
        if action == "add" and status == 200 and isinstance(body.get("urls"), list):
            try:
                result = {**result, **self.events.collect("download.added", body["urls"][:500])}
            except Exception as e:  # noqa: BLE001 - a warning must never fail an add
                print(f"harbor: couldn't check the library for duplicates: {e}", flush=True)
        return (status, result, *extra)


def url_from(events):
    """dl-queue's ``url_for``: the module that answers ``download.url(job)`` gives the real address of
    a download added with its reference. None for an ordinary one (no reference, or a saved site
    key's "auto"). Without an answer it fails: its own URL is only a page there, not the file."""

    def url_for(job):
        if job.auth_ref in ("", "auto"):
            return None
        url = events.collect("download.url", job).get("url")
        if not url:
            raise ValueError(f"needs the {job.auth_ref} module, which is off: turn it on, then retry")
        return url

    return url_for


def requests_from(events, api, queue, owners) -> None:
    """Let another module put downloads in the queue: ``download.check(body)`` checks what the
    request's user asked for (``dest``, ``lane``, ``after``) as an add does, and
    ``download.queue(request)`` adds it for ``owner``, now or much later. What was allowed when it
    was asked for stays allowed, as with restored jobs."""
    from cbzwebp.web import current_user
    from dlqueue.paths import normalize_path

    from . import CHECK_DOWNLOAD, QUEUE_DOWNLOAD

    def check(body: dict) -> dict:
        me = current_user()
        refusal = api._add_refusal(body, set(me.get("perms", ()))) if me else "sign in first"
        if refusal:
            raise PermissionError(refusal)
        after, lane = body.get("after") or {}, str(body.get("lane") or "").strip()
        if not isinstance(after, dict):
            raise ValueError("after must be an object")
        if not str(body.get("dest") or "").strip():
            raise ValueError("choose a folder to save to")
        dest = normalize_path(str(body["dest"]))
        if not dest.is_dir():
            raise ValueError(f"save-to folder does not exist: {dest}")
        if lane and lane not in {x.name for x in queue.lanes()}:
            raise ValueError(f"there is no download lane {lane!r}")
        return {"dest": str(dest), "lane": lane, "after": queue.check_after(after)}

    def add(req: dict) -> dict:
        lane = req["lane"] if req["lane"] in {x.name for x in queue.lanes()} else ""  # removed since
        with owners.adding(NAME, queue, req["owner"]):
            added, dupes = queue.add(
                req["urls"], req["dest"], after=req["after"], lane=lane, auth_ref=req["auth_ref"]
            )
        return {"added": len(added), "duplicates": dupes}

    events.on("download.check", CHECK_DOWNLOAD, check, NAME)
    events.on("download.queue", QUEUE_DOWNLOAD, add, NAME)


class State:
    def __init__(self, queue):
        self.queue = queue


def _open(core) -> State:
    from ..app import make_auth_for, queue_lanes
    from ..config import also_list
    from ..module import off_after_keys
    from ..space import there

    s = core.settings
    also = there(also_list(s))
    for folder, is_there in also:
        if not is_there:  # the page's notes go to everyone: no path there
            why = "doesn't answer" if is_there is None else "isn't there"
            core.notes.append(f"HARBOR_MIN_FREE_ALSO: a folder {why}, so its drive isn't checked")
            print(f"harbor: HARBOR_MIN_FREE_ALSO: {folder} {why}", file=sys.stderr, flush=True)
    queue = make_queue(
        core.events,
        workers=s.downloads,
        retries=s.retries,
        on_change=core.on_change,
        rate=s.download_rate,
        hours=s.download_hours,
        fair=s.download_fair,
        keep_parts=s.restore,  # else nothing would pick the files up again
        min_free=s.min_free,
        space_also=[folder for folder, _ in also],
        off=off_after_keys(s),
    )
    queue.auth_for = make_auth_for(s, core.owners, core.site_keys)  # key mode "auto", before restoring jobs
    queue.url_for = url_from(core.events)
    if core.accounts is not None:
        queue.set_lanes(queue_lanes(core.accounts))  # before restoring saved jobs, which may name a lane
    return State(queue)


def _apis(core, st: State) -> dict:
    from ..app import EnvKeyDownloadAPI
    from ..module import after_refusals
    from ..perms import GuardedQueueAPI

    api = GuardedQueueAPI(
        EnvKeyDownloadAPI(st.queue, core.settings.api_key, core.site_keys),
        st.queue,
        NAME,
        core.owners,
        core.guests,
        core.accounts,
        after_refusals(core.modules),  # an off module's check runs only when the after names it
    )
    requests_from(core.events, api, st.queue, core.owners)
    return {"/api/download/": AddAnswerAPI(api, core.events)}


def _stop(core, st: State) -> None:
    st.queue.shutdown()  # before the converter, so no download hands it a new job


def _apply(core, st: State, name: str, value) -> None:
    q = st.queue
    if name == "retries":
        q.retries = value
    elif name == "download_rate":
        q.limiter.rate = value
    elif name == "download_hours":
        from dlqueue.download import parse_hours

        q.hours = parse_hours(value) if value else None
        q.set_paused(q.paused)  # wakes the workers, so a lifted window starts downloads now
    elif name == "download_fair":
        q.fair = value
    elif name == "min_free":
        q.set_min_free(value)


EDITABLE = {
    "download_dir": ("Download", "Default download folder", "now"),
    "auth_mode": ("Download", "API key sent as (none, bearer, header, query)", "now"),
    "auth_name": ("Download", "Header or parameter name for the key", "now"),
    "downloads": ("Download", "Downloads at once", "restart"),
    "retries": ("Download", "Extra attempts after a temporary failure", "now"),
    "download_rate": ("Download", "Speed limit for all downloads, such as 5M (0: none)", "now"),
    "download_hours": ("Download", "Hours new downloads may start, such as 01:00-07:00", "now"),
    "download_fair": ("Download", "Take turns between sites", "now"),
    "min_free": ("Download", "Free space to keep, such as 5G: downloads wait below it (0: off)", "now"),
}
LANES = "download.lanes"


class LanesAdmin:
    """Download lanes (``download.lanes``): named lanes with their own downloads at once, speed
    limit, quiet hours and the roles that may use them. A change applies to the running queue now."""

    actions: ClassVar[dict[str, str]] = {"lane-set": LANES, "lane-remove": LANES}

    def __init__(self, accounts, queue):
        self.accounts, self.queue = accounts, queue

    def state(self, me: dict, perms: set) -> dict:
        from ..accounts import ADMIN_ROLE

        if LANES not in perms:
            return {}
        return {
            "admin_lanes": self.accounts.lanes(),
            "lane_roles": [  # for "who can use it"; Admin always can
                {"id": r["id"], "name": r["name"]} for r in self.accounts.roles() if r["id"] != ADMIN_ROLE
            ],
        }

    def _apply_lanes(self) -> None:
        from ..app import queue_lanes

        self.queue.set_lanes(queue_lanes(self.accounts))

    def post(self, action: str, body: dict, me: dict, within) -> tuple[int, dict]:
        acc = self.accounts
        if action == "lane-set":
            lane = acc.set_lane(
                str(body.get("name", "")),
                body.get("workers", 1),
                str(body.get("rate") or ""),
                str(body.get("hours") or ""),
                body.get("roles"),
            )
            self._apply_lanes()
            rate = body.get("rate") or "no own limit"
            names = {r["id"]: r["name"] for r in acc.roles()}
            who = "every role" if lane["roles"] is None else ", ".join(names[r] for r in lane["roles"])
            detail = (
                f"{lane['workers']} at once, {rate}, {lane['hours'] or 'queue hours'}, "
                f"for {who or 'Admin only'}"
            )
            acc.audit("download lane saved", lane["name"], detail, actor=me)
            return 200, {"lanes": acc.lanes()}
        name = str(body.get("name", "")).strip()  # lane-remove
        if not acc.remove_lane(name):
            return 404, {"error": f"no download lane {name!r}"}
        self._apply_lanes()
        acc.audit("download lane removed", name, actor=me)
        return 200, {"lanes": acc.lanes()}


def _admin(core, st: State):
    return LanesAdmin(core.accounts, st.queue)


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Download",
        setting="download",
        settings=(
            "download",
            "download_dir",
            "auth_mode",
            "auth_name",
            "downloads",
            "retries",
            "download_rate",
            "download_hours",
            "download_fair",
            "min_free",
            "min_free_also",
            "api_key",
        ),
        permissions=(("download", "Download files"), (LANES, "Manage download lanes")),
        dir_perms=("download",),
        editable=EDITABLE,
        read_only={"min_free_also": ("Download", "Other drives that must have that much free too")},
        apply=_apply,
        admin=_admin,
        part="download",
        open=_open,
        apis=_apis,
        stops=((40, _stop),),
    )


MODULE = _module()
