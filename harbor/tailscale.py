"""Signing in through Tailscale (``HARBOR_TAILSCALE_SIGNIN``, plan ``docs/plan-signin.md``).

``tailscale serve`` on this machine passes tailnet requests on to harbor and says who sent them in
``Tailscale-User-Login``. Someone whose login an admin linked to an account is signed in as it.

Why a header may be believed: harbor listens on 127.0.0.1 only (``config.check_reach`` refuses to
start otherwise), and Serve removes the header from what a client sends before adding its own
(``addTailscaleIdentityHeaders`` in Tailscale's ``ipn/ipnlocal/serve.go``). So no other proxy that
passes client headers on may point at harbor while this is on; the README says so.

A web page can reach 127.0.0.1 too, from a browser on this computer: one whose own name starts to
point there (DNS rebinding) is same-origin with harbor and may send any header it likes, except
``Host``, which the browser sets to the page's name. So the header counts only on a request as Serve
sends it: HTTPS, for a ``*.ts.net`` name, with that same name in the real ``Host``.

A Funnel request (public internet) never signs anyone in: Serve marks it and sends no login.
"""

from __future__ import annotations

import threading
from email.errors import HeaderParseError
from email.header import decode_header, make_header

LOGIN, FUNNEL = "Tailscale-User-Login", "Tailscale-Funnel-Request"
LOGIN_MAX = 254


def clean_login(login: str) -> str:
    """A login as it is stored and compared (any case matches), or ValueError."""
    login = str(login or "").strip().lower()
    if len(login) > LOGIN_MAX or not login.isprintable() or any(c.isspace() for c in login):
        raise ValueError("that isn't a Tailscale login, such as alice@example.com")
    return login


def _only(headers, name: str) -> str:
    """The header's value; '' when it's missing or there more than once."""
    found = [v for k, v in headers.items() if k.lower() == name.lower()]
    return found[0].strip() if len(found) == 1 else ""


def identity(headers) -> str:
    """Who Serve says sent the request, or ''."""
    if any(k.lower() == FUNNEL.lower() for k in headers.keys()):
        return ""
    host = _only(headers, "Host").lower()  # Serve passes it on unchanged; a page can't choose it
    if host != _only(headers, "X-Forwarded-Host").lower():
        return ""
    host = host.rsplit(":", 1)[0].rstrip(".")
    if _only(headers, "X-Forwarded-Proto").lower() != "https" or not host.endswith(".ts.net"):
        return ""
    try:  # a login that isn't ASCII comes "Q"-encoded (RFC 2047)
        return clean_login(str(make_header(decode_header(_only(headers, LOGIN)))))
    except (ValueError, LookupError, HeaderParseError):
        return ""


class TailscaleSignIn:
    """A sign-in provider (``accounts.HarborSignIn``). There is no session: Serve names the user on
    every request, so unlinking a login or disabling the account works at once."""

    name = "tailscale"

    def __init__(self, accounts):
        self.accounts = accounts
        self._seen: set[tuple[int, str]] = set()  # audited since harbor started
        self._lock = threading.Lock()

    def user(self, headers) -> dict | None:
        from .accounts import set_unlinked

        login = identity(headers) if headers else ""
        if not login:
            return None
        user = self.accounts.tailscale_user(login)
        if user is None:
            set_unlinked(login)  # the page tells them what to ask an admin for
            return None
        with self._lock:
            new = (user["id"], login) not in self._seen
            self._seen.add((user["id"], login))
        if new:
            self.accounts.audit("sign-in", user["name"], f"through Tailscale as {login}", actor=user)
        return {**user, "_via": login}
