"""Modules and the events between them (docs/plan-modules.md)."""

import contextlib
import http.client
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from harbor import accounts, config, livesettings, maint, module, page, perms
from harbor.app import after_checker, saved_emitter, wire_after, wire_saved
from harbor.config import Settings
from harbor.events import Events

# The order handlers run in on each event. A change here changes which module gets a download
# first, or whose answer wins: update docs/plan-modules.md ("Events") with it.
PRIORITIES = {
    "download.check_after": [(10, "games"), (20, "convert")],
    "download.saved": [(10, "games"), (20, "convert")],
}


def quiet():
    return contextlib.redirect_stdout(io.StringIO())


class EventsTests(unittest.TestCase):
    def test_priority_order_and_clash(self):
        ev, seen = Events(), []
        ev.on("x", 20, lambda: seen.append("b"), "b")
        ev.on("x", 10, lambda: seen.append("a"), "a")
        ev.notify("x")
        self.assertEqual(seen, ["a", "b"])
        with self.assertRaises(ValueError) as cm:
            ev.on("x", 10, lambda: None, "c")
        self.assertIn("a's", str(cm.exception))
        self.assertEqual(ev.priorities(), {"x": [(10, "a"), (20, "b")]})

    def test_notify_survives_a_failing_handler(self):
        ev, seen = Events(), []
        ev.on("x", 1, lambda: 1 / 0, "bad")
        ev.on("x", 2, lambda: seen.append("ran"), "good")
        with quiet() as out:
            ev.notify("x")
        self.assertEqual(seen, ["ran"])
        self.assertIn("bad failed on x", out.getvalue())

    def test_claim_stops_at_the_first_taker_or_failure(self):
        ev, seen = Events(), []
        ev.on("x", 1, lambda: seen.append(1) or False, "a")
        ev.on("x", 2, lambda: seen.append(2) or True, "b")
        ev.on("x", 3, lambda: seen.append(3) or True, "c")
        self.assertIs(ev.claim("x"), True)
        self.assertEqual(seen, [1, 2])
        self.assertIs(Events().claim("x"), False)
        bad = Events()
        bad.on("x", 1, mock.Mock(side_effect=OSError("disk full")), "a")
        later = mock.Mock(return_value=True)
        bad.on("x", 2, later, "b")
        with quiet():
            self.assertEqual(bad.claim("x"), "disk full")  # claimed: the next one never sees it
        later.assert_not_called()

    def test_collect_earlier_wins_and_errors_reach_the_caller(self):
        ev = Events()
        ev.on("x", 2, lambda: {"a": 2, "b": 2}, "late")
        ev.on("x", 1, lambda: {"a": 1}, "early")
        self.assertEqual(ev.collect("x"), {"a": 1, "b": 2})
        self.assertEqual(list(ev.collect("x")), ["a", "b"])
        ev.on("x", 3, mock.Mock(side_effect=ValueError("bad value")), "strict")
        with self.assertRaises(ValueError):
            ev.collect("x")


class QueueEventsTests(unittest.TestCase):
    def wired(self, games_lib=None):
        ev = Events()
        self.cq = mock.Mock()
        self.cq.add.return_value = ([mock.Mock(id=7)], [])
        wire_after(ev, lambda: games_lib)
        wire_saved(ev, self.cq, None, lambda: games_lib)
        return ev

    def test_priorities_are_pinned(self):
        self.assertEqual(self.wired().priorities(), PRIORITIES)

    def test_saved_failure_keeps_the_file_and_says_why(self):
        ev = self.wired()
        self.cq.add.side_effect = OSError("queue closed")
        kept = mock.Mock()
        ev.on("file.kept", 10, kept, "library")
        job = mock.Mock(after=after_checker(ev)({}), message="saved")
        with quiet():
            saved_emitter(ev)(job, Path("/dl/a.zip"))
        self.assertEqual(job.message, "saved; not handed on: queue closed")
        kept.assert_not_called()

    def test_unclaimed_download_is_kept(self):
        ev = self.wired()
        kept = mock.Mock()
        ev.on("file.kept", 10, kept, "library")
        job = mock.Mock(after=after_checker(ev)({"convert": False}), message="saved")
        saved_emitter(ev)(job, Path("/dl/a.zip"))
        kept.assert_called_once_with(Path("/dl/a.zip"))
        self.cq.add.assert_not_called()
        self.assertEqual(job.message, "saved")


# Where each step runs at shutdown. The order is a rule (AGENTS.md): nothing new is queued, the
# unfinished jobs are saved before a queue marks them cancelled, downloads stop before
# conversions, the library and Games close last.
STOPS = [
    (10, "convert"),  # watch folders
    (15, "debrid"),  # hands nothing more to the download queue
    (20, "core"),  # save unfinished jobs
    (25, "core"),  # no saves or history from here on
    (25, "core"),
    (40, "download"),
    (50, "convert"),  # the convert queue
    (70, "core"),  # history
    (80, "library"),
    (85, "video"),  # after both queues: a finished download may still be indexed
    (90, "games"),
]


class ModuleTests(unittest.TestCase):
    def test_builtin(self):
        mods = module.builtin()
        self.assertEqual(
            [m.name for m in mods], ["library", "convert", "download", "debrid", "games", "video"]
        )
        fields = set(Settings.__dataclass_fields__)
        for m in mods:
            with self.subTest(m.name):
                self.assertEqual(m.interface, module.INTERFACE)
                self.assertLessEqual(set(m.settings), fields & set(config.VARS))
                if m.setting:
                    self.assertIn(m.setting, m.settings)
                if m.name != "debrid":  # a section of the Downloads tab
                    self.assertIn(m.part, page.PARTS)
        self.assertEqual(perms.DIR_PERMS, {p for m in mods for p in m.dir_perms})

    def test_off(self):
        self.assertEqual(
            [m.name for m in module.loaded(Settings(games=False))], ["library", "convert", "download"]
        )
        self.assertEqual(
            module.off_after_keys(Settings(games=False)), {"games": "Games is off (HARBOR_GAMES)"}
        )
        self.assertEqual(module.off_after_keys(Settings()), {})
        check = after_checker(Events(), module.off_after_keys(Settings(games=False)))
        with self.assertRaises(ValueError) as cm:
            check({"games": {"root": 1}})
        self.assertIn("Games is off", str(cm.exception))

    def test_databases_on_or_off(self):
        files = maint.data_files(Settings(games=False, library_db="/x/lib.db", games_db="/x/games.db"))
        self.assertEqual(files["library"], Path("/x/lib.db"))
        self.assertEqual(files["games"], Path("/x/games.db"))  # off, but still backed up
        self.assertEqual(set(files), {"accounts", "history", "library", "games", "video", "saved jobs"})

    def test_stop_order(self):
        ran = []
        core = module.Core(Settings(), Events(), None)
        core.store = mock.Mock(save=lambda: ran.append((20, "core")))
        core.history = mock.Mock(close=lambda: ran.append((70, "core")))
        type(core.store).enabled = mock.PropertyMock(side_effect=lambda *_: ran.append((25, "core")))
        type(core.history).enabled = mock.PropertyMock(side_effect=lambda *_: ran.append((25, "core")))
        opened = []
        for m in module.builtin():
            stops = tuple((at, lambda c, s, at=at, n=m.name: ran.append((at, n))) for at, _ in m.stops)
            opened.append((module.Module(m.name, m.label, stops=stops), None))
        module.stop_all(core, opened, save=True)
        self.assertEqual(ran, STOPS)
        ran.clear()
        module.stop_all(core, opened, save=False)
        self.assertNotIn((20, "core"), ran)

    def test_open_failure_stops_what_opened(self):
        ran = []
        good = module.Module("a", "A", open=lambda c: "a-state", stops=((10, lambda c, s: ran.append(s)),))
        bad = module.Module("b", "B", open=mock.Mock(side_effect=module.StartError("harbor: no", "try this")))
        core = module.Core(Settings(), Events(), None)
        with self.assertRaises(module.StartError) as cm:
            module.open_all(core, (good, bad))
        self.assertEqual(cm.exception.lines, ("harbor: no", "try this"))
        self.assertEqual(ran, ["a-state"])

    def test_settings_rows(self):
        self.assertEqual(
            list(livesettings.EDITABLE),
            # The Settings tab's order: groups as in livesettings.GROUPS, then module order.
            [
                "quality",
                "method",
                "delete_original",
                "jobs",
                "threads",
                "download_dir",
                "auth_mode",
                "auth_name",
                "downloads",
                "retries",
                "download_rate",
                "download_hours",
                "download_fair",
                "min_free",
                "watch_dirs",
                "watch_poll",
                "session_days",
                "history_days",
                "audit_days",
                "library_scan",
                "games_local_saves",
                "video_scan",
                "video_streams",
                "video_guest_streams",
                "video_cache",
                "video_picture",
                "video_remote",
                "video_lookup",
            ],
        )
        self.assertEqual(list(livesettings.READ_ONLY), ["min_free_also", "watch_delete_original"])
        without = [m for m in module.builtin() if m.name not in ("convert", "library")]
        rows = livesettings.editable(without)
        self.assertNotIn("quality", rows)
        self.assertNotIn("library_scan", rows)
        self.assertIn("session_days", rows)  # the core's
        self.assertEqual(list(livesettings.read_only(without)), ["min_free_also"])
        for m in module.builtin():
            for name in m.editable:
                with self.subTest(name):
                    self.assertIn(name, m.settings)  # a module only offers its own settings

    def test_live_settings_reach_the_owning_module(self):
        calls = []
        acc = mock.Mock()
        acc.saved_settings.return_value = {}
        live = livesettings.LiveSettings(
            Settings(), acc, appliers={"download_rate": lambda n, v: calls.append((n, v))}
        )
        live.set("download_rate", "5M")
        self.assertEqual(calls, [("download_rate", 5 * 1024 * 1024)])
        live.set("session_days", "3")
        self.assertEqual(acc.session_seconds, 3 * 86400)

    def test_after_checks_in_order(self):
        checks = module.after_refusals()
        self.assertEqual(len(checks), 2)
        everything = {"convert", "delete_original", "games.manage"}
        self.assertEqual(checks[0]({"games": {"root": 1}}, everything), "")  # Games: allowed, stop
        self.assertIn("Games", checks[0]({"games": {"root": 1}}, set()))
        self.assertIsNone(checks[0]({}, set()))
        self.assertIn("convert", checks[1]({}, set()))
        self.assertIsNone(checks[1]({"convert": False}, set()))


class FirstLoadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.acc = accounts.Accounts(Path(self.tmp.name) / "harbor.db")

    def tearDown(self):
        self.acc.close()
        self.tmp.cleanup()

    def test_builtin_modules_are_already_seen(self):
        # The four from before modules were granted by migrations; Video (new in 0.4.0) grants on its
        # first load, to the default roles that read the library.
        self.assertEqual(
            self.acc.grant_new_modules(module.builtin()),
            [("Video", "Member", ["video.watch"]), ("Video", "Reader", ["video.watch"])],
        )
        self.assertEqual(self.acc.grant_new_modules(module.builtin()), [])

    def test_a_new_module_grants_once(self):
        new = module.Module(
            "extra", "Extra", grants={"Member": ("jobs.see_all",), "Admin": ("x",), "Gone": ("y",)}
        )
        self.assertEqual(self.acc.grant_new_modules((new,)), [("Extra", "Member", ["jobs.see_all"])])
        self.assertIn("jobs.see_all", self.acc.role("Member")["perms"])
        self.assertEqual(self.acc.grant_new_modules((new,)), [])  # never again, even if taken away
        (entry,) = self.acc.audit_log(action="module permissions given")["items"]
        self.assertEqual(
            (entry["actor"], entry["target"], entry["detail"]), ("harbor", "Member", "Extra: jobs.see_all")
        )

    def test_permissions_follow_the_loaded_modules(self):
        mods = [m for m in module.builtin() if m.name != "games"]
        names = [p for p, _ in accounts.permissions(mods)]
        self.assertNotIn("games.play", names)
        self.assertEqual(names, [p for p, _ in accounts.PERMISSIONS if not p.startswith("games.")])
        for m in module.builtin():
            for perms_ in m.grants.values():
                self.assertLessEqual(set(perms_), {p for p, _ in m.permissions}, m.name)


class ConvertOffTests(unittest.TestCase):
    def test_after_rules(self):
        s = Settings(convert=False)
        self.assertEqual(module.off_after_keys(s), {"convert": "Convert is off (HARBOR_CONVERT)"})
        check = after_checker(Events(), module.off_after_keys(s))
        self.assertEqual(check({"quality": 80, "method": 4, "delete_original": True}), {})  # always sent
        with self.assertRaises(ValueError) as cm:
            check({"convert": True})
        self.assertIn("Convert is off", str(cm.exception))
        checks = module.after_refusals(module.loaded(s))
        nobody = set()
        self.assertEqual([c({}, nobody) for c in checks], [None, None])  # nothing to convert: no refusal
        self.assertIn("convert", next(r for c in checks if (r := c({"convert": True}, nobody))))
        self.assertIn("Games", next(r for c in checks if (r := c({"games": {"root": 1}}, nobody))))


class LibraryOnlyTests(unittest.TestCase):
    """A harbor with only the Library (HARBOR_CONVERT, _DOWNLOAD and _GAMES off)."""

    def setUp(self):
        from cbzshelf.library import Library

        from harbor.app import serve_modules
        from harbor.modules import library
        from harbor.perms import JobOwners

        self.tmp = tempfile.TemporaryDirectory()
        self.lib = Library(Path(self.tmp.name) / "lib.db", Path(self.tmp.name) / "thumbs")
        core = module.Core(Settings(convert=False, download=False, games=False), Events(), JobOwners())
        core.modules = (library.MODULE,)
        core.states["library"] = self.lib
        self.server = serve_modules(0, core, [(library.MODULE, self.lib)])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.lib.close()
        self.tmp.cleanup()

    def req(self, method, path, body=None):
        port = self.server.server_address[1]
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        headers = {"Content-Type": "application/json", "Origin": f"http://127.0.0.1:{port}"} if body else {}
        conn.request(method, path, json.dumps(body) if body else None, headers)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, data

    def test_only_the_library_is_served(self):
        status, data = self.req("GET", "/api/state")
        self.assertEqual(status, 200)
        st = json.loads(data)
        for key in ("jobs", "downloads", "defaults", "games_can"):
            self.assertNotIn(key, st)
        self.assertIn("library_can", st)
        self.assertEqual(self.req("GET", "/library")[0], 200)
        self.assertEqual(self.req("GET", "/games")[0], 404)
        self.assertEqual(
            self.req("POST", "/api/download/add", {"urls": ["http://127.0.0.1:1/a.zip"]})[0], 404
        )
        self.assertEqual(self.req("POST", "/api/add", {"paths": ["/x.zip"]})[0], 404)
        self.assertEqual(self.req("GET", "/")[0], 200)  # the page, which hides the missing tabs
        self.assertEqual(st["harbor"]["modules"], ["library"])  # for the Chrome extension

    def test_permissions_shown_and_folder_picker(self):
        names = [p for p, _ in accounts.permissions((module.builtin()[0],))]
        self.assertNotIn("convert", names)
        self.assertNotIn("download.lanes", names)
        self.assertIn("library.manage", names)
        self.assertTrue(perms.may_browse_folders({"perms": ["library.manage"]}, {"library.manage"}))
        self.assertFalse(perms.may_browse_folders({"perms": ["convert"]}, {"library.manage"}))


class PackagingTests(unittest.TestCase):
    def test_every_package_is_in_the_wheel(self):
        """CI's wheel failed to start once because harbor.modules wasn't listed (0.3.0)."""
        import re  # not tomllib: Python 3.10 has none

        root = Path(__file__).resolve().parent.parent
        line = re.search(r"^packages = \[(.*)\]$", (root / "pyproject.toml").read_text(), re.M).group(1)
        listed = set(re.findall(r'"([^"]+)"', line))
        found = {".".join(p.parent.relative_to(root).parts) for p in (root / "harbor").rglob("__init__.py")}
        self.assertEqual(listed, found)


if __name__ == "__main__":
    unittest.main()
