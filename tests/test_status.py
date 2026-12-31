"""The Admin page's Status section: harbor/space.py, harbor/status.py and GET /api/admin/status.
Every path is a temp one (``moved_home``), so the real backups, databases and saved jobs are never read."""

import http.client
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from collections import namedtuple
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cbzshelf.library import Library
from rpgmshelf.library import Library as GamesLibrary
from test_permissions import PW, HttpBase

from harbor import maint, module, status
from harbor.accounts import ALL_PERMS
from harbor.config import XDG_DEFAULTS, Settings
from harbor.space import drives

Usage = namedtuple("Usage", "total used free")


def moved_home(test, folder: Path) -> None:
    """Every default path of harbor's under ``folder``, until the test ends."""
    env = {var: str(folder / default) for var, default in XDG_DEFAULTS.items()} | {"HOME": str(folder)}
    patch = mock.patch.dict(os.environ, env)
    patch.start()
    test.addCleanup(patch.stop)
    os.environ.pop("HARBOR_ENV_FILE", None)  # put back when the patch stops


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()  # a temp folder may be behind a link
        moved_home(self, self.dir)


class SpaceTests(Base):
    def test_folders_on_one_drive_are_one_row(self):
        a, b = self.dir / "a", self.dir / "b"
        a.mkdir()
        b.mkdir()
        found, unusable = drives([("Library", a), ("Downloads", b)])
        self.assertEqual(unusable, [])
        (drive,) = found
        self.assertEqual(
            drive["folders"], [{"label": "Library", "path": str(a)}, {"label": "Downloads", "path": str(b)}]
        )
        self.assertTrue(os.path.ismount(drive["mount"]))
        self.assertEqual(drive["total"], shutil.disk_usage(a).total)

    def test_two_drives(self):
        a, b = self.dir / "a", self.dir / "b"
        a.mkdir()
        b.mkdir()
        real = os.stat

        def stat(path, *args, **kw):
            st = real(path, *args, **kw)
            return SimpleNamespace(st_dev=999, st_mode=st.st_mode) if str(path) == str(b) else st

        with (
            mock.patch("os.stat", stat),
            mock.patch("harbor.space.os.path.ismount", lambda p: Path(p) in (b, Path("/"))),
            mock.patch("harbor.space.shutil.disk_usage", lambda p: Usage(100, 60, 40 if p == a else 7)),
        ):
            found, _ = drives([("x", a), ("y", b)])
        self.assertEqual([(d["mount"], d["free"]) for d in found], [("/", 40), (str(b), 7)])

    def test_a_folder_that_is_gone_is_named(self):
        gone, file = self.dir / "gone", self.dir / "file"
        file.write_text("x")
        found, unusable = drives([("Library", gone), ("Video", file)])
        self.assertEqual(found, [])
        self.assertEqual(
            [(u["path"], u["why"]) for u in unusable],
            [(str(gone), "isn't there"), (str(file), "isn't there")],
        )

    def test_a_drive_that_answers_with_an_error_is_named(self):
        with mock.patch("harbor.space.shutil.disk_usage", side_effect=OSError(5, "Input/output error")):
            found, unusable = drives([("Library", self.dir)])
        self.assertEqual((found, unusable[0]["why"]), ([], "Input/output error"))


class ReportTests(Base):
    def setUp(self):
        super().setUp()
        self.settings = Settings()  # every default path is under the moved XDG folders
        self.home = self.dir / XDG_DEFAULTS["XDG_DATA_HOME"] / "harbor"

    def report(self, extras=(), perms=ALL_PERMS):
        return status.Status(lambda: self.settings, extras).report(perms)

    def test_backups(self):
        folder = self.home / "backups"
        self.assertEqual(self.report()["backups"], {"folder": str(folder), "count": 0, "last": None})
        for name in ("20261119-021800", "20261231-235959", "notes", "20260101-000000.old"):
            (folder / name).mkdir(parents=True)
        (folder / "20270101-000000").write_text("a file, not a backup")
        got = self.report()["backups"]
        self.assertEqual(got["count"], 2)
        self.assertEqual(
            status.time.strftime("%Y%m%d-%H%M%S", status.time.localtime(got["last"])), "20261231-235959"
        )

    def test_a_real_backup_is_counted(self):
        maint.backup(self.settings)
        got = self.report()["backups"]
        self.assertEqual(got["count"], 1)
        self.assertLess(abs(status.time.time() - got["last"]), 60)

    def test_folder_names_that_are_not_a_time(self):
        (self.home / "backups" / "99999999-999999").mkdir(parents=True)
        self.assertEqual((self.report()["backups"]["count"], self.report()["backups"]["last"]), (1, None))

    def test_folders_are_the_ones_in_use(self):
        lib = GamesLibrary(self.home / "games.db")
        (self.dir / "Games").mkdir()
        lib.add_root(str(self.dir / "Games"))
        lib.close()
        self.settings.download_dir = str(self.dir / "in")
        self.settings.watch_dirs = f"{self.dir / 'w1'}; {self.dir / 'w2'}"
        got = [(label, str(p)) for label, p in status.folders(self.settings)]
        self.assertEqual(
            got,
            [
                ("Downloads", str(self.dir / "in")),
                ("Games", str(self.dir / "Games")),
                ("Watch folder", str(self.dir / "w1")),
                ("Watch folder", str(self.dir / "w2")),
                ("Harbor's data", str(self.home)),
            ],
        )
        self.settings.games = self.settings.download = self.settings.convert = False
        self.assertEqual([label for label, _ in status.folders(self.settings)], ["Harbor's data"])

    def test_versions_running_pinned_and_on_disk(self):
        with mock.patch("harbor.status._version_on_disk", return_value="99.0.0"):
            rows = {r["name"]: r for r in self.report()["versions"]}
        self.assertEqual(list(rows), ["harbor", *maint.PINNED])
        self.assertEqual(rows["harbor"]["pinned"], None)
        self.assertEqual(rows["dl-queue"]["running"], rows["dl-queue"]["pinned"])
        self.assertEqual(rows["dl-queue"]["disk"], "99.0.0")
        self.assertEqual(
            {r["disk"] for r in self.report()["versions"]} - {None}, {r["running"] for r in rows.values()}
        )

    def test_pins_are_the_ones_harbor_started_with(self):
        # After an update on disk, what is running still matches what it was started with.
        running = status.Status(lambda: self.settings)
        with mock.patch("harbor.maint._pins", return_value={"dl-queue": "99.0.0"}):
            text = "\n".join(c["text"] for c in running.report(ALL_PERMS)["checks"] if c["level"] == "fail")
        self.assertNotIn("99.0.0", text)

    def test_env_changed_since_the_start(self):
        env = self.dir / ".env"
        env.write_text("HARBOR_JOBS=1\n")
        self.settings.source = str(env)
        running = status.Status(lambda: self.settings)
        self.assertFalse(running.report(ALL_PERMS)["env_changed"])
        os.utime(env, (1, 1))
        self.assertTrue(running.report(ALL_PERMS)["env_changed"])
        env.unlink()
        self.assertTrue(running.report(ALL_PERMS)["env_changed"])

    def test_the_port_is_not_checked(self):
        # Harbor holds it itself, and the command's check would call harbor's own server.
        with mock.patch("harbor.maint._port_check", side_effect=AssertionError("asked")):
            self.assertTrue(self.report()["checks"])

    def test_third_party_modules_are_not_loaded_again(self):
        # load_extra empties settings.pending at start: a second call would put a module's settings
        # back to their defaults in the running harbor.
        extra = module.Module("notes", "Notes", version="1.2")
        self.settings.modules_extra = "notes_pkg"
        self.settings.extra["notes"] = {"colour": "red"}
        with (
            mock.patch.dict(module.ORIGINS, {"notes": "/x/notes.py"}),
            mock.patch("harbor.module.load_extra", side_effect=AssertionError("loaded again")),
        ):
            checks = self.report((extra,))["checks"]
        self.assertIn(
            {"level": "warn", "text": "third-party module notes 1.2 from /x/notes.py: runs with full access"},
            checks,
        )
        self.assertEqual(self.settings.extra["notes"], {"colour": "red"})

    def library(self, *roots: Path) -> Path:
        """A library database with these folders, as the running harbor has it: open, in WAL mode."""
        db = self.home / "library.db"
        lib = Library(db, self.dir / "thumbs")
        self.addCleanup(lib.close)
        for r in roots:
            r.mkdir(parents=True)
            lib.add_root(str(r))
        lib.wait_scan(30)
        return db

    def test_nothing_is_written(self):
        db = self.library(self.dir / "Comics")
        maint.backup(self.settings)

        def seen():
            with closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as c:
                version = c.execute("PRAGMA user_version").fetchone()[0]
            return version, db.read_bytes(), sorted(str(p) for p in self.dir.rglob("*"))

        before = seen()
        checks = [c["text"] for c in self.report()["checks"]]
        self.assertIn(f"library folder {(self.dir / 'Comics').resolve()}", checks)  # the database was read
        self.assertEqual(seen(), before)

    def test_a_folder_that_cannot_be_read_does_not_hide_the_rest(self):
        root = self.dir / "locked" / "Comics"
        self.library(root)
        real = os.stat

        def refuse(path, *a, **kw):
            if str(path) == str(root):
                raise PermissionError(13, "Permission denied")
            return real(path, *a, **kw)

        with mock.patch("os.stat", refuse):
            got = self.report()
        self.assertIn(
            {"level": "warn", "text": f"library folder {root} can't be read: Permission denied"},
            got["checks"],
        )
        self.assertEqual([(u["path"], u["why"]) for u in got["unusable"]], [(str(root), "Permission denied")])
        self.assertTrue(got["versions"])

    def test_folders_are_read_as_the_queues_read_them(self):
        (self.dir / "in").mkdir()
        self.settings.download_dir = f'"{self.dir / "in"}"'
        self.settings.watch_dirs = "~no-such-user-here/x"
        got = self.report()
        self.assertIn({"label": "Downloads", "path": str(self.dir / "in")}, got["drives"][0]["folders"])
        self.assertEqual([u["label"] for u in got["unusable"]], ["Watch folder"])

    def test_paths_only_for_those_who_manage_the_library(self):
        self.library(self.dir / "Comics")
        self.settings.download_dir = str(self.dir / "Comics")
        got = self.report(perms={"settings.manage"})
        self.assertIn({"label": "Library", "path": None}, got["drives"][0]["folders"])
        self.assertIn({"label": "Downloads", "path": str(self.dir / "Comics")}, got["drives"][0]["folders"])
        self.assertFalse([c for c in got["checks"] if "library folder" in c["text"]])
        got = self.report(perms={"settings.manage", "library.manage"})
        self.assertIn({"label": "Library", "path": str(self.dir / "Comics")}, got["drives"][0]["folders"])

    def test_a_drive_that_is_a_private_folder_is_not_named(self):
        root = self.dir / "Comics"
        self.library(root)
        found = [
            {"mount": str(root), "total": 2, "free": 1, "folders": [{"label": "Library", "path": str(root)}]}
        ]
        for perms, mount in (({"settings.manage"}, None), ({"library.manage"}, str(root))):
            with mock.patch("harbor.status.drives", return_value=(json.loads(json.dumps(found)), [])):
                self.assertEqual(self.report(perms=perms)["drives"][0]["mount"], mount)

    def test_a_link_to_itself_is_named(self):
        loop = self.dir / "loop"
        loop.symlink_to(loop)
        self.settings.download_dir = str(loop)
        (row,) = self.report()["unusable"]
        self.assertEqual((row["label"], row["path"]), ("Downloads", str(loop)))

    def test_the_start_folder_is_gone(self):
        self.addCleanup(os.chdir, os.getcwd())
        gone = self.dir / "gone"
        gone.mkdir()
        os.chdir(gone)
        running = status.Status(lambda: self.settings)
        gone.rmdir()
        self.assertTrue(running.report(ALL_PERMS)["checks"])

    def test_env_made_after_a_start_without_one(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.dir)
        running = status.Status(lambda: self.settings)
        self.assertFalse(running.report(ALL_PERMS)["env_changed"])
        (self.dir / ".env").write_text("HARBOR_JOBS=1\n")
        self.assertTrue(running.report(ALL_PERMS)["env_changed"])


class StatusHttpTests(HttpBase):
    SITE_KEYS = True

    def setUp(self):
        self.moved = tempfile.TemporaryDirectory()
        self.addCleanup(self.moved.cleanup)
        moved_home(self, Path(self.moved.name))
        super().setUp()
        for name, file in (("accounts_db", "h.db"), ("library_db", "lib.db")):
            setattr(self.settings, name, str(self.dir / file))

    def test_only_with_settings_manage(self):
        self.assertEqual(self.req("Mo", "GET", "/api/admin/status")[0], 403)
        self.assertEqual(self.req("Rea", "GET", "/api/admin/status")[0], 403)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/admin/status")
        self.assertEqual(conn.getresponse().status, 401)
        conn.close()
        code, got = self.req("Ann", "GET", "/api/admin/status")
        self.assertEqual(code, 200, got)
        self.assertEqual(
            set(got), {"at", "checks", "env_changed", "drives", "unusable", "min_free", "backups", "versions"}
        )
        self.assertLessEqual({c["level"] for c in got["checks"]}, {"ok", "warn", "fail"})
        self.assertIn(f"library folder {(self.dir / 'Comics').resolve()}", [c["text"] for c in got["checks"]])

    def test_never_on_a_poll(self):
        with mock.patch("harbor.status.doctor", side_effect=AssertionError("asked")):
            code, st = self.req("Ann", "GET", "/api/state")
        self.assertEqual(code, 200)
        self.assertFalse([k for k in st if "status" in k])

    def test_no_secret_in_the_answer(self):
        self.settings.api_key = "env-key-secret"
        self.settings.video, self.settings.video_lookup = True, "both"
        self.settings.video_tmdb_key = "tmdb-secret"
        _, sid = self.acc.login("Ann", PW)
        ann = next(u for u in self.acc.users() if u["name"] == "Ann")
        self.site_keys.set(
            ann["id"], {"label": "x", "host": "api.example.com", "mode": "bearer", "secret": "site-secret"}
        )
        text = json.dumps(self.req("Ann", "GET", "/api/admin/status")[1])
        for secret in ("env-key-secret", "tmdb-secret", "site-secret", sid, PW):
            self.assertNotIn(secret, text)

    def test_a_restart_setting_is_reported_as_running(self):
        # Saved now, used from the next start: the checks are about the harbor that is running.
        code, got = self.req(
            "Ann", "POST", "/api/admin/setting-set", {"name": "watch_dirs", "value": "/nowhere/new"}
        )
        self.assertEqual(code, 200, got)
        got = self.req("Ann", "GET", "/api/admin/status")[1]
        self.assertNotIn("/nowhere/new", json.dumps(got))
        self.assertEqual(self.settings.watch_dirs, "/nowhere/new")  # what the Settings section shows


if __name__ == "__main__":
    unittest.main()
