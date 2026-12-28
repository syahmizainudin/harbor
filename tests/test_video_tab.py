"""The Video tab: video-shelf mounted at /video and /api/video/, its permissions and first-load
grants, guests (who may watch, but not in a folder hidden from them), audit lines, downloads
indexed as they land, and ffprobe required at start-up."""

import base64
import http.client
import json
import shutil
import unittest
from pathlib import Path
from unittest import mock

from test_permissions import PW, HttpBase, fake_probe

from harbor.config import Settings
from harbor.events import Events
from harbor.module import Core, StartError
from harbor.modules import video as V
from harbor.perms import guest_may


def video(path: Path, data: bytes = b"0123456789" * 10) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class VideoTabTests(HttpBase):
    VIDEO = True

    def setUp(self):
        super().setUp()
        video(self.dir / "Series" / "Show" / "Show.S01E01.mkv")
        video(self.dir / "Series" / "Show" / "Show.S01E02.mkv")

    def guest(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        if body is not None:
            h["Content-Type"] = "application/json"
        conn.request(method, path, body=json.dumps(body).encode() if body is not None else None, headers=h)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw

    def add_folder(self):
        status, res = self.req("Ann", "POST", "/api/video/add-root", {"path": str(self.dir / "Series")})
        self.assertEqual(status, 200, res)
        self.video.scan()  # the API's own scan runs in a thread; this one is done when it returns
        return res

    def episode_id(self):
        sid = self.video.series_list()[0]["id"]
        return self.video.episodes_of(sid)[0]["id"]

    def test_admin_adds_a_folder_and_members_watch(self):
        root = self.add_folder()
        log = self.acc.audit_log(10, 0, "video folder added")["items"]
        self.assertEqual(log[0]["target"], root["path"])
        mo = self.req("Mo", "GET", "/api/state")[1]
        self.assertEqual(mo["video_can"], {"watch": True, "manage": False, "guest": False})
        self.assertIsNone(mo["video_scan"])
        series = self.req("Mo", "GET", "/api/video/series")[1]["series"]
        self.assertEqual([s["title"] for s in series], ["Show"])
        self.assertNotIn("folder", series[0])  # server paths only for managers
        self.assertEqual(self.req("Mo", "GET", "/api/video/roots")[0], 403)
        self.assertEqual(self.req("Mo", "POST", "/api/video/add-root", {"path": "/tmp"})[0], 403)
        self.assertEqual(self.req("Rea", "GET", "/api/video/series")[0], 200)  # Reader was granted watch too
        self.assertEqual(self.req("Ann", "POST", "/api/video/remove-root", {"id": root["id"]})[0], 200)
        log = self.acc.audit_log(10, 0, "video folder removed")["items"]
        self.assertEqual((log[0]["target"], log[0]["detail"]), (root["path"], "progress kept"))

    def test_progress_is_per_user_and_not_audited(self):
        self.add_folder()
        eid = self.episode_id()
        body = {"id": eid, "position": 300, "duration": 1440}
        self.assertEqual(self.req("Mo", "POST", "/api/video/progress", body)[1]["saved"], True)
        mo = self.req("Mo", "GET", f"/api/video/episode?id={eid}")[1]
        ann = self.req("Ann", "GET", f"/api/video/episode?id={eid}")[1]
        self.assertEqual((mo["position"], ann["position"]), (300, 0))
        actions = {x["action"] for x in self.acc.audit_log(100, 0, "")["items"]}
        self.assertFalse({a for a in actions if "progress" in a or "watch" in a}, actions)

    def test_without_video_watch_nothing(self):
        self.add_folder()
        rid = self.acc.role("Reader")["id"]
        status, res = self.req(
            "Ann", "POST", "/api/admin/role-update", {"id": rid, "perms": ["library.read"]}
        )
        self.assertEqual(status, 200, res)
        self.assertNotIn("video.watch", self.acc.role("Reader")["perms"])
        self.sid.pop("Rea", None)
        self.assertEqual(self.req("Rea", "GET", "/api/video/series")[0], 403)
        self.assertEqual(self.req("Rea", "GET", f"/api/video/stream?id={self.episode_id()}")[0], 403)
        self.assertFalse(self.req("Rea", "GET", "/api/state")[1]["video_can"]["watch"])

    def test_guests_watch_but_keep_nothing(self):
        self.add_folder()
        eid = self.episode_id()
        self.assertEqual(self.guest("GET", "/video")[0], 200)
        st = self.guest("GET", "/api/state")[1]
        self.assertEqual(st["video_can"], {"watch": True, "manage": False, "guest": True})
        self.assertEqual([s["title"] for s in self.guest("GET", "/api/video/series")[1]["series"]], ["Show"])
        status, body = self.guest("GET", f"/api/video/stream?id={eid}", headers={"Range": "bytes=0-9"})
        self.assertEqual((status, body), (206, b"0123456789"))
        self.assertEqual(
            self.guest("POST", "/api/video/progress", {"id": eid, "position": 60})[1]["saved"], False
        )
        self.assertEqual(self.video._q("SELECT count(*) FROM progress")[0][0], 0)
        # Favourites, watched marks, folders and the folder list need an account.
        sid = self.video.series_list()[0]["id"]
        self.assertEqual(self.guest("POST", "/api/video/favourite", {"id": sid})[0], 401)
        self.assertEqual(self.guest("POST", "/api/video/watched", {"ids": [eid]})[0], 401)
        self.assertEqual(self.guest("POST", "/api/video/add-root", {"path": "/tmp"})[0], 401)
        self.assertEqual(self.guest("GET", "/api/video/roots")[0], 401)

    def test_a_folder_hidden_from_guests(self):
        root = self.add_folder()
        eid = self.episode_id()
        self.assertEqual(
            self.req("Mo", "POST", "/api/admin/video-guests", {"id": root["id"], "guests": False})[0], 403
        )
        folders = self.req("Ann", "GET", "/api/state")[1]["admin_video_folders"]
        self.assertEqual(
            folders, [{"id": root["id"], "name": "Series", "path": root["path"], "guests": True}]
        )
        status, res = self.req("Ann", "POST", "/api/admin/video-guests", {"id": root["id"], "guests": False})
        self.assertEqual((status, res), (200, {"id": root["id"], "guests": False}))
        log = self.acc.audit_log(10, 0, "video guests changed")["items"]
        self.assertEqual((log[0]["target"], log[0]["detail"]), (root["path"], "guests no"))
        self.assertEqual(self.guest("GET", "/api/video/series")[1]["series"], [])
        for action in ("episode", "stream", "thumb", "subs"):
            self.assertEqual(self.guest("GET", f"/api/video/{action}?id={eid}&track=x0")[0], 404, action)
        self.assertEqual(len(self.req("Mo", "GET", "/api/video/series")[1]["series"]), 1)  # signed in: all
        self.assertEqual(
            self.req("Ann", "POST", "/api/admin/video-guests", {"id": 999, "guests": False})[0], 404
        )
        # Removing the folder drops its rule, so a folder added again later starts open.
        self.req("Ann", "POST", "/api/video/remove-root", {"id": root["id"]})
        self.assertEqual(self.acc.video_guest_hidden(), frozenset())

    def test_video_guests_without_watching_or_managing(self):
        """roles.manage alone may not open a folder to guests (they could then watch it signed out),
        and sees no server paths without video.manage."""
        root = self.add_folder()
        body = {"name": "Keeper", "perms": ["roles.manage"]}
        status, role = self.req("Ann", "POST", "/api/admin/role-add", body)
        self.assertEqual(status, 200, role)
        self.acc.add("Kim", PW, role="Keeper")
        self.assertNotIn("admin_video_folders", self.req("Kim", "GET", "/api/state")[1])
        hide = {"id": root["id"], "guests": False}
        self.assertEqual(self.req("Kim", "POST", "/api/admin/video-guests", hide)[0], 403)
        self.assertEqual(self.acc.video_guest_hidden(), frozenset())
        self.req(
            "Ann",
            "POST",
            "/api/admin/role-update",
            {"id": role["id"], "perms": ["roles.manage", "video.watch"]},
        )
        self.sid.pop("Kim", None)
        folders = self.req("Kim", "GET", "/api/state")[1]["admin_video_folders"]
        self.assertEqual(folders, [{"id": root["id"], "name": "Series", "guests": True}])  # no path
        self.assertEqual(self.req("Kim", "POST", "/api/admin/video-guests", hide)[0], 200)

    def test_reader_tokens_get_no_video(self):
        self.add_folder()
        _, token = self.acc.create_token(self.acc.get("Rea")["id"], "reader", scope="reader")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        auth = base64.b64encode(f"Rea:{token}".encode()).decode()
        conn.request("GET", "/api/video/series", headers={"Authorization": f"Basic {auth}"})
        status = conn.getresponse().status
        conn.close()
        self.assertEqual(status, 403)  # signed in, but a reader token is for GET /api/library/* only


class GuestRuleTests(unittest.TestCase):
    def test_only_named_video_actions(self):
        for action in ("series", "show", "episode", "stream", "thumb", "poster", "subs"):
            self.assertTrue(guest_may("GET", f"/api/video/{action}"), action)
        for action in ("roots", "anything-new", "series/x"):
            self.assertFalse(guest_may("GET", f"/api/video/{action}"), action)
        self.assertTrue(guest_may("POST", "/api/video/progress"))
        for action in ("watched", "favourite", "add-root", "remove-root", "scan"):
            self.assertFalse(guest_may("POST", f"/api/video/{action}"), action)
        self.assertTrue(guest_may("GET", "/video"))


class ModuleTests(unittest.TestCase):
    def setUp(self):
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def settings(self, **kw):
        return Settings(video=True, video_db=str(self.dir / "video.db"), **kw)

    def test_needs_ffprobe(self):
        core = Core(self.settings(video_ffprobe=str(self.dir / "no-ffprobe")), Events(), None)
        with self.assertRaises(StartError) as cm:
            V.MODULE.open(core)
        self.assertIn("ffprobe", cm.exception.lines[0])
        self.assertFalse((self.dir / "video.db").exists())

    def test_without_ffmpeg_a_note(self):
        fake = self.dir / "ffprobe"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        core = Core(
            self.settings(video_ffprobe=str(fake), video_ffmpeg=str(self.dir / "no-ffmpeg")), Events(), None
        )
        with mock.patch("harbor.modules.video.default_video_data", return_value=self.dir / "data"):
            lib = V.MODULE.open(core)
        self.addCleanup(lib.close)
        self.assertEqual(len(core.notes), 1)
        self.assertIn("ffmpeg not found", core.notes[0])

    def test_a_kept_download_is_indexed_off_the_worker(self):
        from videoshelf.library import Library

        lib = Library(self.dir / "video.db", data_dir=self.dir / "data", probe=fake_probe)
        self.addCleanup(lib.close)
        root = self.dir / "Series"
        video(root / "Show" / "Show.S01E01.mkv")
        lib.add_root(str(root))
        ev = Events()
        V.subscribe(ev, lib)
        new = video(root / "Show" / "Show.S01E02.mkv")
        with mock.patch("harbor.modules.video.threading.Thread") as thread:
            ev.notify("file.kept", new)
        target, args = thread.call_args.kwargs["target"], thread.call_args.kwargs["args"]
        thread.return_value.start.assert_called_once()
        target(*args)  # what the thread runs
        self.assertEqual(len(lib.episodes_of(lib.series_list()[0]["id"])), 2)
        target(self.dir / "elsewhere.mkv")  # outside the folders: nothing, no error

    def test_without_accounts_one_user_sees_all(self):
        from videoshelf.library import Library

        lib = Library(self.dir / "video.db", data_dir=self.dir / "data", probe=fake_probe)
        self.addCleanup(lib.close)
        api = V.apis_for(lib)["/api/video/"]
        self.assertEqual(api.state()["video_can"], {"watch": True, "manage": True, "guest": False})

    @unittest.skipUnless(shutil.which("ffprobe"), "needs ffprobe")
    def test_opens_with_real_ffprobe(self):
        core = Core(self.settings(), Events(), None)
        with mock.patch("harbor.modules.video.default_video_data", return_value=self.dir / "data"):
            lib = V.MODULE.open(core)
        self.addCleanup(lib.close)
        self.assertEqual(lib.root_ids(), set())


if __name__ == "__main__":
    unittest.main()
