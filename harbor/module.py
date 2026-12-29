"""Modules: how harbor's features plug into its core (``docs/plan-modules.md``).

A ``Module`` declares what a feature brings: its on/off setting, databases, page part and pages,
APIs, and its steps at start-up and shutdown. The core (``cli.cmd_ui``, ``app.serve_modules``)
opens the modules in ``BUILTIN`` order, serves their APIs, starts them once the server is up, and
stops everything at fixed positions (``STOP_*`` below and each module's ``stops``), so the
shutdown order stays what it has to be: no new work first, saved jobs before the queues stop,
downloads before conversions, the library after both.

Modules talk to each other only through ``Core.events`` (``harbor.events``). The core itself may
read a module's state (``Core.states``) where it still reaches into one (the Admin page, saved
jobs); phase 1 of the plan keeps those as they were.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

from .config import Settings
from .events import Events

INTERFACE = 1  # the version of what a module may declare and use; a breaking change bumps it

# The core's own shutdown steps; modules place theirs around them (``Module.stops``).
STOP_SAVE = 20  # save unfinished jobs: shutting a queue down marks its running jobs cancelled
STOP_DISABLE = 25  # no saves or history records from here on
STOP_HISTORY = 70  # close the history database, after both queues


class StartError(Exception):
    """A module couldn't open. Its lines are printed and harbor doesn't start."""

    def __init__(self, *lines: str):
        super().__init__(lines[0] if lines else "")
        self.lines = lines


@dataclass
class Core:
    """What every module may use. ``states`` holds each opened module's state by name."""

    settings: Settings
    events: Events
    owners: object
    accounts: object | None = None
    history: object | None = None
    site_keys: object | None = None
    store: object | None = None
    notes: list[str] = field(default_factory=list)
    on_change: Callable | None = None  # a job in either queue changed: saved jobs and history
    states: dict[str, object] = field(default_factory=dict)
    modules: tuple = ()  # the loaded modules' declarations (``open_all`` sets them)

    @property
    def guests(self) -> bool:
        """With accounts on, a request without a user is a signed-out visitor."""
        return self.accounts is not None


@dataclass(frozen=True, eq=False)  # one object per module: compared and hashed by identity
class Module:
    name: str
    label: str
    interface: int = INTERFACE
    version: str = ""  # shown by ``harbor doctor`` and at start-up (third-party modules)
    setting: str | None = None  # the Settings field that turns it on or off (HARBOR_<NAME>)
    settings: tuple[str, ...] = ()  # the Settings fields it owns
    databases: Callable[[Settings], dict[str, Path]] | None = None  # for backup and doctor
    schema: Callable[[], dict[str, int]] | None = None  # database label -> the tool's migration count
    after_keys: tuple[str, ...] = ()  # its keys in a download's ``after``
    permissions: tuple[tuple[str, str], ...] = ()  # (name, label), shown on the Admin page while it's on
    grants: dict[str, tuple[str, ...]] = field(default_factory=dict)  # role name -> given on first load
    dir_perms: tuple[str, ...] = ()  # permissions that open the folder picker (``/api/dirs``)
    # (priority, check(after, perms) -> refusal, "" to allow and skip later checks, or None: not mine)
    after_refusal: tuple[int, Callable[[dict, set], str | None]] | None = None
    editable: dict[str, tuple[str, str, str]] = field(default_factory=dict)  # Settings tab rows
    read_only: dict[str, tuple[str, str]] = field(default_factory=dict)  # shown, only set in .env
    apply: Callable[[Core, object, str, object], None] | None = None  # a "now" setting changed
    admin: Callable[[Core, object], object] | None = None  # its part of /api/admin/ (``AdminPart``)
    # Third-party modules: their own settings, HARBOR_<NAME>_<KEY> -> ``Settings.extra[name][key]``
    # (key -> (converter(value, var), default)), and a sidebar tab that frames one of their pages.
    options: dict[str, tuple[Callable[[str, str], object], object]] = field(default_factory=dict)
    tab: str | None = None  # the page path its tab frames, such as "/notes"
    tab_perm: str | None = None  # the permission that shows the tab (None: anyone signed in)
    part: str | None = None  # its file in harbor/ui/
    pages: Callable[[], dict[str, bytes]] | None = None
    open: Callable[[Core], object] | None = None  # returns its state; raises StartError
    apis: Callable[[Core, object], dict] | None = None  # prefix -> API object
    start: Callable[[Core, object], None] | None = None  # after the server is up and jobs are restored
    stops: tuple[tuple[int, Callable[[Core, object], None]], ...] = ()

    def enabled(self, settings: Settings) -> bool:
        return self.setting is None or bool(getattr(settings, self.setting))


class AdminPart:
    """A module's part of the Admin page (``/api/admin/``). ``AdminAPI`` checks ``actions``'
    permission (403) before calling ``post``, turns PermissionError into 403 and KeyError into 404,
    and gives ``within(perms)``, the no-escalation test, so a module keeps that rule too. Every
    change is audited by the module, with ``me`` as the actor."""

    actions: ClassVar[dict[str, str]] = {}  # action -> the permission it needs

    def state(self, me: dict, perms: set) -> dict:
        return {}

    def post(self, action: str, body: dict, me: dict, within: Callable) -> tuple[int, dict]:
        return 404, {"error": "not found"}


def after_refusals(
    loaded_modules: tuple[Module, ...] | None = None,
) -> list[Callable[[dict, set], str | None]]:
    """The modules' checks of who may ask for what in a download's ``after``, in priority order.
    A loaded module's check always runs. One that is off (not in ``loaded_modules``) runs only
    when the ``after`` names it (one of its ``after_keys``), so a missing permission is still a
    403 before "<module> is off" is a 400, and nobody is refused for what won't happen."""
    on = {m.name for m in (builtin() if loaded_modules is None else loaded_modules)}
    checks = []
    for m in builtin() + tuple(m for m in loaded_modules or () if m not in builtin()):
        if not m.after_refusal:
            continue
        priority, fn = m.after_refusal
        if m.name not in on:
            fn = _when_named(fn, m.after_keys)
        checks.append((priority, fn))
    return [fn for _, fn in sorted(checks, key=lambda x: x[0])]


def _when_named(fn, keys):
    return lambda after, perms: fn(after, perms) if any(after.get(k) for k in keys) else None


def load_extra(settings: Settings) -> tuple[Module, ...]:
    """Import the modules named in ``HARBOR_MODULES_EXTRA`` (and nothing else), check each, and
    read their settings from ``settings.pending`` into ``settings.extra``. Raises ConfigError, with
    the module named, for anything wrong; a ``HARBOR_`` name in the .env file that no module took
    is still an unknown setting. Where each came from goes in ``ORIGINS``."""
    import importlib

    from .config import ConfigError, extra_entries

    extras: list[Module] = []
    taken = {m.name for m in builtin()} | {
        "api",
        "login",
        "home",
        "admin",
        "account",
        "harbor",
        "history",
        "state",
        "dirs",
    }
    for entry in extra_entries(settings):
        path, _, attr = entry.partition(":")
        try:
            py = importlib.import_module(path)
        except Exception as e:
            raise ConfigError(f"HARBOR_MODULES_EXTRA: can't import {path}: {e}") from e
        m = getattr(py, attr or "MODULE", None)
        if not isinstance(m, Module):
            raise ConfigError(f"HARBOR_MODULES_EXTRA: {entry} is not a harbor Module")
        problems = _extra_problems(m, taken)
        if problems:
            raise ConfigError(f"HARBOR_MODULES_EXTRA: module {m.name!r} ({entry}): {'; '.join(problems)}")
        labels = list(m.databases(settings)) if m.databases else []
        if bad := [x for x in labels if x != m.name and not x.startswith(m.name + ".")]:
            raise ConfigError(
                f"HARBOR_MODULES_EXTRA: module {m.name!r}: database labels must be {m.name!r} or "
                f"start with {m.name + '.'!r}: {', '.join(bad)}"
            )
        taken.add(m.name)
        values = {}
        for key, (conv, default) in m.options.items():
            var = f"HARBOR_{m.name.upper()}_{key.upper()}"
            raw, where = settings.pending.pop(var, (None, None))
            values[key] = conv(raw, f"{var} ({where})") if raw not in (None, "") else default
        settings.extra[m.name] = values
        ORIGINS[m.name] = getattr(py, "__file__", None) or path
        extras.append(m)
    left = sorted(var for var, (_, where) in settings.pending.items() if where != "environment")
    if left:
        raise ConfigError(f"{settings.source}: unknown setting(s): {', '.join(left)}")
    return tuple(extras)


def _guarded_stop(m: Module, stop, core: Core, state) -> None:
    try:
        stop(core, state)
    except Exception as e:  # noqa: BLE001
        print(f"harbor: module {m.name!r} failed to stop: {e}", flush=True)


ORIGINS: dict[str, str] = {}  # third-party module name -> the file it was imported from


def _extra_problems(m: Module, taken: set[str]) -> list[str]:
    """Why a third-party module can't be loaded: it must not reuse or reach into what harbor or
    another module owns (``docs/modules.md``)."""
    import re

    out = []
    if m.interface != INTERFACE:
        out.append(f"written for module interface {m.interface}, this harbor has {INTERFACE}")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", m.name):
        out.append("its name must be lowercase letters, digits and _")
    elif m.name in taken:
        out.append("that name is taken")
    own = m.name + "."
    if bad := [p for p, _ in m.permissions if not p.startswith(own)]:
        out.append(f"permissions must start with {own!r}: {', '.join(bad)}")
    mine = {p for p, _ in m.permissions}
    for what, perms in (("grants", [p for ps in m.grants.values() for p in ps]), ("dir_perms", m.dir_perms)):
        if bad := [p for p in perms if p not in mine]:
            out.append(f"{what} may only name its own permissions: {', '.join(bad)}")
    if m.tab_perm and m.tab_perm not in mine:
        out.append("tab_perm must be one of its own permissions")
    if m.setting or m.settings or m.editable or m.read_only or m.apply:
        out.append(
            "harbor's own settings and Settings tab rows are not for third-party modules (use options)"
        )
    if m.part:
        out.append("it can't add a part to harbor's page; give it a tab that frames its own page")
    if m.tab and not (m.tab == "/" + m.name or m.tab.startswith(f"/{m.name}/")):
        out.append(f"its tab must frame a page under /{m.name}")
    if bad := [k for k in m.after_keys if not k.startswith(m.name)]:
        out.append(f"after keys must start with its name: {', '.join(bad)}")
    if m.admin:
        out.append("Admin page parts are not for third-party modules yet")
    return out


class GuestHiddenAPI:
    """A third-party module's API with accounts on: a signed-out visitor's ``/api/state`` gets
    nothing from it (its other paths already need a signed-in user, ``perms.guest_may``)."""

    def __init__(self, inner):
        self.inner = inner

    def state(self) -> dict:
        from cbzwebp.web import current_user

        return self.inner.state() if current_user() is not None else {}

    def __getattr__(self, name):
        return getattr(self.inner, name)


def check_served(m: Module, apis: dict, pages: dict) -> None:
    """A third-party module serves only under its own name (raises ValueError)."""
    from .config import ConfigError

    bad = [p for p in apis if not p.startswith(f"/api/{m.name}/")] + [
        p for p in pages if not (p == "/" + m.name or p.startswith(f"/{m.name}/"))
    ]
    if bad:
        raise ConfigError(
            f"module {m.name!r} may only serve under /{m.name} and /api/{m.name}/: {', '.join(bad)}"
        )


def builtin() -> tuple[Module, ...]:
    """harbor's own modules, in the order they open."""
    from .modules import convert, debrid, download, games, library, video

    return (library.MODULE, convert.MODULE, download.MODULE, debrid.MODULE, games.MODULE, video.MODULE)


def loaded(settings: Settings, modules: tuple[Module, ...] | None = None) -> tuple[Module, ...]:
    """The modules that are on."""
    return tuple(m for m in (modules if modules is not None else builtin()) if m.enabled(settings))


def off_after_keys(settings: Settings, modules: tuple[Module, ...] | None = None) -> dict[str, str]:
    """``after`` key -> why it can't be used, for the modules that are off."""
    return {
        key: f"{m.label} is off (HARBOR_{(m.setting or m.name).upper()})"
        for m in (modules if modules is not None else builtin())
        if not m.enabled(settings)
        for key in m.after_keys
    }


def open_all(core: Core, modules: tuple[Module, ...]) -> list[tuple[Module, object]]:
    """Open each module in order. On a StartError, the ones already open are stopped and it is raised."""
    opened: list[tuple[Module, object]] = []
    core.modules = tuple(modules)
    for m in modules:
        try:
            state = m.open(core) if m.open else None
        except StartError:
            stop_all(core, opened, save=False)
            raise
        except Exception as e:  # a module's bug, or an event priority clash: a clean stop, not a traceback
            stop_all(core, opened, save=False)
            raise StartError(f"harbor: module {m.name!r} failed to open: {e}") from e
        core.states[m.name] = state
        opened.append((m, state))
    return opened


def start_all(core: Core, opened: list[tuple[Module, object]]) -> None:
    for m, state in opened:
        if m.start:
            m.start(core, state)


def stop_all(core: Core, opened: list[tuple[Module, object]], save: bool) -> None:
    """Stop the core and the opened modules, in position order. ``save=False`` keeps the saved jobs
    from the last run (start-up failed)."""
    steps: list[tuple[int, Callable[[], None]]] = []
    if core.store is not None:
        if save:
            steps.append((STOP_SAVE, core.store.save))
        steps.append((STOP_DISABLE, lambda: setattr(core.store, "enabled", False)))
    if core.history is not None:
        # Jobs cancelled by the shutdown are restored next time, not recorded as finished.
        steps.append((STOP_DISABLE, lambda: setattr(core.history, "enabled", False)))
        steps.append((STOP_HISTORY, core.history.close))
    ours = builtin()
    for m, state in opened:
        for at, stop in m.stops:
            if m in ours:
                steps.append((at, lambda stop=stop, state=state: stop(core, state)))
            else:  # a third-party module's failure never keeps harbor's own steps from running
                steps.append((at, lambda stop=stop, state=state, m=m: _guarded_stop(m, stop, core, state)))
    for _, step in sorted(steps, key=lambda s: s[0]):  # stable: same position keeps listed order
        step()
