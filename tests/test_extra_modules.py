"""Third-party modules from HARBOR_MODULES_EXTRA (docs/plan-modules.md, phase 3)."""

import contextlib
import http.client
import importlib
import io
import json
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path

from harbor import accounts, maint, module
from harbor.config import ConfigError, Settings, load_settings
from harbor.events import Events

NOTES = """
from pathlib import Path
from harbor.module import Module

class API:
    def state(self):
        return {"notes_count": 0}

    def post(self, action, body):
        return 200, {"ok": True, "action": action}

MODULE = Module(
    "notes",
    "Notes",
    version="1.2",
    permissions=(("notes.read", "Read notes"), ("notes.write", "Write notes")),
    grants={"Member": ("notes.read",)},
    tab="/notes",
    tab_perm="notes.read",
    options={"limit": (lambda v, var: int(v), 10)},
    databases=lambda s: {"notes": Path("/x/notes.db")},
    apis=lambda core, st: {"/api/notes/": API()},
    pages=lambda: {"/notes": b"<!doctype html><title>Notes</title>"},
)
"""


class ExtraBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pkg = self.dir / "pkgs"
        self.pkg.mkdir()
        sys.path.insert(0, str(self.pkg))
        self.addCleanup(sys.path.remove, str(self.pkg))
        self.addCleanup(self.forget)
        self.write("harbor_notes", NOTES)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        (self.pkg / f"{name}.py").write_text(textwrap.dedent(text))
        importlib.invalidate_caches()  # files written within a second of each other

    def forget(self):
        for name in [n for n in sys.modules if n.startswith("harbor_")]:
            del sys.modules[name]
        accounts.register_modules(())

    def settings(self, env: str, environ=None) -> Settings:
        path = self.dir / ".env"
        path.write_text(env)
        return load_settings({}, str(path), environ or {})


class LoadTests(ExtraBase):
    def test_loads_only_what_is_listed(self):
        s = self.settings("HARBOR_MODULES_EXTRA=harbor_notes\nHARBOR_NOTES_LIMIT=25\n")
        (m,) = module.load_extra(s)
        self.assertEqual((m.name, m.version), ("notes", "1.2"))
        self.assertEqual(s.extra["notes"], {"limit": 25})
        self.assertTrue(module.ORIGINS["notes"].endswith("harbor_notes.py"))
        self.assertEqual(module.load_extra(self.settings("HARBOR_PORT=9000\n")), ())  # nothing listed

    def test_default_option_and_attr(self):
        self.write("harbor_two", "from harbor_notes import MODULE as M2\n")
        s = self.settings("HARBOR_MODULES_EXTRA=harbor_two:M2\n")
        self.assertEqual([m.name for m in module.load_extra(s)], ["notes"])
        self.assertEqual(s.extra["notes"], {"limit": 10})

    def test_unknown_settings_still_stop(self):
        with self.assertRaises(ConfigError) as cm:  # not listed: refused at once, as before
            self.settings("HARBOR_NOTES_LIMIT=5\n")
        self.assertIn("HARBOR_NOTES_LIMIT", str(cm.exception))
        s = self.settings("HARBOR_MODULES_EXTRA=harbor_notes\nHARBOR_NOTES_LIMT=5\n")
        with self.assertRaises(ConfigError) as cm:  # listed, but no module took the misspelled one
            module.load_extra(s)
        self.assertIn("HARBOR_NOTES_LIMT", str(cm.exception))
        s = self.settings("HARBOR_MODULES_EXTRA=harbor_notes\n", {"HARBOR_SOMETHING": "1"})
        module.load_extra(s)  # the environment's unknown names are ignored, as before
        with self.assertRaises(ConfigError):
            self.settings("HARBOR_MODULES_EXTRA=harbor notes\n")  # not a module path

    def test_refusals(self):
        cases = {
            "interface": ("MODULE = Module('a', 'A', interface=99)", "module interface 99"),
            "taken": ("MODULE = Module('library', 'L')", "taken"),
            "core path": ("MODULE = Module('admin', 'A')", "taken"),
            "the page's own tab": ("MODULE = Module('home', 'H')", "taken"),
            "name": ("MODULE = Module('Bad-Name', 'B')", "lowercase"),
            "perms": ("MODULE = Module('a', 'A', permissions=(('convert', 'x'),))", "must start with 'a.'"),
            "grants": ("MODULE = Module('a', 'A', grants={'Member': ('users.manage',)})", "own permissions"),
            "part": ("MODULE = Module('a', 'A', part='convert')", "part to harbor's page"),
            "settings": ("MODULE = Module('a', 'A', setting='convert')", "options"),
            "tab": ("MODULE = Module('a', 'A', tab='/admin')", "under /a"),
            "admin": ("MODULE = Module('a', 'A', admin=lambda c, s: None)", "Admin page"),
            "not a module": ("MODULE = object()", "not a harbor Module"),
            "import": ("import does_not_exist_anywhere\nMODULE = None", "can't import"),
        }
        for n, (code, words) in enumerate(cases.values()):
            name = f"harbor_bad{n}"
            self.write(name, "from harbor.module import Module\n" + code + "\n")
            with self.subTest(words), self.assertRaises(ConfigError) as cm:
                module.load_extra(self.settings(f"HARBOR_MODULES_EXTRA={name}\n"))
            self.assertIn(words, str(cm.exception))
        self.write(
            "harbor_db",
            "from harbor.module import Module\n"
            "MODULE = Module('a', 'A', databases=lambda s: {'accounts': 1})\n",
        )
        with self.assertRaises(ConfigError) as cm:  # would replace harbor's own file in backup
            module.load_extra(self.settings("HARBOR_MODULES_EXTRA=harbor_db\n"))
        self.assertIn("database labels", str(cm.exception))
        self.write("harbor_twice", "from harbor_notes import MODULE\n")
        with self.assertRaises(ConfigError) as cm:
            module.load_extra(self.settings("HARBOR_MODULES_EXTRA=harbor_notes,harbor_twice\n"))
        self.assertIn("taken", str(cm.exception))

    def test_permissions_and_data(self):
        s = self.settings("HARBOR_MODULES_EXTRA=harbor_notes\n")
        extras = module.load_extra(s)
        accounts.register_modules(extras)
        self.assertIn("notes.read", accounts.ALL_PERMS)
        self.assertEqual([p for p, _ in accounts.PERMISSIONS][-2:], ["notes.read", "notes.write"])
        self.assertEqual(maint.data_files(s, extras)["notes"], Path("/x/notes.db"))
        acc = accounts.Accounts(self.dir / "harbor.db")
        try:
            self.assertEqual(acc.grant_new_modules(extras), [("Notes", "Member", ["notes.read"])])
            accounts.register_modules(())  # taken off the allow list: the role keeps it
            member = acc.role("Member")
            self.assertIn("notes.read", member["perms"])
            kept = [p for p in member["perms"] if p not in accounts.ALL_PERMS]
            result = acc.update_role(member["id"], perms=["download", *kept], keep=kept)
            self.assertEqual(result["perms"], ["download", "notes.read"])
            with self.assertRaises(ValueError):
                accounts.clean_perms(["notes.read"])  # unknown and not kept: refused
        finally:
            acc.close()


class ServeTests(ExtraBase):
    def serve(self, extra):
        from harbor.app import serve_modules
        from harbor.perms import JobOwners

        core = module.Core(
            Settings(convert=False, download=False, library=False, games=False), Events(), JobOwners()
        )
        core.modules = (extra,)
        server = serve_modules(0, core, [(extra, None)])
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_address[1]

    def get(self, port, path):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", path)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, data

    def test_serves_its_page_api_and_tab(self):
        (m,) = module.load_extra(self.settings("HARBOR_MODULES_EXTRA=harbor_notes\n"))
        port = self.serve(m)
        self.assertEqual(self.get(port, "/notes")[0], 200)
        st = json.loads(self.get(port, "/api/state")[1])
        self.assertEqual(st["notes_count"], 0)
        self.assertEqual(st["harbor"]["modules"], ["notes"])
        self.assertEqual(
            st["harbor"]["tabs"],
            [{"name": "notes", "label": "Notes", "page": "/notes", "perm": "notes.read"}],
        )

    def test_serves_only_under_its_name(self):
        for apis, pages in (
            ({"/api/": object()}, {}),
            ({}, {"/login": b""}),
            ({"/api/notesx/": object()}, {}),
        ):
            m = module.Module("notes", "Notes", apis=lambda c, s, a=apis: a, pages=lambda p=pages: p)
            with self.subTest(apis=list(apis), pages=list(pages)), self.assertRaises(ConfigError):
                self.serve(m)

    def test_guests_get_none_of_its_state(self):
        from harbor.app import serve_modules
        from harbor.perms import JobOwners

        (m,) = module.load_extra(self.settings("HARBOR_MODULES_EXTRA=harbor_notes\n"))
        accounts.register_modules((m,))
        acc = accounts.Accounts(self.dir / "harbor.db")
        self.addCleanup(acc.close)
        acc.add("ann", "secret-pass-123", role=accounts.ADMIN_ROLE)
        core = module.Core(
            Settings(convert=False, download=False, library=False, games=False), Events(), JobOwners(), acc
        )
        core.modules = (m,)
        server = serve_modules(0, core, [(m, None)])
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]
        guest = json.loads(self.get(port, "/api/state")[1])
        self.assertNotIn("notes_count", guest)
        self.assertEqual(self.get(port, "/notes")[0], 303)  # pages need a signed-in user (sent to sign in)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        body = json.dumps({"name": "ann", "password": "secret-pass-123"})
        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"}
        conn.request("POST", "/api/account/login", body, headers)
        resp = conn.getresponse()
        resp.read()
        cookie = resp.getheader("Set-Cookie").split(";")[0]
        conn.request("GET", "/api/state", headers={"Cookie": cookie})
        signed_in = json.loads(conn.getresponse().read())
        conn.close()
        self.assertEqual(signed_in["notes_count"], 0)


class LifecycleTests(ExtraBase):
    def test_open_failure_is_a_clean_stop(self):
        stopped = []
        first = module.Module("a", "A", open=lambda c: "a", stops=((10, lambda c, s: stopped.append(s)),))

        def clash(core):
            core.events.on("download.saved", 10, lambda job, path: False, "b")  # Games' priority

        core = module.Core(Settings(), Events(), None)
        core.events.on("download.saved", 10, lambda job, path: False, "games")
        with self.assertRaises(module.StartError) as cm:
            module.open_all(core, (first, module.Module("b", "B", open=clash)))
        self.assertIn("module 'b' failed to open", str(cm.exception))
        self.assertEqual(stopped, ["a"])

    def test_a_failing_third_party_stop_doesnt_stop_shutdown(self):
        ran = []
        bad = module.Module("b", "B", stops=((15, lambda c, s: 1 / 0),))
        core = module.Core(Settings(), Events(), None)
        core.history = type("H", (), {"close": lambda self: ran.append("history"), "enabled": True})()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            module.stop_all(core, [(bad, None)], save=False)
        self.assertEqual(ran, ["history"])
        self.assertIn("module 'b' failed to stop", out.getvalue())


if __name__ == "__main__":
    unittest.main()
