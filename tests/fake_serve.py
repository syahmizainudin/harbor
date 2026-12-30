"""A stand-in for ``tailscale serve``, written from ``addProxyForwardedHeaders`` and
``addTailscaleIdentityHeaders`` in Tailscale's ``ipn/ipnlocal/serve.go`` (read 2026-12-30): the Host
passes unchanged, the X-Forwarded headers are overwritten, and identity headers a client sends are
removed, in any case and with ``_`` for ``-``. Not the real thing: no tailnet was involved."""

import http.client
import threading
from email.header import Header
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "my-pc.tail1234.ts.net"
OURS = {
    "tailscale-user-login",
    "tailscale-user-name",
    "tailscale-user-profile-pic",
    "tailscale-funnel-request",
    "tailscale-headers-info",
    "x-forwarded-host",
    "x-forwarded-proto",
    "x-forwarded-for",
}


class FakeServe:
    """``login``: who the visitor is ("" for a tagged device). ``funnel``: a public visitor."""

    def __init__(self, backend: int, port: int = 0, ssl_context=None):
        self.login, self.funnel = "", False
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _pass(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                conn = http.client.HTTPConnection("127.0.0.1", backend, timeout=30)
                conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
                for k, v in self.headers.items():
                    if k.lower().replace("_", "-") not in OURS and k.lower() != "connection":
                        conn.putheader(k, v)
                conn.putheader("X-Forwarded-Host", self.headers.get("Host", ""))
                conn.putheader("X-Forwarded-Proto", "https")
                conn.putheader("X-Forwarded-For", "100.101.102.103")
                if outer.funnel:
                    conn.putheader("Tailscale-Funnel-Request", "?1")
                elif outer.login:
                    q = outer.login if outer.login.isascii() else Header(outer.login, "utf-8").encode()
                    conn.putheader("Tailscale-User-Login", q)
                    conn.putheader("Tailscale-User-Name", "Someone")
                conn.endheaders(body)
                r = conn.getresponse()
                data = r.read()
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in ("content-length", "connection", "date", "server"):
                        self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                conn.close()

            do_GET = do_POST = _pass

        self.server = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.server.daemon_threads = True
        if ssl_context:
            self.server.socket = ssl_context.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
