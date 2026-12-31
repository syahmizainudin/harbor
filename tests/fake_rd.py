"""A stand-in for Real-Debrid's REST API and its file servers, written from its documentation. Tests
and by-hand checks use it; nothing in this repo ever talks to the real service."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

KEY = "RDKEY0123456789ABCDEFGHIJ"
SECRET = "zz-secret-zz"  # in every real file address: must never show anywhere


def magnet(n: int = 1, name: str = "Show") -> str:
    return f"magnet:?xt=urn:btih:{n:040x}&dn={quote(name)}"


class FakeRD:
    """``torrents``: magnet hash -> {name, files: [(path, bytes)]}. A torrent moves one status along
    ``steps`` each time it is asked about. ``fail``: path prefix -> [(http status, error_code, headers)],
    used up one by one. ``base`` is the API's address."""

    def __init__(self, steps=("queued", "downloading"), port: int = 0):
        self.torrents: dict[str, dict] = {}
        self.steps = list(steps)
        self.added: dict[str, dict] = {}
        self.fail: dict[str, list] = {}
        self.calls: list[tuple[str, str]] = []
        self.fetched: list[dict] = []  # requests for files, with their headers
        self.minted = 0
        self.ranges = True  # not checked with the real service (docs/plan-p2p-debrid.md)
        self.etag = None  # sent with files when set; not known whether the real service sends one
        self.lock = threading.Lock()
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, status, obj=None, headers=None, raw=None):
                body = raw if raw is not None else (b"" if obj is None else json.dumps(obj).encode())
                self.send_response(status)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self):
                n = int(self.headers.get("Content-Length") or 0)
                form = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode()).items()}
                path = urlsplit(self.path).path
                with outer.lock:
                    if path.startswith("/file/"):
                        return self._send(*outer.file(path, dict(self.headers)))
                    path = path.removeprefix("/rest/1.0/")
                    outer.calls.append((self.command, path))
                    if self.headers.get("Authorization") != f"Bearer {KEY}":
                        return self._send(401, {"error": "bad_token", "error_code": 8})
                    for prefix, answers in outer.fail.items():
                        if path.startswith(prefix) and answers:
                            status, code, headers = answers.pop(0)
                            return self._send(status, {"error": "x", "error_code": code}, headers)
                    return self._send(*outer.api(self.command, path, form))

            do_GET = do_POST = do_DELETE = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.server.daemon_threads = True
        self.host = f"http://127.0.0.1:{self.server.server_port}"
        self.base = self.host + "/rest/1.0/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def put(self, link: str, name: str, *files) -> str:
        self.torrents[re.search(r"btih:(\w+)", link)[1]] = {"name": name, "files": list(files)}
        return link

    def api(self, method: str, path: str, form: dict) -> tuple:
        if path == "torrents/addMagnet":
            known = self.torrents.get(re.search(r"btih:(\w+)", form["magnet"])[1])
            tid = f"T{len(self.added) + 1}"
            self.added[tid] = {"t": known, "status": "waiting_files_selection" if known else "magnet_error"}
            return 201, {"id": tid, "uri": self.base + "torrents/info/" + tid}
        kind, _, tid = path.removeprefix("torrents/").partition("/")
        if path.startswith("torrents/") and tid not in self.added:
            return 404, {"error": "unknown_ressource", "error_code": 7}
        if kind == "selectFiles":
            a = self.added[tid]
            a["picked"], a["status"], a["left"] = form["files"].split(","), "", list(self.steps)
            return 204, None
        if kind == "info":
            a = self.added[tid]
            if a["status"] == "":
                a["status"] = "" if a["left"] else "downloaded"
            status = a["left"].pop(0) if a["status"] == "" else a["status"]
            t = a["t"] or {"name": "", "files": []}
            files = [
                {"id": n, "path": "/" + p, "bytes": len(b), "selected": int(str(n) in a.get("picked", []))}
                for n, (p, b) in enumerate(t["files"], 1)
            ]
            links = [f"{self.host}/d/{tid}x{f['id']}" for f in files if f["selected"]]
            return 200, {
                "id": tid,
                "filename": t["name"],
                "status": status,
                "progress": 100 if status == "downloaded" else 40,
                "files": files,
                "links": links if status == "downloaded" else [],
            }
        if path == "unrestrict/link":
            self.minted += 1
            m = re.search(r"/d/(\w+)x(\d+)$", form["link"])
            name = self.added[m[1]]["t"]["files"][int(m[2]) - 1][0] if m else "hosted file.bin"
            where = f"{m[1]}x{m[2]}" if m else "host"
            url = f"{self.host}/file/{SECRET}{self.minted}/{where}/{quote(name.split('/')[-1])}"
            return 200, {"download": url, "filename": name, "filesize": 1, "chunks": 8}
        return 404, {"error": "unknown_method", "error_code": 3}

    def file(self, path: str, headers: dict) -> tuple:
        self.fetched.append({"path": path, "headers": headers})
        if self.fail.get("file"):
            return self.fail["file"].pop(0)[0], None
        _, _, _, where, name = path.split("/")
        if where == "host":
            return 200, None, {}, b"hosted"
        tid, n = where.split("x")
        want = dict((p.split("/")[-1], b) for p, b in [self.added[tid]["t"]["files"][int(n) - 1]])
        data = want[unquote(name)]
        proof = {"ETag": self.etag} if self.etag else {}
        span = re.fullmatch(r"bytes=(\d+)-", headers.get("Range", ""))
        if span and self.ranges:
            at = int(span[1])
            return 206, None, {"Content-Range": f"bytes {at}-{len(data) - 1}/{len(data)}", **proof}, data[at:]
        return 200, None, proof, data
