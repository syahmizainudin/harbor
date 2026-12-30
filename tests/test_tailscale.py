"""Signing in through Tailscale (docs/plan-signin.md, phase 2), behind a stand-in for
``tailscale serve`` (``fake_serve``). No tailnet and no real login is used."""

import http.client
import json
import unittest
from typing import ClassVar

from fake_serve import HOST, FakeServe
from test_debrid import DebridBase

from harbor import accounts as A
from harbor.config import Settings, check_reach
from harbor.tailscale import clean_login, identity

LOGIN = "alice@example.com"
GOOD = {"X-Forwarded-Host": HOST, "X-Forwarded-Proto": "https", "Tailscale-User-Login": LOGIN}


class IdentityTests(unittest.TestCase):
    def test_only_as_serve_sends_it(self):
        self.assertEqual(identity(GOOD), LOGIN)
        self.assertEqual(identity({**GOOD, "Tailscale-User-Login": "Alice@Example.com"}), LOGIN)
        self.assertEqual(identity({**GOOD, "X-Forwarded-Host": HOST + ":8443"}), LOGIN)
        q = "=?utf-8?q?j=C3=BCrgen@example.com?="
        self.assertEqual(identity({**GOOD, "Tailscale-User-Login": q}), "jürgen@example.com")
        for changed in (
            {"X-Forwarded-Host": "harbor.lan"},
            {"X-Forwarded-Host": "x.ts.net.evil.example"},
            {"X-Forwarded-Host": ""},
            {"X-Forwarded-Proto": "http"},
            {"Tailscale-Funnel-Request": "?1"},
            {"tailscale-funnel-request": ""},
            {"Tailscale-User-Login": ""},
            {"Tailscale-User-Login": "a b"},
            {"Tailscale-User-Login": "=?nope?q?x?="},
            {"Tailscale-User-Login": "x" * 300},
        ):
            self.assertEqual(identity({**GOOD, **changed}), "", changed)
        self.assertEqual(identity({"Tailscale-User-Login": LOGIN}), "")  # sent straight to harbor

    def test_two_logins_are_none(self):
        from email.message import Message

        m = Message()
        for k, v in GOOD.items():
            m[k] = v
        self.assertEqual(identity(m), LOGIN)
        m["tailscale-user-login"] = "bob@example.com"
        self.assertEqual(identity(m), "")

    def test_clean_login(self):
        self.assertEqual(clean_login(" Bob@GitHub "), "bob@github")
        for bad in ("a b", "a\x00b", "a\nb", "x" * 255):
            with self.assertRaises(ValueError):
                clean_login(bad)


class ReachTests(unittest.TestCase):
    OK: ClassVar = {
        "tailscale_signin": True,
        "trust_proxy": True,
        "allowed_hosts": HOST,
        "secure_cookie": True,
    }

    def test_rules(self):
        self.assertEqual(check_reach(Settings(**self.OK)), [])
        for changed, says in (
            ({"host": "0.0.0.0"}, "HARBOR_TAILSCALE_SIGNIN needs HARBOR_HOST=127.0.0.1"),
            ({"trust_proxy": False}, "HARBOR_TAILSCALE_SIGNIN needs HARBOR_TRUST_PROXY=true"),
            ({"accounts": False}, "HARBOR_TAILSCALE_SIGNIN needs HARBOR_ACCOUNTS=true"),
            ({"allowed_hosts": "harbor.lan"}, "Tailscale name in HARBOR_ALLOWED_HOSTS"),
            ({"secure_cookie": False}, "HARBOR_SECURE_COOKIE=true"),
        ):
            with self.subTest(changed):
                self.assertIn(says, " ".join(check_reach(Settings(**{**self.OK, **changed}))))
        self.assertFalse(Settings().tailscale_signin)


class ServeBase(DebridBase):
    ON = True

    def open(self, **settings):
        super().open(
            tailscale_signin=self.ON, trust_proxy=True, allowed_hosts=HOST, secure_cookie=True, **settings
        )
        self.ts = FakeServe(self.port)

    def close(self):
        self.ts.close()
        super().close()

    def via(self, method, path, body=None, port=None, **headers):
        h = {"Host": HOST, **headers}
        if body is not None:
            h = {"Content-Type": "application/json", "Origin": f"https://{HOST}", **h}
        conn = http.client.HTTPConnection("127.0.0.1", port or self.ts.port, timeout=10)
        conn.request(method, path, None if body is None else json.dumps(body), h)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw

    def who(self, **headers):
        a = self.via("GET", "/api/state", **headers)[1]["account"]
        return a and a["name"]

    def link(self, name, login, by="Ann"):
        return self.req(
            by, "POST", "/api/admin/user-tailscale", {"id": self.acc.get(name)["id"], "login": login}
        )


class TailscaleHttpTests(ServeBase):
    def test_linked_login_signs_in(self):
        self.ts.login = LOGIN
        self.assertIsNone(self.who())
        self.assertEqual(self.via("GET", "/api/account/status")[1]["unlinked"], LOGIN)
        self.assertEqual(self.link("Mo", "Alice@Example.com")[1]["tailscale"], LOGIN)
        self.assertEqual(self.who(), "Mo")
        st = self.via("GET", "/api/state")[1]
        self.assertEqual((st["account"]["tailscale"], st["account"]["browser"]), (LOGIN, True))
        self.assertNotIn("admin_users", st)  # Mo's own permissions, nothing more
        self.assertNotIn("unlinked", self.via("GET", "/api/account/status")[1])
        self.assertEqual(self.via("POST", "/api/account/prefs", {"changes": {"quality": 77}})[0], 200)
        self.assertEqual(self.via("GET", "/api/account/sessions"), (200, []))
        self.assertEqual(self.via("POST", "/api/account/logout", {})[0], 400)
        self.assertEqual(self.link("Mo", "")[0], 200)
        self.assertIsNone(self.who())  # at once

    def test_disabled_or_removed_is_out_at_once(self):
        self.ts.login = LOGIN
        self.link("Mo", LOGIN)
        self.assertEqual(self.who(), "Mo")
        self.acc.set_disabled("Mo", True)
        self.assertIsNone(self.who())
        self.acc.set_disabled("Mo", False)
        self.assertEqual(self.who(), "Mo")
        self.acc.remove("Mo")
        self.assertIsNone(self.who())

    def test_forged_headers(self):
        self.link("Ann", LOGIN)
        forged = {"Tailscale-User-Login": LOGIN, "tailscale_user_login": LOGIN}
        self.assertIsNone(self.who(**forged))  # a tagged device: Serve strips them and adds none
        self.ts.login = "eve@example.com"
        self.assertIsNone(self.who(**forged))
        self.ts.login, self.ts.funnel = LOGIN, True
        self.assertIsNone(self.who(**forged))
        st = self.via("GET", "/api/state", port=self.port, Host=f"127.0.0.1:{self.port}", **forged)[1]
        self.assertIsNone(st["account"])  # straight to harbor, without Serve's forwarding

    def test_another_site_cant_post_with_your_identity(self):
        self.ts.login = LOGIN
        self.link("Ann", LOGIN)
        body = {"changes": {"quality": 50}}
        self.assertEqual(self.via("POST", "/api/account/prefs", body, Origin="https://evil.example")[0], 403)
        self.assertEqual(
            self.via("POST", "/api/account/prefs", body, **{"Content-Type": "text/plain"})[0], 415
        )
        self.assertEqual(self.via("GET", "/api/state", Host="evil.example")[0], 403)
        self.assertEqual(self.via("OPTIONS", "/api/state")[0], 501)  # no CORS preflight ever passes

    def test_password_and_tokens_come_first(self):
        self.ts.login = LOGIN
        self.link("Ann", LOGIN)
        _, sid = self.acc.login("Mo", "correct horse")
        self.assertEqual(self.who(Cookie=f"harbor_session={sid}"), "Mo")
        self.assertEqual(self.via("GET", "/api/debrid/files?id=1", **{A.TOKEN_HEADER: "bad"})[0], 401)

    def test_change_password_needs_the_old_one(self):
        self.ts.login = LOGIN
        self.link("Mo", LOGIN)
        self.assertEqual(
            self.via("POST", "/api/account/password", {"current": "x", "new": "longer-pass"})[0], 400
        )
        ok = {"current": "correct horse", "new": "longer-pass"}
        self.assertEqual(self.via("POST", "/api/account/password", ok)[0], 200)
        self.acc.login("Mo", "longer-pass")

    def test_who_may_link(self):
        self.assertEqual(self.link("Ann", LOGIN, by="Mo")[0], 403)
        role = self.acc.add_role("Helper", ["users.manage", "library.read"])
        self.acc.add("Hal", "correct horse", role=role["id"])
        self.assertEqual(self.link("Ann", LOGIN, by="Hal")[0], 403)  # that would make Hal an admin
        self.assertEqual(self.link("Mo", LOGIN, by="Hal")[0], 403)
        self.assertEqual(self.link("Ann", LOGIN)[0], 200)
        status, d = self.link("Mo", LOGIN.upper())
        self.assertEqual((status, d["error"]), (400, f"{LOGIN} is already linked to another account"))
        self.assertEqual(self.link("Mo", "not a login")[0], 400)
        ids = {u["name"]: str(u["id"]) for u in self.acc.users()}
        self.assertEqual(self.req("Ann", "GET", "/api/state")[1]["admin_tailscale"][ids["Ann"]], LOGIN)

    def test_audited_once(self):
        self.ts.login = LOGIN
        self.link("Mo", LOGIN)
        for _ in range(3):
            self.who()
        log = [(x["action"], x["target"], x["detail"]) for x in self.acc.audit_log(50)["items"]]
        self.assertEqual(log.count(("sign-in", "Mo", f"through Tailscale as {LOGIN}")), 1)
        self.assertIn(("Tailscale login changed", "Mo", f"(none) → {LOGIN}"), log)


class OffTests(ServeBase):
    """With the setting off, the header means nothing, linked or not."""

    ON = False

    def test_off(self):
        self.ts.login = LOGIN
        self.acc.set_tailscale(self.acc.get("Ann")["id"], LOGIN)
        self.assertIsNone(self.who())
        self.assertNotIn("unlinked", self.via("GET", "/api/account/status")[1])
        self.assertNotIn("admin_tailscale", self.req("Ann", "GET", "/api/state")[1])


if __name__ == "__main__":
    unittest.main()
