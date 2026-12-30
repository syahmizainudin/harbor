"""A small client for Real-Debrid's REST API (https://api.real-debrid.com/), for ``modules/debrid.py``.

A debrid service fetches a torrent or a file-host link on its own servers and gives an ordinary
HTTPS link to the result. This computer never joins the torrent.

* **The key** is the account's own saved site key, passed in as dl-queue's ``Auth`` for each request.
  It goes only to ``base``: redirects aren't followed.
* **Links it answers with are secrets** (whoever has one can use the account's traffic). Every error
  text here is harbor's own; the service's, and urllib's, are never passed on.
* ``DebridError`` won't get better by itself. ``DebridBusy`` may: ask again after ``retry_after``.
"""

from __future__ import annotations

import http.client
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from . import __version__

BASE = "https://api.real-debrid.com/rest/1.0/"
ANSWER_MAX = 16 * 1024 * 1024
_ID = re.compile(r"^[A-Za-z0-9]{1,64}$")

NAME = "Real-Debrid"
BAD_KEY = f"{NAME} didn't accept your key: save it again under Account, Sites"
# The service's numeric error codes (its documentation) that need words of their own.
REFUSED = {
    8: BAD_KEY,
    9: f"{NAME} refused: your plan may not include this",
    10: f"{NAME} wants its two-factor sign-in first: sign in on its website",
    11: f"{NAME} wants its two-factor sign-in first: sign in on its website",
    14: f"your {NAME} account is locked",
    15: f"your {NAME} account isn't activated",
    16: f"{NAME} doesn't support this site",
    18: f"your {NAME} limit for this site is used up",
    20: f"{NAME} needs a paid plan for this site",
    22: f"{NAME} doesn't accept this internet address (some VPNs and servers are refused)",
    23: f"your {NAME} traffic is used up",
    24: f"{NAME} says the file is no longer available",
    28: f"{NAME} doesn't allow this file",
    29: f"{NAME} says this torrent is too big",
    30: f"{NAME} can't read this torrent",
    35: f"{NAME} won't fetch this: it was reported as infringing",
    36: f"your {NAME} fair-use limit is reached",
}
BUSY = {
    -1: f"{NAME} had a problem",
    5: f"{NAME} asks us to slow down",
    17: "that site is under maintenance",
    19: f"{NAME} can't reach that site for now",
    21: f"{NAME} is already fetching as many as your plan allows",
    25: f"{NAME} is unavailable for now",
    34: f"{NAME} asks us to slow down",
}
# A torrent's statuses. The rest (queued, downloading, compressing, uploading) mean "being fetched".
CONVERTING, CHOOSE, READY = "magnet_conversion", "waiting_files_selection", "downloaded"
FAILED = {
    "magnet_error": f"{NAME} can't read this magnet link",
    "error": f"{NAME} couldn't fetch this",
    "virus": f"{NAME} found a virus in this",
    "dead": "nobody is sharing this any more",
}


class DebridError(ValueError):
    """The service refused; asking again won't help."""


class DebridBusy(Exception):
    """Asking again later may work. ``slow_down``: the account has asked too much, so nothing else
    should be asked for it either until then (refused requests count too)."""

    def __init__(self, reason: str, retry_after: float | None = None, slow_down: bool = False):
        super().__init__(reason)
        self.reason, self.retry_after, self.slow_down = reason, retry_after, slow_down


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # the 3xx is then an HTTPError


class RealDebrid:
    def __init__(self, base: str = "", timeout: float = 30):
        self.base = base or BASE
        self.timeout = timeout
        self._open = build_opener(_NoRedirect).open

    def _ask(self, auth, method: str, path: str, **form):
        url, headers = auth.apply(self.base + path)
        req = Request(url, data=urlencode(form).encode() if form else None, method=method)
        req.add_header("User-Agent", f"harbor/{__version__}")
        for k, v in headers.items():
            req.add_unredirected_header(k, v)
        try:
            with self._open(req, timeout=self.timeout) as r:
                raw = r.read(ANSWER_MAX + 1)
        except HTTPError as e:
            raise self._refusal(e) from None
        except (OSError, http.client.HTTPException):  # URLError and timeouts are OSErrors
            raise DebridBusy(f"{NAME} can't be reached") from None
        if not raw.strip():
            return None
        try:
            if len(raw) > ANSWER_MAX:
                raise ValueError
            return json.loads(raw)
        except ValueError:
            raise DebridBusy(f"{NAME} sent an answer harbor can't read") from None

    @staticmethod
    def _refusal(e: HTTPError) -> Exception:
        try:
            code = int(json.loads(e.read(65536))["error_code"])
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
            code = None
        try:
            after = max(0.0, float(e.headers.get("Retry-After", "")))
        except (TypeError, ValueError):
            after = None
        if code in REFUSED:  # first: "unsupported site" comes as a 503
            return DebridError(REFUSED[code])
        if code in BUSY or e.code == 429 or e.code >= 500:
            slow = code in (5, 34) or e.code == 429
            return DebridBusy(BUSY.get(code) or f"{NAME} is busy", after, slow)
        if e.code == 401:
            return DebridError(BAD_KEY)
        if e.code == 403:
            return DebridError(REFUSED[9])
        if e.code == 404:
            return DebridError(f"{NAME} doesn't have this any more")
        return DebridError(f"{NAME} refused (HTTP {e.code}" + (f", code {code})" if code else ")"))

    @staticmethod
    def _path(kind: str, torrent_id: str) -> str:
        if not _ID.match(torrent_id):
            raise DebridError(f"{NAME} sent an id harbor can't use")
        return f"torrents/{kind}/{torrent_id}"

    def add(self, auth, magnet: str) -> str:
        """Add a magnet link; the torrent's id there."""
        d = self._ask(auth, "POST", "torrents/addMagnet", magnet=magnet)
        torrent_id = str(d.get("id") or "") if isinstance(d, dict) else ""
        self._path("info", torrent_id)
        return torrent_id

    def info(self, auth, torrent_id: str) -> dict:
        """``{name, status, progress, files: [{id, path, bytes}], links}``."""
        d = self._ask(auth, "GET", self._path("info", torrent_id))
        try:
            return {
                "name": str(d.get("filename") or ""),
                "status": str(d["status"]),
                "progress": max(0, min(100, int(float(d.get("progress") or 0)))),
                "files": [
                    {"id": int(f["id"]), "path": str(f["path"]).lstrip("/"), "bytes": int(f["bytes"])}
                    for f in d.get("files") or []
                ],
                "links": [str(x) for x in d.get("links") or []],
            }
        except (AttributeError, KeyError, TypeError, ValueError):
            raise DebridBusy(f"{NAME} sent an answer harbor can't read") from None

    def pick(self, auth, torrent_id: str, files: list[int]) -> None:
        """Choose the torrent's files, which starts it (202, already done, is fine too)."""
        self._ask(auth, "POST", self._path("selectFiles", torrent_id), files=",".join(map(str, files)))

    def file(self, auth, link: str) -> tuple[str, str]:
        """The real address of a file, and its name. The address is a secret, and it expires: ask just
        before using it."""
        d = self._ask(auth, "POST", "unrestrict/link", link=link)
        url = d.get("download") if isinstance(d, dict) else None
        if not isinstance(url, str) or not url:
            raise DebridError(f"{NAME} gave no link for this file")
        return url, str(d.get("filename") or "")

    def link(self, auth, link: str) -> str:
        return self.file(auth, link)[0]
