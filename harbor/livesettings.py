"""Server settings an admin changes on the Admin page's Settings tab (``settings.manage``).

Which settings: ``EDITABLE``. Start-up, security, path and secret settings (port, host, HTTPS,
accounts, databases, the API key...) stay in ``.env`` only, and ``READ_ONLY`` ones are shown but not
changed here (``HARBOR_WATCH_DELETE_ORIGINAL`` deletes files with nobody reviewing them).

Precedence: a setting given in ``.env``, the environment or a flag (``Settings.explicit``) is locked
here; otherwise a value saved here replaces the default. Values are stored as the text a ``.env``
would hold and checked with the same ``config.VARS`` validators.

``now`` settings change the running harbor at once; ``restart`` ones are saved and used from the
next start (the queues fix their workers when they start). The watch folders' ``Watcher`` is built
at start-up too, so it keeps the quality and effort harbor started with until a restart.
"""

from __future__ import annotations

from dataclasses import replace

from .config import VARS, ConfigError, Settings

# Rows the core owns, and the order of the groups on the page. Each module adds its own rows
# (``Module.editable``, ``Module.read_only``); a module's rows sit in their group, after the rows of
# modules before it, with the core's rows between Download's and Library's.
GROUPS = ("Convert", "Download", "Watch folders", "Accounts and records", "Games", "Video")
CORE_EDITABLE: dict[str, tuple[str, str, str]] = {
    "session_days": ("Accounts and records", "Days a sign-in lasts", "now"),
    "history_days": ("Accounts and records", "Days finished jobs are kept in history (0: forever)", "now"),
    "audit_days": ("Accounts and records", "Days the audit log is kept (0: forever)", "now"),
}
CORE_FIRST = ("convert", "download")  # modules whose rows come before the core's


def _grouped(rows: dict) -> dict:
    order = {g: i for i, g in enumerate(GROUPS)}
    return dict(sorted(rows.items(), key=lambda kv: order.get(kv[1][0], len(GROUPS))))  # stable


def editable(modules=None) -> dict[str, tuple[str, str, str]]:
    """name -> (group, label, applies): the core's rows and those of ``modules`` (default: all of
    harbor's), in page order."""
    from .module import builtin

    modules = builtin() if modules is None else modules
    rows: dict = {}
    for m in modules:
        if m.name in CORE_FIRST:
            rows.update(m.editable)
    rows.update(CORE_EDITABLE)
    for m in modules:
        if m.name not in CORE_FIRST:
            rows.update(m.editable)
    return _grouped(rows)


def read_only(modules=None) -> dict[str, tuple[str, str]]:
    from .module import builtin

    return _grouped(
        {k: v for m in (builtin() if modules is None else modules) for k, v in m.read_only.items()}
    )


def text(value) -> str:
    """A setting's value as .env text."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def convert(name: str, raw: str):
    """Check ``raw`` with the setting's own validator; raises ValueError with a readable message."""
    var, conv = VARS[name]
    raw = str(raw).strip()
    if any(c in raw for c in "\r\n\0"):
        raise ValueError(f"{var} must be one line")
    if raw == "":
        return getattr(Settings(), name)
    try:
        return conv(raw, var)
    except ConfigError as e:
        raise ValueError(str(e)) from None


def apply_saved(settings: Settings, saved: dict[str, str]) -> list[str]:
    """At start-up: put saved values into ``settings``, skipping locked ones. Returns the names used.
    A saved value that no longer passes its check is skipped with a message, not a failed start."""
    used = []
    for name, raw in saved.items():
        if name not in EDITABLE or name in settings.explicit:
            continue
        try:
            setattr(settings, name, convert(name, raw))
            used.append(name)
        except ValueError as e:
            print(f"harbor: ignoring the saved setting {VARS[name][0]}: {e}", flush=True)
    return used


EDITABLE = editable()  # every module's, on or off: a saved value is kept for when it's back on
READ_ONLY = read_only()


class LiveSettings:
    """The Settings tab's view of the running harbor, and the changes it makes."""

    def __init__(self, settings: Settings, accounts, history=None, modules=None, appliers=None):
        """``modules``: the loaded ones, whose rows are shown (default: all of harbor's).
        ``appliers``: setting name -> ``apply(name, value)``, from the module that owns it, for
        "now" settings that change a running module."""
        self.settings = settings
        self.accounts = accounts
        self.history = history
        self.editable = editable(modules)
        self.read_only = read_only(modules)
        self.appliers = appliers or {}
        # What the running harbor started with, for "applies after restart" settings.
        self.running = {name: getattr(settings, name) for name in self.editable}

    def in_use(self) -> Settings:
        """The settings the running harbor uses: a changed "restart" one is still its old value."""
        restart = {n: self.running[n] for n, (_, _, applies) in self.editable.items() if applies == "restart"}
        return replace(self.settings, **restart)

    def rows(self) -> list[dict]:
        saved = self.accounts.saved_settings()
        defaults = Settings()
        out = []
        for name, (group, label, applies) in self.editable.items():
            value = getattr(self.settings, name)
            out.append(
                {
                    "name": name,
                    "env": VARS[name][0],
                    "group": group,
                    "label": label,
                    "applies": applies,
                    "value": text(value),
                    "running": text(self.running[name]),
                    "saved": saved.get(name),
                    "default": text(getattr(defaults, name)),
                    "locked": self.settings.explicit.get(name),
                }
            )
        for name, (group, label) in self.read_only.items():
            value = text(getattr(self.settings, name))
            out.append(
                {
                    "name": name,
                    "env": VARS[name][0],
                    "group": group,
                    "label": label,
                    "applies": "env",
                    "value": value,
                    "running": value,
                    "saved": None,
                    "default": text(getattr(defaults, name)),
                    "locked": self.settings.explicit.get(name) or ".env only",
                }
            )
        # One run per group, so the page shows each group's heading once: a read-only row goes after
        # its group's editable rows, not after every editable row.
        order = {g: i for i, g in enumerate(GROUPS)}
        return sorted(out, key=lambda r: order.get(r["group"], len(GROUPS)))  # stable

    def set(self, name: str, raw) -> tuple[str, str]:
        """Save a setting ("" goes back to the default) and apply it if it applies now.
        Returns (old text, new text)."""
        if name not in self.editable:
            if name in self.read_only:
                raise ValueError(f"{VARS[name][0]} can only be set in .env")
            raise KeyError(f"no setting {name!r}")
        if name in self.settings.explicit:
            where = self.settings.explicit[name]
            raise ValueError(f"{VARS[name][0]} is set in {where}; remove it there to manage it here")
        if not isinstance(raw, str):
            raise ValueError("value must be text")
        value = convert(name, raw)  # raises ValueError
        old = text(getattr(self.settings, name))
        self.accounts.save_setting(name, text(value) if raw.strip() else None)
        setattr(self.settings, name, value)
        if self.editable[name][2] == "now":
            self._apply(name, value)
        return old, text(value)

    def _apply(self, name: str, value) -> None:
        """Change the running harbor: the core's own settings here, a module's through its ``apply``.
        Settings the page reads (download folder, key mode, delete original) come from
        ``settings.page_defaults()`` on every request already."""
        if name == "session_days":
            self.accounts.session_seconds = int(value) * 86400
        elif name == "audit_days":
            self.accounts.audit_days = value
        elif name == "history_days" and self.history is not None:
            self.history.keep_days = value
        elif name in self.appliers:
            self.appliers[name](name, value)
