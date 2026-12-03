"""Events: how one module hands work to another (``docs/plan-modules.md``, "Events").

A module subscribes a handler to an event with a priority; lower numbers run first, and two
handlers on one event never share a priority, so the order is fixed and readable
(``priorities()``, pinned in ``tests/test_modules.py``). Three kinds of emit:

* ``notify``: every handler runs. An exception is printed with the module's name and the rest
  still run; the emitter never sees it.
* ``claim``: handlers run until one returns True, and the rest are skipped (a download goes to
  Games *instead of* Convert). A handler that raises counts as having claimed: the next one must
  never get a file the first one may have half handled. ``claim`` returns the error's text then,
  so the emitter can say on the job's row why nothing happened.
* ``collect``: every handler returns a dict; they are merged, and an earlier handler's keys win.
  It runs inside a request, so an exception (a ``ValueError`` for a bad value) goes to the caller.

Handlers run on the emitter's thread (a download or convert worker, or a request) and must not
block it: slow work goes to a thread of its own.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

CLAIMED = True


class Events:
    def __init__(self):
        self._subs: dict[str, list[tuple[int, str, Callable]]] = {}
        self._lock = threading.Lock()  # subscriptions are made at start-up; emits copy the list

    def on(self, event: str, priority: int, handler: Callable, module: str = "") -> None:
        """Subscribe ``handler`` to ``event`` at ``priority`` (raises ValueError if it's taken)."""
        with self._lock:
            subs = self._subs.setdefault(event, [])
            for p, other, _ in subs:
                if p == priority:
                    raise ValueError(f"{event}: priority {priority} is already {other or 'taken'}'s")
            subs.append((priority, module, handler))
            subs.sort(key=lambda s: s[0])

    def _handlers(self, event: str) -> list[tuple[int, str, Callable]]:
        with self._lock:
            return list(self._subs.get(event, ()))

    def priorities(self) -> dict[str, list[tuple[int, str]]]:
        """Event -> [(priority, module)], in the order the handlers run."""
        with self._lock:
            return {e: [(p, m) for p, m, _ in subs] for e, subs in self._subs.items()}

    def notify(self, event: str, *args) -> None:
        for _, module, handler in self._handlers(event):
            try:
                handler(*args)
            except Exception as e:  # noqa: BLE001 - one subscriber's failure never stops the others
                print(f"harbor: {module or 'a module'} failed on {event}: {e}", flush=True)

    def claim(self, event: str, *args) -> bool | str:
        """True when a handler took it, False when none did, or the error text when one failed."""
        for _, module, handler in self._handlers(event):
            try:
                if handler(*args):
                    return CLAIMED
            except Exception as e:  # noqa: BLE001 - claimed: the next handler must not get it
                print(f"harbor: {module or 'a module'} failed on {event}: {e}", flush=True)
                return str(e) or type(e).__name__
        return False

    def collect(self, event: str, *args) -> dict:
        out: dict = {}
        for _, _, handler in reversed(self._handlers(event)):  # later first, so earlier ones win
            out.update(handler(*args) or {})
        return out
