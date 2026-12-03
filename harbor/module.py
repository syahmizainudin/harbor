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


def builtin() -> tuple[Module, ...]:
    """harbor's own modules, in the order they open."""
    from .modules import convert, download, games, library

    return (library.MODULE, convert.MODULE, download.MODULE, games.MODULE)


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
    for m, state in opened:
        for at, stop in m.stops:
            steps.append((at, lambda stop=stop, state=state: stop(core, state)))
    for _, step in sorted(steps, key=lambda s: s[0]):  # stable: same position keeps listed order
        step()
