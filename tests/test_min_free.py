"""Tests for the disk space guard (``HARBOR_MIN_FREE``): the settings, what each person is told, and
held downloads across a restart. Holding itself is dl-queue's, and tested there."""

import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import test_limits_watch
import test_state
from test_permissions import PW, HttpBase

from dlqueue import space
from harbor import space as harbor_space
from harbor.config import ConfigError, Settings, also_list, load_settings
from harbor.maint import _module_settings
from harbor.status import folders

GB = 1024**3


class SettingTests(unittest.TestCase):
    def test_sizes(self):
        for text, size in (
            ("5G", 5 * GB),
            ("500M", 500 * 1024**2),
            ("1.5 GB", 3 * GB // 2),
            ("0", 0),
            ("0G", 0),
        ):
            self.assertEqual(load_settings({}, None, {"HARBOR_MIN_FREE": text}).min_free, size, text)
        # "5" would be five bytes: on, and never holding anything back.
        for bad in ("5", "500K", "5G/s", "lots", "-5G"):
            with (
                self.subTest(bad=bad),
                self.assertRaisesRegex(ConfigError, "HARBOR_MIN_FREE .*: give the size"),
            ):
                load_settings({}, None, {"HARBOR_MIN_FREE": bad})
        self.assertEqual(Settings().min_free, 0)

    def test_doctor(self):
        with tempfile.TemporaryDirectory() as here:
            gone = str(Path(here) / "gone")

            def said(**kw):
                return [
                    (level, text)
                    for level, text in _module_settings(Settings(**kw))
                    if "MIN_FREE" in text or "wait" in text
                ]

            self.assertEqual(said(), [])
            self.assertEqual(
                said(min_free=5 * GB), [("ok", "downloads wait while a drive has less than 5 GB free")]
            )
            self.assertEqual(
                said(min_free_also=here),
                [
                    (
                        "warn",
                        "HARBOR_MIN_FREE_ALSO does nothing until a limit is set "
                        "(HARBOR_MIN_FREE, or the Settings tab)",
                    )
                ],
            )
            self.assertEqual([level for level, _ in said(min_free_also=gone)], ["warn", "warn"])
            self.assertIn("less than 1000 GB free", said(min_free=1000 * GB)[0][1])
            got = said(min_free=5 * GB, min_free_also=f"{here}; {gone}")
            self.assertEqual([level for level, _ in got], ["ok", "warn"])
            self.assertIn(gone, got[1][1])
            self.assertEqual(said(min_free=5 * GB, download=False), [])
            s = Settings(min_free_also=f"{here}; {gone}")
            self.assertEqual(also_list(s), [here, gone])
            self.assertEqual(
                [str(p) for label, p in folders(s) if label == "Kept free too"],
                [str(Path(here).resolve()), gone],
            )

    def test_a_folder_that_does_not_answer_does_not_hold_up_the_start(self):
        dead = threading.Event()
        self.addCleanup(dead.set)
        real = harbor_space.given

        def given(raw):  # a dead network share hangs as soon as its path is resolved
            if raw == "/dead":
                dead.wait(30)
            return real(raw)

        with tempfile.TemporaryDirectory() as here, mock.patch.object(harbor_space, "given", given):
            began = time.monotonic()
            got = harbor_space.there([here, "/dead", here + "/gone"], wait=0.3)
            self.assertLess(time.monotonic() - began, 2)
            at = Path(here).resolve()
            self.assertEqual(got, [(at, True), (Path("/dead"), None), (at / "gone", False)])


class StateTests(HttpBase):
    """Ann is an admin, Mo a Member. Their downloads wait for a made-up drive."""

    def setUp(self):
        super().setUp()
        self.free = 2 * GB
        for patch in (
            mock.patch.object(space, "look", lambda folder: space.Drive(1, "/mnt/d", self.free)),
            mock.patch.object(space, "CHECK_EVERY", 0.1),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def low(self, who):
        return self.req(who, "GET", "/api/state")[1]["download_low_space"]

    def add(self, who, name):
        body = {"urls": [f"{self.files_url()}/files/{name}"], "dest": str(self.dir)}
        self.assertEqual(self.req(who, "POST", "/api/download/add", body)[0], 200)

    def files_url(self):
        from helpers import FileServer

        if not hasattr(self, "server_"):
            self.server_ = FileServer()
            self.addCleanup(self.server_.close)
        return self.server_.base

    def wait_for(self, check):
        deadline = time.monotonic() + 10
        while not check():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.02)

    def test_the_setting_applies_now_and_everyone_is_told_their_own(self):
        self.assertIsNone(self.low("Ann"))
        code, got = self.req("Ann", "POST", "/api/admin/setting-set", {"name": "min_free", "value": "5G"})
        self.assertEqual((code, self.dq.min_free), (200, 5 * GB), got)
        self.assertEqual(
            self.req("Ann", "POST", "/api/admin/setting-set", {"name": "min_free", "value": "5"})[0], 400
        )
        self.assertEqual(
            self.req("Ann", "POST", "/api/admin/setting-set", {"name": "min_free_also", "value": "/"})[0], 400
        )
        self.add("Ann", "a.bin")
        self.add("Ann", "b.bin")
        self.wait_for(lambda: len(self.dq.low_space()) == 2)
        drive = {"mount": "/mnt/d", "free": 2 * GB, "own": True}
        self.assertEqual(self.low("Ann"), {"limit": 5 * GB, "held": 2, "drives": [drive]})
        self.assertEqual(self.low("Mo"), {"limit": 5 * GB, "held": 0, "drives": []})  # not theirs
        self.add("Mo", "c.bin")
        self.wait_for(lambda: self.low("Mo")["held"] == 1)
        self.assertEqual(
            self.low("Mo")["drives"], []
        )  # their row says it waits; the drive is not theirs to fix
        text = json.dumps(self.req("Mo", "GET", "/api/state")[1])
        self.assertNotIn("/mnt/d", text)
        self.assertEqual(
            self.req("Ann", "POST", "/api/admin/setting-set", {"name": "min_free", "value": "0"})[0], 200
        )
        self.wait_for(lambda: {j.state for j in self.dq.jobs()} == {"done"})
        self.assertIsNone(self.low("Ann"))

    def test_guests_are_told_nothing(self):
        self.dq.set_min_free(5 * GB)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/api/state")
        self.assertNotIn("download_low_space", json.loads(conn.getresponse().read()))
        conn.close()

    def test_a_drive_of_downloads_you_cannot_see_is_not_named(self):
        role = self.acc.add_role("Settings", ["settings.manage"])
        self.acc.add("Sam", PW, role=role["id"])
        self.dq.set_min_free(5 * GB)
        self.add("Ann", "a.bin")
        self.wait_for(lambda: self.low("Ann")["held"] == 1)
        self.assertEqual(
            self.low("Sam"),
            {"limit": 5 * GB, "held": 0, "drives": [{"mount": None, "free": 2 * GB, "own": True}]},
        )
        self.dq.space_also = ("/also",)  # one named in the settings is
        self.wait_for(lambda: self.dq._space.drive("/also"))
        self.free = 1 * GB
        with mock.patch.object(
            self.dq._space, "drive", lambda f: space.Drive(2, "/mnt/c", GB) if f == "/also" else None
        ):
            self.assertEqual(self.low("Sam")["drives"], [{"mount": "/mnt/c", "free": GB, "own": False}])

    def test_a_drive_that_stops_answering_does_not_hold_up_a_poll(self):
        self.dq.set_min_free(5 * GB)
        self.add("Ann", "a.bin")
        self.wait_for(lambda: self.low("Ann")["held"] == 1)
        dead = threading.Event()
        self.addCleanup(dead.set)

        def hang(_folder):
            dead.wait(30)
            raise OSError("gone")

        with mock.patch.object(space, "look", hang):
            time.sleep(0.3)  # the next question hangs
            began = time.monotonic()
            self.assertEqual(self.low("Ann")["held"], 1)
            self.assertLess(time.monotonic() - began, 1)


class RestartTests(test_state.StoreTests):
    def test_a_held_download_is_saved_and_restored(self):
        with mock.patch.object(space, "look", lambda f: space.Drive(1, "/", 10)):
            store, cq, dq = self.start(paused=False)
            dq.set_min_free(GB)
            dq.add([self.files_server.base + "/files/a.zip"], self.dir)
            deadline = time.monotonic() + 10
            while not dq.low_space():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
            self.stop(store, cq, dq)
        (saved,) = self.saved()["downloads"]
        # No file name: a waiting download without a .part must not lay claim to another one's.
        self.assertEqual((saved.get("filename"), saved.get("resume")), (None, None))
        store, cq, dq = self.start(paused=False)
        store.restore()
        dq.wait_idle()
        self.assertEqual([j.state for j in dq.jobs()], ["done"])


# Only this file's own test: the class is borrowed for its helpers.
for name in dir(test_state.StoreTests):
    if name.startswith("test_"):
        setattr(RestartTests, name, None)


class RealHarborTests(test_limits_watch.HarborUiTests):
    """A real ``harbor ui`` with a limit no drive has, and an extra folder that isn't there."""

    test_watch_folder_and_limits = None

    def launch(self):
        with open(self.env_file, "a") as f:
            f.write(f"HARBOR_MIN_FREE=900000G\nHARBOR_MIN_FREE_ALSO={self.dir / 'gone'}\n")
        super().launch()

    def test_holds_and_says_so(self):
        from helpers import FileServer

        server = FileServer()
        self.addCleanup(server.close)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = json.dumps({"urls": [server.base + "/files/a.bin"], "dest": str(self.dir)})
        conn.request("POST", "/api/download/add", body, {"Content-Type": "application/json"})
        self.assertEqual(conn.getresponse().status, 200)
        conn.close()
        deadline = time.monotonic() + 15
        while not (low := self.state()["download_low_space"])["held"]:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.1)
        st = self.state()
        self.assertEqual(st["downloads"][0]["waiting"], "space")
        self.assertEqual((low["limit"], len(low["drives"])), (900000 * GB, 1))
        self.assertTrue(Path(low["drives"][0]["mount"]).is_mount())
        note = "HARBOR_MIN_FREE_ALSO: a folder isn't there, so its drive isn't checked"
        self.assertIn(note, st["harbor"]["notes"])
        self.assertTrue(any("gone isn't there" in line for line in self.output))
        self.assertFalse((self.dir / "a.bin").exists())


del test_state, test_limits_watch  # so their tests don't run twice


if __name__ == "__main__":
    unittest.main()
