"""The Download module: dl-queue's download queue. What happens to a saved file is up to the
modules that answer ``download.saved``; what an add's answer carries besides, to ``download.added``."""

from __future__ import annotations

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


class State:
    def __init__(self, queue):
        self.queue = queue


def _open(core) -> State:
    from ..app import make_auth_for, queue_lanes
    from ..module import off_after_keys

    s = core.settings
    queue = make_queue(
        core.events,
        workers=s.downloads,
        retries=s.retries,
        on_change=core.on_change,
        rate=s.download_rate,
        hours=s.download_hours,
        fair=s.download_fair,
        off=off_after_keys(s),
    )
    queue.auth_for = make_auth_for(s, core.owners, core.site_keys)  # key mode "auto", before restoring jobs
    if core.accounts is not None:
        queue.set_lanes(queue_lanes(core.accounts))  # before restoring saved jobs, which may name a lane
    return State(queue)


def _apis(core, st: State) -> dict:
    from ..app import EnvKeyDownloadAPI
    from ..perms import GuardedQueueAPI

    api = GuardedQueueAPI(
        EnvKeyDownloadAPI(st.queue, core.settings.api_key, core.site_keys),
        st.queue,
        NAME,
        core.owners,
        core.guests,
        core.accounts,
    )
    return {"/api/download/": AddAnswerAPI(api, core.events)}


def _stop(core, st: State) -> None:
    st.queue.shutdown()  # before the converter, so no download hands it a new job


def _module():
    from ..module import Module

    return Module(
        name=NAME,
        label="Download",
        settings=("downloads", "retries", "download_rate", "download_hours", "download_fair", "api_key"),
        dir_perms=("download",),
        part="download",
        open=_open,
        apis=_apis,
        stops=((40, _stop),),
    )


MODULE = _module()
